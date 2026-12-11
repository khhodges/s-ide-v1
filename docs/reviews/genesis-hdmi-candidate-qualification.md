# Genesis HDMI Candidate Qualification — Preflight

## Status

**Qualification Verdict (Board 1, `20250619ac5c01`):**
- **Non-HDMI Genesis Foundation & Persistent Flash Boot: PASSED**
  - Bitstream `genesis-hdmi-candidate-EXPERIMENTAL.bit` (`f8173fa7…`) was
    converted to SPIx4 `.mcs` (`9fa90a80…`, 10,521,876 bytes, `MCS_RECORDS_PASS`),
    erased/programmed/verified into Board 1's Micron N25Q064 SPI NOR flash via
    Vivado Hardware Manager (`localhost:3121/xilinx_tcf/Xilinx/20250619ac5c01`,
    3m 46s), and booted cleanly without JTAG into `idle`, epoch 0, `hard_fault=false`
    (cmd 17).
  - All non-HDMI foundation stages passed with zero unexpected faults:
    read-only `QUERY`/`INSPECT` (cmds 1–2, 17), install without implicit START
    (cmd 3, 24.8s; cmd 18, 24.0s), explicit `START` (cmds 5–6), whole-image
    replacement across epochs 1 → 2 (cmds 7–8, 25.9s), retained restart to
    epoch 3 (cmds 9–10, 24.9s), and physical fresh-allocation Lazy Load at
    epoch 4 (`ram-verified` in 1.5s + post-release `INSPECT` confirming slot 5,
    base 32768, 64 words / 256 bytes, `receiver_owned=false`, `lazy_verified=true`,
    cmds 11–15).
  - *Observed anomaly:* Staging a new image immediately after the Epoch 4 Lazy
    Load run (cmd 16, session `0d877a32…`) was consumed by the bridge without
    returning an acknowledgement within 120s (`upload_in_flight=true`). After
    power-cycling Board 1 into a fresh session (`231947c7…`) and clearing the
    interrupted tracking, the exact same HDMI image installed cleanly in 24.0s
    (cmd 18).
- **Physical HDMI Console Output: FAILED ("Monitor stayed no signal")**
  - The attached HDMI test bundle (`fb540467…`, SYSTEM slot 6, SR slot 9) staged
    cleanly to `READY` (cmd 18, 24.0s; `INSPECT` cmd 19 confirmed
    `header_tag_valid=true`, `binding_valid=true`, `boot_entry_byte=16384`),
    with operator-confirmed **no signal on HDMI** before START.
  - Across **two independent physical runs** (epoch 1 via IDE START, cmds 20–22;
    and epoch 2 via `genesis-restart` + `genesis-start`, cmds 23–27), the CPU
    executed the full ~16-second test sequence with exact expected timing:
    `hard_fault=false` at t+3s (cmd 25) and t+10s (cmd 26), transitioning to
    the intentional BOUNDS `hard_fault=true` by t+20s (cmd 27).
  - Despite clean CPU execution on both runs, the physical HDMI monitor
    remained **"no signal"** throughout (no color bars, no "HDMI OK" text, no
    640×480 mode lock). The experimental candidate is therefore **not qualified
    for physical HDMI output**; root-cause investigation of the Bank-35 TMDS
    output path / clocking / pinout / HPD is required before promoting HDMI.

## Candidate identity

| Artifact | Observed identity |
| --- | --- |
| Uploaded BIT | `genesis-hdmi-candidate-EXPERIMENTAL.bit`, 3,826,002 bytes |
| BIT SHA-256 | `f8173fa7f55c234a4f5b3c127eb10f1b7c62105a15feec4ff1ff927347c940b0` |
| BIT header | `church_wukong_xc7a100t`, Vivado 2026.1 |
| Supplied build note | Wukong V3, experimental; states routed timing passed and zero DRC errors |
| Genesis test image | 131,072-byte V2 image, SHA-256 `fb540467bc4b8d45935e3e5a95ac3160c22a0e3c5e99d2f845ace9be7fe54955` |
| Image roles | Namespace base 0, SYSTEM slot 6, SecurityRegulator slot 9 |

