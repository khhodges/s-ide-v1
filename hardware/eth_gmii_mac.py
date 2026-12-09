"""Bounded 10/100/1000 full-duplex GMII/MII MAC, Clause 22 MDIO, and PHYRSTB sequencer.

Targets the QMTECH Wukong V3 onboard RTL8211EG PHY (GMII/MII mode, Bank 34).
- No DMA, no half-duplex mode, no legacy v1.1 RGMII ODDR/IDDR path.
- Explicit CDC AsyncFIFOs between 25 MHz `sync`, `eth_tx`, and `eth_rx` domains.
- RX never backpressures the wire: overflow/FCS/RX_ER/length errors drop whole frames.
"""
from amaranth import Cat, Const, DomainRenamer, Elaboratable, Module, Mux, Signal
from amaranth.lib.cdc import FFSynchronizer, PulseSynchronizer
from amaranth.lib.fifo import AsyncFIFO


ETH_CRC_RESIDUE = 0xDEBB20E3  # Reflected CRC-32 residue over payload + FCS (before final invert)
ETH_MIN_FRAME_BYTES = 60      # Without 4-byte FCS (64 bytes on wire with FCS)
ETH_MAX_FRAME_BYTES = 1518    # Without 4-byte FCS (1522 bytes on wire with FCS)


def crc32_next_byte(crc, data_byte):
    """Combinational 8-bit reflected IEEE 802.3 CRC-32 (polynomial 0xEDB88320)."""
    c = crc ^ Cat(data_byte, Const(0, 24))
    for _ in range(8):
        c = Mux(c[0], (c >> 1) ^ 0xEDB88320, c >> 1)
    return c


class EthPhyResetSequencer(Elaboratable):
    """Deterministic PHYRSTB active-low reset pulse + post-reset MDIO settle wait."""

    def __init__(self, *, reset_cycles=250_000, post_reset_cycles=1_250_000):
        if reset_cycles < 1 or post_reset_cycles < 1:
            raise ValueError("Reset and post-reset waits must be positive")
        self.reset_cycles = reset_cycles
        self.post_reset_cycles = post_reset_cycles
        self.soft_reset = Signal()
        self.phy_rst_n = Signal(init=0)
        self.phy_ready = Signal(init=0)

    def elaborate(self, platform):
        m = Module()
        max_wait = max(self.reset_cycles, self.post_reset_cycles)
        counter = Signal(range(max_wait + 1))

        with m.FSM(init="HOLD_RESET"):
            with m.State("HOLD_RESET"):
                m.d.comb += [self.phy_rst_n.eq(0), self.phy_ready.eq(0)]
                with m.If(self.soft_reset):
                    m.d.sync += counter.eq(0)
                with m.Elif(counter == self.reset_cycles - 1):
                    m.d.sync += counter.eq(0)
                    m.next = "SETTLE"
                with m.Else():
                    m.d.sync += counter.eq(counter + 1)

            with m.State("SETTLE"):
                m.d.comb += [self.phy_rst_n.eq(1), self.phy_ready.eq(0)]
                with m.If(self.soft_reset):
                    m.d.sync += counter.eq(0)
                    m.next = "HOLD_RESET"
                with m.Elif(counter == self.post_reset_cycles - 1):
                    m.d.sync += counter.eq(0)
                    m.next = "READY"
                with m.Else():
                    m.d.sync += counter.eq(counter + 1)

            with m.State("READY"):
                m.d.comb += [self.phy_rst_n.eq(1), self.phy_ready.eq(1)]
                with m.If(self.soft_reset):
                    m.d.sync += counter.eq(0)
                    m.next = "HOLD_RESET"

        return m


