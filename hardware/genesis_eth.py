"""Approved Genesis Wukong V3 Ethernet MMIO peripheral (non-DMA, bounded 2 KiB buffers)."""
from amaranth import Cat, Const, Elaboratable, Module, Mux, Signal, unsigned
from amaranth.lib.memory import Memory

from .eth_gmii_mac import (
    ETH_MAX_FRAME_BYTES,
    EthGmiiRx,
    EthGmiiTx,
    EthMdioController,
    EthPhyResetSequencer,
)


(
    ETH_COMMAND,
    ETH_STATUS,
    ETH_CONFIG,
    ETH_TX_LEN,
    ETH_TX_DATA,
    ETH_TX_INDEX,
    ETH_RX_LEN,
    ETH_RX_DATA,
    ETH_RX_INDEX,
    ETH_MDIO_ADDR,
    ETH_MDIO_DATA,
    ETH_RX_DROPS,
    ETH_TX_UNDERFLOWS,
    ETH_ERROR,
    ETH_CAPABILITIES,
) = range(0x40000400, 0x4000043C, 4)

# Commands written to ETH_COMMAND
ETH_CMD_TX_CLEAR = 1
ETH_CMD_TX_SEND = 2
ETH_CMD_RX_POP = 3
ETH_CMD_MDIO_READ = 4
ETH_CMD_MDIO_WRITE = 5
ETH_CMD_RESET_PHY = 6
ETH_CMD_ACK_ERR = 7

# Error codes reported in ETH_ERROR
ETH_ERR_OK = 0
ETH_ERR_NOT_READY = 1
ETH_ERR_INVALID_LEN = 2
ETH_ERR_TX_BUSY = 3
ETH_ERR_NO_RX_FRAME = 4
ETH_ERR_HALF_DUPLEX = 5
ETH_ERR_MDIO_BUSY = 6
ETH_ERR_MODE_LOCKED = 7

# Speed encoding in ETH_CONFIG[2:1]
ETH_SPEED_10M = 0
ETH_SPEED_100M = 1
ETH_SPEED_1000M = 2

# Capability word: version 3 (V3 GMII/MII), max frame 1518 (0x05EE)
ETH_CAP_VALUE = 0x000305EE


