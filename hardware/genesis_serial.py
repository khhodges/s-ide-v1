"""Genesis-only typed serial composition; legacy candidate wiring is unchanged.

One in-flight control operation and one frozen reply slot. Unsupported
pipelining is a stream fault, not a silently dropped reply. Application types
are assigned here, never by application code. TX custody outlives core reset.
"""
from amaranth import Cat, Const, Elaboratable, Module, Mux, Signal

from hardware.genesis_command_rx import GenesisCommandRX
from hardware.genesis_frame_tx import GenesisFrameTX


class GenesisSerial(Elaboratable):
    def __init__(self, transport, application, *, clock_hz=25_000_000,
                 lazy=None, metadata=None):
        self.transport, self.application = transport, application
        self.lazy = lazy
        self.metadata = metadata
        allow_inspect = metadata is not None
        self.ingress = GenesisCommandRX(
            clock_hz=clock_hz, allow_lazy=lazy is not None,
            allow_inspect=allow_inspect)
        self.encoder = GenesisFrameTX(
            allow_lazy=lazy is not None, allow_inspect=allow_inspect)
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
        reply_kind = Signal(8, init=3)
        reply_id, reply_epoch = Signal(32), Signal(32)
        reply_op, reply_result, reply_state = Signal(8), Signal(8), Signal(8)
        reply_dest_base, reply_dest_words = Signal(32), Signal(32)
        # Latched last RAM-verified DRX1 destination for the current epoch.
        last_lazy_valid = Signal()
        last_lazy_epoch = Signal(32)
        last_lazy_base, last_lazy_words = Signal(32), Signal(32)
        last_lazy_slot = Signal(16)
        # Snapshotted read-only INSPECT fields (only emitted when metadata is wired).
        insp_root_base = Signal(32)
        insp_w0, insp_w1 = Signal(32), Signal(32)
        insp_w3, insp_w4 = Signal(32), Signal(32)
        insp_lazy_base, insp_lazy_words = Signal(32), Signal(32)
        insp_lazy_slot, insp_flags = Signal(16), Signal(16)
        overflow = Signal()
        # A fresh opening delimiter is legal only with room for its outcome.
        # BEGIN's pending flag is set only when its header is replayed, so
        # remaining bytes of that already-open frame continue streaming.
        inside = Signal()
        live_state = ctl.state | Mux(
            (ctl.state == ctl.RUNNING) & self.fault_catastrophic, 0x80, 0)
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
            tx.kind.eq(Mux(reply_pending, reply_kind, 1)),
            tx.application.eq(app.tx_data),
            tx.request_id.eq(reply_id), tx.command.eq(reply_op),
            tx.result.eq(reply_result), tx.state.eq(reply_state),
            tx.epoch.eq(reply_epoch),
            tx.dest_base.eq(reply_dest_base),
            tx.dest_words.eq(reply_dest_words),
            tx.inspect_root_base.eq(insp_root_base),
            tx.inspect_header_word0.eq(insp_w0),
            tx.inspect_header_word1.eq(insp_w1),
            tx.inspect_header_word3.eq(insp_w3),
            tx.inspect_header_word4.eq(insp_w4),
            tx.inspect_last_lazy_base.eq(insp_lazy_base),
            tx.inspect_last_lazy_words.eq(insp_lazy_words),
            tx.inspect_last_lazy_slot.eq(insp_lazy_slot),
            tx.inspect_flags.eq(insp_flags),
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
        with m.If(rx.command_valid & (rx.operation != 6)):
            m.d.sync += closed.eq(1)
        # Clear last-verified Lazy record whenever a new image load starts or epoch changes.
        loading_state = getattr(ctl, "LOADING", 1)
        with m.If((ctl.state == loading_state) | (ctl.epoch != last_lazy_epoch)):
            m.d.sync += [last_lazy_valid.eq(0), last_lazy_base.eq(0),
                         last_lazy_words.eq(0), last_lazy_slot.eq(0)]
        lazy_complete, lazy_ok = Const(1), Const(0)
        lazy_base_val, lazy_words_val, lazy_slot_val = Const(0, 32), Const(0, 32), Const(0, 16)
        receiver_owned = Const(0)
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
            lazy_base_val = w.frozen_base
            lazy_words_val = w.frozen_words
            lazy_slot_val = w.frozen_slot
            receiver_owned = w.owned
        terminal = (Mux(operation == 5, lazy_complete,
                       (operation != 2) | (ctl.state == ctl.READY) |
                       (ctl.state == ctl.FAILED)) | ~accepted)
        with m.If(pending & closed & outcome & terminal & ~reply_pending):
            is_lazy_op = operation == 5
            lazy_verified_ok = is_lazy_op & accepted & lazy_ok
            m.d.sync += [
                reply_pending.eq(1),
                reply_kind.eq(Mux(is_lazy_op, 5, 3)),
                reply_id.eq(request_id),
                reply_op.eq(operation), reply_epoch.eq(ctl.epoch),
                reply_state.eq(live_state),
                reply_result.eq(~accepted | ((operation == 2) &
                                              (ctl.state != ctl.READY)) |
                                (is_lazy_op & ~lazy_ok)),
                reply_dest_base.eq(Mux(lazy_verified_ok, lazy_base_val, 0)),
                reply_dest_words.eq(Mux(lazy_verified_ok, lazy_words_val, 0)),
                pending.eq(0), closed.eq(0), outcome.eq(0)]
            with m.If(lazy_verified_ok):
                m.d.sync += [
                    last_lazy_valid.eq(1),
                    last_lazy_epoch.eq(ctl.epoch),
                    last_lazy_base.eq(lazy_base_val),
                    last_lazy_words.eq(lazy_words_val),
                    last_lazy_slot.eq(lazy_slot_val),
                ]
        if self.metadata is not None:
            md = self.metadata
            meta_live = md.valid & (md.bound_epoch == ctl.epoch)
            lazy_live = last_lazy_valid & (last_lazy_epoch == ctl.epoch)
            with m.If(rx.inspect_valid & ~pending & ~reply_pending):
                m.d.sync += [
                    reply_pending.eq(1),
                    reply_kind.eq(6),
                    reply_id.eq(rx.request_id),
                    reply_op.eq(6),
                    reply_result.eq(0),
                    reply_state.eq(live_state),
                    reply_epoch.eq(ctl.epoch),
                    insp_root_base.eq(Mux(meta_live, md.bound_namespace[32:64], 0)),
                    insp_w0.eq(Mux(meta_live, md.bound_header_word0, 0)),
                    insp_w1.eq(Mux(meta_live, md.bound_header_word1, 0)),
                    insp_w3.eq(Mux(meta_live, md.bound_header_word3, 0)),
                    insp_w4.eq(Mux(meta_live, md.bound_header_word4, 0)),
                    insp_lazy_base.eq(Mux(lazy_live, last_lazy_base, 0)),
                    insp_lazy_words.eq(Mux(lazy_live, last_lazy_words, 0)),
                    insp_lazy_slot.eq(Mux(lazy_live, last_lazy_slot, 0)),
                    insp_flags.eq(Cat(meta_live, lazy_live, receiver_owned, Const(0, 13))),
                ]
        with m.If(reply_pending & tx.accepted):
            m.d.sync += reply_pending.eq(0)
        with m.If(rx.transport_error | self.recover):
            m.d.sync += [
                pending.eq(0), closed.eq(0), outcome.eq(0), inside.eq(0),
                reply_pending.eq(0)]
        return m