class EthMdioController(Elaboratable):
    """IEEE 802.3 Clause 22 MDIO master in `sync` domain (MDC <= 2.5 MHz)."""

    def __init__(self, *, mdc_half_div=5):
        # At 25 MHz sync, half_div=5 -> full period 10 cycles -> 2.5 MHz MDC.
        if mdc_half_div < 1:
            raise ValueError("mdc_half_div must be >= 1")
        self.mdc_half_div = mdc_half_div
        self.start = Signal()
        self.is_write = Signal()
        self.phy_addr = Signal(5)
        self.reg_addr = Signal(5)
        self.wdata = Signal(16)
        self.busy = Signal()
        self.done = Signal()
        self.rdata = Signal(16)
        self.mdc = Signal()
        self.mdio_o = Signal(init=1)
        self.mdio_oe = Signal(init=0)
        self.mdio_i = Signal(init=1)

    def elaborate(self, platform):
        m = Module()
        div_cnt = Signal(range(self.mdc_half_div))
        bit_idx = Signal(6)  # 0..63 (64-bit Clause 22 frame)
        shift_out = Signal(64)
        shift_in = Signal(16)
        active_write = Signal()
        mdc_r = Signal()

        m.d.comb += self.mdc.eq(mdc_r)
        m.d.sync += self.done.eq(0)

        # Drive MDIO during preamble+ST+OP+PHYAD+REGAD (bits 0..45),
        # and during TA+DATA (bits 46..63) ONLY on writes. On reads, release
        # bus during TA+DATA (bits 46..63) for tri-state turnaround.
        drive_bit = active_write | (bit_idx < 46)

        with m.FSM(init="IDLE"):
            with m.State("IDLE"):
                m.d.comb += [self.busy.eq(0), self.mdio_oe.eq(0), self.mdio_o.eq(1)]
                m.d.sync += [mdc_r.eq(0), div_cnt.eq(0)]
                with m.If(self.start):
                    op_bits = Mux(self.is_write, Const(0b01, 2), Const(0b10, 2))
                    ta_bits = Mux(self.is_write, Const(0b10, 2), Const(0b11, 2))
                    frame = Cat(
                        self.wdata,          # [0:16]
                        ta_bits,             # [16:18]
                        self.reg_addr,       # [18:23]
                        self.phy_addr,       # [23:28]
                        op_bits,             # [28:30]
                        Const(0b01, 2),      # [30:32] ST
                        Const(0xFFFFFFFF, 32),  # [32:64] 32-bit preamble
                    )
                    m.d.sync += [
                        shift_out.eq(frame),
                        shift_in.eq(0),
                        active_write.eq(self.is_write),
                        bit_idx.eq(0),
                        div_cnt.eq(0),
                        mdc_r.eq(0),
                    ]
                    m.next = "LOW"

            with m.State("LOW"):
                m.d.comb += [
                    self.busy.eq(1),
                    self.mdio_oe.eq(drive_bit),
                    self.mdio_o.eq(shift_out[63]),
                ]
                with m.If(div_cnt == self.mdc_half_div - 1):
                    m.d.sync += [div_cnt.eq(0), mdc_r.eq(1)]
                    # Sample MDIO on rising edge of MDC during read data phase (bits 48..63)
                    with m.If(~active_write & (bit_idx >= 48)):
                        m.d.sync += shift_in.eq(Cat(self.mdio_i, shift_in[:15]))
                    m.next = "HIGH"
                with m.Else():
                    m.d.sync += div_cnt.eq(div_cnt + 1)

            with m.State("HIGH"):
                m.d.comb += [
                    self.busy.eq(1),
                    self.mdio_oe.eq(drive_bit),
                    self.mdio_o.eq(shift_out[63]),
                ]
                with m.If(div_cnt == self.mdc_half_div - 1):
                    m.d.sync += [div_cnt.eq(0), mdc_r.eq(0)]
                    with m.If(bit_idx == 63):
                        m.d.sync += [
                            self.rdata.eq(shift_in),
                            self.done.eq(1),
                        ]
                        m.next = "IDLE"
                    with m.Else():
                        m.d.sync += [
                            shift_out.eq(Cat(Const(1, 1), shift_out[:63])),
                            bit_idx.eq(bit_idx + 1),
                        ]
                        m.next = "LOW"
                with m.Else():
                    m.d.sync += div_cnt.eq(div_cnt + 1)

        return m


