"""Minimal 640x480@60 Hz HDMI/DVI timing generator, TMDS 8b/10b encoder, and Artix-7 PHY.

Designed for QMTECH Wukong V3 (XC7A100T, Bank 35, VCCO = 3.3 V, TMDS_33).
Uses the existing 25 MHz pixel clock (59.52 Hz refresh, -0.69% from 25.175 MHz)
and 125 MHz 5x DDR serializer clock from WukongClock25 — zero extra MMCMs.
"""
from amaranth import Cat, Const, Elaboratable, Instance, Module, Mux, Signal, signed


# Standard VESA 640x480@60 Hz timings (active-low HSYNC and VSYNC)
H_ACTIVE = 640
H_FP = 16
H_SYNC = 96
H_BP = 48
H_TOTAL = H_ACTIVE + H_FP + H_SYNC + H_BP  # 800

V_ACTIVE = 480
V_FP = 10
V_SYNC = 2
V_BP = 33
V_TOTAL = V_ACTIVE + V_FP + V_SYNC + V_BP  # 525

# DVI 1.0 / HDMI 1.4b control-period 10-bit tokens (LSB first)
TMDS_CTRL_00 = 0b1101010100
TMDS_CTRL_01 = 0b0010101011
TMDS_CTRL_10 = 0b0101010100
TMDS_CTRL_11 = 0b1010101011


class HdmiTimingGen(Elaboratable):
    """VESA 640x480 timing generator running in the pixel clock (sync) domain."""

    def __init__(self, *, h_active=H_ACTIVE, h_fp=H_FP, h_sync=H_SYNC, h_bp=H_BP,
                 v_active=V_ACTIVE, v_fp=V_FP, v_sync=V_SYNC, v_bp=V_BP):
        self.h_active = h_active
        self.h_fp = h_fp
        self.h_sync = h_sync
        self.h_bp = h_bp
        self.h_total = h_active + h_fp + h_sync + h_bp
        self.v_active = v_active
        self.v_fp = v_fp
        self.v_sync = v_sync
        self.v_bp = v_bp
        self.v_total = v_active + v_fp + v_sync + v_bp

        self.enable = Signal()
        self.x = Signal(10)
        self.y = Signal(10)
        self.de = Signal()
        self.hsync = Signal(init=1)  # active-low
        self.vsync = Signal(init=1)  # active-low
        self.in_vblank = Signal()
        self.frame_tick = Signal()

    def elaborate(self, platform):
        m = Module()
        h_sync_start = self.h_active + self.h_fp
        h_sync_end = h_sync_start + self.h_sync
        v_sync_start = self.v_active + self.v_fp
        v_sync_end = v_sync_start + self.v_sync

        m.d.comb += [
            self.de.eq(self.enable & (self.x < self.h_active) & (self.y < self.v_active)),
            self.hsync.eq(~((self.x >= h_sync_start) & (self.x < h_sync_end))),
            self.vsync.eq(~((self.y >= v_sync_start) & (self.y < v_sync_end))),
            self.in_vblank.eq(self.y >= self.v_active),
            self.frame_tick.eq(
                self.enable & (self.x == self.h_total - 1) & (self.y == self.v_total - 1)),
        ]

        with m.If(~self.enable):
            m.d.sync += [self.x.eq(0), self.y.eq(0)]
        with m.Elif(self.x == self.h_total - 1):
            m.d.sync += self.x.eq(0)
            with m.If(self.y == self.v_total - 1):
                m.d.sync += self.y.eq(0)
            with m.Else():
                m.d.sync += self.y.eq(self.y + 1)
        with m.Else():
            m.d.sync += self.x.eq(self.x + 1)

        return m


