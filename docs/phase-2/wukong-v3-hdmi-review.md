# Wukong V3 HDMI Output Investigation and Prototype Review

Date: 2026-12-10.
Status: **HDMI RTL is wired into the guarded Genesis engineering candidate, and the candidate build selects its Bank-35 constraint file. A lock-step simulation comparison of the optimized export against the frozen reference passed for the exercised scenario; formal whole-design equivalence remains unproven. The full Vivado implementation routed with all timing constraints met and zero DRC errors, and it produced an experimental bitstream. Physical monitor output is not yet qualified.**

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
- Candidate HDMI (`hardware/genesis_wukong_v3_hdmi_proposal.xdc`): 12 pins (all Bank 35).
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

Implemented prototype and candidate integration:

- `hardware/hdmi_tmds.py`: `HdmiTimingGen` (VESA 640x480), `TmdsEncoder` (IEEE/DVI 1.0 8b/10b DC-balanced encoder), and `HdmiOserdesPhy` (Artix-7 10:1 DDR `OSERDESE2` Master/Slave + `OBUFDS`).
- `hardware/genesis_hdmi.py`: Bounded non-DMA MMIO peripheral (`0x40000500..0x40000514`, fail-closed on invalid/RO/WO/unaligned access) supporting color bars, border/grid, solid RGB fill, and an 80x30 16-color ASCII text console. The shared Genesis decoder routes this window.
- `hardware/genesis_runtime.py` and `hardware/wukong_top.py`: Connect the HDMI MMIO peripheral and TMDS PHY to the existing 25 MHz and 125 MHz clocks and the Wukong V3 Bank-35 pins. HPD is sampled; DDC and CEC remain high-impedance.
- `hardware/genesis_wukong_v3_hdmi_proposal.xdc`: The 12-pin Bank-35 overlay is selected by `hardware/genesis_candidate_build.tcl`.
- `hardware/test_genesis_hdmi.py`: Offline RTL simulation verifies sync/blanking timing, TMDS DC balance and decode roundtrip, MMIO register behavior and text glyph rendering, PHY elaboration, peripheral routing, and 53-pin non-overlap. Candidate Tcl checks HDMI ports, primitive counts, BRAM36 device capacity, expected OSERDESE2 clock periods, and the existing nonnegative routed timing metrics.

## 6. Recommendation

**The minimal HDMI prototype is now included in the guarded Genesis engineering candidate; it is not a qualified production bitstream.** The design retains the reviewed scope:

1. **Zero MMCM cost and zero CDC complexity** — it directly reuses `WukongClock25`'s existing 25 MHz and 125 MHz locked outputs.
2. **Zero pin conflicts** — all 12 HDMI signals occupy Bank 35 (`VCCO_35 = 3.3 V`) cleanly separated from UART, microSD, and Bank-34 GMII Ethernet.
3. **Fits comfortably within the BRAM36 budget** — 2 BRAM36 tiles (130 / 135 total, 5 tiles remaining), or 0 BRAM36 tiles if built in pattern-only mode.
4. **High diagnostic value** — provides standalone monitor output for boot/fault/console status without requiring a host serial bridge.

