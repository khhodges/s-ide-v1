# Genesis export: RAM collision investigation

## Result

**The changed collision don't-care masks apply only to collisions proved
unreachable in the frozen control logic and both isolated export read-backs.**
No RAM design correction is indicated by these checks. This resolves the
collision-mask-specific concern, not the outstanding whole-design equivalence
proof or the synthesis timeout.

Only local, isolated analysis and SAT checks were performed. No design source,
saved artifact, frozen candidate, constraint or production exporter was
changed. No new export, vendor build, network transfer or hardware operation
was performed during this collision investigation.

## Port identity mattered

The collected memories do not retain the same read-port ordering through
Verilog read-back. In all three banks:

| Logical read channel | Frozen reference index | Export read-back index |
| --- | ---: | ---: |
| CPU access | 2 | 0 |
| Instruction fetch | 1 | 1 |
| Inspection | 0 | 2 |

The checks aligned ports using their preserved read-enable net identities,
correlated with the frozen source's access/fetch/inspection construction order.
They did not assume equal indices meant equal channels.

An initial index-based query found a real inspection/write collision in the
reference. It was retained as evidence, not interpreted as an unsafe CPU-access
collision. Reordering also matters when comparing address/data vectors and
per-read-port memory parameters in the future whole-design proof.

## What was proved

For each bank and logical read channel, the query was:

`read_enable AND any_write_enable AND (read_address == write_address)`

The queried RAM ports use the same clock and edge; this was checked before
constructing each query. Each query retained the complete combinational fan-in
of its enable/address signals. Register outputs, RAM outputs and external
primitive outputs at that cone's boundary were arbitrary independent inputs,
not constrained to a convenient reset state. Any `x`/`z` input literal in the
extracted combinational logic was replaced with an independent arbitrary input,
so a fixed interpretation of unknown values could not create a passing proof.

No software, protocol, initialization or sequential-reachability assumptions
were required. The proof is a two-state hardware-control proof with arbitrary
boundary values, not a four-state event-driven simulation.

| Bank | CPU-access/write collision | Fetch/write collision | Inspection/write collision |
| --- | --- | --- | --- |
| bank0, lower allocation | Unreachable | Reachable; nontransparent behavior retained | Reachable; nontransparent behavior retained |
| bank1, upper allocation | Unreachable | Reachable; nontransparent behavior retained | Reachable; nontransparent behavior retained |
| bank2, staging | Unreachable | Unreachable | Reachable; nontransparent behavior retained |

The four unreachable cases are exactly the cases marked don't-care after
read-back. All five reachable cases retain zero collision-X and transparency
mask bits after channel alignment; those cases were not waived.

Across the frozen reference, flat export read-back and hierarchical export
read-back:

- **12 noncollision proofs passed:** four forbidden cases in each design.
- **15 positive controls produced collision witnesses:** five permitted cases
  in each design.
- **Three deliberately weakened query controls produced counterexamples:**
  omitting the read-enable term made the noncollision claim fail as expected.

All checks completed with the expected SAT result. Here, a reachable positive
control logs a failed claim that collision is always zero and exits successfully
under `-falsify`; that is the intended result, not a failed validation.

## Interpretation

The source's shared CPU access channel cannot accept a valid read and write
at once. Maintenance ownership, writer selection, reservation exclusion and
range checks handle competing writers. Access and fetch reads cannot reach
the staging bank because their address limits exclude it. Inspection remains
independent and can observe a simultaneous write; the export must preserve
that defined behavior.

These source-level explanations are supported by the SAT checks of the
actual frozen and read-back netlists, not substituted for them.

## Evidence and remaining boundary

The final results are retained in:

`generated-artifacts/genesis-export-experiment-2026-11-24/collision-freeundef-study-summary.json`

The same directory contains `collision_study.py`, extracted query netlists,
per-query Yosys scripts/logs/hashes and positive-control witnesses. Earlier
ordinal-based and initial two-state checks remain separately retained.

The next equivalence harness must align RAM ports by identity, remap all
port-indexed contracts, and permit collision-mask differences only where these
exact netlist-specific noncollision proofs apply. It must not erase masks
globally or abstract reachable inspection/fetch collisions as don't-cares.
Whole-design state, data-path and assertion-predicate equivalence still needs
to pass. No fit, timing, DRC, bitstream or physical-acceptance claim is made.
