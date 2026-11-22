"""The two physical Wukong LEDs in the approved Artix7 MMIO window.

Each register is one bit (0 off, 1 on); all other values/addresses fault.
The caller supplies the checked-bus interface. No capability is minted here.
"""
from amaranth import Cat, Elaboratable, Module, Mux, Signal

LED0 = 0x40000000
LED1 = 0x40000004


class GenesisLEDs(Elaboratable):
    def __init__(self, bus):
        self.bus = bus
        self.enabled = Signal()
        self.reset = Signal()
        self.install_error = Signal()
        self.catastrophic = Signal()
        self.on = Signal(2)
        self.pins = Signal(2)  # Wukong physical LEDs are active low.

    def elaborate(self, platform):
        m = Module()
        p = self.bus
        selected = (p.address == LED0) | (p.address == LED1)
        m.d.comb += [
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & (
                ~selected | (p.read & p.write) | (p.write & (p.wdata > 1)))),
            self.pins.eq(Mux(
                self.reset | self.install_error | self.catastrophic,
                Cat(self.reset, ~(self.install_error | self.catastrophic)),
                ~self.on)),
        ]
        m.d.sync += [
            p.rvalid.eq(p.ready & p.read), p.rerror.eq(p.error),
            p.rdata.eq(Mux(p.address == LED1, self.on[1], self.on[0])),
        ]
        with m.If(self.reset):
            m.d.sync += [self.on.eq(0), p.rvalid.eq(0), p.rerror.eq(0), p.rdata.eq(0)]
        with m.Elif(p.ready & p.write & ~p.error):
            with m.If(p.address == LED0):
                m.d.sync += self.on[0].eq(p.wdata[0])
            with m.Else():
                m.d.sync += self.on[1].eq(p.wdata[0])
        return m
