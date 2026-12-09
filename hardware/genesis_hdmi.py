"""Minimal bounded MMIO HDMI output prototype for Genesis (Wukong V3 Bank 35).

Fits within <= 2 BRAM36 tiles (0 tiles if text console is omitted):
  - Mode 0: SMPTE-style 8-bar color pattern
  - Mode 1: Border + 32x32 calibration grid
  - Mode 2: Solid 24-bit RGB fill (HDMI_BG_COLOR)
  - Mode 3: Compact 80x30 ASCII text console (2,400 x 16-bit cells, 8x8 font ROM)

MMIO register map (proposed window 0x40000500..0x40000514, non-DMA, aligned 32-bit):
  0x40000500  HDMI_CTRL         RW  [0]=enable, [2:1]=mode, [3]=clear_screen
  0x40000504  HDMI_STATUS       RO  [0]=enabled, [1]=hpd, [2]=in_vblank, [15:8]=frame_count
  0x40000508  HDMI_CURSOR       RW  [6:0]=col (0..79), [12:8]=row (0..29)
  0x4000050C  HDMI_CHAR         WO  [7:0]=ascii, [11:8]=fg4, [15:12]=bg4 (auto-advances cursor)
  0x40000510  HDMI_BG_COLOR     RW  [23:16]=R, [15:8]=G, [7:0]=B
  0x40000514  HDMI_CAPABILITIES RO  0x00010280 (v1, 640x480, 80x30 text + test patterns)
"""
from amaranth import Cat, Const, Elaboratable, Module, Mux, Signal
from amaranth.lib.cdc import FFSynchronizer
from amaranth.lib.memory import Memory as LibMemory

from .hdmi_tmds import HdmiTimingGen, TmdsEncoder


HDMI_CTRL = 0x40000500
HDMI_STATUS = 0x40000504
HDMI_CURSOR = 0x40000508
HDMI_CHAR = 0x4000050C
HDMI_BG_COLOR = 0x40000510
HDMI_CAPABILITIES = 0x40000514

HDMI_CAP_VALUE = 0x00010280

HDMI_MODE_BARS = 0
HDMI_MODE_GRID = 1
HDMI_MODE_SOLID = 2
HDMI_MODE_TEXT = 3

TEXT_COLS = 80
TEXT_ROWS = 30
TEXT_CELLS = TEXT_COLS * TEXT_ROWS  # 2400 cells (fits in 2 BRAM36 tiles at 16-bit)

