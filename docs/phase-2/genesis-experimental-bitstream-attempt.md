# Genesis experimental bitstream attempt

## Latest result: experimental BIT generated and download verified

The separately approved complete-original-constraints run finished successfully
at **18:48:02.678779 UTC / 1:48:02.678779 p.m. Eastern** on 24 November 2026,
after **27 minutes 29.648 seconds**. Vendor exit was `0`; there was no timeout.

The downloaded **`experimental-genesis.bit`** is **3,826,002 bytes**. Its SHA-256
matches the remote receipt:

`19eb5e16b801f0cce292ac2c37198a21f361ef7116580ebc0731b37eab1286d7`

Its parsed BIT header names `church_wukong_xc7a100t`, device `7a100tfgg676`,
and Vivado 2026.1. All 15 declared report hashes and byte counts were independently
verified, along with the executed completion marker and explicit successful
`write_bitstream` completion. The original run's before/after inventory matched;
no residual owned workers needed termination and no board operations occurred.

- All 65,865 routable nets fully routed, zero routing errors.
- Constrained worst setup/hold slack **+0.260 / +0.055 ns**.
- Routed DRC: **zero violations**; bitstream-precondition DRC: zero Errors.
- Original 25 MHz user-clock contract retained; external I/O timing remains
  unqualified as described below.

The remote routed checkpoint remains retained, not downloaded:

`7a74684a0183e1fb7d877d76821c082cc5f4765e1cd58b69c4228d24a168a6f5`
(25,866,873 bytes).

Terminal receipt SHA-256:
`fd99b66bbde5344035f457dcd19416bb4e5bb3803a7061a334a3052617282c61`

The immutable remote receipt predates transfer and therefore records the BIT
artifact's `transferred` field as false. The local runner subsequently downloaded
and hash-checked that exact file; the separate local
`download-verification.json` records this verification without changing the
receipt.

Two noncritical vendor warnings remain: the flat primitive-heavy netlist is not
ideal for floorplanning, and a fan-in/fan-out limit caused the optional power
optimization pass to exit. No limit, source or constraint was changed to hide
them. There were no terminal Errors or Critical Warnings.

**This is an experimental bitstream, not a physically accepted release.**
Whole-design equivalence, external SD timing/polarity and board acceptance remain
open. The board has not been programmed, and the final-form bitstream task
remains open.

## Authorization and limits

On 24 November 2026 the owner asked, **“can we try to make a bitstream??”**
This authorizes an experimental BIT-generation attempt, superseding the earlier
implementation-only restriction for this fresh attempt. It does not authorize
programming the FPGA, changing the design, or calling the result a verified release.

The attempt reuses the existing synthesis checkpoint and preserves all original
files. Limits remain two worker threads, 5,400 seconds including cleanup, one
fresh isolated session, bounded report transfer and no automatic retry.

- Checkpoint SHA-256:
  `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f`
- Unchanged deferred implementation XDC SHA-256:
  `2264c530f0e877c352488dd7893f23568f71784513fba16f0701a4191da6763e`
- New profile SHA-256:
  `0e386dd89c9c2f38fde75151d4d4e18bad0399e53b88f3dc610db6704b3eee95`
- Local retained bundle:
  `generated-artifacts/genesis-bitstream-attempt-2026-11-24/`

## Complete original setup restoration

The fresh runner loads the exact retained physical XDC. It then restores only
settings explicitly present in the original project:

- `CFGBVS=VCCO`, `CONFIG_VOLTAGE=3.3`.
- `BITSTREAM.CONFIG.SPI_BUSWIDTH=4`, `BITSTREAM.CONFIG.CONFIGRATE=33`.
- Error severity for `NSTD-1` and `UCIO-1`.

It logs actual configuration and DRC values before and after restoration.
Disabled DRC rules remain a failure; the runner does not enable a disabled
rule, downgrade severity, edit pins, recreate clocks or add timing exceptions.
The existing full 25 MHz clock/MMCM/gate/connectivity guard is unchanged.
Clock and exception reports are retained before optimization.

## Generation and evidence

After optimization, placement and routing, the attempt retains a routed
checkpoint and utilization, route, setup/hold timing and DRC reports. BIT
generation is blocked on Error/Critical-Warning DRC findings, missing timing
evidence or negative worst setup/hold slack. `write_bitstream` runs without a
force or DRC-waiver option and retains Vivado's native generation checks.

Success requires vendor exit zero, the exact executed completion marker, a
routed checkpoint and a nonempty BIT. The first actual error remains primary
if any stage fails. The finite supervisor stops only its own workers and
compares the original run's full before/after inventory.

A successful BIT is transferred separately with a maximum size of 16 MiB;
its size and SHA-256 are verified. The routed checkpoint stays remote with its
hash recorded. The report transfer remains capped at 16 MiB independently.

## Local validation and startup

