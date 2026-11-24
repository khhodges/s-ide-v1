# Genesis candidate build preflight

The source-manifest and SD build-selection gaps are addressed for **new
Genesis engineering-candidate exports**. This is not a final-release
qualification or authorization to run vendor synthesis or program a board.

## Exact inputs, separate from historical builds

The exporter defaults to `genesis-runtime-image-25mhz-v1` and now selects
`GENESIS_SOURCES`, not the historical image-pinned source manifest. The list
covers the production elaboration's Python dependencies, including SD, the
direct receiver, shared format parsers and dynamically imported CSI3 runtime
blocks under `docs/phase-2/cooperative-retry/`. Conservative import dependencies
include legacy parser/helper code; no application image, saved LUMP, catalog
or boot configuration is a build input.

The existing historical manifest declaration, constraints and build scripts
remain separate. Existing retained outputs have not been restamped or
retrospectively certified.

A new Genesis export includes:

- RTLIL and Verilog stamped with the Genesis source fingerprint;
- the exact hardware profile: XC7A100T FGG676-2, 50 MHz board input,
  25 MHz execution, 57,600-baud UART, 128 KiB allocation and 16 KiB staging;
- a source snapshot and per-file source hashes;
- Python/Amaranth version records and per-file generated RTL/build hashes;
- the unchanged baseline XDC **and** the five-pin approved Genesis SD overlay;
- the dedicated candidate `build.tcl`, existing 25 MHz clock checker and
  portable `verify.py`.

Inputs are captured before export and rechecked before staging. A source or
constraint change during export fails rather than silently mixing revisions.
The portable verifier checks manifest completeness against the frozen literal
source declaration, file hashes, both RTL stamps/headers, profile values and
explicit build-file selection. It never imports or executes snapshot code.
These checks establish consistency, not a cryptographic approval signature.

## Commands and authorization boundary

Create a fresh export in an ignored generated-output directory:

```sh
python3 -m hardware.gen_rtlil generated-artifacts/genesis-candidate-UNIQUE \
  --profile genesis-runtime-image-25mhz-v1
python3 generated-artifacts/genesis-candidate-UNIQUE/verify.py
```

The exporter elaborates RTL and uses the existing generic Yosys RTL-to-Verilog
lowering. It does not run Vivado implementation or write a bitstream.

**Only after separate synthesis authorization**, the candidate bundle can be
built with `vivado -mode batch -source build.tcl` from that bundle. The script
verifies inputs before project creation, selects both constraint files,
checks all eleven physical ports/pins/directions, keeps NSTD-1 and UCIO-1
enabled at Error severity, and applies the existing strict 25 MHz clock-tree
checks. It retains utilization, unconstrained timing and DRC reports and
refuses bitstream writing on failed runs, routed DRC errors, missing timing
metrics or negative WNS/WHS/TPWS. It has no programming or flash-image command.

## Qualification that remains open

Neither assigning pins nor positive internal timing metrics establishes SD
external timing closure. The fitted socket's insertion polarity, card timing,
I/O delay budgets and both SPI operating rates still need qualification.
No guessed delays, timing exceptions, new clocks or DRC downgrades were added.

Resource fit, implemented timing/DRC, vendor-tool provenance, physical
acceptance and final release approval remain separate gates. No saved
application or hardware mechanism was changed by this preflight work.

## Local evidence

`hardware/test_genesis_build_inputs.py` passed all 35 cases, including a real
production-top RTLIL elaboration dependency check and mocked-vendor Tcl
execution of positive and denial paths. The positive export tests use
explicitly mocked RTL conversion; they are not vendor implementation evidence.
The suite is included in the existing release-only `genesis-production-tests`.

The combined build-input/SD-review run passed **45 checks**; the two existing
software-independence/profile-rejection checks also passed, for **47 focused
checks**. Syntax and diff checks passed. The project-wide workflow registry
check still fails on 55 unmatched suites; running it against the unchanged
HEAD release runner produced identical failures. That existing release gate
was neither repaired nor bypassed by this scoped work.

A **real** RTLIL/Verilog export, followed by its standalone verifier, completed
successfully at
`generated-artifacts/genesis-candidate-preflight-2026-11-23/`. It captures 103
source files and all five explicit build inputs. Large generated outputs are
excluded from Git and deployment.

- Source fingerprint:
  `df30e4fbf7c1218a70c477a1e76f19ec4e22bd5b066405423cc556783e2a475d`
