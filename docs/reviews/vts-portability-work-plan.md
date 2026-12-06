# VST/VTS portability work plan

**Updated:** 2026-12-06  
**Status:** Planning update; only the next bounded step is proposed for approval.

## Governing direction

Follow the owner-adopted [heap-first Thread-confinement design](heap-first-thread-confinement-design.md)
and the standing project instructions. Ordinary application state belongs in
CR5 Heap. Cooperating instances in one Thread share a trust domain; reservations
are placement, not adversarial isolation. Observation is an independently bound
output effect, not a resident RW application progress object.

Preserve portable originals, localized derivatives, destination bindings and
execution evidence as separate identities. No new ISA/RTL, manual GT insertion,
silent artifact substitution or diagnostic-driven application DATA extension.

## Current evidence and hold

The earlier normal packaging attempt produced a complete portable Requester,
but did not produce a fully bound executable image. Unresolved dependencies and
the larger allocation blocked continuation. Packaging evidence is not execution
or portability evidence; the earlier diagnostic remains historical.

Task #4147 (Test the frozen LUMP with independent later binding on another FPGA)
is held for the affected DATA-dependent trial. Task #4148 (Fetch and execute one
complete portable LUMP lazily) and Task #4149 (Make exactly one further executable
Lazy with visible evidence) remain later stages, not authorization to bypass
that hold.

Their already accepted task descriptions and dependencies have not been
rewritten. This work plan records the changed direction and prerequisite gates;
the old frozen Requester must not be silently replaced within its task.
Adopting a new baseline for those trials requires explicit review of the exact
replacement inputs and revised scope before resuming them. A blocked physical
trial is not completed by documentation or by an offline result.

## Review stages

| Stage | Bounded deliverable | What it establishes | Stop and review |
|---|---|---|---|
| 1 — proposed next | One newly authored Counter compiled and saved normally in an isolated test library; inspectable IDE evidence | Ordinary packaging can retain symbolic heap requirements and exact portable identity, or identifies its first blocker | Source, API, schema, word/byte breakdown, hashes and unresolved dependencies; no execution claim |
| 2 — later | One explicit Thread design with two cooperating instances of that exact saved Counter and separately selected helper/output dependencies | Normal reservation, initialization planning, placement and local binding work together | Both reservations, original versus derivative bytes, all bindings and complete memory map; initialization and scheduler assumptions explicit |
| 3 — later | Bounded exact-byte offline execution of the reviewed design | Left returns 1 then 2, Right returns 1, helper returns normally; state persists for the defined session | Ordered output, status, faults and interruptions; no host-emulated counter substitute |
| 4 — later | Freeze accepted artifacts; independently prepare a later destination and execute on a distinct identified FPGA | Bounded portability through changed placement and independently generated bindings at a later time | Both identities/layouts/binding times and independent physical results; separate operational approvals |
| 5 — later | Change exactly one executable from resident to Lazy | Complete portable-artifact fetch, destination binding and original CALL resumption | Request/transfer/validation/binding/execution, repeat call, continued progress, fault/reset and telemetry coverage |
| 6 — later | Make one further eligible executable Lazy | One additional measured reduction in residency | Resident inventory, reason for each remaining resident, bytes saved and bounded regression evidence |

Stages 2–6 describe sequencing, not newly approved implementation tasks.
Create or revise their executable scopes after reviewing the preceding result.
Do not bundle all stages into the next task. Unrelated stateless Lazy work is
not architecturally frozen, but still needs its own approval and evidence.

## Next step: one portable Counter

**Proposed Task #4150 — Package one heap-first Counter for IDE review.**
This is the only newly proposed implementation task; work has not started.

Use a new abstraction identity, never overwrite the historical Requester.
The owner-selected Counter dot-name is `heap.counter`: `heap` resolves at
runtime to the active Thread's CR5 context, not a globally fixed data object.
Preparation may localize offsets within that context; it must not freeze the
portable abstraction to a particular Thread, address or GT. Verify this exact
contextual naming through the ordinary compiler/API/IDE path, and report any
unsupported mechanism rather than substituting a global name. Multiple instances
in one Thread still require explicit instance selection.

Specify one named scalar heap state initialized to zero for a fresh session,
an Advance method returning the next value, and the reviewed helper call
contract. Preserve DR1 for status and DR2 for the returned scalar under the
bounded diagnostic ABI.

Compile and save through the ordinary trusted path in an isolated test library.
Keep destination references and heap relocations unresolved in the portable
original. Do not populate a live Namespace, bind a Thread, initialize RAM,
execute code, or introduce a resident DATA object.

Expose a read-only review in the existing IDE evidence workflow: exact source,
declared API, named heap schema, artifact hash, binary size and component
breakdown, plus explicitly unbound dependencies. The source/API/padding/C-list
costs must explain the saved size; do not compare a full portable artifact with
a stripped historical payload as if they were the same format.

If the normal path cannot represent or preserve the contract, retain the first
exact diagnostic and stop. Do not expand this task into compiler architecture,
instance binding, a new output service, or runtime repair.

## Limits and future acceptance

- The output provider's exact implementation, bounded readiness policy,
  framing, failure status, delivery ordering and loss reporting must be reviewed
  before any execution; its E-only application interface does not remove its
  private transport requirements.
- Stage 2 must define ownership, session lifetime, initialization-once rules,
  teardown/reuse and layout exhaustion, and inspect scheduler/re-entry behavior.
- Same-Thread neighbor access is not an expected security denial. Actual
  capability-boundary negative tests and cross-Thread qualification are separate.
- Later destination preparation begins fresh state; it does not prove live-state
  migration. No finite trial proves universal time/space virtualization.
- Free-running qualification needs bounded, session-correlated evidence of
  continuing work, faults and resets. Silence, incomplete telemetry, or a single
  returned call cannot prove uninterrupted fail-safe operation.
- No physical image replacement, START, FPGA flashing, publication, live
  rebinding or residency change is authorized by this planning update.
