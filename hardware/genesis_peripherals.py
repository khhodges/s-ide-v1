"""Exact-address LED/UART routing; reserved/unimplemented addresses reject."""
from amaranth import Elaboratable, Module, Mux, Signal

from .genesis_leds import GenesisLEDs, LED0, LED1
from .genesis_uart import GenesisUART, UART_TX, UART_STATUS


class GenesisPeripherals(Elaboratable):
    def __init__(self, bus, *, port_factory):
        self.bus = bus
        self.enabled = Signal()
        self.reset = Signal()
        self.leds = GenesisLEDs(port_factory("led_mmio"))
        self.uart = GenesisUART(port_factory("uart_mmio"))

    def elaborate(self, platform):
        m = Module()
        m.submodules.leds = self.leds
        m.submodules.uart = self.uart
        p, led, uart = self.bus, self.leds.bus, self.uart.bus
        led_selected = (p.address == LED0) | (p.address == LED1)
        uart_selected = (p.address == UART_TX) | (p.address == UART_STATUS)
        unknown_read = Signal()
        for device, selected in ((self.leds, led_selected), (self.uart, uart_selected)):
            q = device.bus
            m.d.comb += [
                device.enabled.eq(self.enabled), device.reset.eq(self.reset),
                q.address.eq(p.address), q.wdata.eq(p.wdata),
                q.read.eq(p.read & selected), q.write.eq(p.write & selected),
            ]
        m.d.comb += [
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & (
                ~(led_selected | uart_selected) | led.error | uart.error)),
            p.rvalid.eq(~self.reset & (led.rvalid | uart.rvalid | unknown_read)),
            p.rerror.eq(unknown_read | (led.rvalid & led.rerror) |
                       (uart.rvalid & uart.rerror)),
            p.rdata.eq(Mux(led.rvalid, led.rdata, uart.rdata)),
        ]
        m.d.sync += unknown_read.eq(
            p.ready & p.read & ~(led_selected | uart_selected))
        with m.If(self.reset):
            m.d.sync += unknown_read.eq(0)
        return m
