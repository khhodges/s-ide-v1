# Ordinary RETURN correction — scope review

**Qualification update:** the subsequent
[tests-only results](pocket-return-qualification-results.md) reproduced the
snapshot dependence and caller-preservation risk, including a wrong nested
expression result. The stated stop condition was reached; no engine correction
followed. The scope review below remains the pre-test recommendation.

## Decision recommended

**Do not apply a one-line global deletion yet.** Retain the reviewed Pocket
register-result design, but qualify caller preservation before changing ordinary
simulator CALL-return behavior.

The [bounded comparison](pocket-return-comparison-results.md) established an
execution difference. This review identifies compatibility dependencies; it
does not approve a correction, choose new ISA semantics or implement changes.

## Intended correction boundary

The candidate production change is confined to ordinary CALL-frame RETURN:
stop replaying a diagnostic caller DR snapshot over callee-written result
registers, consistently with the intended machine contract after review.

Do not add a Pocket-name exception, caller allowlist, result-width heuristic,
compatibility fallback or flag selecting different RETURN meanings. Such a
workaround would make saved abstraction behavior depend on hidden host policy.

The current replay covers DR4–DR15. The completed same-instruction probe
qualified only DR1–DR10. Effects involving DR11–DR15 and architectural M-window
roles require explicit checks before describing removal of the whole replay as
fully qualified. Do not turn those registers into Pocket scratch or invent a
new register-range boundary to conceal the evidence gap.

## Findings from current source

### 1. Explicit old-behavior test

`simulator/test_alice_mallory_lumps.js` contains a direct RETURN test that expects
DR1–DR3 to retain callee values and DR4–DR15 to regain caller values.

This is a real compatibility expectation, not proof of the intended hardware
contract. If a correction is approved, replace that specific expectation with
native CALL/RETURN coverage of the agreed rule. Do not merely remove the test
or weaken its assertions.

### 2. Potential compiler reliance

In `simulator/cloomc_compiler.js`, the PetName allocator prefers DR4–DR11.
Its call-protection routine relocates named values from DR1–DR3 into that
higher range; that routine does not emit heap spills for all live values in
DR4–DR11.

Consequently, removing automatic restoration can expose a live-local bug when
a called method clobbers those registers without software preservation.
This review has **not** executed a new compiler-generated counterexample or
proved that every such callee violates its declared convention.

A callee-saved software convention may remain valid if the callee actually
preserves those values. It must not be confused with automatic machine
restoration, nor applied blindly to Pocket's explicitly caller-clobbered ABI.

Do not repair this risk by silently changing the allocator, rewriting old
saved LUMPs or allocating unreviewed workspace. First reproduce the affected
case and identify which caller/callee convention owns preservation.

### 3. Snapshot-presence dependence

The simulator finds an optional runtime snapshot by matching a protected frame.
If that shadow is unavailable, `savedDRs` is null and the ordinary RETURN
restoration block does not run.

The source therefore makes this data-register behavior conditional on a
non-serialized snapshot even when protected continuation words remain valid.
That is a reason to test shadow independence; it is **not yet a demonstrated
restart, suspension or portability failure**.

Do not delete all `savedDRs` fields: other code uses similarly named snapshots
to resume suspended execution. Snapshot capture may remain useful diagnostically
even if ordinary RETURN no longer consumes it.

### 4. Thread-return checks are not ordinary-call expectations

`simulator/test_alice_thread_methods.js` checks a manager register after guarded
CHANGE returns to its Thread. That check must not be rewritten merely because
its message mentions callee saving. It exercises a distinct context-restoration
boundary.

## Must remain unchanged

| Area | Boundary |
|---|---|
| DR0 | Hardwired zero and normal write-through rules |
| Capabilities | RETURN keep-mask semantics, clearing, protected caller identity and CR6 reconstruction |
| CR5 | Current Thread heap authority; no implicit instance switching |
| Protected control | Frame validation, poison root, NIA, FLAGS, SZ and STO restoration |
| Faults | Rejected RETURN must not publish a successful continuation or discard faulting state |
| LAMBDA | Its existing frame-specific rules, not a workaround for CALL |
| Thread switching | CHANGE, Thread DR homes and suspended-context restoration |
| Interrupts | IRQ entry/exit and fault-recovery snapshots |
| Lazy execution | Resumption of an interrupted instruction/context |
| Hardware | RTL, ISA encodings, bitstreams and physical boards |
| Artifacts | Saved library revisions, Namespace assignments, bindings and live images |

The separate X/XR executable-view difference recorded in the bounded comparison
is outside this correction. Do not claim full capability or engine parity.

## Evidence needed before an engine edit

1. **Compiler live values:** a real clobbering callee plus compiled caller with
   a variable needed after the call; include a nested expression and a value
   captured from an earlier call. Identify the actual software convention and
   any required explicit preservation.
2. **Shadow independence:** the same valid protected call/return with its
   diagnostic shadow present and absent. Observe the ordinary result, protected
   continuation and fault behavior, without manufacturing a host RETURN.
3. **Complete register boundary:** retain the existing DR1–DR10 observations;
   separately establish DR11–DR15/M-window effects without treating architectural
   roles as available general scratch.
4. **Unchanged boundaries:** focused checks for capability masks, LAMBDA,
   Thread CHANGE, IRQ/fault restoration and Lazy resumption.

These are qualification gates, not permission to broaden the work into generic
compiler, saved-source or full simulator/FPGA alignment changes. Stop if the
first caller-preservation case requires a wider design change.

## Acceptance after a separately approved correction

- The native register-return comparison no longer shows the targeted DR
  mismatch for the agreed contract. Update its expected observation openly;
  preserve the historical result as historical evidence.
- Real multi-register Text crosses both `Pocket.Display → caller` and the
  caller's outward return. Inline framing fixtures alone are insufficient.
- Caller-owned values survive by explicit, demonstrated software convention,
  not by the removed diagnostic replay.
- The compiler exposes a clear failure rather than generating silently unsafe
  code for an unsupported call-preservation case.
- Retain status propagation, collective-assignment rules and native validation;
  remeasure the driver against 512 words if generated code changes.
- All unchanged-boundary checks above remain valid. Report existing failures
  separately rather than rewriting them into passes.

This still does not complete native arithmetic, canonical Pocket dependency
binding, saved-artifact admission or physical FPGA qualification.

## Scope of this review

Only this review document and its evidence links were added/updated.
No compiler, simulator, RTL, test expectation, task dependency, saved LUMP or
runtime state was changed by this review. Existing task #4160 remains incomplete;
no duplicate implementation task is created here.
