"""Application TX/STATUS only; no RX, control registers, or capability authority."""
from amaranth import Elaboratable, Module, Signal

UART_TX = 0x40000040
UART_STATUS = 0x40000044


class GenesisUART(Elaboratable):
    def __init__(self, bus):
        self.bus = bus
        self.enabled = Signal()
        self.reset = Signal()
        self.wire_busy = Signal()
        self.wire_done = Signal()
        self.installer_busy = Signal()
        self.pending = Signal()
        self.busy = Signal()
        self.tx_req = Signal()
        self.tx_data = Signal(8)
        self.tx_ack = Signal()

    def elaborate(self, platform):
        m = Module()
        p = self.bus
        m.d.comb += [
            self.busy.eq(self.reset | self.pending | self.wire_busy |
                         self.wire_done | self.installer_busy),
            self.tx_req.eq(self.pending & ~self.reset),
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & (
                (p.read & p.write) |
                (p.read & (p.address != UART_STATUS)) |
                (p.write & ((p.address != UART_TX) | (p.wdata > 255) | self.pending)))),
        ]
        m.d.sync += [
            p.rvalid.eq(p.ready & p.read), p.rerror.eq(p.error),
            p.rdata.eq(self.busy),
        ]
        with m.If(self.reset):
            m.d.sync += [
                self.pending.eq(0), self.tx_data.eq(0),
                p.rvalid.eq(0), p.rerror.eq(0), p.rdata.eq(0),
            ]
        with m.Else():
            with m.If(self.tx_req & self.tx_ack):
                m.d.sync += self.pending.eq(0)
            with m.If(p.ready & p.write & ~p.error):
                m.d.sync += [self.pending.eq(1), self.tx_data.eq(p.wdata[:8])]
        return m
