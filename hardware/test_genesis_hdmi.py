"""Offline RTL simulation, elaboration, and pin-audit tests for Wukong V3 HDMI prototype."""
from pathlib import Path
import re

import pytest
from amaranth import Elaboratable, Module, Signal
from amaranth.back import rtlil
from amaranth.sim import Simulator

from hardware.genesis_hdmi import (
    HDMI_BG_COLOR,
    HDMI_CAP_VALUE,
    HDMI_CAPABILITIES,
    HDMI_CHAR,
    HDMI_CTRL,
    HDMI_CURSOR,
    HDMI_MODE_BARS,
    HDMI_MODE_GRID,
    HDMI_MODE_SOLID,
    HDMI_MODE_TEXT,
    HDMI_STATUS,
    TEXT_CELLS,
    _GLYPH_TABLE,
    _build_font_rom_init,
    GenesisHdmi,
)
from hardware.genesis_runtime import runtime_module
from hardware.genesis_peripherals import GenesisPeripherals
from hardware.hdmi_tmds import (
    H_ACTIVE,
    H_FP,
    H_SYNC,
    H_TOTAL,
    TMDS_CTRL_00,
    TMDS_CTRL_01,
    TMDS_CTRL_10,
    TMDS_CTRL_11,
    V_ACTIVE,
    V_FP,
    V_SYNC,
    V_TOTAL,
    HdmiOserdesPhy,
    HdmiTimingGen,
    TmdsEncoder,
)


ROOT = Path(__file__).resolve().parents[1]


def _tmds_decode(word10: int) -> int:
    """Decode an active-video 10-bit TMDS symbol back to its 8-bit pixel value."""
    inv = (word10 >> 9) & 1
    xor_mode = (word10 >> 8) & 1
    q = (word10 & 0xFF) ^ (0xFF if inv else 0x00)
    out = q & 1
    for i in range(1, 8):
        bit_i = (q >> i) & 1
        bit_prev = (q >> (i - 1)) & 1
        d_i = (bit_i ^ bit_prev) if xor_mode else (1 ^ bit_i ^ bit_prev)
        out |= (d_i << i)
    return out


async def _mmio_write(ctx, bus, addr, data):
    ctx.set(bus.address, addr)
    ctx.set(bus.wdata, data)
    ctx.set(bus.write, 1)
    ctx.set(bus.read, 0)
    await ctx.tick()
    err = ctx.get(bus.error)
    ctx.set(bus.write, 0)
    return err


async def _mmio_read(ctx, bus, addr):
    ctx.set(bus.address, addr)
    ctx.set(bus.read, 1)
    ctx.set(bus.write, 0)
    await ctx.tick()
    ctx.set(bus.read, 0)
    assert ctx.get(bus.rvalid) == 1
    return ctx.get(bus.rdata), ctx.get(bus.rerror)


def test_hdmi_timing_gen_vesa_640x480_sync_and_blanking():
    """Verify VESA 640x480@60 Hz horizontal/vertical active, sync, and frame_tick."""
    tg = HdmiTimingGen()
    sim = Simulator(tg)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(tg.enable, 1)
        # Verify one full line (800 pixels) on y=0
        de_count = 0
        hsync_low = []
        for x_exp in range(H_TOTAL):
            assert ctx.get(tg.x) == x_exp
            assert ctx.get(tg.y) == 0
            if ctx.get(tg.de):
                de_count += 1
            if ctx.get(tg.hsync) == 0:
                hsync_low.append(x_exp)
            assert ctx.get(tg.vsync) == 1
            assert ctx.get(tg.in_vblank) == 0
            await ctx.tick()
        assert de_count == H_ACTIVE
        assert hsync_low == list(range(H_ACTIVE + H_FP, H_ACTIVE + H_FP + H_SYNC))
        assert ctx.get(tg.y) == 1 and ctx.get(tg.x) == 0

    sim.add_testbench(bench)
    sim.run()

    # Also verify vertical sync and frame_tick using a scaled frame (16x8) for speed.
    small = HdmiTimingGen(h_active=8, h_fp=2, h_sync=4, h_bp=2,
                          v_active=4, v_fp=1, v_sync=2, v_bp=1)
    sim2 = Simulator(small)
    sim2.add_clock(40e-9)

    async def bench2(ctx):
        ctx.set(small.enable, 1)
        vsync_rows = set()
        vblank_rows = set()
        ticks = 0
        for _ in range(16 * 8):
            y = ctx.get(small.y)
            if ctx.get(small.vsync) == 0:
                vsync_rows.add(y)
            if ctx.get(small.in_vblank) == 1:
                vblank_rows.add(y)
            if ctx.get(small.frame_tick) == 1:
                ticks += 1
                assert ctx.get(small.x) == 15 and y == 7
            await ctx.tick()
        assert vsync_rows == {5, 6}
        assert vblank_rows == {4, 5, 6, 7}
        assert ticks == 1
        assert ctx.get(small.x) == 0 and ctx.get(small.y) == 0

    sim2.add_testbench(bench2)
    sim2.run()