class GenesisEth(Elaboratable):
    """Bounded non-DMA GMII/MII Ethernet MMIO peripheral for Genesis."""

    def __init__(self, bus, *, clock_hz=25_000_000,
                 reset_cycles=250_000, post_reset_cycles=1_250_000,
                 mdc_half_div=5, fifo_depth=2048):
        self.bus = bus
        self.clock_hz = clock_hz
        self.enabled = Signal()
        self.reset = Signal()

        # Submodules exposed for focused tests and top-level wiring
        self.phy_reset = EthPhyResetSequencer(
            reset_cycles=reset_cycles, post_reset_cycles=post_reset_cycles)
        self.mdio = EthMdioController(mdc_half_div=mdc_half_div)
        self.tx = EthGmiiTx(fifo_depth=fifo_depth)
        self.rx = EthGmiiRx(fifo_depth=fifo_depth)

        # Physical/wire-side signals (28 Wukong V3 Bank-34 pins)
        self.txd = self.tx.txd
        self.tx_en = self.tx.tx_en
        self.tx_er = self.tx.tx_er
        self.rxd = self.rx.rxd
        self.rx_dv = self.rx.rx_dv
        self.rx_er = self.rx.rx_er
        self.col = Signal()
        self.crs = Signal()
        self.mdc = self.mdio.mdc
        self.mdio_o = self.mdio.mdio_o
        self.mdio_oe = self.mdio.mdio_oe
        self.mdio_i = self.mdio.mdio_i
        self.phy_rst_n = self.phy_reset.phy_rst_n

        # Mode output for top-level clock mux (1 = 1000M GMII, 0 = 10/100M MII)
        self.gmii_mode = Signal()

        # Observable status signals
        self.link_enable = Signal()
        self.speed_sel = Signal(2)
        self.full_duplex_ok = Signal()
        self.tx_busy = Signal()
        self.rx_ready = Signal()
        self.error_code = Signal(4)
        self.rx_drops = Signal(32)
        self.tx_underflows = Signal(32)

    def elaborate(self, platform):
        m = Module()
        m.submodules.phy_reset = phy_rst = self.phy_reset
        m.submodules.mdio = mdio = self.mdio
        m.submodules.tx = tx = self.tx
        m.submodules.rx = rx = self.rx

        # Private 2 KiB TX frame buffer (512 x 32-bit, 1 BRAM36 tile)
        m.submodules.tx_mem = tx_mem = Memory(shape=unsigned(32), depth=512, init=[])
        tx_wr = tx_mem.write_port()
        tx_rd = tx_mem.read_port(domain="comb")

        # Private 2 KiB RX frame buffer (512 x 32-bit, 1 BRAM36 tile)
        m.submodules.rx_mem = rx_mem = Memory(shape=unsigned(32), depth=512, init=[])
        rx_wr = rx_mem.write_port(granularity=8)
        rx_rd = rx_mem.read_port(domain="comb")

        tx_len = Signal(12)
        tx_idx = Signal(range(513))
        tx_stream_byte = Signal(12)

        rx_len = Signal(12)
        rx_idx = Signal(range(513))
        rx_fill_byte = Signal(12)
        rx_discarding = Signal()

        mdio_phy = Signal(5, init=1)  # RTL8211EG on Wukong V3 = PHY address 001b
        mdio_reg = Signal(5)
        mdio_wdata = Signal(16)
        mdio_done_sticky = Signal()
        rx_promisc = Signal()

        p = self.bus
        accepted = p.ready & ~p.error

        # GMII active only when 1000M full-duplex is selected
        m.d.comb += [
            self.gmii_mode.eq(self.speed_sel == ETH_SPEED_1000M),
            tx.gmii_mode_sync.eq(self.gmii_mode),
            rx.gmii_mode_sync.eq(self.gmii_mode),
            tx.tx_enable_sync.eq(self.link_enable & phy_rst.phy_ready & self.full_duplex_ok),
            rx.rx_enable_sync.eq(self.link_enable & phy_rst.phy_ready & self.full_duplex_ok),
            mdio.phy_addr.eq(mdio_phy),
            mdio.reg_addr.eq(mdio_reg),
            mdio.wdata.eq(mdio_wdata),
        ]

        # Read/write permission checks
        read_ok = Signal()
        write_ok = Signal()
        m.d.comb += [
            read_ok.eq(
                (p.address == ETH_STATUS) | (p.address == ETH_CONFIG) |
                (p.address == ETH_TX_LEN) | (p.address == ETH_TX_INDEX) |
                (p.address == ETH_RX_LEN) | (p.address == ETH_RX_INDEX) |
                (p.address == ETH_MDIO_ADDR) | (p.address == ETH_MDIO_DATA) |
                (p.address == ETH_RX_DROPS) | (p.address == ETH_TX_UNDERFLOWS) |
                (p.address == ETH_ERROR) | (p.address == ETH_CAPABILITIES) |
                ((p.address == ETH_RX_DATA) & self.rx_ready & (rx_idx < 512))
            ),
            write_ok.eq(
                (p.address == ETH_COMMAND) |
                (p.address == ETH_CONFIG) |
                ((p.address == ETH_TX_LEN) & ~self.tx_busy) |
                ((p.address == ETH_TX_DATA) & ~self.tx_busy & (tx_idx < 512)) |
                ((p.address == ETH_MDIO_ADDR) & ~mdio.busy) |
                ((p.address == ETH_MDIO_DATA) & ~mdio.busy)
            ),
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & ((p.read & p.write) |
                                  (p.read & ~read_ok) | (p.write & ~write_ok))),
        ]

        # TX buffer port routing
        tx_word = tx_rd.data
        tx_byte_sel = tx_stream_byte[:2]
        tx_cur_byte = Signal(8)
        with m.Switch(tx_byte_sel):
            with m.Case(0):
                m.d.comb += tx_cur_byte.eq(tx_word[0:8])
            with m.Case(1):
                m.d.comb += tx_cur_byte.eq(tx_word[8:16])
            with m.Case(2):
                m.d.comb += tx_cur_byte.eq(tx_word[16:24])
            with m.Case(3):
                m.d.comb += tx_cur_byte.eq(tx_word[24:32])

        m.d.comb += [
            tx_wr.addr.eq(tx_idx[:9]),
            tx_wr.data.eq(p.wdata),
            tx_wr.en.eq(accepted & p.write & (p.address == ETH_TX_DATA)),
            tx_rd.addr.eq(tx_stream_byte[2:11]),
            rx_rd.addr.eq(rx_idx[:9]),
        ]

        # Status register layout
        status_word = Cat(
            phy_rst.phy_ready,                 # bit 0
            self.link_enable & phy_rst.phy_ready,  # bit 1
            self.full_duplex_ok,               # bit 2
            self.speed_sel,                    # bits 4:3
            self.tx_busy,                      # bit 5
            self.rx_ready,                     # bit 6
            mdio.busy,                         # bit 7
            mdio_done_sticky,                  # bit 8
            self.link_enable & self.full_duplex_ok,  # bit 9 (tx_enabled)
            self.link_enable & self.full_duplex_ok,  # bit 10 (rx_enabled)
            self.error_code != 0,              # bit 11 (err_sticky)
        )
        config_word = Cat(
            self.link_enable, self.speed_sel, self.full_duplex_ok, rx_promisc,
        )
        mdio_addr_word = Cat(mdio_reg, Const(0, 3), mdio_phy)

        response = Signal(32)
        with m.Switch(p.address):
            with m.Case(ETH_STATUS):
                m.d.comb += response.eq(status_word)
            with m.Case(ETH_CONFIG):
                m.d.comb += response.eq(config_word)
            with m.Case(ETH_TX_LEN):
                m.d.comb += response.eq(tx_len)
            with m.Case(ETH_TX_INDEX):
                m.d.comb += response.eq(tx_idx)
            with m.Case(ETH_RX_LEN):
                m.d.comb += response.eq(rx_len)
            with m.Case(ETH_RX_DATA):
                m.d.comb += response.eq(rx_rd.data)
            with m.Case(ETH_RX_INDEX):
                m.d.comb += response.eq(rx_idx)
            with m.Case(ETH_MDIO_ADDR):
                m.d.comb += response.eq(mdio_addr_word)
            with m.Case(ETH_MDIO_DATA):
                m.d.comb += response.eq(mdio.rdata)
            with m.Case(ETH_RX_DROPS):
                m.d.comb += response.eq(self.rx_drops)
            with m.Case(ETH_TX_UNDERFLOWS):
                m.d.comb += response.eq(self.tx_underflows)
            with m.Case(ETH_ERROR):
                m.d.comb += response.eq(self.error_code)
            with m.Case(ETH_CAPABILITIES):
                m.d.comb += response.eq(ETH_CAP_VALUE)

        m.d.sync += [
            p.rvalid.eq(p.ready & p.read),
            p.rerror.eq(p.error),
            p.rdata.eq(Mux(p.error, 0, response)),
        ]

        # Sticky counters from CDC pulses + simultaneous CPU-busy drop
        cpu_busy_drop = Signal()
        m.d.comb += cpu_busy_drop.eq(
            rx.r_rdy & self.rx_ready & rx.r_data[8])
        with m.If(tx.underflow_pulse_sync):
            m.d.sync += self.tx_underflows.eq(self.tx_underflows + 1)
        with m.If(rx.drop_pulse_sync | cpu_busy_drop):
            m.d.sync += self.rx_drops.eq(
                self.rx_drops + rx.drop_pulse_sync + cpu_busy_drop)
        with m.If(mdio.done):
            m.d.sync += mdio_done_sticky.eq(1)

        # TX streaming engine: copies private TX buffer into TX AsyncFIFO
        m.d.comb += [tx.w_en.eq(0), tx.w_data.eq(0)]
        with m.If(self.tx_busy):
            with m.If(tx.w_rdy):
                last = tx_stream_byte == (tx_len - 1)
                m.d.comb += [
                    tx.w_en.eq(1),
                    tx.w_data.eq(Cat(tx_cur_byte, last)),
                ]
                with m.If(last):
                    m.d.sync += [self.tx_busy.eq(0), tx_stream_byte.eq(0)]
                with m.Else():
                    m.d.sync += tx_stream_byte.eq(tx_stream_byte + 1)

        # RX drain engine: moves one complete good frame from RX AsyncFIFO
        # into private RX buffer ONLY when CPU does not own a frame (~rx_ready).
        m.d.comb += [rx.r_en.eq(0), rx_wr.en.eq(0), rx_wr.addr.eq(rx_fill_byte[2:11]),
                     rx_wr.data.eq(Cat(rx.r_data[:8], rx.r_data[:8], rx.r_data[:8], rx.r_data[:8]))]
        rx_eof_good = rx.r_data[8]
        rx_eof_bad = rx.r_data[9]
        with m.If(rx.r_rdy):
            with m.If(self.rx_ready | rx_discarding):
                # CPU already owns a frame (or discarding an errored frame):
                # drain without overwriting CPU buffer, count whole-frame drop on EOF.
                m.d.comb += rx.r_en.eq(1)
                with m.If(rx_eof_good | rx_eof_bad):
                    m.d.sync += [rx_discarding.eq(0), rx_fill_byte.eq(0)]
                with m.Else():
                    m.d.sync += rx_discarding.eq(1)
            with m.Else():
                m.d.comb += rx.r_en.eq(1)
                with m.If(rx_eof_good):
                    m.d.sync += [
                        rx_len.eq(rx_fill_byte),
                        rx_idx.eq(0),
                        rx_fill_byte.eq(0),
                        self.rx_ready.eq(1),
                    ]
                with m.Elif(rx_eof_bad):
                    m.d.sync += rx_fill_byte.eq(0)
                with m.Else():
                    with m.If(rx_fill_byte < ETH_MAX_FRAME_BYTES):
                        m.d.comb += rx_wr.en.eq(1 << rx_fill_byte[:2])
                        m.d.sync += rx_fill_byte.eq(rx_fill_byte + 1)
                    with m.Else():
                        m.d.sync += rx_discarding.eq(1)

        # MMIO register writes & commands
        m.d.comb += [phy_rst.soft_reset.eq(0), mdio.start.eq(0), mdio.is_write.eq(0)]
        with m.If(accepted & p.read & (p.address == ETH_RX_DATA)):
            m.d.sync += rx_idx.eq(rx_idx + 1)

        with m.If(accepted & p.write):
            with m.Switch(p.address):
                with m.Case(ETH_TX_LEN):
                    m.d.sync += tx_len.eq(p.wdata[:12])
                with m.Case(ETH_TX_DATA):
                    m.d.sync += tx_idx.eq(tx_idx + 1)
                with m.Case(ETH_MDIO_ADDR):
                    m.d.sync += [mdio_reg.eq(p.wdata[0:5]), mdio_phy.eq(p.wdata[8:13])]
                with m.Case(ETH_MDIO_DATA):
                    m.d.sync += mdio_wdata.eq(p.wdata[:16])
                with m.Case(ETH_CONFIG):
                    new_en = p.wdata[0]
                    new_speed = p.wdata[1:3]
                    new_fd = p.wdata[3]
                    new_promisc = p.wdata[4]
                    # Reject half-duplex enable and speed changes while link is enabled.
                    with m.If(new_en & (~new_fd | (new_speed == 3))):
                        m.d.sync += self.error_code.eq(ETH_ERR_HALF_DUPLEX)
                    with m.Elif(self.link_enable & new_en & (new_speed != self.speed_sel)):
                        m.d.sync += self.error_code.eq(ETH_ERR_MODE_LOCKED)
                    with m.Else():
                        m.d.sync += [
                            self.link_enable.eq(new_en),
                            self.speed_sel.eq(new_speed),
                            self.full_duplex_ok.eq(new_fd),
                            rx_promisc.eq(new_promisc),
                        ]
                        # Reset RX buffer state across disable/mode transition.
                        with m.If(~new_en):
                            m.d.sync += [self.rx_ready.eq(0), rx_len.eq(0), rx_idx.eq(0)]
                with m.Case(ETH_COMMAND):
                    with m.Switch(p.wdata[:4]):
                        with m.Case(ETH_CMD_TX_CLEAR):
                            with m.If(~self.tx_busy):
                                m.d.sync += [tx_idx.eq(0), tx_len.eq(0)]
                            with m.Else():
                                m.d.sync += self.error_code.eq(ETH_ERR_TX_BUSY)
                        with m.Case(ETH_CMD_TX_SEND):
                            with m.If(self.tx_busy):
                                m.d.sync += self.error_code.eq(ETH_ERR_TX_BUSY)
                            with m.Elif(~(self.link_enable & phy_rst.phy_ready & self.full_duplex_ok)):
                                m.d.sync += self.error_code.eq(ETH_ERR_NOT_READY)
                            with m.Elif((tx_len < 14) | (tx_len > ETH_MAX_FRAME_BYTES)):
                                m.d.sync += self.error_code.eq(ETH_ERR_INVALID_LEN)
                            with m.Else():
                                m.d.sync += [self.tx_busy.eq(1), tx_stream_byte.eq(0)]
                        with m.Case(ETH_CMD_RX_POP):
                            with m.If(self.rx_ready):
                                m.d.sync += [self.rx_ready.eq(0), rx_len.eq(0), rx_idx.eq(0)]
                            with m.Else():
                                m.d.sync += self.error_code.eq(ETH_ERR_NO_RX_FRAME)
                        with m.Case(ETH_CMD_MDIO_READ):
                            with m.If(mdio.busy):
                                m.d.sync += self.error_code.eq(ETH_ERR_MDIO_BUSY)
                            with m.Elif(~phy_rst.phy_ready):
                                m.d.sync += self.error_code.eq(ETH_ERR_NOT_READY)
                            with m.Else():
                                m.d.comb += [mdio.start.eq(1), mdio.is_write.eq(0)]
                                m.d.sync += mdio_done_sticky.eq(0)
                        with m.Case(ETH_CMD_MDIO_WRITE):
                            with m.If(mdio.busy):
                                m.d.sync += self.error_code.eq(ETH_ERR_MDIO_BUSY)
                            with m.Elif(~phy_rst.phy_ready):
                                m.d.sync += self.error_code.eq(ETH_ERR_NOT_READY)
                            with m.Else():
                                m.d.comb += [mdio.start.eq(1), mdio.is_write.eq(1)]
                                m.d.sync += mdio_done_sticky.eq(0)
                        with m.Case(ETH_CMD_RESET_PHY):
                            m.d.comb += phy_rst.soft_reset.eq(1)
                            m.d.sync += [
                                self.link_enable.eq(0), self.tx_busy.eq(0),
                                self.rx_ready.eq(0), rx_len.eq(0), rx_idx.eq(0),
                            ]
                        with m.Case(ETH_CMD_ACK_ERR):
                            m.d.sync += self.error_code.eq(ETH_ERR_OK)

        with m.If(self.reset):
            m.d.sync += [
                self.link_enable.eq(0), self.speed_sel.eq(0), self.full_duplex_ok.eq(0),
                rx_promisc.eq(0), self.tx_busy.eq(0), tx_idx.eq(0), tx_len.eq(0),
                tx_stream_byte.eq(0), self.rx_ready.eq(0), rx_idx.eq(0), rx_len.eq(0),
                rx_fill_byte.eq(0), rx_discarding.eq(0), mdio_done_sticky.eq(0),
                self.error_code.eq(0), self.rx_drops.eq(0), self.tx_underflows.eq(0),
                p.rvalid.eq(0), p.rerror.eq(0), p.rdata.eq(0),
            ]

        return m
