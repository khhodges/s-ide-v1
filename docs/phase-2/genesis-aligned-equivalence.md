# Genesis export: aligned equivalence proof

## Scope

The owner authorized resuming isolated whole-design equivalence work, without a
design change or vendor rebuild. The proof models derive from the same frozen
RTLIL and the two isolated Verilog read-backs. They are not replacement build
inputs or release artifacts.

**Final outcome of this attempt: inconclusive.** The broad comparison and both
short-cone comparisons reached their local time limits. No whole-design
equivalence certificate or reachable hardware-mismatch counterexample was
obtained. No worker from those attempts remains active.

The owner subsequently authorized
[smaller, explicitly state-mapped proofs](genesis-state-mapped-equivalence.md).
Their evidence and outcome are separate from these timed-out comparisons.

## Contract preparation completed

The harness now:

- aligns all three bank read channels by their preserved identities;
- remaps every read-port-indexed address/data/control vector and parameter;
- permits a collision-X difference only for the exact cases covered by the
  previously hash-checked noncollision proofs;
- ignores read-clock polarity/clock-connection metadata only for asynchronous
  read ports whose clock-enable parameter is zero;
- compares complete initialization and remaining parameters for all seven RAMs;
- compares the explicit parameters of all four external clock/buffer primitives;
- exposes component inputs as comparison outputs and component outputs as
  arbitrary common inputs;
- compares read/write addresses only while enabled, and write-data bits only
  while their corresponding write-enable bits are active;
- exposes both assertion predicates, enables and trigger clocks as proof
  outputs, rather than discarding assertions.

All **eleven component contracts match** under these explicit conditions.
Mutating RAM initialization, setting a reachable inspection-collision don't-care
bit or changing the MMCM divide is rejected. A mutated assertion predicate
remains visible at an explicit proof output; it is not hidden by the abstraction.

This is a compositional setup, not a vendor primitive implementation proof.
The RAM/primitive boundary conditions and initialization/state obligations must
all hold before any whole-design equivalence claim is justified.

Both prepared comparisons have the same 93 port contracts, including 75
observable output buses totaling 557 bits. Setup-log checks confirmed that all
six physical outputs and both assertion predicate/enable/clock triplets were
included. This is coverage of the comparison setup, not a passing proof.

## Initial-state audit

The inspected models contain:

| Model | Defined initialized bits | Matched reference initialized-bit pairs | Observed value mismatches among those pairs |
| --- | ---: | ---: | ---: |
| Frozen reference | 33,109 | — | — |
| Flat word-level read-back | 33,109 | 33,102 | 0 |
| Hierarchical word-level read-back | 33,262 | 33,091 | 0 |

This audit uses preserved names and bit positions. It is not a proof that
unpaired or duplicated state corresponds correctly. The remaining unmatched
reference state includes seven anonymous SD-protocol bits, plus twelve
response-encoder bits for the hierarchical variant.

## Proof attempts

The first aligned, broad Yosys `equiv_simple -undef -seq 1` attempt reached its
**180-second local limit** during the flat comparison. Some enable-bit
obligations passed, but write-address and other obligations remained unproved.
No whole-design verdict was obtained. A local solver timeout or an unsuccessful
intermediate `$equiv` obligation is not a reachable hardware counterexample.

Both follow-on short-cone comparisons also reached their **180-second local
limits**:

| Comparison | Terminal outcome |
| --- | --- |
| Flat word-level read-back | Local timeout; equivalence unproved |
| Hierarchical word-level read-back | Local timeout; equivalence unproved |

The runner exited zero because it successfully recorded both timeout outcomes,
not because either comparison passed. The final summary and script/log hashes
are retained in
`generated-artifacts/genesis-export-experiment-2026-11-24/short-cone-proof-summary.json`.
The solver was interrupted before its final status/save commands, so no
completed partial-proof netlist was produced.

The logs contain both discharged and unsuccessful intermediate obligations.
Neither those local successes nor failures settle whole-design equivalence
while other internal correspondence obligations remain open. In particular,
they are not a proof that the assertions hold and not a demonstrated reachable
hardware defect.

## Diagnostic: dead state and internal-name obligations

A separate cleanup-only probe used `opt_clean -purge` on proof-model copies,
without running a further equivalence attempt. It retained all 93 declared
observable port contracts (names, directions and widths) and reported:

| Model | Register bits before | Register bits after |
| --- | ---: | ---: |
| Reference | 33,109 | 33,109 |
| Flat read-back | 33,405 | 33,109 |
| Hierarchical read-back | 33,558 | 33,262 |

Read-back/normalization therefore retained 296 dead register bits in each export
proof model. Direct equivalence also compares numerous generated internal
aliases that are not themselves observable contracts. Those obligations need
careful cleanup or state mapping; they must not simply be excluded while
retaining an unsupported passing claim about the outputs that depend on them.
The cleanup probe is diagnostic evidence, not an equivalence certificate.

## Evidence

The isolated experiment directory retains `aligned_boundary_proof.py`,
`short_equivalence.py`, `prune_probe.py`, prepared model JSON, all Yosys command
files/logs and per-stage receipts. Production design sources and the frozen
candidate remain unchanged. No Vivado run, bitstream, fit/timing/DRC result or
hardware operation is part of this work.
