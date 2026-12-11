"""Hardware-only Genesis board composition.

This is selected by the real RTL exporter, not a second build entrypoint.
LEDs, application TX/STATUS, the approved SPI SDHC interface and the protected
four-register direct receiver are mapped. Other CPU MMIO
hard-fails; staged/static-table service and the legacy debugger remain absent.
The legacy production profile retains its debugger and upload protocol.
"""
from importlib import import_module
from types import SimpleNamespace

from amaranth import ClockDomain, ClockSignal, Instance, Module, ResetInserter, Signal

from .uart_rx import UartRx
from .uart_tx import UartTx
from .genesis_peripherals import GenesisPeripherals
from .hdmi_tmds import HdmiOserdesPhy
from .genesis_break_rx import GenesisBreakRX
from .genesis_serial import GenesisSerial


def runtime_module(name):
    """Reuse the reviewed CSI3 blocks; do not import test fixtures or server."""
    return import_module("docs.phase-2.cooperative-retry." + name)


def elaborate_board(board, platform):
    from .wukong_top import WukongClock25

    m = Module()
    m.domains += ClockDomain("sync", reset_less=True)
    m.domains += ClockDomain("eth_tx", reset_less=True)
    m.domains += ClockDomain("eth_rx", reset_less=True)
    if not board.sim_mode:
        if board.clock_mode != "mmcm-25mhz":
            raise ValueError("Genesis hardware requires the approved 25 MHz clock")
        clock = m.submodules.clock25 = WukongClock25(enable_125mhz=True)
        m.d.comb += [clock.clk_in.eq(board.clk),
                     ClockSignal("sync").eq(clock.clk_out)]
    port = runtime_module("candidate_memory").Port
    devices = GenesisPeripherals(
        port("device_mmio"), port_factory=port, clock_hz=board.clk_freq)
    leds, app_uart, hdmi = devices.leds, devices.uart, devices.hdmi
    runtime = m.submodules.runtime = runtime_module(
        "candidate_core").CandidateRuntimeCoreTop(
             clock_hz=board.clk_freq, boot_metadata_frame=True, peripherals=devices,
             direct_receiver=True)
    route = m.submodules.route = GenesisSerial(
        runtime.admission.transport, app_uart, clock_hz=board.clk_freq,
        lazy=runtime.direct, metadata=runtime.admission.metadata)
    if not board.sim_mode:
        # Wukong V3 GMII/MII clock routing and MDIO IOBUF (Bank 34).
        mii_txclk_ibuf = Signal()
        mii_txclk_bufg = Signal()
        rxclk_ibuf = Signal()
        rxclk_bufg = Signal()
        m.submodules.eth_txclk_ibuf = Instance(
            "IBUF", i_I=board.eth_txclk, o_O=mii_txclk_ibuf)
        m.submodules.eth_txclk_bufg = Instance(
            "BUFG", i_I=mii_txclk_ibuf, o_O=mii_txclk_bufg)
        # BUFGMUX_CTRL selects with the S pins, which UG472 specifies as
        # glitch-free even when S changes asynchronously to both inputs.
        # Plain BUFGMUX selects through CE and can glitch on a setup/hold
        # violation; the select here comes from the 25 MHz MMIO domain and is
        # asynchronous to the PHY TX_CLK.
        m.submodules.eth_txclk_mux = Instance(
            "BUFGMUX_CTRL", i_I0=mii_txclk_bufg, i_I1=clock.clk_125_out,
            i_S=devices.eth.gmii_mode, o_O=ClockSignal("eth_tx"))
        m.submodules.eth_gtx_oddr = Instance(
            "ODDR", p_DDR_CLK_EDGE="SAME_EDGE",
            i_C=clock.clk_125_out, i_CE=1,
            i_D1=devices.eth.gmii_mode, i_D2=0, i_R=0, i_S=0,
            o_Q=board.eth_gtx_clk)
        m.submodules.eth_rxclk_ibuf = Instance(
            "IBUF", i_I=board.eth_rxclk, o_O=rxclk_ibuf)
        m.submodules.eth_rxclk_bufg = Instance(
            "BUFG", i_I=rxclk_ibuf, o_O=rxclk_bufg)
        m.d.comb += ClockSignal("eth_rx").eq(rxclk_bufg)
        m.submodules.eth_mdio_iobuf = Instance(
            "IOBUF", i_I=devices.eth.mdio_o, i_T=~devices.eth.mdio_oe,
            o_O=devices.eth.mdio_i, io_IO=board.eth_mdio)
        # The prototype currently uses HPD only. Keep DDC and CEC pads
        # high-impedance until their open-drain controllers are implemented.
        for name, pad in (
                ("scl", board.hdmi_scl), ("sda", board.hdmi_sda),
                ("cec", board.hdmi_cec)):
            m.submodules[f"hdmi_{name}_iobuf"] = Instance(
                "IOBUF", i_I=0, i_T=1, io_IO=pad)
        phy = m.submodules.hdmi_phy = HdmiOserdesPhy()
        m.d.comb += [
            phy.pixel_clk.eq(ClockSignal("sync")),
            phy.tmds_5x_clk.eq(clock.clk_125_out),
            phy.rst.eq(0),
            *[phy.tmds_d[i].eq(signal) for i, signal in enumerate(
                (hdmi.tmds_d0, hdmi.tmds_d1, hdmi.tmds_d2))],
            board.hdmi_clk_p.eq(phy.hdmi_clk_p),
            board.hdmi_clk_n.eq(phy.hdmi_clk_n),
            *[board.hdmi_d_p[i].eq(phy.hdmi_d_p[i]) for i in range(3)],
            *[board.hdmi_d_n[i].eq(phy.hdmi_d_n[i]) for i in range(3)],
            hdmi.hpd_in.eq(board.hdmi_hpd),
        ]
    else:
        m.d.comb += [
            devices.eth.mdio_i.eq(board.sim_eth_mdio_i),
            board.eth_gtx_clk.eq(0),
            board.hdmi_clk_p.eq(0), board.hdmi_clk_n.eq(0),
            *[pad.eq(0) for pad in board.hdmi_d_p + board.hdmi_d_n],
            hdmi.hpd_in.eq(0),
        ]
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
        *[board.eth_txd[i].eq(devices.eth.txd[i]) for i in range(8)],
        board.eth_tx_en.eq(devices.eth.tx_en),
        board.eth_tx_er.eq(devices.eth.tx_er),
        *[devices.eth.rxd[i].eq(board.eth_rxd[i]) for i in range(8)],
        devices.eth.rx_dv.eq(board.eth_rx_dv),
        devices.eth.rx_er.eq(board.eth_rx_er),
        devices.eth.col.eq(board.eth_col),
        devices.eth.crs.eq(board.eth_crs),
        board.eth_mdc.eq(devices.eth.mdc),
        board.eth_rst_n.eq(devices.eth.phy_rst_n),
    ]
    board.model_leds = leds
    board.model_uart = app_uart
    board.model_sd = devices.sd
    board.model_eth = devices.eth
    board.model_hdmi = hdmi
    board.model_runtime = runtime
    board.model_core = runtime.core
    if board.sim_mode:
        board.sim_uart_rx = rx
        board.sim_core = runtime.core
    return m