class EthGmiiTx(Elaboratable):
    """10/100 MII + 1000M GMII full-duplex TX engine in `eth_tx` clock domain."""

    def __init__(self, *, fifo_depth=2048):
        self.fifo_depth = fifo_depth
        # Write side (`sync` domain): bit 8 = end-of-frame, bits 7:0 = byte
        self.w_data = Signal(9)
        self.w_en = Signal()
        self.w_rdy = Signal()
        # Control (`sync` domain)
        self.gmii_mode_sync = Signal()
        self.tx_enable_sync = Signal()
        self.underflow_pulse_sync = Signal()
        # Wire outputs (`eth_tx` domain)
        self.txd = Signal(8)
        self.tx_en = Signal()
        self.tx_er = Signal()

    def elaborate(self, platform):
        m = Module()
        m.submodules.fifo = fifo = AsyncFIFO(
            width=9, depth=self.fifo_depth, w_domain="sync", r_domain="eth_tx")
        m.d.comb += [
            fifo.w_data.eq(self.w_data),
            fifo.w_en.eq(self.w_en),
            self.w_rdy.eq(fifo.w_rdy),
        ]

        gmii_mode = Signal()
        tx_enable = Signal()
        m.submodules.sync_mode = FFSynchronizer(
            self.gmii_mode_sync, gmii_mode, o_domain="eth_tx", init=0)
        m.submodules.sync_en = FFSynchronizer(
            self.tx_enable_sync, tx_enable, o_domain="eth_tx", init=0)

        underflow_tx = Signal()
        m.submodules.uf_sync = uf_sync = PulseSynchronizer(
            i_domain="eth_tx", o_domain="sync")
        m.d.comb += [
            uf_sync.i.eq(underflow_tx),
            self.underflow_pulse_sync.eq(uf_sync.o),
        ]

        # Store-and-forward frame count: wait until the full frame (EOF written
        # in 25 MHz sync) has entered the AsyncFIFO before starting 125 MHz GMII
        # preamble so a slower CPU domain never underflows a faster wire clock.
        eof_pulse_tx = Signal()
        m.submodules.eof_sync = eof_sync = PulseSynchronizer(
            i_domain="sync", o_domain="eth_tx")
        m.d.comb += [
            eof_sync.i.eq(self.w_en & self.w_rdy & self.w_data[8]),
            eof_pulse_tx.eq(eof_sync.o),
        ]
        frames_ready = Signal(4)
        frame_consumed = Signal()
        m.d.comb += frame_consumed.eq(0)
        with m.If(eof_pulse_tx & ~frame_consumed):
            m.d.eth_tx += frames_ready.eq(frames_ready + 1)
        with m.Elif(~eof_pulse_tx & frame_consumed & (frames_ready != 0)):
            m.d.eth_tx += frames_ready.eq(frames_ready - 1)

        # Byte-level shift/state in `eth_tx` domain.
        # In MII mode (gmii_mode==0), each byte takes 2 cycles: nibble_hi=0 (low) then 1 (high).
        nibble_hi = Signal()
        byte_done = Mux(gmii_mode, Const(1), nibble_hi)
        pre_cnt = Signal(3)
        byte_cnt = Signal(11)
        fcs_cnt = Signal(2)
        ifg_cnt = Signal(4)
        crc = Signal(32, init=0xFFFFFFFF)
        cur_byte = Signal(8)
        cur_eof = Signal()

        def emit_byte(val):
            return [
                self.tx_en.eq(1),
                self.txd.eq(Mux(
                    gmii_mode, val,
                    Cat(Mux(nibble_hi, val[4:8], val[0:4]), Const(0, 4)))),
            ]

        m.d.comb += [self.tx_en.eq(0), self.tx_er.eq(0), self.txd.eq(0),
                     fifo.r_en.eq(0), underflow_tx.eq(0)]

        with m.FSM(domain="eth_tx", init="IDLE"):
            with m.State("IDLE"):
                m.d.eth_tx += [nibble_hi.eq(0), pre_cnt.eq(0), byte_cnt.eq(0),
                               fcs_cnt.eq(0), crc.eq(0xFFFFFFFF)]
                with m.If(tx_enable & (frames_ready != 0) & fifo.r_rdy):
                    m.d.comb += frame_consumed.eq(1)
                    m.next = "PREAMBLE"
                with m.Elif(~tx_enable & fifo.r_rdy):
                    # Drain stale queued bytes while TX is disabled.
                    m.d.comb += fifo.r_en.eq(1)
                    with m.If(fifo.r_data[8]):
                        m.d.comb += frame_consumed.eq(1)

            with m.State("PREAMBLE"):
                pre_byte = Mux(pre_cnt == 7, Const(0xD5, 8), Const(0x55, 8))
                m.d.comb += emit_byte(pre_byte)
                with m.If(~gmii_mode):
                    m.d.eth_tx += nibble_hi.eq(~nibble_hi)
                with m.If(byte_done):
                    with m.If(pre_cnt == 7):
                        with m.If(fifo.r_rdy):
                            m.d.comb += fifo.r_en.eq(1)
                            m.d.eth_tx += [
                                cur_byte.eq(fifo.r_data[:8]),
                                cur_eof.eq(fifo.r_data[8]),
                                crc.eq(crc32_next_byte(Const(0xFFFFFFFF, 32), fifo.r_data[:8])),
                                byte_cnt.eq(1),
                                nibble_hi.eq(0),
                            ]
                            m.next = "PAYLOAD"
                        with m.Else():
                            m.d.comb += [self.tx_er.eq(1), underflow_tx.eq(1)]
                            m.d.eth_tx += [ifg_cnt.eq(0), nibble_hi.eq(0)]
                            m.next = "IFG"
                    with m.Else():
                        m.d.eth_tx += pre_cnt.eq(pre_cnt + 1)

            with m.State("PAYLOAD"):
                m.d.comb += emit_byte(cur_byte)
                with m.If(~gmii_mode):
                    m.d.eth_tx += nibble_hi.eq(~nibble_hi)
                with m.If(byte_done):
                    m.d.eth_tx += nibble_hi.eq(0)
                    with m.If(cur_eof):
                        with m.If(byte_cnt < ETH_MIN_FRAME_BYTES):
                            m.d.eth_tx += [
                                crc.eq(crc32_next_byte(crc, Const(0, 8))),
                                byte_cnt.eq(byte_cnt + 1),
                            ]
                            m.next = "PAD"
                        with m.Else():
                            m.d.eth_tx += fcs_cnt.eq(0)
                            m.next = "FCS"
                    with m.Elif(fifo.r_rdy):
                        m.d.comb += fifo.r_en.eq(1)
                        m.d.eth_tx += [
                            cur_byte.eq(fifo.r_data[:8]),
                            cur_eof.eq(fifo.r_data[8]),
                            crc.eq(crc32_next_byte(crc, fifo.r_data[:8])),
                            byte_cnt.eq(byte_cnt + 1),
                        ]
                    with m.Else():
                        # TX underflow: assert TX_ER and abort cleanly.
                        m.d.comb += [self.tx_er.eq(1), underflow_tx.eq(1)]
                        m.d.eth_tx += ifg_cnt.eq(0)
                        m.next = "IFG"

            with m.State("PAD"):
                m.d.comb += emit_byte(Const(0, 8))
                with m.If(~gmii_mode):
                    m.d.eth_tx += nibble_hi.eq(~nibble_hi)
                with m.If(byte_done):
                    m.d.eth_tx += nibble_hi.eq(0)
                    with m.If(byte_cnt >= ETH_MIN_FRAME_BYTES):
                        m.d.eth_tx += fcs_cnt.eq(0)
                        m.next = "FCS"
                    with m.Else():
                        m.d.eth_tx += [
                            crc.eq(crc32_next_byte(crc, Const(0, 8))),
                            byte_cnt.eq(byte_cnt + 1),
                        ]

            with m.State("FCS"):
                fcs_word = ~crc
                fcs_byte = Signal(8)
                with m.Switch(fcs_cnt):
                    with m.Case(0):
                        m.d.comb += fcs_byte.eq(fcs_word[0:8])
                    with m.Case(1):
                        m.d.comb += fcs_byte.eq(fcs_word[8:16])
                    with m.Case(2):
                        m.d.comb += fcs_byte.eq(fcs_word[16:24])
                    with m.Case(3):
                        m.d.comb += fcs_byte.eq(fcs_word[24:32])
                m.d.comb += emit_byte(fcs_byte)
                with m.If(~gmii_mode):
                    m.d.eth_tx += nibble_hi.eq(~nibble_hi)
                with m.If(byte_done):
                    m.d.eth_tx += nibble_hi.eq(0)
                    with m.If(fcs_cnt == 3):
                        m.d.eth_tx += ifg_cnt.eq(0)
                        m.next = "IFG"
                    with m.Else():
                        m.d.eth_tx += fcs_cnt.eq(fcs_cnt + 1)

            with m.State("IFG"):
                with m.If(~gmii_mode):
                    m.d.eth_tx += nibble_hi.eq(~nibble_hi)
                with m.If(byte_done):
                    m.d.eth_tx += nibble_hi.eq(0)
                    with m.If(ifg_cnt == 11):
                        m.next = "IDLE"
                    with m.Else():
                        m.d.eth_tx += ifg_cnt.eq(ifg_cnt + 1)

        return m