def test_tmds_encoder_control_tokens_roundtrip_and_dc_balance():
    """Verify DVI 1.0 control tokens, exact 8b/10b decode, and bounded DC disparity."""
    enc = TmdsEncoder()
    sim = Simulator(enc)
    sim.add_clock(40e-9)

    async def bench(ctx):
        # 1. Exact control tokens during blanking (de=0)
        for ctrl_val, expected in (
            (0b00, TMDS_CTRL_00),
            (0b01, TMDS_CTRL_01),
            (0b10, TMDS_CTRL_10),
            (0b11, TMDS_CTRL_11),
        ):
            ctx.set(enc.de, 0)
            ctx.set(enc.ctrl, ctrl_val)
            await ctx.tick()
            assert ctx.get(enc.q_out) == expected
            assert ctx.get(enc.disparity) == 0

        # 2. Active video stream: solid 0x00, solid 0xFF, ramp 0..255, alternating
        stream = [0x00] * 32 + [0xFF] * 32 + list(range(256)) + [0xAA, 0x55] * 32
        running_ones_minus_zeros = 0
        for val in stream:
            ctx.set(enc.de, 1)
            ctx.set(enc.data, val)
            await ctx.tick()
            q = ctx.get(enc.q_out)
            assert _tmds_decode(q) == val, f"TMDS decode mismatch for 0x{val:02X}: 0x{q:03X}"
            ones = bin(q).count("1")
            running_ones_minus_zeros += (ones - (10 - ones))
            assert -10 <= running_ones_minus_zeros <= 10, (
                f"TMDS DC balance drifted out of bounds: {running_ones_minus_zeros}")

    sim.add_testbench(bench)
    sim.run()


