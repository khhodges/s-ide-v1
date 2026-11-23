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

No Vivado synthesis, implementation, bitstream generation, network transfer or
board operation was performed. This freezes engineering-candidate inputs,
not a final-release approval.