class EthGmiiRx(Elaboratable):
    """10/100 MII + 1000M GMII full-duplex RX engine in `eth_rx` clock domain."""

    def __init__(self, *, fifo_depth=2048):
        self.fifo_depth = fifo_depth
        # Wire inputs (`eth_rx` domain)
        self.rxd = Signal(8)
        self.rx_dv = Signal()
        self.rx_er = Signal()
        # Control (`sync` domain)
        self.gmii_mode_sync = Signal()
        self.rx_enable_sync = Signal()
        # Read side (`sync` domain): [7:0]=byte, [8]=eof_good, [9]=eof_bad
        self.r_data = Signal(10)
        self.r_en = Signal()
        self.r_rdy = Signal()
        self.drop_pulse_sync = Signal()

    def elaborate(self, platform):
        m = Module()
        m.submodules.fifo = fifo = AsyncFIFO(
            width=10, depth=self.fifo_depth, w_domain="eth_rx", r_domain="sync")
        m.d.comb += [
            self.r_data.eq(fifo.r_data),
            fifo.r_en.eq(self.r_en),
            self.r_rdy.eq(fifo.r_rdy),
        ]

        gmii_mode = Signal()
        rx_enable = Signal()
        m.submodules.sync_mode = FFSynchronizer(
            self.gmii_mode_sync, gmii_mode, o_domain="eth_rx", init=0)
        m.submodules.sync_en = FFSynchronizer(
            self.rx_enable_sync, rx_enable, o_domain="eth_rx", init=0)

        drop_rx = Signal()
        m.submodules.drop_sync = drop_sync = PulseSynchronizer(
            i_domain="eth_rx", o_domain="sync")
        m.d.comb += [
            drop_sync.i.eq(drop_rx),
            self.drop_pulse_sync.eq(drop_sync.o),
        ]

        # Nibble-to-byte assembly in MII mode (gmii_mode==0)
        nibble_hi = Signal()
        low_nib = Signal(4)
        byte_valid = Signal()
        byte_val = Signal(8)
        m.d.comb += [
            byte_valid.eq(self.rx_dv & Mux(gmii_mode, Const(1), nibble_hi)),
            byte_val.eq(Mux(gmii_mode, self.rxd, Cat(low_nib, self.rxd[:4]))),
        ]

        crc = Signal(32, init=0xFFFFFFFF)
        byte_cnt = Signal(12)
        err_seen = Signal()
        sfd_seen = Signal()
        fifo_overflow = Signal()
        pushed_any = Signal()
        # 4-byte delay pipeline so we strip the 4-byte FCS before pushing payload bytes
        pipe = [Signal(8, name=f"rx_pipe{i}") for i in range(4)]

        m.d.comb += [fifo.w_en.eq(0), fifo.w_data.eq(0), drop_rx.eq(0)]

        with m.FSM(domain="eth_rx", init="IDLE"):
            with m.State("IDLE"):
                m.d.eth_rx += [
                    nibble_hi.eq(0), crc.eq(0xFFFFFFFF), byte_cnt.eq(0),
                    err_seen.eq(0), sfd_seen.eq(0), fifo_overflow.eq(0),
                    pushed_any.eq(0),
                ]
                with m.If(rx_enable & self.rx_dv):
                    with m.If(gmii_mode):
                        with m.If(self.rxd == 0x55):
                            m.next = "PREAMBLE"
                        with m.Elif(self.rxd == 0xD5):
                            m.next = "DATA"
                    with m.Else():
                        with m.If(self.rxd[:4] == 0x5):
                            m.next = "PREAMBLE"

            with m.State("PREAMBLE"):
                with m.If(~self.rx_dv):
                    m.next = "IDLE"
                with m.Elif(self.rx_er):
                    m.d.eth_rx += err_seen.eq(1)
                    m.next = "DROP"
                with m.Elif(gmii_mode):
                    with m.If(self.rxd == 0xD5):
                        m.d.eth_rx += [crc.eq(0xFFFFFFFF), byte_cnt.eq(0), pushed_any.eq(0)]
                        m.next = "DATA"
                    with m.Elif(self.rxd != 0x55):
                        m.next = "DROP"
                with m.Else():
                    with m.If(self.rxd[:4] == 0xD):
                        m.d.eth_rx += [nibble_hi.eq(0), crc.eq(0xFFFFFFFF), byte_cnt.eq(0), pushed_any.eq(0)]
                        m.next = "DATA"
                    with m.Elif(self.rxd[:4] != 0x5):
                        m.next = "DROP"

            with m.State("DATA"):
                with m.If(~self.rx_dv):
                    # End of frame on wire: validate length (64..1522 incl. 4-byte FCS),
                    # CRC-32 residue, RX_ER, and FIFO overflow.
                    good_frame = (
                        ~err_seen & ~fifo_overflow &
                        (byte_cnt >= ETH_MIN_FRAME_BYTES + 4) &
                        (byte_cnt <= ETH_MAX_FRAME_BYTES + 4) &
                        (crc == ETH_CRC_RESIDUE)
                    )
                    with m.If(fifo.w_rdy & ~fifo_overflow):
                        m.d.comb += [
                            fifo.w_en.eq(1),
                            fifo.w_data.eq(Cat(Const(0, 8), good_frame, ~good_frame)),
                        ]
                        with m.If(~good_frame):
                            m.d.comb += drop_rx.eq(1)
                        m.next = "IDLE"
                    with m.Elif(pushed_any):
                        # Partial payload bytes already entered the FIFO: we MUST emit
                        # an eof_bad sentinel as soon as space opens so the next valid
                        # frame is never concatenated onto these partial bytes.
                        m.d.comb += drop_rx.eq(1)
                        m.next = "FLUSH_EOF_BAD"
                    with m.Else():
                        m.d.comb += drop_rx.eq(1)
                        m.next = "IDLE"
                with m.Else():
                    with m.If(self.rx_er):
                        m.d.eth_rx += err_seen.eq(1)
                    with m.If(~gmii_mode):
                        with m.If(~nibble_hi):
                            m.d.eth_rx += [low_nib.eq(self.rxd[:4]), nibble_hi.eq(1)]
                        with m.Else():
                            m.d.eth_rx += nibble_hi.eq(0)
                    with m.If(byte_valid):
                        m.d.eth_rx += [
                            crc.eq(crc32_next_byte(crc, byte_val)),
                            pipe[0].eq(byte_val),
                            pipe[1].eq(pipe[0]),
                            pipe[2].eq(pipe[1]),
                            pipe[3].eq(pipe[2]),
                        ]
                        with m.If(byte_cnt <= ETH_MAX_FRAME_BYTES + 4):
                            m.d.eth_rx += byte_cnt.eq(byte_cnt + 1)
                        with m.If(byte_cnt >= 4):
                            # Emit delayed byte (strips trailing 4-byte FCS)
                            with m.If(fifo.w_rdy & ~fifo_overflow &
                                      (byte_cnt < ETH_MAX_FRAME_BYTES + 4)):
                                m.d.comb += [
                                    fifo.w_en.eq(1),
                                    fifo.w_data.eq(Cat(pipe[3], Const(0, 2))),
                                ]
                                m.d.eth_rx += pushed_any.eq(1)
                            with m.Elif(~fifo.w_rdy):
                                m.d.eth_rx += fifo_overflow.eq(1)

            with m.State("FLUSH_EOF_BAD"):
                # Wait for 1 slot in the RX FIFO to write eof_bad, then wait for
                # wire idle (~rx_dv) before admitting any new frame.
                with m.If(fifo.w_rdy):
                    m.d.comb += [
                        fifo.w_en.eq(1),
                        fifo.w_data.eq(Cat(Const(0, 8), Const(0, 1), Const(1, 1))),
                    ]
                    with m.If(~self.rx_dv):
                        m.next = "IDLE"
                    with m.Else():
                        m.next = "DROP"

            with m.State("DROP"):
                with m.If(~self.rx_dv):
                    m.d.comb += drop_rx.eq(1)
                    m.next = "IDLE"

        return m