The BIT digest matches the attached README. It differs from the older
`generated-artifacts/genesis-flash-download/experimental-genesis.bit`
(`19eb5e16…`). The attached test-image digest and V2 role metadata also validate
against the exact decoded image bytes. The uploaded README is not a full vendor
build receipt; its timing and DRC statements remain owner-supplied claims.

## Foundation feature matrix

| Feature | Local evidence | Physical status (Board 1, `20250619ac5c01`) |
| --- | --- | --- |
| Read-only QUERY & INSPECT | Covered in `hardware/test_genesis_image_commands.py` | **PASSED** (`id=1, 2`): initial `state=idle`, `epoch=0`, `hard_fault=false`, clean live header readback |
| Genesis install and separate START | `hardware/test_genesis_image_commands.py`: 14 passed | **PASSED** (`id=3, 4, 5, 6`): Image 1 (`dbeb2010…`) installed in 24.8s to `READY` (`epoch=1`, no implicit start), `INSPECT` confirmed `header_tag_valid=true`, `binding_valid=true`, `boot_entry_byte=16384`; explicit `START` entered `RUNNING` (`epoch=1`, `hard_fault=false`) |
| Whole-image replacement & retained restart | `hardware/test_genesis_runtime_image.py`: 1 passed | **PASSED** (`id=7, 8, 9, 10`): distinct Image 2 (`afa3cb16…`) replaced running Image 1 in 25.9s (`READY` → `RUNNING`, `epoch=2`, `hard_fault=false`); `genesis-restart` reloaded retained Image 2 in 24.9s (`READY` → `RUNNING`, `epoch=3`, `hard_fault=false`) |
| Fresh-allocation Lazy Load | `hardware/test_genesis_lazy_native.py`: 2 passed | **PASSED** (`id=11–15`): Lazy image (`5d678799…`, `system_slot=7, sr_slot=4`) installed to `epoch=4` (25.6s) and started (`RUNNING`); pre-lazy `INSPECT` confirmed `receiver_owned=true, lazy_verified=false`; DRX1 packet (`418360bd…`, 304 bytes) delivered in 1.5s with `genesis_lazy=ram-verified`; post-lazy `INSPECT` confirmed `receiver_owned=false, lazy_verified=true, last_lazy_slot=5, last_lazy_base=32768, last_lazy_words=64 (256B), hard_fault=false` |
| Persistent N25Q064 SPI flash boot | `scripts/validate_mcs.py` (`MCS_RECORDS_PASS`, 10,521,876 bytes) | **PASSED**: Vivado Program/Verify succeeded on `20250619ac5c01` (3m 46s); JTAG-free power-cycle booted cleanly to `idle`, epoch 0, `hard_fault=false` (`id=17`, 1.2s) |
| Live reuse and retirement | Existing safety evidence does not close all alias-root cases required for general reuse | Not qualified; not attempted |
| HDMI console | Existing offline RTL coverage is separate from physical evidence | **FAILED (physical video)**: staged to `READY` (`id=18–19`, no signal before START); ran twice (epoch 1 `id=20–22`, epoch 2 `id=23–27`) with exact ~16s CPU timing (`hard_fault=false` at t+3s & t+10s, intentional BOUNDS `hard_fault=true` by t+20s), but physical HDMI monitor stayed **"no signal"** throughout |

This was a bounded engineering-candidate qualification, not full release
acceptance: the critical foundation sequence was not repeated three times, no
invalid-image negative transfer was sent to the board, and live reuse/retirement
remains unqualified and unattempted. The HDMI test was run twice because the
first run's observed result was uncertain; both runs ended at the intended
BOUNDS fault with no physical display signal.

The local simulations establish RTL behavior only. Physical runtime evidence is
recorded above; the Vivado flash-programming receipt and subsequent JTAG-free
Genesis QUERY establish persistent boot and board command operation, but cannot
measure HDMI electrical output.

## HDMI failure diagnosis

The HDMI image sequence completed on the physical board twice, and the operator
reported that the monitor stayed at “no signal.” The observed `hard_fault=false`
at approximately 3 and 10 seconds followed by `hard_fault=true` at approximately
20 seconds is consistent with the program reaching its deliberate final
out-of-bounds access. It does **not**, by itself, prove that the HDMI MMIO writes
were accepted or that the FPGA emitted TMDS edges.

