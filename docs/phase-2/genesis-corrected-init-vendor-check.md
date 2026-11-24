# Corrected-export vendor initialization check

## Authorization and launch

The owner accepted the bounded vendor-check proposal, then explicitly asked
the main chat to kick it off after the queued task did not start.

The single remote supervisor started at **14:15:50 UTC on 24 November 2026**
(**9:15:50 a.m. Eastern**). It finished at **14:52:18 UTC / 9:52:18 a.m.
Eastern**, after **36 minutes 27 seconds**, within the approved budget.
Synthesis completed, but the initialization audit remains unresolved.

The run is limited to **3,600 seconds**, including synthesis, initialization
inspection and a termination reserve. The expected deadline is approximately
**15:15:50 UTC / 10:15:50 a.m. Eastern**. There are no automatic retries or
time extensions.

The previous task-status transition attempt failed; its queued display must
not be taken as the state of this now-running remote process. The retained
operation record and terminal receipt are authoritative for the actual run.
Do not start another run merely because the task card still looks queued.

## Exact inputs and boundaries

| Input | SHA-256 |
| --- | --- |
| Corrected self-contained Verilog | `705a042c1562082c4d2de2a6205196091c71a6eb2260364c44a56a164235a6be` |
| New check profile | `e5830785bbdf973e2de6d9cc9b66c0647809296d0b30aa592071d0233467b9e1` |
| Source/control archive | `dde006ed40e002b33c5c20bfb5fc28e5f1b7a8897c87ad4b63cf744edf39a7e3` |

The [review correction](genesis-initialization-export-correction.md) is the
only Verilog input. Its six attribute edits were revalidated, along with the
byte-identical completed local read-back evidence. All 111 frozen reference
files and prior trial inputs remained unchanged. Constraints, physical-port
checks and the 25 MHz clock checks were copied unchanged.

No implementation, bitstream generation, board transfer, installation,
activation, programming or flashing is included. Neither synthesis success
nor a complete initialization audit closes the earlier whole-design
equivalence gap or the final-form bitstream task.

## Safeguards and evidence collection

- Fresh remote directory and a persistent single-launch intent prevent reuse
  or relaunch. The existing public host-key pin is enforced strictly.
- Archive, profile and payload hashes were verified locally and after staging.
  No credentials were packaged.
- The shared vendor lock was available, no vendor processes were running,
  and the host had 7,344 MiB available memory and 71 GiB free disk before staging.
- Vivado 2026.1, the existing Artix-7 part, explicit SystemVerilog mode and
  two worker threads; synthesis only.
- The existing finite supervisor stops only its owned process group/workers
  within the one-hour budget. The finite observer retrieves declared bounded
  reports, never checkpoints or core dumps.
- Read-only synthesized-design inspection attempts to trace each of the
  **63 live source bits** to its driving cell, Q/G pin and explicit `INIT`
  property. A direct ground connection may justify an optimized constant;
  absent, ambiguous or unsupported mappings stay unresolved.
- The original constant alias positions are retained separately in the
  accounting report. Missing bits, missing initialization, nonzero startup
  values and unknown values cannot produce a passing audit.
- Critical warnings, errors and internal subprocess abort messages are
  classified independently of the parent's exit code. Synthesis completion
  does not by itself mean the vendor evidence is clean.

Twelve offline tests passed before launch, including complete/missing/duplicate
bit accounting, explicit nonzero/unknown initialization, connectivity and
constant-driver checks, internal-abort reporting, changed RTL/constraints,
forbidden commands, expanded budgets and execution of the Tcl collector with
stubbed cells.

## Retained records

`generated-artifacts/genesis-corrected-init-vendor-check-2026-11-24/`

The directory contains the frozen new inputs, controls, exact operation
record and finite observer. The owned remote directory is
`/root/church-genesis-corrected-init-20261124T141543Z-e5830785bbdf`;
its session is `genesis-corrected-init-20261124T141543Z`.

