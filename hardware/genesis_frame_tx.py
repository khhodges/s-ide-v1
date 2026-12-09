"""Fixed-size Genesis output framing, composed by GenesisSerial.

submit/ready captures a complete typed record. accepted acknowledges custody,
not wire completion. A producer must withdraw submit after that handshake.
producer_reset blocks new captures but NEVER cancels a captured frame.
The encoder must not share an application ResetInserter/reset domain.

tx_ack consumes exactly one offered byte (as in UartPacketArbiter). tx_req
remains asserted through the closing boundary, where tx_last is asserted.
Only fixed-size APP/REPLY/EVENT records are supported; no image buffering,
command reception, reply attribution, arbitration or authorization is added.
"""
from amaranth import Cat, Const, Elaboratable, Module, Mux, Signal


def _big_endian(value):
    return Cat(*(value[i:i + 8] for i in (24, 16, 8, 0)))


def _big_endian_16(value):
    return Cat(value[8:16], value[0:8])


class GenesisFrameTX(Elaboratable):
    def __init__(self, *, allow_lazy=False, allow_inspect=False):
        self.allow_lazy = allow_lazy
        self.allow_inspect = allow_inspect
        self.submit = Signal()
        self.ready = Signal()
        self.accepted = Signal()
        self.rejected = Signal()
        self.producer_reset = Signal()
        self.kind = Signal(8)
        self.application = Signal(8)
        self.request_id = Signal(32)
        self.command = Signal(8)
        self.result = Signal(8)
        self.state = Signal(8)
        self.epoch = Signal(32)
        # Optional fields for Kind.LAZY_RECEIPT (5) and Kind.INSPECT (6).
        self.dest_base = Signal(32)
        self.dest_words = Signal(32)
        self.inspect_root_base = Signal(32)
        self.inspect_header_word0 = Signal(32)
        self.inspect_header_word1 = Signal(32)
        self.inspect_header_word3 = Signal(32)
        self.inspect_header_word4 = Signal(32)
        self.inspect_last_lazy_base = Signal(32)
        self.inspect_last_lazy_words = Signal(32)
        self.inspect_last_lazy_slot = Signal(16)
        self.inspect_flags = Signal(16)
        self.busy = Signal()
        self.tx_req = Signal()
        self.tx_data = Signal(8)
        self.tx_last = Signal()
        self.tx_ack = Signal()

    def elaborate(self, platform):
        m = Module()
        # Version + kind + largest enabled body:
        #   base (REPLY=11B) -> 13B, lazy (LAZY_RECEIPT=19B) -> 21B,
        #   inspect (INSPECT=42B) -> 44B.
        max_bytes = 44 if self.allow_inspect else (21 if self.allow_lazy else 13)
        content = Signal(max_bytes * 8)
        length = Signal(range(max_bytes + 1))
        index = Signal(range(max_bytes))
        phase = Signal(2)  # idle, opening boundary, content, closing boundary
        escaped = Signal()
        byte = content.word_select(index, 8)
        reserved = (byte == 0x7e) | (byte == 0x7d)
        # Bit 7 (0x80) reports latched core.fault_catastrophic while RUNNING (4).
        valid_reply_state = (self.state <= 5) | (self.state == (4 | 0x80))
        valid_record = (
            (self.kind == 1) |
            ((self.kind == 3) & (self.request_id != 0) &
             (self.command <= (5 if self.allow_lazy else 4)) &
             (self.result <= 1) & valid_reply_state) |
            ((self.kind == 4) & (self.state <= 5)) |
            (Const(int(self.allow_lazy)) & (self.kind == 5) &
             (self.request_id != 0) & (self.command == 5) &
             (self.result <= 1) & valid_reply_state) |
            (Const(int(self.allow_inspect)) & (self.kind == 6) &
             (self.request_id != 0) & (self.result <= 1) & valid_reply_state))
        m.d.comb += [
            self.busy.eq(phase != 0),
            self.ready.eq(~self.busy & ~self.producer_reset),
            self.accepted.eq(self.submit & self.ready & valid_record),
            self.rejected.eq(self.submit & self.ready & ~valid_record),
            self.tx_req.eq(self.busy),
            self.tx_last.eq(phase == 3),
            self.tx_data.eq(Mux(
                phase == 2,
                Mux(escaped, byte ^ 0x20, Mux(reserved, 0x7d, byte)),
                0x7e)),
        ]
        with m.If(self.accepted):
            m.d.sync += [phase.eq(1), index.eq(0), escaped.eq(0)]
            with m.Switch(self.kind):
                with m.Case(1):
                    m.d.sync += [
                        content.eq(Cat(Const(1, 8), self.kind, self.application)),
                        length.eq(3)]
                with m.Case(3):
                    m.d.sync += [
                        content.eq(Cat(
                            Const(1, 8), self.kind, _big_endian(self.request_id),
                            self.command, self.result, self.state,
                            _big_endian(self.epoch))),
                        length.eq(13)]
                with m.Case(4):
                    m.d.sync += [
                        content.eq(Cat(Const(1, 8), self.kind, self.state,
                                       _big_endian(self.epoch))),
                        length.eq(7)]
                if self.allow_lazy:
                    with m.Case(5):
                        m.d.sync += [
                            content.eq(Cat(
                                Const(1, 8), self.kind,
                                _big_endian(self.request_id),
                                self.command, self.result, self.state,
                                _big_endian(self.epoch),
                                _big_endian(self.dest_base),
                                _big_endian(self.dest_words))),
                            length.eq(21)]
                if self.allow_inspect:
                    with m.Case(6):
                        m.d.sync += [
                            content.eq(Cat(
                                Const(1, 8), self.kind,
                                _big_endian(self.request_id),
                                self.result, self.state,
                                _big_endian(self.epoch),
                                _big_endian(self.inspect_root_base),
                                _big_endian(self.inspect_header_word0),
                                _big_endian(self.inspect_header_word1),
                                _big_endian(self.inspect_header_word3),
                                _big_endian(self.inspect_header_word4),
                                _big_endian(self.inspect_last_lazy_base),
                                _big_endian(self.inspect_last_lazy_words),
                                _big_endian_16(self.inspect_last_lazy_slot),
                                _big_endian_16(self.inspect_flags))),
                            length.eq(44)]
        with m.If(self.tx_req & self.tx_ack):
            with m.Switch(phase):
                with m.Case(1):
                    m.d.sync += phase.eq(2)
                with m.Case(2):
                    with m.If(reserved & ~escaped):
                        m.d.sync += escaped.eq(1)
                    with m.Else():
                        m.d.sync += escaped.eq(0)
                        with m.If(index == length - 1):
                            m.d.sync += phase.eq(3)
                        with m.Else():
                            m.d.sync += index.eq(index + 1)
                with m.Case(3):
                    m.d.sync += phase.eq(0)
        return m
