# Genesis export: partitioned, state-mapped equivalence

## Outcome

**Partial formal progress, not whole-design equivalence.** The final evidence
audit verified 114 distinct flat-export lemmas:

| Flat-export obligation | Proved under the candidate current-state relation | Required |
| --- | ---: | ---: |
| Register next-state and clock preservation | 6,272 register bits on each side | 33,109 bits on each side |
| Declared output functions | 65 buses | 75 buses |

All flat register initial values were mapped and checked. However, preservation
of the complete relation remains unproved. The passing output-function lemmas
therefore do not establish equal behavior over an execution.

The remaining core-control cones repeatedly exceeded local word-level or
bit-normalized SAT limits. The sweeps were stopped rather than extending those
limits repeatedly. One final ABC-normalized core-cone probe also reached its
90-second process-group deadline without a verdict. No partition produced a
counterexample in these attempts, but no whole-design certificate was obtained.

The hierarchical relation was prepared and its initial values checked; its
transition/output sweep was not reached. No new hierarchical behavioral lemmas
are claimed. All workers have stopped. The 111 frozen inputs and eleven aligned
component contracts were revalidated unchanged.

## Authorization and boundaries

The owner authorized continuing with smaller proofs after the monolithic
comparisons timed out. This work changes verification helpers and evidence only.
The frozen candidate, production exporter, design sources and application data
remain outside its scope. No vendor build, transfer or hardware operation is
authorized by a successful local comparison.

## Proof construction

1. Start from the previously aligned component-boundary models. RAM and external
   primitive interfaces remain explicit; assertion predicates, enables and
   clocks remain observable outputs.
2. Clean dead logic in verification copies. Restore surviving original aliases
   across JSON bit-number changes without changing any surviving cell connection.
3. Apply Yosys `dffunmap` to express synchronous reset and clock-enable behavior
   in combinational next-state functions. The only remaining state cells are
   ordinary `$dff` cells.
4. Propose a register relation from preserved Q-bit identities. For the anonymous
   seven-bit SD register, require one source-location/width candidate only.
   Names select a candidate relation; they do **not** prove it.
5. Check every related initial value. All live register bits have defined initial
   values. No unknown initial state is silently fixed to zero.
6. Extract complete combinational fan-in cones for next-state, clock and output
   comparisons. Their only shared arbitrary inputs are declared primary inputs
   and the explicitly related current state. No intermediate combinational wire
   is assumed equal.
7. Prove each relation's next-state and clock preservation, and all declared
   outputs. Completeness requires all register constraints and all outputs;
   a count of locally successful partitions is not sufficient.

State-clock polarity is checked explicitly. Clock functions are compared along
with next-state data. Every `x`/`z` literal occurrence becomes an independent
arbitrary input, including different occurrences in the two designs. This is a
two-state, conservatively overapproximated logic comparison, not a four-state
event-driven simulation or proof of analog clock behavior.

## State relations

| Model | Live register bits | Initial-value audit |
| --- | ---: | --- |
| Frozen reference | 33,109 | All defined |
| Flat export read-back | 33,109 | Every bit mapped; related values matched |
| Hierarchical export read-back | 33,262 | Candidate relation includes constant invariants |

The flat pair has a complete register mapping. Hierarchical optimization leaves
state that the flattened version specializes away, as well as reference framing
bits that become constants in the hierarchical read-back.

The hierarchical candidate relation therefore includes **176 state-bit
constant hypotheses**: 12 reference bits and 164 hierarchical bits. Each starts
at its specified initial value. Each must separately prove that its next-state
function retains that value under the complete candidate relation. They are not
waived registers, assumptions about reachable software, or completed proofs.
One additional hierarchical state duplication is included in the candidate
equality relation.

## Solver controls and bounded runs

- Six harness tests cover positive comparisons, output/next-state mutations,
  an initial-value mutation, a clock-polarity mutation, unmapped-state rejection,
  independent unknown literals and a deliberately invalid constant invariant.
- Real-model output and transition mutation controls are retained separately.
- The first sequential sweep retains its completed individual lemmas. It was
  stopped to reuse them in a bounded four-worker sweep, not declared complete.
- A lemma is reused only when the complete extracted query has the same SHA-256
  and its successful SAT log/script hashes still match.
- Hard cones may undergo width reduction and local combinational `techmap`
  before SAT. This never techmaps the design's RAMs into registers: the extracted
  cones contain no memory or state cells.
- Every query has a solver/process limit, and the parallel sweep has a total
  scheduling limit. Pending, timed-out, tool-failed and counterexample outcomes
  must remain distinguishable from proven obligations.

One previously timed-out bank read-enable comparison passed after local
combinational normalization. That result is one lemma, not the overall verdict.

## Retained evidence and outcome

Evidence is retained in the ignored isolated experiment directory:

`generated-artifacts/genesis-export-experiment-2026-11-24/`

It includes the state-preparation receipts, complete state maps, six-test
harness, per-partition queries/scripts/logs, exact-lemma reuse receipts,
incremental progress and the final **`mapped-evidence-audit.json`**.

The interrupted sweeps did not produce their ordinary terminal summary. The
final audit explicitly labels pending work as unproved, verifies each reused or
new successful lemma against its query/script/log hashes and SAT verdict, and
counts unique covered register bits and output functions. Both complete
inductive-comparison flags remain false.

Neither a runner exit code nor a collection of passing partitions is a
substitute for complete state-preservation and output coverage. These exports
are still not replacements for the frozen candidate, and this work provides no
fit, timing, DRC, bitstream or physical-acceptance result.
