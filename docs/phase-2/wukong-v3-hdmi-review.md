# Wukong V3 HDMI Output Investigation and Prototype Review

Date: 2026-12-09.  
Status: **Desktop schematic audit and offline RTL prototype complete; production Genesis bitstream unchanged and physical hardware not flashed.**

## 1. Schematic Evidence (Sheet 6 — U16 TPD12S016 & P3 HDMI_TYPEA)

Inspected directly from rendered wiring diagrams (350 DPI crop of Sheet 6) of the retained manufacturer schematic `generated-artifacts/wukong-v3-schematic.pdf` (QMTECH-XC7A100T_200T-WUKONG-BOARD Rev 3.0, December 12, 2023, SHA-256 `bec53e6201c5c47a7059ce5b5af86e0f3a48535ebdf5643af7583171f7331aee`):

- **HDMI companion / ESD / level-shifter IC:** `U16` is a Texas Instruments **TPD12S016** paired with Type-A receptacle `P3` (`HDMI_TYPEA`).
- **Always-enabled 5 V rail and level shifters:** `U16` pins `VCCA` (24), `LS_OE` (5), and `CT_HPD` (12) are all strapped directly to `3V3` (decoupled by `C92` 100 nF). `VCC5V` (11) is fed from board `VIN` (`C93` 100 nF) and drives `5V_OUT` (13) -> `HDMI_5V` (`C94` 100 nF) to `P3` pin 18 (`+5V`). No FPGA GPIO is required to enable `TPD12S016`.
- **Bank voltage & electrical standard:** Sheet 1 supplies `VCCO_35 = 3V3`. XC7A100T Bank 35 is an Artix-7 High-Range (HR) bank at 3.3 V, which natively supports `TMDS_33` differential outputs via `OBUFDS` for the four TMDS pairs and `LVCMOS33` for the four 3.3 V sideband pins on the A-side of `U16`.
- **Direct TMDS routing:** `TPD12S016` provides low-capacitance ESD clamping on `CLK±`, `D0±`, `D1±`, and `D2±` straight through to `P3` without active redriving or AC-coupling capacitors.

## 2. Exact Wukong V3 HDMI Pin Map (12 Bank-35 Pins)

| Signal | Schematic Net | Package Pin | Bank | Direction (FPGA) | Proposed IOSTANDARD | P3 Pin(s) |
|---|---|---|---|---|---|---|
| `hdmi_clk_p` | `HDMI_CLK+` / `BANK35_D4` | `D4` | 35 | Output (diff P) | `TMDS_33` | 10 (`CLK+`) |
| `hdmi_clk_n` | `HDMI_CLK-` / `BANK35_C4` | `C4` | 35 | Output (diff N) | `TMDS_33` | 12 (`CLK-`) |
| `hdmi_d0_p` | `HDMI_D0+` / `BANK35_E1` | `E1` | 35 | Output (diff P) | `TMDS_33` | 7 (`DATA0+`) |
| `hdmi_d0_n` | `HDMI_D0-` / `BANK35_D1` | `D1` | 35 | Output (diff N) | `TMDS_33` | 9 (`DATA0-`) |
| `hdmi_d1_p` | `HDMI_D1+` / `BANK35_F2` | `F2` | 35 | Output (diff P) | `TMDS_33` | 4 (`DATA1+`) |
| `hdmi_d1_n` | `HDMI_D1-` / `BANK35_E2` | `E2` | 35 | Output (diff N) | `TMDS_33` | 6 (`DATA1-`) |
| `hdmi_d2_p` | `HDMI_D2+` / `BANK35_G2` | `G2` | 35 | Output (diff P) | `TMDS_33` | 1 (`DATA2+`) |
| `hdmi_d2_n` | `HDMI_D2-` / `BANK35_G1` | `G1` | 35 | Output (diff N) | `TMDS_33` | 3 (`DATA2-`) |
| `hdmi_scl` | `SCL_A` / `BANK35_B2` | `B2` | 35 | Inout (DDC I2C) | `LVCMOS33` | 15 (`SCL` via U16) |
| `hdmi_sda` | `SDA_A` / `BANK35_A2` | `A2` | 35 | Inout (DDC I2C) | `LVCMOS33` | 16 (`SDA` via U16) |
| `hdmi_hpd` | `HPD_A` / `BANK35_A3` | `A3` | 35 | Input (Hot-Plug) | `LVCMOS33` | 19 (`HPDET` via U16) |
| `hdmi_cec` | `CEC_A` / `BANK35_B1` | `B1` | 35 | Inout (CEC) | `LVCMOS33` | 13 (`CEC` via U16) |

### Pin-Uniqueness Audit (53 Total Unique Pins, Zero Collisions)

- Base Genesis (`hardware/wukong_xc7a100t.xdc`): 6 pins (`M21`, `M6`, `G21`, `G20`, `E3`, `F3`).
- MicroSD (`hardware/genesis_wukong_v3_sd_candidate.xdc` + reserved DAT1/DAT2): 7 pins (`L4`, `J8`, `M5`, `J6`, `N6`, plus reserved `M7`, `H6`).
- GMII/MII Ethernet (`hardware/genesis_wukong_v3_eth_candidate.xdc`): 28 pins (all Bank 34).
- Proposed HDMI (`hardware/genesis_wukong_v3_hdmi_proposal.xdc`): 12 pins (all Bank 35).
- **Result:** 53 distinct package pins, **0 overlaps**. Verified automatically by `hardware/test_genesis_hdmi.py`.

## 3. Clocking and MMCM / OSERDESE2 Audit