- Frozen `guarded-profile.json` SHA-256:
  `550dcd929f7b1f54c0bfca9c582429efc3b504632b8df7521c32d363291d0075`

At completion of local preflight, no Vivado synthesis, implementation,
bitstream generation, network transfer or board operation had been performed.
That preflight froze engineering-candidate inputs, not a final-release approval.

## Authorized vendor run — 23 November 2026

The owner subsequently selected **Start candidate build**, authorizing
experimental synthesis and implementation only, without programming or
flashing. The exact bundle above was transferred to a fresh isolated vendor
directory and reverified there before launch.

Vivado **2026.1** started at **21:58:58 UTC**. The host was idle and the shared
vendor lock was available. The run held that lock, limited workers to two and
had a six-hour timeout. It obtained its synthesis license, but failed during
RTL elaboration at **22:02:19 UTC** with exit code 1. Vivado reported
`Synth 8-36: 'assert' is not declared`: the generated `.v` contains retained
immediate assertions, but the candidate script had left the file in plain
Verilog mode. This was not a resource-fit, timing or DRC result. No BIT exists
for that attempt.

The owned job's local control/evidence directory is
`generated-artifacts/genesis-vendor-build-2026-11-23/`. Its observer will fetch
terminal reports and any candidate outputs and verify their receipt hashes.
The failed run's receipt and logs were fetched and hash-checked. No
served/latest bitstream or existing build directory was replaced.

### Input-language correction and fresh retry

The candidate script now explicitly sets the generated file's type to
**SystemVerilog** before synthesis. No assertion was removed and no RTL was
regenerated or edited. Fourteen focused export/legacy-isolation/Tcl checks
passed, including a guard requiring language selection before synthesis.

The new bundle at
`generated-artifacts/genesis-candidate-preflight-2026-11-23-sv/` has identical
RTL bytes, source snapshots, source fingerprint and generated-RTL hashes. The
only build-input change is `build.tcl`; the separately frozen profile hash is
`c5d3aca3af6fa256f15a9cb96888917c871f8263cf0e1663b52c69f66f980d5e`.
The failed bundle and evidence were preserved, not overwritten.

After confirming the prior vendor processes had exited, memory recovered and
the shared lock was available, the metadata-corrected retry was staged in a
new remote directory. Its hashes and portable verifier passed. It started at
**22:05:29 UTC**, under the existing engineering-candidate build authorization,
without extending that authorization to hardware or application changes.
The retry's control/evidence directory is
`generated-artifacts/genesis-vendor-build-2026-11-23-systemverilog/`.
Vendor success, implementation, fit, timing, DRC and BIT output remain pending.

At the **22:36 UTC** check, actual vendor RTL elaboration and constraint
validation had completed: the SystemVerilog setting resolved the earlier parser
failure. Synthesis was still running, with its main process consuming CPU;
there was no terminal receipt or implementation log. Host memory was tight
(about 553 MiB available, with about 1.8 GiB swap used), but the sampled interval
showed no active swapping. This is progress, not synthesis completion or fit
evidence.

Vendor warnings also remain to be reviewed: synthesis ignores a non-constant
assertion, reports `rst_n` as having no load, and changes the BUFGCE `SIM_DEVICE`
from `ULTRASCALE` to `7SERIES`. Parsing an assertion does not mean that Vivado
implements it as a hardware check. No source or frozen build input was changed
in response to these warnings.

### Retry terminal outcome — six-hour timeout

The corrected run ended at **04:05:34 UTC on 24 November 2026** with
**exit code 124**, after the configured six-hour timeout. Its last recorded
synthesis stage was **Cross Boundary and Area Optimization**. Although CPU
time continued to increase during observation, synthesis never completed;
CPU activity did not establish convergence.

The observer fetched the terminal receipt and logs. All three receipt-declared
outputs (vendor version, console log and Vivado log) passed local byte-count
and SHA-256 checks against that receipt. The receipt matches the corrected
frozen profile identified above. No synthesis-utilization report, implementation
report, routed checkpoint, timing report, DRC report or BIT was produced.
Consequently this run establishes neither resource fit nor a resource-fit
failure, and provides no implemented timing or DRC result.

At **04:06 UTC**, no Vivado processes remained, the shared vendor lock was
available and host available memory had recovered to about 7.35 GiB. No retry
was launched, no build input was changed and no programming occurred.
The next engineering step is to diagnose synthesis complexity from the frozen
RTL and retained logs before selecting another build attempt; extending the
timeout alone has not been shown to solve the problem. The final-form bitstream
task remains open.
