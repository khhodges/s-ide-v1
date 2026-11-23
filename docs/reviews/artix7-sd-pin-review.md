# Wukong V3 SD pin review

**Status: owner approved candidate pin bindings on 2026-11-23.**
The separate Genesis-only SD overlay is implemented. Historical constraints
and automatic build selection are unchanged. Synthesis is not approved.

## Verified evidence

Rechecked the retained manufacturer V3 schematic, including a fresh rendered
crop of sheet 6's J9 socket and net labels. Its SHA-256 still matches
`bec53e6201c5c47a7059ce5b5af86e0f3a48535ebdf5643af7583171f7331aee`.
The source is the seven-sheet V3.0 drawing referenced by the
[earlier dependency review](../phase-2/wukong-v3-sd-ethernet-plan.md).
The owner previously confirmed Wukong V3 and the microSD slot; no physical
inspection was performed in this review.

The machine-readable companion is
[`artix7-sd-pin-review.json`](artix7-sd-pin-review.json).

## Approved pin-only candidate bindings

Directions are relative to the FPGA. LVCMOS33 follows the documented 3.3 V
socket supply and bank 34/35 supplies; electrical and fitted-board
qualification remain separate.

| Exported RTL port | FPGA pin | Bank | Socket connection | Direction |
|---|---|---|---|---|
| `sd_clk` | L4 | 34 | J9.5, CLK | Output |
| `sd_mosi` | J8 | 35 | J9.3, CMD | Output |
| `sd_miso` | M5 | 34 | J9.7, DAT0 | Input |
| `sd_cs_n` | J6 | 35 | J9.2, DAT3 | Output |
| `sd_card_detect_n` | N6 | 34 | J9.9, mechanical CD | Input |

Keep DAT1 on M7/J9.8 and DAT2 on H6/J9.1 undriven/high impedance in SPI
mode. They are not additional controller outputs or a four-bit SD interface.
DAT3's `CD/DAT3` signal is **not** the separate card-detect contact at J9.9.

Preserve M21 clock, M6 reset-button input, G21/G20 LEDs and E3/F3 UART.
The SD signals and the two reserved data pins do not collide with those
assignments. No UART relocation, Ethernet reassignment or MMIO/GT change
is required.

## What the existing build actually contains

- The Genesis top and RTL exporter expose all five SD logical ports.
- `hardware/wukong_xc7a100t.xdc` assigns the clock, reset button, LEDs and
  UART, but **none of the five SD ports**.
- The separate historical `combined-board.xdc` also has no SD assignments;
  it names its maintenance input differently and is not a drop-in replacement
  for the Genesis top.
- Existing retained-build packaging scripts copy historical constraints.
  They are not evidence that an SD-capable Genesis package is ready.

The subsequent owner approval permits these five assignments in
[`hardware/genesis_wukong_v3_sd_candidate.xdc`](../../hardware/genesis_wukong_v3_sd_candidate.xdc),
a **Genesis-only overlay**, used alongside—not instead of—the unchanged
`hardware/wukong_xc7a100t.xdc`. It contains only the five LVCMOS33 pin bindings.
Genesis export bundles now select both files through their dedicated
`genesis_candidate_build.tcl`; historical build scripts and their six-port
constraints remain unchanged. This is build preparation, not synthesis
authorization. See [Genesis build preflight](../phase-2/genesis-build-preflight.md).

A build using only the historical XDC still has unconstrained SD ports; the
candidate overlay resolves their proposed pin/IOSTANDARD assignments only
when explicitly added to the appropriate Genesis build. It does not supply
timing closure. Do not downgrade UCIO-1 or NSTD-1 to bypass a problem, and do
not reuse a frozen package as though it contains the new SD controller.

The separate source-freshness gap is now addressed for new Genesis exports:
the exporter selects a Genesis-specific manifest covering the real production
elaboration closure, including SD and the dynamically imported runtime blocks.
Exports retain per-file source/build hashes and source snapshots and include a
portable consistency verifier. The historical `WUKONG_SOURCES` declaration and
retained manifests were not rewritten. Old exports are not retrospectively
certified; the new candidate requires a fresh verified export.

## Unresolved polarity and timing

Sheet 6 shows R68 pulling mechanical CD up through 4.7 kΩ, but does not draw
the socket switch's inserted/open contact state or identify a part number.
The RTL's `_n` name and normalization currently **assume insertion is low**.
That is a tested logical convention, not verified fitted-socket behavior.
Pull-up presence alone does not prove insertion polarity.

Before physical SD use, identify the fitted socket's contact specification or
verify inserted/removed voltage under separately authorized board work.
There is no shown FPGA-controlled card-power switch; controller RESET cannot
be treated as power cycling.

The source-clock enables produce 195.3125 kHz initialization SPI and 6.25 MHz
transfer SPI from 25 MHz execution. Neither those rates nor passing digital
card-model tests provide package/board/card setup-and-hold evidence.
Input/output delays, propagation/flight time, uncertainty and both operating
rates need an explicit timing review. No guessed delays, blanket false paths,
new generated-clock declarations or timing exceptions are proposed here.

## Local checks and next boundary

The companion checks compare the proposal with the maintained logical ports,
export list, existing pin assignments, reserved pins and
approved divider constants. These are source-consistency/pin-uniqueness
checks, not package legality, DRC, timing or physical qualification.
They do not require the ignored schematic PDF to exist in a fresh checkout.

The original nine local review checks passed. The retained PDF's checksum and rendered
J9 wiring were verified separately; the tests do not claim to parse a schematic
or establish insertion polarity.

After approval, an additional check compares the actual overlay commands with
all five reviewed bindings and rejects duplicate or additional commands.
The updated ten-check suite covers the candidate file and authorization
boundary as well as the earlier source-consistency checks.

Approval and implementation cover **these pin assignments only** in candidate
constraints. They do not establish insertion polarity, timing, resource fit or
card behavior, and do not authorize synthesis or board operation. No timing
exceptions, new clocks, internal pull settings or unused-pin configuration
changes were added.