The observer exited successfully after retrieving and hash-checking the terminal
evidence. Reports are retained in `results/`; `fetched-manifest.json` records
the hashes and lengths of 11 retrieved evidence files, including the synthesis
worker log. The receipt also pins the exact input profile and export.

## Terminal result

**Successful synthesis is established; initialization acceptance is not.**

- Receipt status: `synthesis-complete`; supervisor and vendor exit codes `0`;
  synthesis progress `100%`, status `synth_design Complete!`.
- No timeout, missing required outputs or residual owned workers requiring
  termination were reported.
- The previous 28 `Netlist 29-72` initialization warnings did **not** recur.
- No critical warnings, errors or internal abort signatures were found in the
  retrieved parent, worker, console and supervisor logs. In particular, the
  previous `Bad file descriptor` / abort was not observed in this run.
- Ordinary warnings remain: unused MMCM ports/incomplete connection list,
  ignored nonconstant assertion, unloaded `rst_n`, BUFGCE `SIM_DEVICE`
  correction to `7SERIES`, trimmed registers, removed unused sequential
  elements and flat-netlist floorplanning advice. These were not fixed or
  waived by this check.

### Initialization coverage

All 63 live source bits have accounting records. Only one record has a verified
direct cell mapping; record coverage is **not** successful mapping coverage.

| Source alias | Live bits | Verified zero | Unresolved |
| --- | ---: | ---: | ---: |
| `route.result` | 1 | 1 | 0 |
| `route.state` | 3 | 0 | 3 |
| `runtime.bridge.core.fault_entry.$signal$8` | 22 | 0 | 22 |
| `runtime.bridge.core.fault_entry.stash.words` | 22 | 0 | 22 |
| `runtime.bridge.peripherals.sd.protocol.$signal$42` | 7 | 0 | 7 |
| `runtime.bridge.peripherals.sd.protocol.received_crc` | 8 | 0 | 8 |
| **Total** | **63** | **1** | **62** |

`route.result[0]` maps through net `route.result_reg[0]` to
`route.result_reg[0]_reg/Q`, an `FDRE` with explicit `INIT=1'b0`.
The other 62 records report `missing_net`: the bounded exact-name collector did
not find the requested alias nets. This does not establish that the corresponding
state was removed, merged, renamed, or incorrectly initialized. No optimization
explanation is accepted without connectivity evidence.

There are **zero observed nonzero INIT mismatches**, but 62 unresolved bits;
therefore `initializationAuditPassed=false` and `vendorRunAccepted=false`.
Original constant alias positions remain separately recorded. No additional
vendor launch or post-budget inspection was attempted.

### Resource estimates and limits

| Resource | Used | Available | Utilization |
| --- | ---: | ---: | ---: |
| Slice LUTs | 36,971 | 63,400 | 58.31% |
| Slice registers | 28,684 | 126,800 | 22.62% |
| Block RAM tiles | 100.5 | 135 | 74.44% |

These match the earlier trial's reported utilization percentages. They are
synthesis estimates, not placement/routing, timing closure or physical-fit
evidence. Whole-design behavioral equivalence remains unproved.

### Local evidence verification

After retrieval, the report hashes and byte counts were independently rechecked,
the complete per-bit accounting was recomputed from the raw TSV, and diagnostics
were rechecked against all retrieved logs. The exact current payload and policy,
all 111 frozen reference files, and previous trial inputs were verified unchanged.

| Record | SHA-256 |
| --- | --- |
| Terminal receipt (`results/run-status.json`) | `0c353655ceb1310f89bee575bc3735bf477eb570b34ea83fa8b15b1bf4ffe502` |
| Fetched evidence manifest | `5fb0f74b11d2326530b75dfa5b0807dae6eb9b008c4c7c839c4d18e4fd1e5bb4` |

The approved single run has ended. Closing the initialization gap requires a
separately approved bounded investigation, not an automatic retry. No
implementation, bitstream/MCS generation or board operation was performed.
The final-form bitstream work remains open.
