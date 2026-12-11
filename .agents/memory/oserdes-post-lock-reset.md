---
name: OSERDESE2 post-lock synchronous reset
description: Artix-7 10:1 DDR MASTER/SLAVE OSERDESE2 requires a post-lock CLKDIV RST pulse; tying RST to 0 causes physical no-signal while passing behavioral sims.
---

Every Artix-7 `OSERDESE2` (especially cascaded 10:1 DDR MASTER/SLAVE pairs used for TMDS HDMI) must receive a synchronous `RST` pulse on `CLKDIV` after both `CLK` and `CLKDIV` are locked and running. Never tie `phy.rst` to `0`.

**Why:** On Wukong V3 physical testing (2026-12-11), live UART telemetry proved `hdmi_en=1`, `HPD=1`, and `frame_count` advancing (`0x4A`), yet the HDMI monitor stayed at "no signal." Because `BUFGCE` gates both 25 MHz and 125 MHz clocks off until MMCM `LOCKED` rises (after GSR ends), hardwiring `phy.rst.eq(0)` meant `OSERDESE2` never received a post-lock reset per Xilinx UG471. Behavioral Amaranth simulation does not simulate `OSERDESE2` internals, so simulation passed completely.

**How to apply:** In the next HDMI-capable Genesis bitstream, drive `phy.rst` from a short `sync`-domain post-lock counter/shift register (initialized to assert `RST` for several `CLKDIV` cycles after `BUFGCE` starts the clocks, then deassert synchronously to `CLKDIV`).
