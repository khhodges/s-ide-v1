"""Hardware-only Genesis board composition.

This is selected by the real RTL exporter, not a second build entrypoint.
LEDs, application TX/STATUS, the approved SPI SDHC interface and the protected
four-register direct receiver are mapped. Other CPU MMIO
hard-fails; staged/static-table service and the legacy debugger remain absent.
The legacy production profile retains its debugger and upload protocol.
"""
from importlib import import_module
from types import SimpleNamespace

from amaranth import ClockDomain, ClockSignal, Module, ResetInserter, Signal

from .uart_rx import UartRx
from .uart_tx import UartTx
from .genesis_peripherals import GenesisPeripherals
from .genesis_break_rx import GenesisBreakRX
from .genesis_serial import GenesisSerial


def runtime_module(name):
    """Reuse the reviewed CSI3 blocks; do not import test fixtures or server."""
    return import_module("docs.phase-2.cooperative-retry." + name)


def elaborate_board(board, platform):
    from .wukong_top import WukongClock25

    m = Module()
    m.domains += ClockDomain("sync", reset_less=True)
    if not board.sim_mode:
        if board.clock_mode != "mmcm-25mhz":
            raise ValueError("Genesis hardware requires the approved 25 MHz clock")
        clock = m.submodules.clock25 = WukongClock25()
        m.d.comb += [clock.clk_in.eq(board.clk),
                     ClockSignal("sync").eq(clock.clk_out)]
    port = runtime_module("candidate_memory").Port
    devices = GenesisPeripherals(
        port("device_mmio"), port_factory=port, clock_hz=board.clk_freq)
    leds, app_uart = devices.leds, devices.uart
    runtime = m.submodules.runtime = runtime_module(
        "candidate_core").CandidateRuntimeCoreTop(
             clock_hz=board.clk_freq, boot_metadata_frame=True, peripherals=devices,
             direct_receiver=True)
    route = m.submodules.route = GenesisSerial(
        runtime.admission.transport, app_uart, clock_hz=board.clk_freq,
        lazy=runtime.direct, metadata=runtime.admission.metadata)
    if board.sim_genesis_bytes:
        # Only the UART bit timing is replaced; installation bytes, actual
        # banked RAM hashing, binding and native execution remain real.
        rx = SimpleNamespace(valid=Signal(), data=Signal(8), error=Signal(),
                             recover=Signal())
        tx = SimpleNamespace(start=Signal(), data=Signal(8), busy=0, done=0)
        board.sim_genesis_rx, board.sim_genesis_tx = rx, tx
        m.d.comb += board.uart_tx_pin.eq(1)
    else:
        breaker = m.submodules.breaker = GenesisBreakRX(
            clock_hz=board.clk_freq, baud=board.baud)
        rx = UartRx(clk_freq=board.clk_freq, baud=board.baud)
        m.submodules.uart_rx = ResetInserter(breaker.blocked)(rx)
        tx = m.submodules.uart_tx = UartTx(
            clk_freq=board.clk_freq, baud=board.baud)
        m.d.comb += [
            breaker.rx.eq(board.uart_rx_pin),
            route.recover.eq(breaker.recovered),
            rx.rx.eq(board.uart_rx_pin), board.uart_tx_pin.eq(tx.tx)]
    if board.sim_genesis_bytes:
        m.d.comb += route.recover.eq(rx.recover)
    # Authorization is the Genesis-directed IDE command on the trusted
    # controller channel. No button, FPGA key, or second metadata approval.
    m.d.comb += [
        route.valid.eq(rx.valid), route.byte.eq(rx.data), route.error.eq(rx.error),
        route.ready.eq(~tx.busy & ~tx.done),
        tx.start.eq(route.tx_start), tx.data.eq(route.tx_data),
        app_uart.wire_busy.eq(tx.busy), app_uart.wire_done.eq(tx.done),
        app_uart.installer_busy.eq(route.application_blocked),
        leds.install_error.eq(runtime.admission.install_error),
        leds.catastrophic.eq(runtime.core.fault_catastrophic),
        route.fault_catastrophic.eq(runtime.core.fault_catastrophic),
        board.led[0].eq(leds.pins[0]), board.led[1].eq(leds.pins[1]),
        board.sd_cs_n.eq(devices.sd.cs_n), board.sd_clk.eq(devices.sd.sck),
        board.sd_mosi.eq(devices.sd.mosi), devices.sd.miso.eq(board.sd_miso),
        devices.sd.card_present.eq(~board.sd_card_detect_n),
    ]
    board.model_leds = leds
    board.model_uart = app_uart
    board.model_sd = devices.sd
    board.model_runtime = runtime
    board.model_core = runtime.core
    if board.sim_mode:
        board.sim_uart_rx = rx
        board.sim_core = runtime.core
    return m
