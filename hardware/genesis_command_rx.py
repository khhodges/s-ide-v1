"""Strict Genesis command framing, with bounded prefix storage only.

Short commands cannot reach CSI3 until exact frame closure. BEGIN alone is
provisional: replay its validated header, then stream payload into held RAM.
The producer must leave 16 system clocks after a BEGIN header and after a
short command closes. Real UART byte timing exceeds this; overrun fails
explicitly rather than dropping bytes. GenesisSerial owns active composition.
"""
from amaranth import Array, Cat, Elaboratable, Module, Mux, Signal
from shared.genesis_image import METADATA_BYTES


class GenesisCommandRX(Elaboratable):
    def __init__(self, *, clock_hz=25_000_000, image_bytes=131072,
                 allow_lazy=False, allow_inspect=False):
        if type(clock_hz) is not int or clock_hz <= 0:
            raise ValueError("clock_hz must be a positive integer")
        if type(image_bytes) is not int or not 0 < image_bytes <= 131072:
            raise ValueError("image_bytes must fit the approved allocation")
        self.clock_hz, self.image_bytes = clock_hz, image_bytes
        self.allow_lazy = allow_lazy
        self.allow_inspect = allow_inspect
        self.valid, self.uart_error, self.recover = Signal(), Signal(), Signal()
        self.byte = Signal(8)
        self.transport_valid, self.transport_error = Signal(), Signal()
        self.transport_byte = Signal(8)
        self.command_valid, self.command_sent = Signal(), Signal()
        self.inspect_valid = Signal()
        self.request_id, self.epoch = Signal(32), Signal(32)
        self.operation = Signal(8)
        self.failed, self.provisional_begin = Signal(), Signal()
        self.provisional_lazy, self.lazy_begin = Signal(), Signal()
        self.lazy_valid, self.lazy_error = Signal(), Signal()
        self.lazy_byte = Signal(8)

    def elaborate(self, platform):
        m = Module()
        maximum = 22 + METADATA_BYTES + 32 + self.image_bytes
        active, escaped, replaying = Signal(), Signal(), Signal()
        count, expected = Signal(range(maximum + 1)), Signal(range(maximum + 1))
        header = Signal(176)
        replay_index = Signal(4)
        gap = Signal(range(self.clock_hz * 2))
        decoded = Mux(escaped, self.byte ^ 0x20, self.byte)
        boundary, escape = self.byte == 0x7e, self.byte == 0x7d
        escape_ok = (self.byte == 0x5e) | (self.byte == 0x5d)
        content = self.valid & active & ~boundary & (~escape | escaped)
        candidate = Cat(decoded, header[:168])
        op, length = candidate[88:96], candidate[:32]
        lazy_bytes = length - 48
        valid_header = (
            (candidate[168:176] == 1) & (candidate[160:168] == 2) &
            (candidate[128:160] != 0) &
            (candidate[96:128] == int.from_bytes(b"CSI3", "big")) &
            (candidate[64:88] == 0) &
            (((op == 1) & (length == self.image_bytes)) |
             (((op == 0) | ((op >= 2) & (op <= 4))) & (length == 0)) |
             ((op == 5) & self.allow_lazy & (length >= 304) & (length <= 131120) &
              ((lazy_bytes & (lazy_bytes - 1)) == 0)) |
             ((op == 6) & self.allow_inspect & (length == 0))))
        fault = Signal()
        m.d.comb += [
            fault.eq(~self.failed & (
                self.uart_error | (self.valid & replaying) |
                (active & ~self.valid & (gap == self.clock_hz * 2 - 1)) |
                (self.valid & ~replaying & (
                    (~active & ~boundary) |
                    (active & boundary & (escaped | (count < 22) |
                                           (count != expected))) |
                    (active & ~boundary & escaped & ~escape_ok) |
                    (content & (count >= expected) & (count >= 22)) |
                    (content & (count == 0) & (decoded != 1)) |
                    (content & (count == 1) & (decoded != 2)) |
                    (content & (count == 21) & ~valid_header))))),
            self.transport_error.eq(fault & ~self.provisional_lazy),
            self.lazy_error.eq(fault & self.provisional_lazy),
            self.lazy_valid.eq(~self.failed & ~fault & ~self.recover &
                               content & self.provisional_lazy & (count >= 22)),
            self.lazy_byte.eq(decoded),
            self.transport_valid.eq(~self.failed & ~fault & ~self.recover & (
                replaying | (content & self.provisional_begin & (count >= 22)))),
            self.transport_byte.eq(Mux(
                replaying,
                Array(header[i:i + 8] for i in range(120, -1, -8))[replay_index],
                decoded)),
        ]
        m.d.sync += [self.command_valid.eq(0), self.command_sent.eq(0),
                     self.lazy_begin.eq(0), self.inspect_valid.eq(0)]
        with m.If(self.recover):
            m.d.sync += [
                self.failed.eq(0), active.eq(0), escaped.eq(0), replaying.eq(0),
                count.eq(0), expected.eq(0), header.eq(0), replay_index.eq(0),
                gap.eq(0), self.provisional_begin.eq(0),
                self.provisional_lazy.eq(0),
                self.request_id.eq(0), self.operation.eq(0), self.epoch.eq(0)]
        with m.Elif(fault):
            m.d.sync += [
                self.failed.eq(1), active.eq(0), replaying.eq(0),
                self.provisional_begin.eq(0), escaped.eq(0)]
        with m.Elif(~self.failed):
            with m.If(active & ~self.valid & ~replaying):
                m.d.sync += gap.eq(gap + 1)
            with m.If(replaying):
                with m.If(replay_index == 15):
                    m.d.sync += [replaying.eq(0), self.command_sent.eq(1)]
                with m.Else():
                    m.d.sync += replay_index.eq(replay_index + 1)
            with m.Elif(self.valid):
                m.d.sync += gap.eq(0)
                with m.If(boundary):
                    with m.If(~active):
                        m.d.sync += [
                            active.eq(1), count.eq(0), expected.eq(22),
                            header.eq(0), escaped.eq(0),
                            self.provisional_begin.eq(0)]
                        m.d.sync += self.provisional_lazy.eq(0)
                    with m.Else():
                        m.d.sync += [
                            active.eq(0), self.command_valid.eq(1),
                            escaped.eq(0)]
                        with m.If(self.operation == 6):
                            # Read-only live inspection: never enters StarterTransport.
                            m.d.sync += self.inspect_valid.eq(1)
                        with m.Elif(~self.provisional_begin & ~self.provisional_lazy):
                            m.d.sync += [replaying.eq(1), replay_index.eq(0)]
                with m.Elif(escape & ~escaped):
                    m.d.sync += escaped.eq(1)
                with m.Else():
                    m.d.sync += [escaped.eq(0), count.eq(count + 1)]
                    with m.If(count < 22):
                        m.d.sync += header.eq(candidate)
                        with m.If(count == 21):
                            m.d.sync += [
                                self.request_id.eq(candidate[128:160]),
                                self.operation.eq(op),
                                self.epoch.eq(candidate[32:64])]
                            with m.If(op == 1):
                                m.d.sync += [
                                    self.provisional_begin.eq(1),
                                    expected.eq(maximum),
                                    replaying.eq(1), replay_index.eq(0)]
                            with m.Elif(op == 5):
                                m.d.sync += [
                                    self.provisional_lazy.eq(1),
                                    expected.eq(22 + length), self.lazy_begin.eq(1)]
        return m