def test_genesis_hdmi_mmio_patterns_text_console_and_fail_closed():
    """Verify MMIO registers, solid fill, 2-cycle BRAM text rendering across rows, and clear guard."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("hdmi_mmio")
    # 16x32 active frame (20x34 total) covers two 16-pixel-tall text rows (row 0 and row 1).
    hdmi = GenesisHdmi(
        bus,
        timing_kwargs=dict(h_active=16, h_fp=1, h_sync=2, h_bp=1,
                           v_active=32, v_fp=1, v_sync=1, v_bp=0),
    )
    sim = Simulator(hdmi)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(hdmi.enabled, 1)
        ctx.set(hdmi.hpd_in, 1)
        for _ in range(4):
            await ctx.tick()

        # 1. Capabilities and synchronized HPD status
        cap, err = await _mmio_read(ctx, bus, HDMI_CAPABILITIES)
        assert err == 0 and cap == HDMI_CAP_VALUE
        st, err = await _mmio_read(ctx, bus, HDMI_STATUS)
        assert err == 0 and ((st >> 1) & 1) == 1  # HPD high

        # 2. Fail-closed checks: RO write, WO read, unaligned/unmapped access
        assert await _mmio_write(ctx, bus, HDMI_STATUS, 0) == 1
        assert await _mmio_write(ctx, bus, HDMI_CAPABILITIES, 0) == 1
        _, err = await _mmio_read(ctx, bus, HDMI_CHAR)
        assert err == 1
        _, err = await _mmio_read(ctx, bus, 0x40000502)  # unaligned
        assert err == 1
        _, err = await _mmio_read(ctx, bus, 0x400005FC)  # unmapped
        assert err == 1

        # 3. Solid fill mode: set RGB=0x123456, enable, wait 2-cycle BRAM pipeline
        assert await _mmio_write(ctx, bus, HDMI_BG_COLOR, 0x123456) == 0
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_SOLID << 1)) == 0
        await ctx.tick()
        await ctx.tick()
        assert ctx.get(hdmi.pixel_de) == 1
        assert (ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)) == (0x12, 0x34, 0x56)
        await ctx.tick()
        assert _tmds_decode(ctx.get(hdmi.tmds_d2)) == 0x12
        assert _tmds_decode(ctx.get(hdmi.tmds_d1)) == 0x34
        assert _tmds_decode(ctx.get(hdmi.tmds_d0)) == 0x56

        # 4. Text console mode (8x16 cells, 2x vertical font scaling):
        #    Write 'A' at (row=0, col=0) with fg=15 (white), bg=1 (blue 0x0000AA)
        #    Write 'H' at (row=1, col=0) with fg=15 (white), bg=4 (red 0xAA0000)
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 0) == 0  # disable to reset (x,y)=(0,0)
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, 0) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x1F << 8) | ord("A")) == 0
        cur, err = await _mmio_read(ctx, bus, HDMI_CURSOR)
        assert err == 0 and (cur & 0x7F) == 1  # cursor auto-advanced to col 1
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, (1 << 8) | 0) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x4F << 8) | ord("H")) == 0

        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_TEXT << 1)) == 0
        # Wait 2 cycles for synchronous BRAM pipeline (text_mem -> font_rom)
        await ctx.tick()
        await ctx.tick()

        # Verify row 0, scanline y=0 ('A' glyph row 0 = 0x18, bg=blue)
        row0_y0 = []
        for _ in range(8):
            row0_y0.append((ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)))
            await ctx.tick()
        expected_a_r0 = [
            (0xFF, 0xFF, 0xFF) if (0x18 >> (7 - x)) & 1 else (0x00, 0x00, 0xAA)
            for x in range(8)
        ]
        assert row0_y0 == expected_a_r0

        # Advance to scanline y=1 (2x vertical scale: still 'A' glyph row 0 = 0x18!)
        for _ in range(20 - 8):
            await ctx.tick()
        row0_y1 = []
        for _ in range(8):
            row0_y1.append((ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)))
            await ctx.tick()
        assert row0_y1 == expected_a_r0

        # Advance 15 more scanlines to y=16 (text row 1, 'H' glyph row 0 = 0x66, bg=red)
        for _ in range(15 * 20 - 8):
            await ctx.tick()
        row1_y16 = []
        for _ in range(8):
            row1_y16.append((ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)))
            await ctx.tick()
        expected_h_r0 = [
            (0xFF, 0xFF, 0xFF) if (0x66 >> (7 - x)) & 1 else (0xAA, 0x00, 0x00)
            for x in range(8)
        ]
        assert row1_y16 == expected_h_r0

        # Advance through remainder of frame -> frame_count increments
        for _ in range(20 * 20):
            await ctx.tick()
        st, _ = await _mmio_read(ctx, bus, HDMI_STATUS)
        assert ((st >> 8) & 0xFF) >= 1

        # 5. Guard during clear_screen: HDMI_CHAR write while clearing must fail closed
        assert await _mmio_write(ctx, bus, HDMI_CTRL, (1 << 3)) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x0F << 8) | ord("X")) == 1

    sim.add_testbench(bench)
    sim.run()


def test_genesis_hdmi_font_rom_contains_96_distinct_printable_glyphs():
    """Verify every byte from space through DEL has one unique 8x8 glyph."""
    assert set(_GLYPH_TABLE) == set(range(0x20, 0x80))
    assert all(len(glyph) == 8 and all(0 <= row <= 0xFF for row in glyph)
               for glyph in _GLYPH_TABLE.values())
    assert len(set(_GLYPH_TABLE.values())) == 96
    assert len(_build_font_rom_init()) == 96 * 8
    assert _GLYPH_TABLE[0x20] == (0,) * 8
    assert any(_GLYPH_TABLE[0x7F])  # DEL is a visible marker, not another blank.


def test_genesis_hdmi_renders_every_ascii_glyph_pixel_through_text_pipeline():
    """Compare all 96 rendered text glyphs, including lowercase and DEL, pixel by pixel."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("hdmi_ascii_glyphs")
    hdmi = GenesisHdmi(
        bus,
        timing_kwargs=dict(h_active=640, h_fp=0, h_sync=0, h_bp=0,
                           v_active=32, v_fp=0, v_sync=0, v_bp=0),
    )
    sim = Simulator(hdmi)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(hdmi.enabled, 1)

        # The text buffer is 80 columns wide, so render the ASCII range in two rows.
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, 0) == 0
        for code in range(0x20, 0x70):
            assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x0F << 8) | code) == 0
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, 1 << 8) == 0
        for code in range(0x70, 0x80):
            assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x0F << 8) | code) == 0

        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_TEXT << 1)) == 0
        # The text RAM and font ROM are both synchronous; align to output pixel (0, 0).
        await ctx.tick()
        await ctx.tick()

        for y in range(32):
            glyph_row = (y % 16) // 2
            for x in range(640):
                code = 0x20 + x // 8 if y < 16 else (
                    0x70 + x // 8 if x < 16 * 8 else 0x20
                )
                bit = (_GLYPH_TABLE[code][glyph_row] >> (7 - (x % 8))) & 1
                expected = (0xFF, 0xFF, 0xFF) if bit else (0, 0, 0)
                actual = (
                    ctx.get(hdmi.pixel_r),
                    ctx.get(hdmi.pixel_g),
                    ctx.get(hdmi.pixel_b),
                )
                assert ctx.get(hdmi.pixel_de) == 1, (
                    f"pixel data enable missing at x={x}, y={y}, code=0x{code:02X}"
                )
                assert actual == expected, (
                    f"render mismatch at x={x}, y={y}, code=0x{code:02X}, "
                    f"glyph row={glyph_row}: expected {expected}, got {actual}"
                )
                await ctx.tick()

    sim.add_testbench(bench)
    sim.run()