The exact new Tcl passed four focused tests with fourteen subtests. The harness
starts with missing physical bindings, unconfigured board properties and
non-Error DRC severities, then verifies complete restoration before
implementation. Failure cases cover bad pins/clocks, missing XDC, disabled
rules, failed restoration, failed implementation/generation stages, negative
or missing timing, DRC findings, source-echo false success and missing output.
The payload hashes, denylist and unchanged 111 frozen references were checked.

Before staging, the host had an available vendor lock, no vendor workers,
7,376 MiB available memory and 71 GiB free disk. The observer confirmed vendor
startup at **17:29:37 UTC / 12:29:37 p.m. Eastern** in:

`/root/church-implementation-20261124T172920Z-0e386dd89c9c`

The supervisor's deadline is approximately **18:59:36 UTC / 1:59:36 p.m.
Eastern**, including cleanup. Terminal results must be read from its receipt,
not inferred from startup.

## Terminal result: clock-context setup failed before optimization

The attempt ended at **17:30:46.864800 UTC / 12:30:46.864800 p.m.
Eastern**, after **70.367 seconds**, with vendor exit `1`, not timeout.
No optimization, placement, routing, routed checkpoint or BIT generation occurred.
The observer itself exited zero because it successfully collected the failed
vendor result; that observer exit is not build success.

The actual log confirms:

- All eleven pin and LVCMOS33 checks passed.
- Both DRC rules were enabled with **Critical Warning** severity before
  restoration and **Error** afterward. Their subsequent policy checks passed.
- All four board/configuration properties were empty before restoration and
  matched the original project values afterward.
- The next actual error was:
  `ERROR: IMPLEMENTATION_TCL: Board input: expected exactly one clock`.

The clock guard did not print the returned clock collection, so this result
alone does not distinguish zero clocks from multiple clocks.

### Remaining omission identified

A subsequent **file-only** inspection of the copied DCP found eleven archive
members. Its `dcp.xml` has no XDC member, nor does the archive list an XDC file.
The archive inventory and XML are retained locally as
`checkpoint-archive-inventory.txt`; no new vendor session was started.
Binary archive members were not interpreted as clock-state evidence.

The exact original baseline XDC contains the board clock declaration and two
asynchronous-input false paths. Neither those commands nor that baseline XDC
was loaded by this standalone runner. The physical-only deferred XDC contains
none of them. Assuming timing context was retained was another preparation
mistake; the earlier statement of complete context restoration was incorrect.

The next correction must restore the **complete unchanged original constraint
set**, not invent clock periods or extra timing exceptions. It must record the
actual clock collection before validation and exercise an initially absent
clock in its offline fixture. The successful local fixture had assumed existing
clock objects; it did not establish that real checkpoint timing was restored.

### Evidence and boundary

All six report hashes and byte counts were independently verified. The
original-run before/after inventory matched, and no owned residual workers
needed termination. No board operation or resynthesis occurred.

Terminal receipt SHA-256:
`c27c8aa4a3500f7b5d9fb3ba6d07f6592cca86239c3047601cbb7929d380d2e9`

**There is no bitstream. No further attempt has been launched.** The one-attempt
authorization ended with this result; a future vendor run needs fresh approval.

## Separately approved attempt with the complete original constraints

The owner subsequently selected **Run with original constraints**. The fresh
attempt is retained in:

`generated-artifacts/genesis-bitstream-original-constraints-2026-11-24/`

It opens a new copy of the same synthesis checkpoint and loads the following
two original files **unchanged**, instead of relying on a physical-only XDC:

| File | SHA-256 |
| --- | --- |
| `wukong_xc7a100t.xdc` | `a50dbe318aaa62a092a0d4417c8ef9a8d1899bd84ad78710c145c98d3d7476e2` |
| `genesis_wukong_v3_sd_candidate.xdc` | `f5deda5dd44017b4b6b4c5280068bb38d45c565d2ccd02f076295e7ccd563ccc` |

The baseline restores the original 20 ns board-input clock, the two original
reset/UART-input false paths, physical bindings and configuration properties.
The SD overlay restores the five approved SD pin bindings and adds no timing
exceptions. The existing guard still requires the original 40 ns user clock,
MMCM settings and gate connectivity. DRC Error policy and BIT generation checks
remain unchanged.

Actual clock collections are printed before and after reading the original
XDCs. Clock and exception reports are now emitted **before** the clock guard,
so another guard failure would retain diagnostic evidence.

### Validation and launch controls

The new fixture starts with **no clock objects** and unbound physical pins.
It executes the two actual original XDC files and requires exactly the original
clock command and two exception commands before physical implementation.

Both setup suites passed: **eight tests and 31 subtests**, including absent
clock/constraint cases, bad pins/clocks, disabled rules, failed restoration,
implementation/generation failures, bad/missing timing, DRC failures and
rejection of additional clock or exception commands. Python compilation and
whitespace checks passed; all 111 frozen reference files were verified unchanged.
A local control-normalization newline error was corrected before these checks
passed; no vendor run had started, and the final payload/profile hashes were
updated before authorization binding.

Final profile SHA-256:
`aa626ea059e0f12885d9256fb85cf2e6ae7c80e7d43e5ca45fdf61e579b7334e`

