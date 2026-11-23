"""Mode-0, MSB-first byte shifter. Only clock enables, no derived clock domain."""
from amaranth import Cat, Elaboratable, Module, Mux, Signal, Value


def crc_byte(crc, byte, width, polynomial):
    """Unrolled CRC update, usable with Amaranth values (CRC7 or CRC16)."""
    value, byte = crc, Value.cast(byte)
    for bit in range(7, -1, -1):
        feedback = value[width - 1] ^ byte[bit]
        value = ((value << 1) ^ Mux(feedback, polynomial, 0))[:width]
    return value


class SDSPIByte(Elaboratable):
    def __init__(self, *, init_divider=128, transfer_divider=4):
        if any(type(d) is not int or d < 2 or d % 2
               for d in (init_divider, transfer_divider)):
            raise ValueError("SPI dividers must be positive even integers >= 2")
        self.dividers = init_divider, transfer_divider
        self.reset = Signal()
        self.fast = Signal()
        self.start = Signal()
        self.tx = Signal(8, init=255)
        self.rx = Signal(8)
        self.ready = Signal()
        self.done = Signal()
        self.sck = Signal()
        self.mosi = Signal(init=1)
        self.miso = Signal(init=1)

    def elaborate(self, platform):
        m = Module()
        active, clock = Signal(), Signal()
        count = Signal(range(max(self.dividers) // 2))
        half = Signal(range(max(self.dividers) // 2 + 1))
        left = Signal(4)
        tx, rx = Signal(8), Signal(8)
        m.d.comb += [
            self.ready.eq(~active & ~self.reset),
            self.sck.eq(clock & ~self.reset),
            self.mosi.eq(Mux(active & ~self.reset, tx[7], 1)),
        ]
        m.d.sync += self.done.eq(0)
        with m.If(self.reset):
            m.d.sync += [active.eq(0), clock.eq(0), count.eq(0),
                         self.done.eq(0), self.rx.eq(0)]
        with m.Elif(~active):
            with m.If(self.start):
                m.d.sync += [
                    active.eq(1), tx.eq(self.tx), rx.eq(0), left.eq(8),
                    half.eq(Mux(self.fast, self.dividers[1] // 2,
                                self.dividers[0] // 2)),
                    count.eq(Mux(self.fast, self.dividers[1] // 2 - 1,
                                 self.dividers[0] // 2 - 1)),
                ]
        with m.Elif(count != 0):
            m.d.sync += count.eq(count - 1)
        with m.Else():
            m.d.sync += [count.eq(half - 1), clock.eq(~clock)]
            with m.If(~clock):
                m.d.sync += rx.eq(Cat(self.miso, rx[:7]))
            with m.Else():
                with m.If(left == 1):
                    m.d.sync += [active.eq(0), self.done.eq(1), self.rx.eq(rx)]
                with m.Else():
                    m.d.sync += [left.eq(left - 1), tx.eq(tx << 1)]
        return m