def test_genesis_hdmi_clear_screen_sweep_blanks_first_and_last_text_rows():
    """Verify the complete clear sweep removes glyphs at its first and final rows."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("hdmi_clear")
    hdmi = GenesisHdmi(
        bus,
        timing_kwargs=dict(h_active=8, h_fp=0, h_sync=0, h_bp=0,
                           v_active=480, v_fp=0, v_sync=0, v_bp=0),
    )
    sim = Simulator(hdmi)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(hdmi.enabled, 1)
        # Put conspicuous text in the sweep's first cell and its final text row.
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, 0) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x4F << 8) | ord("X")) == 0
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, 29 << 8) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x4F << 8) | ord("X")) == 0

        # Clearing owns the text RAM for exactly one 2,400-cell background sweep.
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 << 3) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x0F << 8) | ord("Y")) == 1
        for _ in range(TEXT_CELLS):
            await ctx.tick()
        ctrl, err = await _mmio_read(ctx, bus, HDMI_CTRL)
        assert err == 0 and ((ctrl >> 3) & 1) == 0

        # Default cleared cells are blank with palette-0 (black) background.
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_TEXT << 1)) == 0
        await ctx.tick()
        await ctx.tick()
        assert ctx.get(hdmi.pixel_de) == 1
        assert (ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)) == (0, 0, 0)

        # Row 29 starts at scanline 464; the former white-on-red glyph must also be gone.
        for _ in range(464 * 8):
            await ctx.tick()
        assert ctx.get(hdmi.pixel_de) == 1
        assert (ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)) == (0, 0, 0)

    sim.add_testbench(bench)
    sim.run()


def test_genesis_hdmi_color_bars_and_grid_emit_expected_rgb():
    """Verify all eight color-bar transitions and grid/border pixel colors."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("hdmi_patterns")
    hdmi = GenesisHdmi(
        bus,
        timing_kwargs=dict(h_active=640, h_fp=0, h_sync=0, h_bp=0,
                           v_active=64, v_fp=0, v_sync=0, v_bp=0),
    )
    sim = Simulator(hdmi)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(hdmi.enabled, 1)
        expected_bars = {
            0: (0xFF, 0xFF, 0xFF),
            79: (0xFF, 0xFF, 0xFF),
            80: (0xFF, 0xFF, 0x00),
            159: (0xFF, 0xFF, 0x00),
            160: (0x00, 0xFF, 0xFF),
            239: (0x00, 0xFF, 0xFF),
            240: (0x00, 0xFF, 0x00),
            319: (0x00, 0xFF, 0x00),
            320: (0xFF, 0x00, 0xFF),
            399: (0xFF, 0x00, 0xFF),
            400: (0xFF, 0x00, 0x00),
            479: (0xFF, 0x00, 0x00),
            480: (0x00, 0x00, 0xFF),
            559: (0x00, 0x00, 0xFF),
            560: (0x00, 0x00, 0x00),
            639: (0x00, 0x00, 0x00),
        }
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_BARS << 1)) == 0
        await ctx.tick()
        await ctx.tick()
        assert ctx.get(hdmi.pixel_de) == 1
        for x in range(640):
            if x in expected_bars:
                rgb = (ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b))
                assert rgb == expected_bars[x], f"bar RGB mismatch at x={x}: {rgb}"
            if x != 639:
                await ctx.tick()

        # Restart timing at (0, 0) before checking the calibration grid.
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 0) == 0
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_GRID << 1)) == 0
        await ctx.tick()
        await ctx.tick()
        expected_grid = {
            0: (0xFF, 0xD7, 0x00),       # outer border
            1: (0xFF, 0xD7, 0x00),       # top border
            32: (0xFF, 0xD7, 0x00),      # top border takes precedence over grid
            63: (0xFF, 0xD7, 0x00),      # right border
            640: (0xFF, 0xD7, 0x00),     # left border on row 1
            641: (0x10, 0x14, 0x1C),     # ordinary background
            672: (0x40, 0x60, 0x80),     # 32-pixel grid line
        }
        for pixel in range(max(expected_grid) + 1):
            if pixel in expected_grid:
                rgb = (ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b))
                assert rgb == expected_grid[pixel], f"grid RGB mismatch at pixel={pixel}: {rgb}"
            if pixel != max(expected_grid):
                await ctx.tick()

    sim.add_testbench(bench)
    sim.run()