class TmdsEncoder(Elaboratable):
    """DVI 1.0 / HDMI 1.4b 8b/10b TMDS encoder with DC-balance running disparity."""

    def __init__(self):
        self.data = Signal(8)
        self.ctrl = Signal(2)
        self.de = Signal()
        self.q_out = Signal(10, init=TMDS_CTRL_00)
        # Exposed for offline disparity verification
        self.disparity = Signal(signed(6))

    def elaborate(self, platform):
        m = Module()

        # Stage 1: transition-minimized 9-bit encoding q_m[8:0]
        n1_d = Signal(4)
        m.d.comb += n1_d.eq(sum(self.data[i] for i in range(8)))
        use_xnor = Signal()
        m.d.comb += use_xnor.eq((n1_d > 4) | ((n1_d == 4) & (self.data[0] == 0)))

        q_m = Signal(9)
        m.d.comb += q_m[0].eq(self.data[0])
        for i in range(1, 8):
            m.d.comb += q_m[i].eq(
                Mux(use_xnor, ~(q_m[i - 1] ^ self.data[i]), q_m[i - 1] ^ self.data[i]))
        m.d.comb += q_m[8].eq(~use_xnor)

        # Stage 2: DC-balance running disparity (signed)
        n1_qm = Signal(4)
        n0_qm = Signal(4)
        m.d.comb += [
            n1_qm.eq(sum(q_m[i] for i in range(8))),
            n0_qm.eq(8 - n1_qm),
        ]
        # diff = n1_qm - n0_qm in [-8, +8] (even)
        diff = Signal(signed(6))
        m.d.comb += diff.eq(n1_qm - n0_qm)

        cnt = self.disparity

        with m.If(~self.de):
            m.d.sync += cnt.eq(0)
            with m.Switch(self.ctrl):
                with m.Case(0b00):
                    m.d.sync += self.q_out.eq(TMDS_CTRL_00)
                with m.Case(0b01):
                    m.d.sync += self.q_out.eq(TMDS_CTRL_01)
                with m.Case(0b10):
                    m.d.sync += self.q_out.eq(TMDS_CTRL_10)
                with m.Case(0b11):
                    m.d.sync += self.q_out.eq(TMDS_CTRL_11)
        with m.Else():
            with m.If((cnt == 0) | (n1_qm == n0_qm)):
                m.d.sync += [
                    self.q_out[9].eq(~q_m[8]),
                    self.q_out[8].eq(q_m[8]),
                    self.q_out[0:8].eq(Mux(q_m[8], q_m[0:8], ~q_m[0:8])),
                ]
                with m.If(q_m[8] == 0):
                    m.d.sync += cnt.eq(cnt - diff)
                with m.Else():
                    m.d.sync += cnt.eq(cnt + diff)
            with m.Elif(((cnt > 0) & (n1_qm > n0_qm)) | ((cnt < 0) & (n0_qm > n1_qm))):
                m.d.sync += [
                    self.q_out[9].eq(1),
                    self.q_out[8].eq(q_m[8]),
                    self.q_out[0:8].eq(~q_m[0:8]),
                    cnt.eq(cnt + Mux(q_m[8], Const(2, signed(6)), Const(0, signed(6))) - diff),
                ]
            with m.Else():
                m.d.sync += [
                    self.q_out[9].eq(0),
                    self.q_out[8].eq(q_m[8]),
                    self.q_out[0:8].eq(q_m[0:8]),
                    cnt.eq(cnt - Mux(~q_m[8], Const(2, signed(6)), Const(0, signed(6))) + diff),
                ]

        return m


class HdmiOserdesPhy(Elaboratable):
    """Artix-7 10:1 DDR OSERDESE2 + OBUFDS TMDS serializer for 3 data + 1 clock pair.

    Hardware-only Xilinx 7-series primitives (Bank 35, IOSTANDARD TMDS_33).
    Expects `pixel_clk` (25 MHz) and `tmds_5x_clk` (125 MHz, phase-aligned from
    the same MMCM). Not for Amaranth behavioral simulation; test elaboration only.
    """

    def __init__(self):
        self.pixel_clk = Signal()
        self.tmds_5x_clk = Signal()
        self.rst = Signal()
        self.tmds_d = [Signal(10, name=f"tmds_d{i}") for i in range(3)]

        self.hdmi_clk_p = Signal()
        self.hdmi_clk_n = Signal()
        self.hdmi_d_p = [Signal(name=f"hdmi_d{i}_p") for i in range(3)]
        self.hdmi_d_n = [Signal(name=f"hdmi_d{i}_n") for i in range(3)]

    def elaborate(self, platform):
        m = Module()
        channels = [
            ("d0", self.tmds_d[0], self.hdmi_d_p[0], self.hdmi_d_n[0]),
            ("d1", self.tmds_d[1], self.hdmi_d_p[1], self.hdmi_d_n[1]),
            ("d2", self.tmds_d[2], self.hdmi_d_p[2], self.hdmi_d_n[2]),
            ("clk", Const(0b0000011111, 10), self.hdmi_clk_p, self.hdmi_clk_n),
        ]
        for tag, word10, pad_p, pad_n in channels:
            shift1 = Signal(name=f"{tag}_shift1")
            shift2 = Signal(name=f"{tag}_shift2")
            serial_out = Signal(name=f"{tag}_oq")
            m.submodules[f"oserdes_{tag}_master"] = Instance(
                "OSERDESE2",
                p_DATA_RATE_OQ="DDR",
                p_DATA_RATE_TQ="SDR",
                p_DATA_WIDTH=10,
                p_TRISTATE_WIDTH=1,
                p_SERDES_MODE="MASTER",
                i_CLK=self.tmds_5x_clk,
                i_CLKDIV=self.pixel_clk,
                i_RST=self.rst,
                i_OCE=1,
                i_D1=word10[0], i_D2=word10[1], i_D3=word10[2], i_D4=word10[3],
                i_D5=word10[4], i_D6=word10[5], i_D7=word10[6], i_D8=word10[7],
                i_SHIFTIN1=shift1, i_SHIFTIN2=shift2,
                o_OQ=serial_out,
            )
            m.submodules[f"oserdes_{tag}_slave"] = Instance(
                "OSERDESE2",
                p_DATA_RATE_OQ="DDR",
                p_DATA_RATE_TQ="SDR",
                p_DATA_WIDTH=10,
                p_TRISTATE_WIDTH=1,
                p_SERDES_MODE="SLAVE",
                i_CLK=self.tmds_5x_clk,
                i_CLKDIV=self.pixel_clk,
                i_RST=self.rst,
                i_OCE=1,
                i_D3=word10[8], i_D4=word10[9],
                o_SHIFTOUT1=shift1, o_SHIFTOUT2=shift2,
            )
            m.submodules[f"obufds_{tag}"] = Instance(
                "OBUFDS",
                p_IOSTANDARD="TMDS_33",
                i_I=serial_out,
                o_O=pad_p,
                o_OB=pad_n,
            )
        return m
