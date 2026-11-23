"""Receive-only UART BREAK qualifier; no execution or installation reset."""
from amaranth import Elaboratable, Module, Signal


class GenesisBreakRX(Elaboratable):
    def __init__(self, *, clock_hz=25_000_000, baud=57600, bit_periods=20):
        if (type(clock_hz) is not int or type(baud) is not int or
                type(bit_periods) is not int or baud <= 0 or
                clock_hz // baud < 2 or bit_periods < 11):
            raise ValueError("BREAK requires valid clock/baud and at least 11 bits")
        self.cycles = (clock_hz // baud) * bit_periods
        self.rx = Signal(init=1)
        self.blocked, self.recovered = Signal(), Signal()

    def elaborate(self, platform):
        m = Module()
        sync = Signal(2, init=3)
        low = Signal(range(self.cycles + 1))
        high = Signal(range(self.cycles + 1))
        m.d.sync += [sync.eq((sync << 1) | self.rx), self.recovered.eq(0)]
        with m.If(~self.blocked):
            with m.If(sync[1]):
                m.d.sync += low.eq(0)
            with m.Elif(low == self.cycles - 1):
                m.d.sync += [self.blocked.eq(1), high.eq(0), low.eq(0)]
            with m.Else():
                m.d.sync += low.eq(low + 1)
        with m.Else():
            with m.If(~sync[1]):
                m.d.sync += high.eq(0)
            with m.Elif(high == self.cycles - 1):
                m.d.sync += [self.blocked.eq(0), self.recovered.eq(1),
                             high.eq(0), low.eq(0)]
            with m.Else():
                m.d.sync += high.eq(high + 1)
        return m