# Compact 8x8 printable ASCII bitmap font (0x20..0x7F), 96 x 8 bytes.
# The base bitmaps are the public-domain IBM VGA-derived font8x8_basic by
# Daniel Hepper (github.com/dhepper/font8x8); existing console glyphs retain
# their original row patterns.
# DEL is drawn as a boxed marker so it is distinct from the blank space glyph.
_GLYPH_TABLE = {
    0x20: (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),  # space
    0x21: (0x18, 0x18, 0x18, 0x18, 0x18, 0x00, 0x18, 0x00),  # !
    0x22: (0x36, 0x36, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),  # "
    0x23: (0x36, 0x36, 0x7F, 0x36, 0x7F, 0x36, 0x36, 0x00),  # #
    0x24: (0x0C, 0x3E, 0x03, 0x1E, 0x30, 0x1F, 0x0C, 0x00),  # $
    0x25: (0x00, 0x63, 0x33, 0x18, 0x0C, 0x66, 0x63, 0x00),  # %
    0x26: (0x1C, 0x36, 0x1C, 0x6E, 0x3B, 0x33, 0x6E, 0x00),  # &
    0x27: (0x06, 0x06, 0x03, 0x00, 0x00, 0x00, 0x00, 0x00),  # '
    0x28: (0x18, 0x0C, 0x06, 0x06, 0x06, 0x0C, 0x18, 0x00),  # (
    0x29: (0x06, 0x0C, 0x18, 0x18, 0x18, 0x0C, 0x06, 0x00),  # )
    0x2A: (0x00, 0x66, 0x3C, 0xFF, 0x3C, 0x66, 0x00, 0x00),  # *
    0x2B: (0x00, 0x0C, 0x0C, 0x3F, 0x0C, 0x0C, 0x00, 0x00),  # +
    0x2C: (0x00, 0x00, 0x00, 0x00, 0x00, 0x0C, 0x0C, 0x06),  # ,
    0x2D: (0x00, 0x00, 0x00, 0x7E, 0x00, 0x00, 0x00, 0x00),  # -
    0x2E: (0x00, 0x00, 0x00, 0x00, 0x00, 0x18, 0x18, 0x00),  # .
    0x2F: (0x60, 0x30, 0x18, 0x0C, 0x06, 0x03, 0x01, 0x00),  # /
    0x30: (0x3C, 0x66, 0x6E, 0x76, 0x66, 0x66, 0x3C, 0x00),  # 0
    0x31: (0x18, 0x38, 0x18, 0x18, 0x18, 0x18, 0x7E, 0x00),  # 1
    0x32: (0x3C, 0x66, 0x06, 0x1C, 0x30, 0x60, 0x7E, 0x00),  # 2
    0x33: (0x3C, 0x66, 0x06, 0x1C, 0x06, 0x66, 0x3C, 0x00),  # 3
    0x34: (0x0C, 0x1C, 0x3C, 0x6C, 0x7E, 0x0C, 0x0C, 0x00),  # 4
    0x35: (0x7E, 0x60, 0x7C, 0x06, 0x06, 0x66, 0x3C, 0x00),  # 5
    0x36: (0x3C, 0x60, 0x7C, 0x66, 0x66, 0x66, 0x3C, 0x00),  # 6
    0x37: (0x7E, 0x06, 0x0C, 0x18, 0x30, 0x30, 0x30, 0x00),  # 7
    0x38: (0x3C, 0x66, 0x66, 0x3C, 0x66, 0x66, 0x3C, 0x00),  # 8
    0x39: (0x3C, 0x66, 0x66, 0x3E, 0x06, 0x0C, 0x38, 0x00),  # 9
    0x3A: (0x00, 0x18, 0x18, 0x00, 0x18, 0x18, 0x00, 0x00),  # :
    0x3B: (0x00, 0x0C, 0x0C, 0x00, 0x00, 0x0C, 0x0C, 0x06),  # ;
    0x3C: (0x18, 0x0C, 0x06, 0x03, 0x06, 0x0C, 0x18, 0x00),  # <
    0x3D: (0x00, 0x00, 0x3F, 0x00, 0x00, 0x3F, 0x00, 0x00),  # =
    0x3E: (0x06, 0x0C, 0x18, 0x30, 0x18, 0x0C, 0x06, 0x00),  # >
    0x3F: (0x1E, 0x33, 0x30, 0x18, 0x0C, 0x00, 0x0C, 0x00),  # ?
    0x40: (0x3E, 0x63, 0x7B, 0x7B, 0x7B, 0x03, 0x1E, 0x00),  # @
    0x41: (0x18, 0x3C, 0x66, 0x66, 0x7E, 0x66, 0x66, 0x00),  # A
    0x42: (0x7C, 0x66, 0x66, 0x7C, 0x66, 0x66, 0x7C, 0x00),  # B
    0x43: (0x3C, 0x66, 0x60, 0x60, 0x60, 0x66, 0x3C, 0x00),  # C
    0x44: (0x78, 0x6C, 0x66, 0x66, 0x66, 0x6C, 0x78, 0x00),  # D
    0x45: (0x7E, 0x60, 0x60, 0x78, 0x60, 0x60, 0x7E, 0x00),  # E
    0x46: (0x7E, 0x60, 0x60, 0x78, 0x60, 0x60, 0x60, 0x00),  # F
    0x47: (0x3C, 0x66, 0x60, 0x6E, 0x66, 0x66, 0x3E, 0x00),  # G
    0x48: (0x66, 0x66, 0x66, 0x7E, 0x66, 0x66, 0x66, 0x00),  # H
    0x49: (0x3C, 0x18, 0x18, 0x18, 0x18, 0x18, 0x3C, 0x00),  # I
    0x4A: (0x78, 0x30, 0x30, 0x30, 0x33, 0x33, 0x1E, 0x00),  # J
    0x4B: (0x66, 0x6C, 0x78, 0x70, 0x78, 0x6C, 0x66, 0x00),  # K
    0x4C: (0x60, 0x60, 0x60, 0x60, 0x60, 0x60, 0x7E, 0x00),  # L
    0x4D: (0x63, 0x77, 0x7F, 0x6B, 0x63, 0x63, 0x63, 0x00),  # M
    0x4E: (0x66, 0x76, 0x7E, 0x7E, 0x6E, 0x66, 0x66, 0x00),  # N
    0x4F: (0x3C, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x00),  # O
    0x50: (0x7C, 0x66, 0x66, 0x7C, 0x60, 0x60, 0x60, 0x00),  # P
    0x51: (0x1E, 0x33, 0x33, 0x33, 0x3B, 0x1E, 0x38, 0x00),  # Q
    0x52: (0x7C, 0x66, 0x66, 0x7C, 0x6C, 0x66, 0x66, 0x00),  # R
    0x53: (0x3C, 0x66, 0x60, 0x3C, 0x06, 0x66, 0x3C, 0x00),  # S
    0x54: (0x7E, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x00),  # T
    0x55: (0x66, 0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x00),  # U
    0x56: (0x66, 0x66, 0x66, 0x66, 0x66, 0x3C, 0x18, 0x00),  # V
    0x57: (0x63, 0x63, 0x63, 0x6B, 0x7F, 0x77, 0x63, 0x00),  # W
    0x58: (0x66, 0x66, 0x3C, 0x18, 0x3C, 0x66, 0x66, 0x00),  # X
    0x59: (0x66, 0x66, 0x66, 0x3C, 0x18, 0x18, 0x18, 0x00),  # Y
    0x5A: (0x7E, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x7E, 0x00),  # Z
    0x5B: (0x1E, 0x06, 0x06, 0x06, 0x06, 0x06, 0x1E, 0x00),  # [
    0x5C: (0x03, 0x06, 0x0C, 0x18, 0x30, 0x60, 0x40, 0x00),  # \
    0x5D: (0x1E, 0x18, 0x18, 0x18, 0x18, 0x18, 0x1E, 0x00),  # ]
    0x5E: (0x08, 0x1C, 0x36, 0x63, 0x00, 0x00, 0x00, 0x00),  # ^
    0x5F: (0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0xFF),  # _
    0x60: (0x0C, 0x0C, 0x18, 0x00, 0x00, 0x00, 0x00, 0x00),  # `
    0x61: (0x00, 0x00, 0x1E, 0x30, 0x3E, 0x33, 0x6E, 0x00),  # a
    0x62: (0x07, 0x06, 0x06, 0x3E, 0x66, 0x66, 0x3B, 0x00),  # b
    0x63: (0x00, 0x00, 0x1E, 0x33, 0x03, 0x33, 0x1E, 0x00),  # c
    0x64: (0x38, 0x30, 0x30, 0x3E, 0x33, 0x33, 0x6E, 0x00),  # d
    0x65: (0x00, 0x00, 0x1E, 0x33, 0x3F, 0x03, 0x1E, 0x00),  # e
    0x66: (0x1C, 0x36, 0x06, 0x0F, 0x06, 0x06, 0x0F, 0x00),  # f
    0x67: (0x00, 0x00, 0x6E, 0x33, 0x33, 0x3E, 0x30, 0x1F),  # g
    0x68: (0x07, 0x06, 0x36, 0x6E, 0x66, 0x66, 0x67, 0x00),  # h
    0x69: (0x0C, 0x00, 0x0E, 0x0C, 0x0C, 0x0C, 0x1E, 0x00),  # i
    0x6A: (0x30, 0x00, 0x30, 0x30, 0x30, 0x33, 0x33, 0x1E),  # j
    0x6B: (0x07, 0x06, 0x66, 0x36, 0x1E, 0x36, 0x67, 0x00),  # k
    0x6C: (0x0E, 0x0C, 0x0C, 0x0C, 0x0C, 0x0C, 0x1E, 0x00),  # l
    0x6D: (0x00, 0x00, 0x33, 0x7F, 0x7F, 0x6B, 0x63, 0x00),  # m
    0x6E: (0x00, 0x00, 0x1F, 0x33, 0x33, 0x33, 0x33, 0x00),  # n
    0x6F: (0x00, 0x00, 0x1E, 0x33, 0x33, 0x33, 0x1E, 0x00),  # o
    0x70: (0x00, 0x00, 0x3B, 0x66, 0x66, 0x3E, 0x06, 0x0F),  # p
    0x71: (0x00, 0x00, 0x6E, 0x33, 0x33, 0x3E, 0x30, 0x78),  # q
    0x72: (0x00, 0x00, 0x3B, 0x6E, 0x66, 0x06, 0x0F, 0x00),  # r
    0x73: (0x00, 0x00, 0x3E, 0x03, 0x1E, 0x30, 0x1F, 0x00),  # s
    0x74: (0x08, 0x0C, 0x3E, 0x0C, 0x0C, 0x2C, 0x18, 0x00),  # t
    0x75: (0x00, 0x00, 0x33, 0x33, 0x33, 0x33, 0x6E, 0x00),  # u
    0x76: (0x00, 0x00, 0x33, 0x33, 0x33, 0x1E, 0x0C, 0x00),  # v
    0x77: (0x00, 0x00, 0x63, 0x6B, 0x7F, 0x7F, 0x36, 0x00),  # w
    0x78: (0x00, 0x00, 0x63, 0x36, 0x1C, 0x36, 0x63, 0x00),  # x
    0x79: (0x00, 0x00, 0x33, 0x33, 0x33, 0x3E, 0x30, 0x1F),  # y
    0x7A: (0x00, 0x00, 0x3F, 0x19, 0x0C, 0x26, 0x3F, 0x00),  # z
    0x7B: (0x38, 0x0C, 0x0C, 0x07, 0x0C, 0x0C, 0x38, 0x00),  # {
    0x7C: (0x18, 0x18, 0x18, 0x00, 0x18, 0x18, 0x18, 0x00),  # |
    0x7D: (0x07, 0x0C, 0x0C, 0x38, 0x0C, 0x0C, 0x07, 0x00),  # }
    0x7E: (0x6E, 0x3B, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00),  # ~
    0x7F: (0x7E, 0x42, 0x5A, 0x5A, 0x5A, 0x42, 0x7E, 0x00),  # DEL
}