def test_genesis_hdmi_row29_bottom_of_480_line_frame_does_not_wrap():
    """Verify row 29 (y=464..479) on a full 480-line height maps cleanly without wrapping."""
    port_cls = runtime_module("candidate_memory").Port
    bus = port_cls("hdmi_mmio")
    # Narrow 8-pixel-wide, full 480-line-tall frame so we reach y=464 in ~4000 ticks.
    hdmi = GenesisHdmi(
        bus,
        timing_kwargs=dict(h_active=8, h_fp=0, h_sync=0, h_bp=0,
                           v_active=480, v_fp=0, v_sync=0, v_bp=0),
    )
    sim = Simulator(hdmi)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(hdmi.enabled, 1)
        # Put 'Z' (row 0 = 0x7E) at row 29, col 0 with fg=15 (white), bg=2 (green 0x00AA00)
        assert await _mmio_write(ctx, bus, HDMI_CURSOR, (29 << 8) | 0) == 0
        assert await _mmio_write(ctx, bus, HDMI_CHAR, (0x2F << 8) | ord("Z")) == 0
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1 | (HDMI_MODE_TEXT << 1)) == 0

        # Wait 2 pipeline cycles + 464 scanlines * 8 pixels/line to land on y=464, x=0
        for _ in range(2 + 464 * 8):
            await ctx.tick()
        row29_y464 = []
        for _ in range(8):
            row29_y464.append((ctx.get(hdmi.pixel_r), ctx.get(hdmi.pixel_g), ctx.get(hdmi.pixel_b)))
            await ctx.tick()
        expected_z_r0 = [
            (0xFF, 0xFF, 0xFF) if (0x7E >> (7 - x)) & 1 else (0x00, 0xAA, 0x00)
            for x in range(8)
        ]
        assert row29_y464 == expected_z_r0

    sim.add_testbench(bench)
    sim.run()


