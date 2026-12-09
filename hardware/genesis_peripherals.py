"""Shared Artix7 LED/UART/SD/Ethernet routing; reserved/unimplemented addresses reject."""
from amaranth import Elaboratable, Module, Mux, Signal

from .genesis_leds import GenesisLEDs, LED0, LED1
from .genesis_uart import GenesisUART, UART_TX, UART_STATUS
from .genesis_sd import GenesisSD, SD_COMMAND, SD_BLOCK_BYTES
from .genesis_eth import GenesisEth, ETH_COMMAND, ETH_CAPABILITIES


class GenesisPeripherals(Elaboratable):
    def __init__(self, bus, *, port_factory, clock_hz=25_000_000, sd=None, eth=None):
        self.bus = bus
        self.enabled = Signal()
        self.reset = Signal()
        self.leds = GenesisLEDs(port_factory("led_mmio"))
        self.uart = GenesisUART(port_factory("uart_mmio"))
        self.sd = (sd if sd is not None else
                   GenesisSD(port_factory("sd_mmio"), clock_hz=clock_hz))
        self.eth = (eth if eth is not None else
                    GenesisEth(port_factory("eth_mmio"), clock_hz=clock_hz))

    def elaborate(self, platform):
        m = Module()
        m.submodules.leds = self.leds
        m.submodules.uart = self.uart
        m.submodules.sd = self.sd
        m.submodules.eth = self.eth
        p, led, uart, sd, eth = (
            self.bus, self.leds.bus, self.uart.bus, self.sd.bus, self.eth.bus)
        led_selected = (p.address == LED0) | (p.address == LED1)
        uart_selected = (p.address == UART_TX) | (p.address == UART_STATUS)
        # Dispatch aligned ABI words only; holes/misalignment remain hard errors.
        sd_selected = ((p.address >= SD_COMMAND) & (p.address <= SD_BLOCK_BYTES) &
                       (p.address[:2] == 0))
        eth_selected = ((p.address >= ETH_COMMAND) & (p.address <= ETH_CAPABILITIES) &
                        (p.address[:2] == 0))
        any_selected = led_selected | uart_selected | sd_selected | eth_selected
        unknown_read = Signal()
        for device, selected in (
                (self.leds, led_selected), (self.uart, uart_selected),
                (self.sd, sd_selected), (self.eth, eth_selected)):
            q = device.bus
            m.d.comb += [
                device.enabled.eq(self.enabled), device.reset.eq(self.reset),
                q.address.eq(p.address), q.wdata.eq(p.wdata),
                q.read.eq(p.read & selected), q.write.eq(p.write & selected),
            ]
        m.d.comb += [
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & (
                ~any_selected |
                led.error | uart.error | sd.error | eth.error)),
            p.rvalid.eq(~self.reset & (
                led.rvalid | uart.rvalid | sd.rvalid | eth.rvalid | unknown_read)),
            p.rerror.eq(unknown_read | (led.rvalid & led.rerror) |
                        (uart.rvalid & uart.rerror) | (sd.rvalid & sd.rerror) |
                        (eth.rvalid & eth.rerror)),
            p.rdata.eq(Mux(led.rvalid, led.rdata,
                       Mux(uart.rvalid, uart.rdata,
                       Mux(sd.rvalid, sd.rdata, eth.rdata)))),
        ]
        m.d.sync += unknown_read.eq(p.ready & p.read & ~any_selected)
        with m.If(self.reset):
            m.d.sync += unknown_read.eq(0)
        return m