Before production use, complete these qualification gates in order:
1. ~~Establish that the optimized export behaves like the reference.~~ The owner accepted a lock-step simulation comparison for this gate. It passed with zero pin mismatches and zero TMDS word mismatches over a 187 ms scenario covering real-UART commands, the full image upload, color bars, the text console and a deliberate fault. Formal equivalence is not claimed.
2. ~~Correct the Ethernet clock-domain-crossing hold paths and add the missing Ethernet PHY clock constraints.~~ Synthesis had reported -0.685 ns worst hold slack on 28 Ethernet TX CDC endpoints and 259 unconstrained internal endpoints. `hardware/genesis_wukong_v3_eth_candidate.xdc` now defines the PHY RX/TX clocks, the two exclusive clocks on the TX clock selector, datapath-only bounds on every synchronizer and Gray-pointer crossing, `ASYNC_REG` on all 114 synchronizer stages and bus-skew limits on the four Gray pointers. Applied to the retained synthesis checkpoint, these constraints left 0 unconstrained internal endpoints and no Ethernet CDC hold failures. One real hazard remained: the plain `BUFGMUX` selected the TX clock through its CE pins, with the select coming from the 25 MHz MMIO domain (-3.717 ns hold). UG472 states that a CE setup/hold miss can glitch the clock. The selector is now `BUFGMUX_CTRL`, which switches with the S pins; UG472 specifies S as glitch-free at any time. Only that S arc is excluded from timing, and the build guard rejects a CE-switched `BUFGMUX`. The re-exported netlist differs from the simulated one only in this primitive type and in source-line attributes. External GMII/MII I/O delays remain open.
3. ~~Run the guarded Vivado implementation to confirm routed BRAM36 utilization is at most 135 tiles, `OSERDESE2`/`OBUFDS` Bank-35 placement, zero DRC errors, and nonnegative timing metrics for the required clock domains.~~ The production `hardware/genesis_candidate_build.tcl` completed synthesis, placement, routing and bitstream generation in 54 minutes on Vivado 2026.1 (bitstream SHA-256 `f8173fa7f55c234a4f5b3c127eb10f1b7c62105a15feec4ff1ff927347c940b0`). Routed results:
   - Block RAM: 104.5 of 135 tiles (103 RAMB36 + 3 RAMB18). LUTs 37,016 of 63,400 (58.4%).
   - Timing: all user constraints met. Worst setup slack +1.220 ns, worst hold slack +0.057 ns, worst pulse-width slack +3.146 ns, with 0 failing endpoints. The 25 MHz core and pixel clock has +1.220 ns setup slack. The 125 MHz serializer clock has +6.408 ns pulse-width slack, and the one 25→125 MHz path has +4.175 ns setup and +0.851 ns hold slack. GMII TX has +1.969 ns, MII TX +34.016 ns and RX +2.285 ns. The four Gray-pointer bus-skew limits pass with at least 7.2 ns slack.
   - `check_timing`: 0 unclocked registers and 0 unconstrained internal endpoints. 15 inputs and 24 outputs have no I/O delay. These are the Ethernet, UART, SD and HPD pins, and the Ethernet ones are tracked separately.
   - DRC: 0 errors. The only warnings are 3 `BUFC-1` warnings for the unused DDC/CEC input buffers, which are intentionally high-impedance.
   - The routed design passed the build's port, pin, standard and HDMI resource checks: 8 `OSERDESE2`, 4 `OBUFDS` on Bank 35, and 8 ns / 40 ns serializer clocks.
   - Clock-domain-crossing review: the select pin `eth_txclk_mux/S0` crossing is the intended glitch-free path. The UART receive-pin findings predate this work. `CDC-10` (combinational logic before a synchronizer) flags the Ethernet enable and mode controls decoded from `speed_sel` and the PHY reset state. These are quasi-static, but they are not registered before synchronization.
   - Evidence: `generated-artifacts/task-4193-genesis-hdmi/impl/result/`.
4. With operator approval and an available Wukong V3 board, physically test 640x480@59.52 Hz monitor lock (color bars + 80x30 text) and HPD detection on an HDMI display. **Open (deferred 2026-12-11):** no monitor was connected, and the operator moved this gate to the separate physical HDMI board-test task. A board-test kit was prepared but is not tracked in Git. It contains the routed bitstream above (volatile JTAG programming only) and a Genesis image bundle, image SHA-256 `fb540467bc4b8d45935e3e5a95ac3160c22a0e3c5e99d2f845ace9be7fe54955`. The image shows about 8 s of color bars, then "HDMI OK" plus a green `*` on a blue cell at row 1, column 2, and then deliberately raises a BOUNDS Hard Fault. The test program comes from `hardware/export_compare/hdmi_program.py`. To recreate the bitstream, run `hardware/genesis_candidate_build.tcl` unchanged. A rebuild is not guaranteed to be byte-identical, so record the SHA-256 of the bitstream actually programmed. The candidate remains unqualified for monitor output until this gate passes.

The synthesis-only trial reports 105 of 135 BRAM tiles, eight OSERDESE2s, four OBUFDSs, and the expected 25 MHz / 125 MHz clocks. Intra-clock synthesis estimates are positive for both clocks; the overall hold failures are on Ethernet CDC paths. Vivado also drops partial-`x` initialization attributes already present in the original export. A custom RAM/primitive-boundary harness confirmed matching memory and primitive contracts, but whole-design state correspondence remains unproven: two bounded sequential runs timed out, and an alias-only state audit leaves 1,563 reference register bits unmapped. This is neither a complete equivalence pass nor a behavioral counterexample. None of the unmapped bits are HDMI state. A follow-up lock-step simulation (`hardware/export_compare/`) then ran the full upload, the native HDMI program, color bars, the text console and a deliberate fault, with zero output mismatches. The trial did not run placement, routing or DRC, generate a bitstream, or program a board. The candidate remains unqualified; see `docs/phase-2/genesis-synthesis-timeout-analysis.md` for the evidence and limits.