def test_hdmi_oserdes_phy_elaborates_cleanly_to_rtlil():
    """Verify Artix-7 OSERDESE2 (10:1 DDR Master/Slave) + OBUFDS PHY elaborates cleanly."""
    phy = HdmiOserdesPhy()
    text = rtlil.convert(
        phy,
        ports=[
            phy.pixel_clk, phy.tmds_5x_clk, phy.rst,
            *phy.tmds_d,
            phy.hdmi_clk_p, phy.hdmi_clk_n,
            *phy.hdmi_d_p, *phy.hdmi_d_n,
        ],
        emit_src=False,
    )
    assert text.count("cell \\OSERDESE2") == 8
    assert text.count("cell \\OBUFDS") == 4
    assert '"TMDS_33"' in text


def test_genesis_peripherals_route_hdmi_mmio_and_reject_unmapped_addresses():
    """Exercise HDMI through the production peripheral decoder, not only standalone."""
    port_cls = runtime_module("candidate_memory").Port

    class InertPeripheral(Elaboratable):
        def __init__(self, name):
            self.bus = port_cls(name)
            self.enabled = Signal()
            self.reset = Signal()

        def elaborate(self, platform):
            m = Module()
            p = self.bus
            m.d.comb += [
                p.ready.eq(self.enabled & ~self.reset & (p.read | p.write)),
                p.error.eq(0), p.rvalid.eq(0), p.rerror.eq(0), p.rdata.eq(0),
            ]
            return m

    bus = port_cls("device_mmio")
    peripherals = GenesisPeripherals(
        bus, port_factory=port_cls, sd=InertPeripheral("sd"),
        eth=InertPeripheral("eth"))
    m = Module()
    m.submodules.peripherals = peripherals
    sim = Simulator(m)
    sim.add_clock(40e-9)

    async def bench(ctx):
        ctx.set(peripherals.enabled, 1)
        value, error = await _mmio_read(ctx, bus, HDMI_CAPABILITIES)
        assert error == 0 and value == HDMI_CAP_VALUE
        assert await _mmio_write(ctx, bus, HDMI_CTRL, 1) == 0
        _, error = await _mmio_read(ctx, bus, 0x40000518)
        assert error == 1

    sim.add_testbench(bench)
    sim.run()


def test_wukong_v3_hdmi_pins_unique_and_non_overlapping_with_genesis():
    """Verify all 12 proposed Bank-35 HDMI pins have zero conflicts with UART, SD, and Ethernet."""
    def parse_xdc(relative):
        pins = {}
        for props, port in re.findall(
                r"set_property\s+-dict\s+\{([^}]+)\}\s+\[get_ports\s+\{\s*(\w+)\s*\}\]",
                (ROOT / relative).read_text()):
            m_pin = re.search(r"\bPACKAGE_PIN\s+(\w+)", props)
            m_std = re.search(r"\bIOSTANDARD\s+(\w+)", props)
            assert m_pin and m_std
            assert port not in pins
            pins[port] = (m_pin[1], m_std[1])
        return pins

    base = parse_xdc("hardware/wukong_xc7a100t.xdc")
    sd = parse_xdc("hardware/genesis_wukong_v3_sd_candidate.xdc")
    eth = parse_xdc("hardware/genesis_wukong_v3_eth_candidate.xdc")
    hdmi = parse_xdc("hardware/genesis_wukong_v3_hdmi_proposal.xdc")

    assert len(hdmi) == 12
    for name in ("hdmi_clk_p", "hdmi_clk_n", "hdmi_d0_p", "hdmi_d0_n",
                 "hdmi_d1_p", "hdmi_d1_n", "hdmi_d2_p", "hdmi_d2_n"):
        assert hdmi[name][1] == "TMDS_33"
    for name in ("hdmi_scl", "hdmi_sda", "hdmi_hpd", "hdmi_cec"):
        assert hdmi[name][1] == "LVCMOS33"

    reserved_sd = {"M7", "H6"}
    all_pkg_pins = (
        [p for p, _ in base.values()] +
        [p for p, _ in sd.values()] +
        [p for p, _ in eth.values()] +
        [p for p, _ in hdmi.values()] +
        list(reserved_sd)
    )
    assert len(all_pkg_pins) == 53
    assert len(all_pkg_pins) == len(set(all_pkg_pins)), "Duplicate FPGA package pin detected!"
    build = (ROOT / "hardware/genesis_candidate_build.tcl").read_text()
    assert "genesis_wukong_v3_hdmi_proposal.xdc" in build
    assert "assert_genesis_hdmi_resources" in build