# 16-color VGA-style palette (RGB888) for compact 4-bit fg/bg text attributes
_PALETTE_16 = (
    0x000000, 0x0000AA, 0x00AA00, 0x00AAAA,
    0xAA0000, 0xAA00AA, 0xAA5500, 0xAAAAAA,
    0x555555, 0x5555FF, 0x55FF55, 0x55FFFF,
    0xFF5555, 0xFF55FF, 0xFFFF55, 0xFFFFFF,
)


def _build_font_rom_init():
    return [row for code in range(0x20, 0x80) for row in _GLYPH_TABLE[code]]


class GenesisHdmi(Elaboratable):
    """Non-DMA MMIO HDMI output prototype with 640x480 test patterns and 80x30 text."""

    def __init__(self, bus, *, timing_kwargs=None):
        self.bus = bus
        self.timing_kwargs = timing_kwargs or {}
        self.enabled = Signal()
        self.reset = Signal()
        self.hpd_in = Signal()

        # 10-bit parallel TMDS outputs (fed into HdmiOserdesPhy on hardware)
        self.tmds_d0 = Signal(10)  # Blue + HSYNC/VSYNC
        self.tmds_d1 = Signal(10)  # Green
        self.tmds_d2 = Signal(10)  # Red
        # Pixel-stage debug signals for offline RTL simulation
        self.pixel_r = Signal(8)
        self.pixel_g = Signal(8)
        self.pixel_b = Signal(8)
        self.pixel_de = Signal()
        self.pixel_hsync = Signal(init=1)
        self.pixel_vsync = Signal(init=1)

    def elaborate(self, platform):
        m = Module()
        p = self.bus

        # Synchronize external Hot-Plug Detect input into sync domain
        hpd_sync = Signal()
        m.submodules.hpd_ff = FFSynchronizer(self.hpd_in, hpd_sync, o_domain="sync")

        # Control/configuration state
        hdmi_en = Signal()
        mode = Signal(2, init=HDMI_MODE_BARS)
        cursor_col = Signal(7)  # 0..79
        cursor_row = Signal(5)  # 0..29
        bg_color = Signal(24, init=0x101828)
        frame_count = Signal(8)
        clearing = Signal()
        clear_addr = Signal(12)

        # Timing generator (pixel clock == sync clock = 25 MHz)
        timing = m.submodules.timing = HdmiTimingGen(**self.timing_kwargs)
        m.d.comb += timing.enable.eq(hdmi_en & ~self.reset)
        with m.If(timing.frame_tick):
            m.d.sync += frame_count.eq(frame_count + 1)

        # Text buffer: 2,400 x 16-bit cells ([7:0]=ASCII, [11:8]=fg4, [15:12]=bg4).
        # Uses a synchronous read port so Artix-7 Vivado infers RAMB36E1 (<=2 tiles).
        text_mem = m.submodules.text_mem = LibMemory(
            shape=16, depth=TEXT_CELLS, init=[0x0F20] * TEXT_CELLS)
        text_wp = text_mem.write_port()
        text_rp = text_mem.read_port(domain="sync")

        # Compact 8x8 font ROM: 96 glyphs x 8 rows = 768 bytes (synchronous BRAM18).
        font_rom = m.submodules.font_rom = LibMemory(
            shape=8, depth=96 * 8, init=_build_font_rom_init())
        font_rp = font_rom.read_port(domain="sync")

        # Stage 0 -> Stage 1 (text_mem sync read): 80x30 on 640x480 uses 8x16 cells
        # (cell_col = x // 8 = x[3:10], cell_row = y // 16 = y[4:9], 2x vertical font).
        cell_col = timing.x[3:10]  # 0..79
        cell_row = timing.y[4:9]   # 0..29 across y=0..479
        cell_idx = Signal(12)
        m.d.comb += cell_idx.eq((cell_row << 6) + (cell_row << 4) + cell_col)  # row*80 + col
        m.d.comb += [
            text_rp.en.eq(1),
            text_rp.addr.eq(Mux(cell_idx < TEXT_CELLS, cell_idx, 0)),
        ]

        # Pipeline stage 1 (aligned with text_rp.data)
        s1_x = Signal(10)
        s1_y = Signal(10)
        s1_de = Signal()
        s1_hsync = Signal(init=1)
        s1_vsync = Signal(init=1)
        m.d.sync += [
            s1_x.eq(timing.x), s1_y.eq(timing.y), s1_de.eq(timing.de),
            s1_hsync.eq(timing.hsync), s1_vsync.eq(timing.vsync),
        ]

        # Stage 1 -> Stage 2 (font_rom sync read): font row = s1_y[1:4] (2x vertical scale)
        ascii_ch = text_rp.data[0:8]
        glyph_idx = Signal(7)
        m.d.comb += [
            glyph_idx.eq(Mux((ascii_ch >= 0x20) & (ascii_ch <= 0x7F), ascii_ch - 0x20, 0)),
            font_rp.en.eq(1),
            font_rp.addr.eq(Cat(s1_y[1:4], glyph_idx)),
        ]

        # Pipeline stage 2 (aligned with font_rp.data)
        s2_x = Signal(10)
        s2_y = Signal(10)
        s2_de = Signal()
        s2_hsync = Signal(init=1)
        s2_vsync = Signal(init=1)
        s2_fg = Signal(4)
        s2_bg = Signal(4)
        m.d.sync += [
            s2_x.eq(s1_x), s2_y.eq(s1_y), s2_de.eq(s1_de),
            s2_hsync.eq(s1_hsync), s2_vsync.eq(s1_vsync),
            s2_fg.eq(text_rp.data[8:12]),
            s2_bg.eq(text_rp.data[12:16]),
        ]

        # MSB of font row is leftmost pixel (s2_x % 8 == 0 -> bit 7)
        font_bit = font_rp.data.bit_select((~s2_x[0:3]).as_unsigned(), 1)

        fg_rgb = Signal(24)
        bg_rgb = Signal(24)
        with m.Switch(s2_fg):
            for idx, color in enumerate(_PALETTE_16):
                with m.Case(idx):
                    m.d.comb += fg_rgb.eq(color)
        with m.Switch(s2_bg):
            for idx, color in enumerate(_PALETTE_16):
                with m.Case(idx):
                    m.d.comb += bg_rgb.eq(color)

        # Pattern generator (aligned to stage 2 coordinates s2_x, s2_y)
        r = Signal(8)
        g = Signal(8)
        b = Signal(8)
        bar_idx = Signal(3)
        # 8 equal vertical bars across 640 pixels (80 px each)
        m.d.comb += bar_idx.eq(
            Mux(s2_x < 80, 0,
            Mux(s2_x < 160, 1,
            Mux(s2_x < 240, 2,
            Mux(s2_x < 320, 3,
            Mux(s2_x < 400, 4,
            Mux(s2_x < 480, 5,
            Mux(s2_x < 560, 6, 7))))))))

        bar_colors = (
            (0xFF, 0xFF, 0xFF),  # White
            (0xFF, 0xFF, 0x00),  # Yellow
            (0x00, 0xFF, 0xFF),  # Cyan
            (0x00, 0xFF, 0x00),  # Green
            (0xFF, 0x00, 0xFF),  # Magenta
            (0xFF, 0x00, 0x00),  # Red
            (0x00, 0x00, 0xFF),  # Blue
            (0x00, 0x00, 0x00),  # Black
        )

        with m.Switch(mode):
            with m.Case(HDMI_MODE_BARS):
                with m.Switch(bar_idx):
                    for idx, (cr, cg, cb) in enumerate(bar_colors):
                        with m.Case(idx):
                            m.d.comb += [r.eq(cr), g.eq(cg), b.eq(cb)]
            with m.Case(HDMI_MODE_GRID):
                on_border = (
                    (s2_x == 0) | (s2_x == timing.h_active - 1) |
                    (s2_y == 0) | (s2_y == timing.v_active - 1))
                on_grid = (s2_x[0:5] == 0) | (s2_y[0:5] == 0)
                with m.If(on_border):
                    m.d.comb += [r.eq(0xFF), g.eq(0xD7), b.eq(0x00)]  # Gold border
                with m.Elif(on_grid):
                    m.d.comb += [r.eq(0x40), g.eq(0x60), b.eq(0x80)]
                with m.Else():
                    m.d.comb += [r.eq(0x10), g.eq(0x14), b.eq(0x1C)]
            with m.Case(HDMI_MODE_SOLID):
                m.d.comb += [r.eq(bg_color[16:24]), g.eq(bg_color[8:16]), b.eq(bg_color[0:8])]
            with m.Case(HDMI_MODE_TEXT):
                pix_rgb = Mux(font_bit, fg_rgb, bg_rgb)
                m.d.comb += [r.eq(pix_rgb[16:24]), g.eq(pix_rgb[8:16]), b.eq(pix_rgb[0:8])]

        m.d.comb += [
            self.pixel_r.eq(Mux(s2_de, r, 0)),
            self.pixel_g.eq(Mux(s2_de, g, 0)),
            self.pixel_b.eq(Mux(s2_de, b, 0)),
            self.pixel_de.eq(s2_de),
            self.pixel_hsync.eq(s2_hsync),
            self.pixel_vsync.eq(s2_vsync),
        ]

        # Three TMDS encoders: D0 carries Blue + HSYNC/VSYNC, D1 Green, D2 Red
        enc0 = m.submodules.enc0 = TmdsEncoder()
        enc1 = m.submodules.enc1 = TmdsEncoder()
        enc2 = m.submodules.enc2 = TmdsEncoder()
        m.d.comb += [
            enc0.data.eq(b), enc0.de.eq(s2_de),
            enc0.ctrl.eq(Cat(s2_hsync, s2_vsync)),
            enc1.data.eq(g), enc1.de.eq(s2_de), enc1.ctrl.eq(0),
            enc2.data.eq(r), enc2.de.eq(s2_de), enc2.ctrl.eq(0),
            self.tmds_d0.eq(enc0.q_out),
            self.tmds_d1.eq(enc1.q_out),
            self.tmds_d2.eq(enc2.q_out),
        ]

        # MMIO interface (aligned 32-bit registers, fail-closed on invalid access)
        in_range = (p.address >= HDMI_CTRL) & (p.address <= HDMI_CAPABILITIES) & (p.address[:2] == 0)
        ro_write = p.write & ((p.address == HDMI_STATUS) | (p.address == HDMI_CAPABILITIES))
        wo_read = p.read & (p.address == HDMI_CHAR)
        # Reject HDMI_CHAR writes while background clear_screen sweep owns text_wp
        char_during_clear = p.write & (p.address == HDMI_CHAR) & clearing
        bad_req = ~in_range | (p.read & p.write) | ro_write | wo_read | char_during_clear
        m.d.comb += [
            p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
            p.error.eq(p.ready & bad_req),
        ]

        # Text RAM write port: either background clear sweep or CPU HDMI_CHAR write
        m.d.comb += [text_wp.en.eq(0), text_wp.addr.eq(0), text_wp.data.eq(0x0F20)]
        with m.If(clearing):
            m.d.comb += [text_wp.en.eq(1), text_wp.addr.eq(clear_addr), text_wp.data.eq(0x0F20)]
            with m.If(clear_addr == TEXT_CELLS - 1):
                m.d.sync += [clearing.eq(0), clear_addr.eq(0)]
            with m.Else():
                m.d.sync += clear_addr.eq(clear_addr + 1)

        with m.If(self.reset):
            m.d.sync += [
                hdmi_en.eq(0), mode.eq(HDMI_MODE_BARS),
                cursor_col.eq(0), cursor_row.eq(0),
                bg_color.eq(0x101828), frame_count.eq(0),
                clearing.eq(0), clear_addr.eq(0),
                p.rvalid.eq(0), p.rerror.eq(0), p.rdata.eq(0),
            ]
        with m.Else():
            m.d.sync += [
                p.rvalid.eq(p.ready & p.read),
                p.rerror.eq(p.ready & p.read & bad_req),
            ]
            with m.If(p.ready & p.read & ~bad_req):
                with m.Switch(p.address):
                    with m.Case(HDMI_CTRL):
                        m.d.sync += p.rdata.eq(Cat(hdmi_en, mode, clearing))
                    with m.Case(HDMI_STATUS):
                        m.d.sync += p.rdata.eq(
                            Cat(hdmi_en, hpd_sync, timing.in_vblank, Const(0, 5), frame_count))
                    with m.Case(HDMI_CURSOR):
                        m.d.sync += p.rdata.eq(Cat(cursor_col, Const(0, 1), cursor_row))
                    with m.Case(HDMI_BG_COLOR):
                        m.d.sync += p.rdata.eq(bg_color)
                    with m.Case(HDMI_CAPABILITIES):
                        m.d.sync += p.rdata.eq(HDMI_CAP_VALUE)
                    with m.Default():
                        m.d.sync += p.rdata.eq(0)

            with m.If(p.ready & p.write & ~bad_req):
                with m.Switch(p.address):
                    with m.Case(HDMI_CTRL):
                        m.d.sync += [hdmi_en.eq(p.wdata[0]), mode.eq(p.wdata[1:3])]
                        with m.If(p.wdata[3]):
                            m.d.sync += [clearing.eq(1), clear_addr.eq(0),
                                         cursor_col.eq(0), cursor_row.eq(0)]
                    with m.Case(HDMI_CURSOR):
                        m.d.sync += [
                            cursor_col.eq(Mux(p.wdata[0:7] < TEXT_COLS, p.wdata[0:7], TEXT_COLS - 1)),
                            cursor_row.eq(Mux(p.wdata[8:13] < TEXT_ROWS, p.wdata[8:13], TEXT_ROWS - 1)),
                        ]
                    with m.Case(HDMI_CHAR):
                        wr_idx = (cursor_row << 6) + (cursor_row << 4) + cursor_col
                        m.d.comb += [
                            text_wp.en.eq(1),
                            text_wp.addr.eq(wr_idx),
                            text_wp.data.eq(p.wdata[0:16]),
                        ]
                        with m.If(cursor_col == TEXT_COLS - 1):
                            m.d.sync += cursor_col.eq(0)
                            with m.If(cursor_row == TEXT_ROWS - 1):
                                m.d.sync += cursor_row.eq(0)
                            with m.Else():
                                m.d.sync += cursor_row.eq(cursor_row + 1)
                        with m.Else():
                            m.d.sync += cursor_col.eq(cursor_col + 1)
                    with m.Case(HDMI_BG_COLOR):
                        m.d.sync += bg_color.eq(p.wdata[0:24])

        return m