A major architectural advantage of the current Genesis clocking tree (`WukongClock25` in `hardware/wukong_top.py`) is that **no additional MMCM or PLL is required** for 640x480@60 Hz DVI-over-HDMI:

- `WukongClock25` multiplies the 50 MHz oscillator (`M21`) by 20 (`VCO = 1000 MHz`) and already outputs two locked, phase-aligned `BUFGCE`-gated clocks:
  - `CLKOUT0_DIVIDE_F = 40.0` -> **25.000 MHz** (Genesis `sync` clock, reused directly as `pixel_clk`).
  - `CLKOUT1_DIVIDE = 8` -> **125.000 MHz** (GMII TX clock, reused directly as the **5x DDR serializer clock** for 10:1 `OSERDESE2`).
- **Timing accuracy:** 25.000 MHz pixel clock with standard VESA 640x480 totals (`800 x 525`) produces **59.52 Hz** vertical refresh (-0.69% from nominal 25.175 MHz / 59.94 Hz), well within standard HDMI/DVI monitor lock tolerances (±1–2%).
- **Zero CDC:** Because `pixel_clk` equals the 25 MHz CPU `sync` clock, MMIO writes to `GenesisHdmi` require zero clock-domain-crossing FIFOs (only a 2-FF `FFSynchronizer` on the external `hdmi_hpd` input).
- **Serializer primitives:** Four channels (`D0`, `D1`, `D2`, `CLK`) each use a Master/Slave pair of Artix-7 `OSERDESE2` (`DATA_RATE_OQ="DDR"`, `DATA_WIDTH=10`) feeding an `OBUFDS` (`IOSTANDARD="TMDS_33"`), implemented in `hardware/hdmi_tmds.py` (`HdmiOserdesPhy`).
- **MMCM headroom:** XC7A100T provides 6 CMTs (6 MMCMs + 6 PLLs); Genesis uses only 1 MMCM, leaving 5 CMTs free if an exact 25.175 MHz / 125.875 MHz clock domain is ever needed later.

## 4. BRAM36 Resource Headroom Audit

| Subsystem | BRAM36 Tiles | Notes |
|---|---:|---|
| Genesis + SD + Ethernet planning cap (`docs/phase-2/wukong-v3-sd-ethernet-plan.md`) | 128 | Leaves 7 tiles margin on XC7A100T (135 total) |
| HDMI Prototype — Test-pattern-only mode (Modes 0–2) | 0 | Counters + 3 TMDS encoders only (~250–400 LUTs) |
| HDMI Prototype — Compact 80x30 text console (Mode 3) | **2** | 2,400 x 16-bit text RAM (38.4 Kb -> 1.5 BRAM36) + 96 x 8B font ROM (6.1 Kb -> 0.5 BRAM36 / LUTROM) |
| **Combined Total (Genesis + SD + Eth + HDMI Text/Pattern)** | **130 / 135** | **5 BRAM36 tiles remaining margin** |

Full high-resolution bitmaps (e.g. 640x480x8-bit = 307 KiB = 69 BRAM36 tiles) remain out of scope without DDR3.

## 5. Offline Prototype Summary

Implemented as standalone, non-production prototype modules:

- `hardware/hdmi_tmds.py`: `HdmiTimingGen` (VESA 640x480), `TmdsEncoder` (IEEE/DVI 1.0 8b/10b DC-balanced encoder), and `HdmiOserdesPhy` (Artix-7 10:1 DDR `OSERDESE2` Master/Slave + `OBUFDS`).
- `hardware/genesis_hdmi.py`: Bounded non-DMA MMIO peripheral (`0x40000500..0x40000514`, fail-closed on invalid/RO/WO/unaligned access) supporting color bars, border/grid, solid RGB fill, and an 80x30 16-color ASCII text console.
- `hardware/genesis_wukong_v3_hdmi_proposal.xdc`: Proposed 12-pin Bank-35 overlay (not yet added to `genesis_candidate_build.tcl`).
- `hardware/test_genesis_hdmi.py`: Offline RTL simulation verifying sync/blanking timing, TMDS DC balance and decode roundtrip, MMIO register behavior and text glyph rendering, `OSERDESE2`/`OBUFDS` RTLIL elaboration, and 53-pin non-overlap.

## 6. Recommendation

**Recommend including the minimal 2-BRAM36 HDMI prototype (`GenesisHdmi`, 640x480 test patterns + 80x30 text console) in a future Genesis candidate build after operator review**, because:

1. **Zero MMCM cost and zero CDC complexity** — it directly reuses `WukongClock25`'s existing 25 MHz and 125 MHz locked outputs.
2. **Zero pin conflicts** — all 12 HDMI signals occupy Bank 35 (`VCCO_35 = 3.3 V`) cleanly separated from UART, microSD, and Bank-34 GMII Ethernet.
3. **Fits comfortably within the BRAM36 budget** — 2 BRAM36 tiles (130 / 135 total, 5 tiles remaining), or 0 BRAM36 tiles if built in pattern-only mode.
4. **High diagnostic value** — provides standalone monitor output for boot/fault/console status without requiring a host serial bridge.

Before merging into the production Genesis bitstream, complete two qualification gates:
1. Run Vivado synthesis and implementation with `genesis_wukong_v3_hdmi_proposal.xdc` to confirm routed BRAM36 utilization, `OSERDESE2`/`OBUFDS` Bank-35 placement, and 125 MHz `CLK`/`CLKDIV` skew/timing closure.
2. With operator approval, physically test 640x480@59.52 Hz monitor lock (color bars + 80x30 text) and HPD detection on a Wukong V3 board connected to an HDMI display.