The host preflight found no active vendor process, an available lock, 7,368 MiB
available memory and 71 GiB free disk. One finite runner was launched with the
same 5,400-second limit, two threads, no automatic retry and no board operations.
**Startup is not a bitstream or physical-qualification result.**

The observer confirmed actual vendor startup at **18:20:34 UTC / 1:20:34 p.m.
Eastern**, in:

`/root/church-implementation-20261124T182012Z-aa626ea059e0`

The supervisor budget ends at approximately **19:50:33 UTC / 2:50:33 p.m.
Eastern**, including cleanup. No terminal result was present in that observation.

### Confirmed milestone: setup checks passed and optimization was invoked

A later bounded, file-only observation confirmed the actual clock collection
was empty before loading the original XDCs. After loading, the vendor reported:

| Clock | Actual period |
| --- | --- |
| `sys_clk_pin` | 20.000 ns |
| `clock25.divided` | 40.000 ns |
| `clock25.feedback_raw` | 20.000 ns |

The complete unchanged clock/MMCM/gate-connectivity guard passed, as did all
eleven pin/standard checks and both enabled/Error DRC-policy checks. The
input clock, exception and DRC report commands completed, and the executed
phase advanced to **optimizing** with `Command: opt_design` in the live log.

The observation is retained as `optimization-start-observation.json`. No
terminal receipt existed at that point. This establishes that the earlier
setup failures were passed, not that optimization, resource fit, placement,
routing, timing closure, DRC qualification or BIT generation has succeeded.

### Confirmed milestone: optimization completed; placement started

The next live observer snapshot explicitly reported
`opt_design completed successfully`, after **4 minutes 5 seconds elapsed**,
with zero Errors, zero Critical Warnings and one Warning in the optimization
summary. Peak vendor memory was approximately 3,269 MB.

The executed phase advanced to **placing**. Vivado obtained its implementation
license and its placement-precondition DRC reported zero Errors. Placement
entered initialization and I/O/clock placement; no terminal receipt was present.
This is not completed placement, a resource-fit verdict, routing completion,
timing closure or BIT generation.

### Confirmed milestone: placement completed; routing started

The next observer snapshot reported `place_design completed successfully`
after **7 minutes 49 seconds elapsed**, with zero Errors and zero Critical
Warnings in the placement summary. All post-placement pin/standard,
DRC-policy and clock checks passed. Vivado then invoked `route_design`,
obtained its implementation license and began building the routing design.
No terminal receipt was present.

A bounded file-only snapshot of `placed-utilization.txt` reported:

| Resource | Used | Available | Utilization |
| --- | ---: | ---: | ---: |
| Slice LUTs | 36,515 | 63,400 | 57.59% |
| Slice registers | 28,670 | 126,800 | 22.61% |
| Block RAM tiles | 100.5 | 135 | 74.44% |
| DSPs | 0 | 240 | 0.00% |

Placed-utilization report SHA-256:
`da754d06022b6162f783cb59f0ec642e675fcd8a547ba2066b874698aaf7b82c`

The live snapshot is retained as `placement-utilization-observation.json`.
Placement and resource availability are now demonstrated, but routing,
post-route timing/DRC and BIT generation remain unproved.

### Confirmed milestone: routing and constrained timing passed; BIT writing began

A bounded file-only review of the completed route/timing/DRC reports confirmed:

- **65,865 of 65,865 routable nets fully routed**, zero routing errors.
- Worst setup slack **+0.260 ns**, worst hold slack **+0.055 ns**.
- Zero failing setup or hold endpoints; worst pulse-width slack **+7.000 ns**.
- Zero unconstrained internal endpoints, clock-multiplicity issues or
  disconnected generated clocks.
- The fully routed default DRC report found **zero checks/violations**.

The routed checkpoint was written. The live log then reported:

```text
BITSTREAM_GATE errors=0 critical=0 setupSlack=0.260 holdSlack=0.055
IMPLEMENTATION_PHASE=writing_bitstream
Command: write_bitstream experimental-genesis.bit
```

Vivado's additional bitstream-precondition DRC also reported zero Errors.
The observed operation was loading site and route data for generation; a
completed BIT and terminal success were not yet established.

The live reports are retained as `route-gate-observation.json`. Their timing
summary explicitly leaves external I/O timing unqualified: no input delays
are specified for `sd_card_detect_n` and `sd_miso`; `uart_rx_pin` has the original
false path rather than an input delay. No output delays are specified for
the two LEDs, three SD outputs and UART TX. No constraints were added or waived
to hide those limits. Passing constrained internal timing is not physical SD
qualification or full release acceptance.

## Qualification boundary

This is an architecture-test artifact only. Whole-design equivalence, external
SD timing/polarity qualification and physical-board acceptance remain open.
The targeted startup accounting remains 54 physical zero-INIT mappings plus
nine source bits proved irrelevant—not 63 physical INIT observations.
The final-form bitstream task remains open.