Static RTL review found the intended path connected: the Genesis HDMI
peripheral drives three 10-bit TMDS words into four OSERDESE2 master/slave
channel pairs and four TMDS_33 OBUFDS outputs; the forwarded clock uses the
10-bit clock pattern. The candidate runtime connects the common-MMCM 25 MHz
pixel clock and 125 MHz serializer clock. The candidate build selects the
Bank-35 HDMI XDC overlay and checks the expected pins, I/O standards, primitive
counts, and serializer clock periods. The reviewed pin map matches the retained
Wukong V3 schematic evidence in `docs/phase-2/wukong-v3-hdmi-review.md`.

These static and synthesis/route checks do not establish that the board
connector produced a valid differential clock or data signal. The deployed
status endpoint has no HDMI HPD, pixel-clock, or TMDS-output telemetry; after the
intentional fault it reported `fault_candidate=missing_trace` and
`total_trace_posts=0`. The test program reads HDMI STATUS and CAPABILITIES, but
does not export those values over the bridge. Therefore the exact failure point
is unresolved; the available evidence does not justify changing RTL, pin
assignments, or MMCM settings yet.

Next discriminating checks, before another FPGA rebuild or flash operation:

1. Verify the monitor is on the correct HDMI input and test that input/cable
   with a known-good source; connect the Wukong directly without adapters.
2. With the candidate running, check the connector's HDMI +5 V and HPD level,
   then use suitable high-bandwidth differential measurement equipment to
   verify the TMDS clock pair and data pairs at the board connector. Do not probe
   differential TMDS pins with ordinary grounded oscilloscope clips.
3. If +5 V and HPD are present but the TMDS clock is absent, investigate the
   MMCM/BUFG and OSERDESE2 clock path. If the clock is present, capture the
   differential lanes and compare their rate, polarity, and control periods
   against the expected DVI/TMDS link before changing RTL.

**Physical HDMI qualification remains failed** until the monitor locks to
640×480 and displays both the color bars and the “HDMI OK” screen.

### Follow-up software-only diagnostic (2026-12-11, deferred to next bitstream)

A software-only extended diagnostic bundle (`ea17e9f6…`, ~32 s holds per
pattern, emitting `HDMI STATUS[15:0]` over framed Genesis APP UART output via a
separate 2-register UART Inform GT) was installed into RAM and run on Board 1
without modifying or reflashing the FPGA:

- Observed live UART output: `HDMI STATUS=0100101000000011` (`0x4A03`):
  - `bit 0` (`enable`) = `1`
  - `bit 1` (`HPD`) = `1` (monitor physically detected through Bank-35 `A3` and `U16` `TPD12S016`)
  - `bit 2` (`vblank`) = `0`
  - `bits 15:8` (`frame_count`) = `0x4A` (`74` mod 256, proving the 25 MHz pixel clock and VESA timing generator are advancing frames)
- Physical monitor remained at "no signal."
- **Root cause identified for the next bitstream:** `hardware/genesis_runtime.py`
  hardwires `phy.rst.eq(0)` on `HdmiOserdesPhy`. Per Xilinx UG471, 7-series
  cascaded 10:1 DDR `OSERDESE2` MASTER/SLAVE pairs require a synchronous `RST`
  pulse on `CLKDIV` after both `CLK` (125 MHz) and `CLKDIV` (25 MHz) are locked
  and running (`BUFGCE` enables both clocks after GSR ends). Without a post-lock
  `RST` pulse, the serializers never initialize/align their shift registers.
- **Disposition:** Operator deferred the RTL `phy.rst` fix and Vivado rebuild to
  the next bitstream; current focus returns to testing IDE commands against the
  live FPGA.

## Physical-operation and security record

Physical commands targeted Board 1 UID `20250619ac5c01` only. The experimental
candidate was programmed into the Wukong V3 Micron N25Q064 SPI NOR; no JTAG
programming or persistent flash writes were sent from the IDE. The remote
Genesis bridge remained bound to Board 1 for software image tests. Bridge
authorization used the previously deployed owner-only Replit sign-in flow;
authorization remained fail-closed and no manual-token security bypass was
introduced.
