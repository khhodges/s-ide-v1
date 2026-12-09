"""Genesis-only typed serial composition; legacy candidate wiring is unchanged.

One in-flight control operation and one frozen reply slot. Unsupported
pipelining is a stream fault, not a silently dropped reply. Application types
are assigned here, never by application code. TX custody outlives core reset.
"""
from amaranth import Const, Elaboratable, Module, Mux, Signal

from hardware.genesis_command_rx import GenesisCommandRX
from hardware.genesis_frame_tx import GenesisFrameTX


class GenesisSerial(Elaboratable):
    def __init__(self, transport, application, *, clock_hz=25_000_000, lazy=None):
        self.transport, self.application = transport, application
        self.lazy = lazy
        self.ingress = GenesisCommandRX(clock_hz=clock_hz, allow_lazy=lazy is not None)
        self.encoder = GenesisFrameTX(allow_lazy=lazy is not None)
        self.valid, self.error, self.recover = Signal(), Signal(), Signal()
        self.byte = Signal(8)
        self.ready, self.tx_start = Signal(), Signal()
        self.tx_data = Signal(8)
        self.fault_catastrophic = Signal()
        self.application_blocked = Signal()
        self.failed = Signal()

    def elaborate(self, platform):
        m = Module()
        m.submodules.ingress = rx = self.ingress
        m.submodules.encoder = tx = self.encoder
        tr, app, ctl = self.transport, self.application, self.transport.control
        pending, closed, outcome, accepted = Signal(), Signal(), Signal(), Signal()
        request_id, operation = Signal(32), Signal(8)
        reply_pending = Signal()
        reply_id, reply_epoch = Signal(32), Signal(32)
        reply_op, reply_result, reply_state = Signal(8), Signal(8), Signal(8)
        overflow = Signal()
        # A fresh opening delimiter is legal only with room for its outcome.
        # BEGIN's pending flag is set only when its header is replayed, so
        # remaining bytes of that already-open frame continue streaming.
        inside = Signal()
        m.d.comb += [
            overflow.eq(self.valid & (self.byte == 0x7e) & ~inside &
                        (pending | reply_pending)),
            rx.valid.eq(self.valid),
            rx.byte.eq(self.byte),
            rx.uart_error.eq(self.error | overflow |
                (tr.response_valid & (tr.response_operation == 1) &
                 ~tr.response_accepted)),
            rx.recover.eq(self.recover),
            self.failed.eq(rx.failed),
            tr.maintenance.eq(1),
            tr.valid.eq(rx.transport_valid),
            tr.byte.eq(rx.transport_byte),
            tr.error.eq(rx.transport_error | self.recover),
            # Historical status output is not used as a reply. Drain it so it
            # cannot obstruct the separate typed outcome producer.
            tr.tx_ack.eq(tr.tx_req),
            tx.submit.eq(reply_pending | app.tx_req),
            tx.kind.eq(Mux(reply_pending, 3, 1)),
            tx.application.eq(app.tx_data),
            tx.request_id.eq(reply_id), tx.command.eq(reply_op),
            tx.result.eq(reply_result), tx.state.eq(reply_state),
            tx.epoch.eq(reply_epoch),
            tx.tx_ack.eq(self.ready & tx.tx_req),
            self.tx_start.eq(self.ready & tx.tx_req),
            self.tx_data.eq(tx.tx_data),
            app.tx_ack.eq(tx.accepted & ~reply_pending),
            self.application_blocked.eq(pending | reply_pending | tx.busy),
        ]
        with m.If(self.valid & (self.byte == 0x7e) & ~rx.failed):
            m.d.sync += inside.eq(~inside)
        with m.If(tr.response_valid):
            m.d.sync += [
                pending.eq(1), outcome.eq(1), accepted.eq(tr.response_accepted),
                request_id.eq(rx.request_id), operation.eq(rx.operation)]
        with m.If(rx.command_valid):
            m.d.sync += closed.eq(1)
        lazy_complete, lazy_ok = Const(1), Const(0)
        if self.lazy is not None:
            direct = self.lazy
            u, r = direct.ingress, direct.ingress.receiver
            w = r.window
            lazy_closed, lazy_active = Signal(), Signal()
            lazy_authorized = ((ctl.state == ctl.RUNNING) &
                               (rx.epoch == ctl.epoch) & w.owned &
                               (u.state == u.HEADER))
            m.d.comb += [
                u.byte_valid.eq(rx.lazy_valid & lazy_active),
                u.byte.eq(rx.lazy_byte),
                u.byte_error.eq(rx.lazy_error | (rx.lazy_valid & ~lazy_active)),
                direct.cancel.eq(rx.lazy_error | self.recover |
                                 (rx.lazy_begin & ~lazy_authorized)),
                r.transport_complete.eq(lazy_closed),
            ]
            with m.If(rx.lazy_begin):
                m.d.sync += [
                    pending.eq(1), outcome.eq(1), closed.eq(0),
                    accepted.eq(lazy_authorized), lazy_active.eq(lazy_authorized),
                    request_id.eq(rx.request_id), operation.eq(5), lazy_closed.eq(0)]
            with m.If(rx.command_valid & (rx.operation == 5) & lazy_active):
                m.d.sync += lazy_closed.eq(1)
            with m.If(w.start_accepted | ~w.owned | self.recover | rx.lazy_error):
                m.d.sync += [lazy_closed.eq(0), lazy_active.eq(0)]
            lazy_ok = r.verified
            lazy_complete = (r.verified | r.digest_error | direct.memory_error |
                             u.protocol_error | (w.state == w.FAILED))
        terminal = (Mux(operation == 5, lazy_complete,
                       (operation != 2) | (ctl.state == ctl.READY) |
                       (ctl.state == ctl.FAILED)) | ~accepted)
        with m.If(pending & closed & outcome & terminal & ~reply_pending):
            m.d.sync += [
                reply_pending.eq(1), reply_id.eq(request_id),
                reply_op.eq(operation), reply_epoch.eq(ctl.epoch),
                reply_state.eq(
                    ctl.state | Mux(
                        (ctl.state == ctl.RUNNING) & self.fault_catastrophic,
                        0x80, 0)),
                reply_result.eq(~accepted | ((operation == 2) &
                                              (ctl.state != ctl.READY)) |
                                ((operation == 5) & ~lazy_ok)),
                pending.eq(0), closed.eq(0), outcome.eq(0)]
        with m.If(reply_pending & tx.accepted):
            m.d.sync += reply_pending.eq(0)
        with m.If(rx.transport_error | self.recover):
            m.d.sync += [
                pending.eq(0), closed.eq(0), outcome.eq(0), inside.eq(0),
                reply_pending.eq(0)]
        return m
