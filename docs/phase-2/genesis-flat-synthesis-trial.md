# Flat-export synthesis feasibility trial

## Authorization and current state

The owner selected **Authorize synthesis trial** for one isolated, synthesis-only
experiment with a 60-minute limit. This is a resource/runtime feasibility trial,
not a replacement release candidate or a waiver of the incomplete equivalence
proof.

The owned supervisor started at **12:36:53 UTC on 24 November 2026** and
finished at **13:14:07 UTC**, approximately **37 minutes 14 seconds** later.
The terminal receipt records **synthesis-complete**, vendor and supervisor
exit codes zero, no timeout, no missing required outputs and no residual
workers requiring cleanup. The finite observer exited successfully after
retrieving the evidence and verifying its hashes.

Vivado reports `synth_design Complete!` and progress 100% for
`xc7a100tfgg676-2`. This establishes synthesis completion, not behavioral
equivalence, placed/routed fit or timing closure.

## Synthesis result and unresolved warnings

| Resource | Used | Available | Utilization |
| --- | ---: | ---: | ---: |
| Slice LUTs | 36,971 | 63,400 | 58.31% |
| Slice registers | 28,684 | 126,800 | 22.62% |
| Block RAM tiles | 100.5 | 135 | 74.44% |
| DSPs | 0 | 240 | 0% |

The synthesized design is below the reported device resource totals.
Placement, routing and timing have not been tested.

The synthesis log contains **28 critical warnings, Netlist 29-72**, about
partially unknown `init` values that Vivado says may be defaulted or dropped.
These are unresolved correctness concerns, not evidence that the resulting
initial state matches the reference. Other warnings include the unused
`rst_n` port, an ignored non-constant assertion and automatic conversion of a
clock buffer's `SIM_DEVICE` from `ULTRASCALE` to `7SERIES`, as well as unused
ports, trimmed registers and a flat-netlist floorplanning warning.

No RTL or constraints were changed to address these warnings, and no new
vendor run was launched. The next technical review should trace the affected
initialization properties and clock/reset assumptions against the reference;
the whole-design equivalence gap remains open.

The subsequent [initialization warning review](genesis-initialization-warning-review.md)
traced all six mixed aliases: unknown metadata bits are constant-zero
connections, while all 63 live backing-register bits have explicit zero
initializers matching the frozen reference intent. This narrows the source
cause but does not verify the synthesized cells' initialization properties.
The review also records an internal vendor subprocess abort message despite
the successful parent flow. The run must not be described as warning-free.

Only source inputs and trial controls were staged to the existing vendor host.
No image or bitstream was transferred to a board. Implementation, bitstream
generation, installation and programming remain unauthorized.

## Exact inputs

The trial uses the already generated, self-contained **flat word-level export**,
not the hierarchical variant and not the verifier-only external-memory form.
No RTL was regenerated or edited for this trial.

| Input | SHA-256 or size |
| --- | --- |
| Flat Verilog | `3234624c2cf5fa3479a34e6ab5fc61e45d6de8b2463aee619e061ca7490214bf` |
| Verilog size | 7,290,206 bytes |
| Trial profile | `4292cdc628ed2415e6b3c25a1d62e3ff9dd8662de58dda2c54393b4b070e259a` |
| Staged archive | `8c4ad817bc120bb3fb30796f949131807f5aa02f0df67889611f56d5e9b4e77e` |
| Reference frozen profile | `c5d3aca3af6fa256f15a9cb96888917c871f8263cf0e1663b52c69f66f980d5e` |

Both XDC files and the 25 MHz clock-check Tcl were copied byte-for-byte from the
frozen reference. The new trial profile is distinct from that reference profile
and explicitly records that behavioral equivalence is unproved. All 111
reference files retained their exact hashes and membership during preparation.

The hypothesis is that preserving word-level operators for Vivado may reduce
synthesis complexity compared with the original generally techmapped input.
Smaller Verilog size alone does not establish faster synthesis, lower FPGA
usage, resource fit or correct behavior.

## Execution safeguards

- A fresh, uniquely named remote directory; never reuse the failed candidate's
  work tree.
- SHA-256 verification of the archive, profile and all packaged inputs locally
  and after staging.
- The existing shared vendor-build lock and a refusal to interfere with another
  vendor process. The host was idle before staging, with about 7.2 GiB available
  memory and 71 GiB free disk.
- Explicit SystemVerilog input mode and the existing physical-port, pin,
  I/O-standard and 25 MHz clock checks.
- Two worker threads and only `launch_runs synth_1 -jobs 2`.
- A 3,600-second supervisor budget, with time reserved inside it for terminating
  the owned process group and cleaning owned residual workers.
- No implementation run or bitstream command in the trial Tcl.
- A finite observer that checks the exact owned job and fetches only its
  declared outputs and synthesis log.

Nine offline tests passed before launch. They covered exact export identity,
bundle/archive verification, changed RTL and constraints, forbidden
implementation/bitstream commands, scope/deadline expansion and bounded owned
process-group supervision. No private credential was placed in the bundle.

## Evidence and interpretation

Local controls and results are retained under:

`generated-artifacts/genesis-flat-synthesis-trial-2026-11-24/`

`operation.json` identifies the single owned remote directory/session.
`inputs/authorization.json` binds the owner's approval to the exact trial
profile. `last-observation.json` is observation only; terminal success requires
the matching `results/run-status.json`, completed synthesis/report evidence
and fetched-file hash checks.

If synthesis completes, `synth-utilization.txt` provides synthesis-stage
resource estimates. It is not a placed/routed fit or timing result. A timeout,
vendor error, missing report or lost observation must not be described as a
successful synthesis or a proven resource-fit failure.

The [state-mapped equivalence work](genesis-state-mapped-equivalence.md) remains
partial. Neither this trial's launch nor eventual synthesis success establishes
behavioral equivalence, release approval or hardware acceptance. The final-form
bitstream task remains open.
