# Final design direction: heap-first data with Thread confinement

**Date:** 2026-12-06

**Status:** Owner-adopted standing direction for all VST/VTS design tasks and
implementation artifacts; includes a bounded first implementation specification.
No implementation or hardware acceptance is claimed.

**Decision:** Adopt **Option A: the Thread is the confinement unit** across
VST/VTS design and implementation, including the first heap-first diagnostic.

**Scope adoption:** On 2026-12-06 the owner directed that this apply to all
VST/VTS design tasks and implementation artifacts. The standing project
instructions carry that requirement. The counter example, selected diagnostic
ABI and bounded test sequence below are the first concrete slice, not universal
APIs or compulsory examples for every application.

This document supersedes the unresolved choice of confinement boundary in the
[earlier proposal](heap-first-data-architecture-proposal.md). It does not
authorize changes to saved artifacts, live bindings, the ISA, RTL, or hardware.

## 1. The decision and its limit

Ordinary application state belongs in the Heap accessed through CR5, within
an explicitly selected Thread context. Do not introduce independently resident
application DATA objects merely to store the diagnostic's progress.

**All abstractions executing within that Thread share its heap trust domain.**
Named instances within it receive reviewed, disjoint reservations, but these
are not machine-enforced security boundaries between those instances.

Therefore:

- Mutually cooperating instances may share a Thread.
- Mutually distrusting application components require separately provisioned
  Thread contexts with appropriate capability isolation. Giving them different
  Thread names is not sufficient; their actual authority must be checked.
- Ordinary CALL/RETURN do not select or restore a narrower instance CR5.
- No independent per-instance RW data GT is added by this design.
- No new CALL, RETURN, CHANGE, instruction encoding, or runtime instance
  selector is introduced.

The present finding is **blocked: no established same-Thread instance-
confinement mechanism** under the inspected mechanisms. This is not another
paper experiment to repeat. Option A accepts that limit rather than claiming
to have solved it.

Thread confinement here concerns ordinary heap access under the reviewed
capability configuration. It is not an absolute claim that state cannot
leave a Thread: code can return values, emit I/O, or use explicitly granted
communication authority. Other capabilities, privileged services and
configuration errors must remain within the security analysis.

## 2. Why this direction, rather than the alternatives?

| Boundary | Decision | Reason |
|---|---|---|
| A. Thread-scoped CR5 Heap; instances share one trust domain | Standing VST/VTS direction | Fits the inspected entry behavior and the heap-first direction without new ISA/RTL or independent application-data GTs. |
| B. Instance-private data object reached through its capability list | Not selected | A non-exported GT could provide a different encapsulation design; it is not inherently shared just because it is a GT. But it reintroduces per-instance objects, provisioning and lifetime obligations. Its precise privacy and non-export conditions have not been qualified here. |
| C. Instance-bounded CR5 installed on entry and restored on return | Deferred | Requires a concrete authority, bounds, restoration and CHANGE design and potentially ISA/RTL changes. It is not an existing property to assume. |

Option B is not rejected as an invalid capability technique. It is rejected
as the default VST/VTS implementation direction. Open B or C
only for a concrete requirement for mutually distrusting instances inside
one Thread, under a separate proposal.

SecurityRegulator is not assigned ownership of application state or shared
storage by this decision.

## 3. Lambda Calculus: specification, not a storage claim

Use:

```text
Step(input, previousState) -> (output, nextState)
```

to specify a method's transition. For the chosen representation, state remains
in a named instance's heap reservation between method applications and may be
updated there. The caller receives the declared result, not a state value
that it must carry back into the next invocation.

This is mutable state with Thread-level confinement. It is **not pure Lambda
Calculus storage**, nor does CR5 placement alone make it referentially
transparent. The benefit is a smaller, explicit ownership domain without
independent application-cell GTs.

Inside the Thread, a method-only state interface is a programming convention
for cooperating components, not an adversarial isolation guarantee.
Invocation order, callbacks and re-entry can still change behavior.

## 4. Concrete instance and artifact model

### State identity

**Owner clarification:** The Counter's dot-name is `heap.counter`.
Here `heap` denotes the active Thread's CR5 Heap context, resolved at runtime;
it is not a globally fixed Namespace, RAM address or separately granted RW
data object. Preserve that contextual meaning in source, API and IDE labels.
Do not silently replace the requested name with a fixed global Counter name.

Distinguish runtime context from destination preparation: preparation may
resolve a scalar access to a reviewed CR5-relative offset, but the access
uses the actual Thread CR5 context at execution. This does not require a
runtime string-name lookup, a new GT, or CR5 switching on ordinary CALL/RETURN.
Support for this exact contextual dot-name in the normal compiler/API/IDE path
must be verified, not assumed. If that path only accepts globally owned
dot-names, report the mismatch rather than reinterpret `heap` as a global owner.

A local instance is an explicitly named state context of an exact saved
abstraction, reserved within one specified Thread context and reviewed layout.
Multiple local instances of the same abstraction may exist in one Thread.
An abstraction/Thread pair alone does not distinguish them.

The reference `heap.counter` alone does not distinguish two counter instances
inside the same Thread. The Left/Right instance selections below remain
explicit and must not be inferred by changing CR5 or by name alone.

### Existing localization mechanism

[Named tuple localization](../../server/named_tuples.py) validates an exact
saved artifact/schema and instance reservation, then emits a **private
destination-local code derivative** whose declared tuple accesses use
concrete CR5-relative offsets. It also returns an initialization plan.
That function does not itself write running memory.

For two instances with different offsets, use two independently identified
localized derivatives of the same portable saved abstraction:

```text
one immutable portable Counter artifact
    -> Left derivative: tuple accesses localized to Left's reservation
    -> Right derivative: tuple accesses localized to Right's reservation
```

The diagnostic must explicitly select the derivative it calls. Selecting a
code copy selects the statically localized accesses; it does **not** narrow
CR5 or prevent that code from addressing other parts of the Thread heap.
Where concrete offsets differ, the localized instruction bytes differ.

The existing localizer establishes how to produce those derivatives. It does
not by itself prove that the complete normal IDE path can place, bind, select
and prepare both copies together. That integration must be verified before
execution. If unsupported, report the exact gap; do not substitute a
host-managed dispatch table, hand-inserted GTs or a new implicit entry rule.

### Evidence identities

Retain separately:

1. Exact saved portable filename, full binary hash, schema and source identity.
2. Named instance and exact destination Thread/layout identity.
3. Reservation, initialization plan, binding time and binding receipt.
4. Localized derivative hash, exact words and normal destination capabilities.
5. Prepared image hash and, later, the actual execution/observation identity.

Both derivatives must identify the same portable original. Do not give
modified bytes the original's binary hash or imply that localization
recompiled the source. Different local derivatives are not different
portable source artifacts.

This does not authorize copying original-machine bindings into a destination.

## 5. First implementation slice

Use **one Thread, two cooperating counter instances, and one cooperating
helper abstraction**. Paper labels below do not create canonical identities,
Namespace entries or grants.

### State and lifetime

- `Counter.Left` and `Counter.Right` each reserve one ordinary scalar word.
- A fresh, explicitly prepared test session initializes both to zero once.
- Reserve the words for that session's Thread lifetime. No dynamic allocation,
  early release, free list or reclamation algorithm is introduced.
- Bind, inspect and ordinary method entry do not reset live values.
- Fresh-session preparation is explicit and distinct from continuing a
  suspended or already running session.
- Teardown, clearing and safe reuse must follow an identified Thread lifecycle
  mechanism; they are not inferred from removing a UI row.
- Reject a proposed layout that lacks sufficient supported space before
  publishing the candidate. Preserve the draft and report the reason.
- Runtime bounds or stack/heap violations use the existing applicable fault
  path. Do not add silent growth, relocation, rollback, repair or retry.
- Use small fixed values, avoiding integer overflow in this bounded slice.
  A general counter API must separately define arithmetic limits.

### Entry and sequence

```text
Enter Left.Advance
    Left: 0 -> 1
    CALL Helper.Check(ordinary value 1), receive ordinary value 1
    return result 1

Enter Left.Advance again
    Left: 1 -> 2
    return result 2

Enter Right.Advance
    Right: 0 -> 1
    return result 1

Expected state after the sequence: Left = 2; Right = 1
```

For this slice, choose the ordinary register ABI explicitly:

| Method | Input | Output |
|---|---|---|
| Counter `Advance` | No caller-supplied state | DR2 = new counter value; DR1 = 0 on success. |
| Helper `Check` | DR2 = scalar to check | DR2 = unchanged scalar; DR1 = 0 on success. |
| Observation `Emit` | DR2 = stage identifier; DR3 = scalar value | DR1 = 0 on accepted completion, nonzero on a defined service failure. |

These are method conventions, not ISA changes. Declare them in the saved
APIs and verify normal CALL/RETURN result preservation. The driver copies
an `Advance` result into the observation arguments explicitly; no hidden
result register is invented. Do not overwrite API status with the counter
value or infer delivery from DR1 alone.

Helper has no instance state in this slice and receives an ordinary scalar.
It still inherits the same Thread CR5 on CALL. RETURN preserves that
descriptor; there is no hidden restoration of a different private heap.

### Re-entry

The initial call graph contains only the explicit calls above, no callbacks
and no program-requested yields during an unfinished counter method. This
is a bounded test profile, not a runtime lock or an architectural prohibition
on re-entry.

Before execution, inspect the selected scheduler/interrupt profile for any
possible re-entry. If re-entry is possible, either review its precise state
transition semantics or report a blocker. Do not silently disable interrupts
or claim that sequential ownership proves atomicity.

A fault or interruption between state update and result/event emission may
leave the updated state without a completion result. Do not infer rollback
or exactly-once completion. Mark that observation incomplete and retain the
fault evidence; no automatic replay of the operation is authorized.

## 6. Correct interpretation of the former negative cases

| Case | Expected interpretation under Option A |
|---|---|
| Left addresses Right's reservation inside the same authorized Thread heap | Not an instance-boundary fault. Such an access can be within CR5 bounds. A wrong access in generated code is a localization/programming error. |
| Helper addresses a counter reservation through inherited CR5 | Not denied merely because Helper is another abstraction. Helper belongs to the same trust domain. |
| Application caller addresses retained instance state through its Thread CR5 | Not denied merely because the methods did not return the state. No per-instance security promise is made. |
| Re-entry during an unfinished operation | Still a semantics issue requiring the explicit profile above; Option A does not solve it. |
| Access beyond the actual permitted heap descriptor extent | Requires the existing applicable runtime check and fault; test using the exact descriptor and instruction form. |

The normal sequence should demonstrate that the localized program uses the
intended disjoint words. A deliberate same-Thread neighbor-access probe, if
separately included, characterizes the shared domain; successful access must
not be mislabeled an isolation failure or secretly suppressed by a host test.

Cross-Thread isolation needs its own exact authority configuration and denial
tests. This first slice does not establish that broader property.

## 7. Output-only observation, independently bound

Replace read-modify-write `test.Progress` instrumentation with a separately
reviewed **output-only `Emit(stage, value)` software interface**. The
application may emit stage records; it has no observation read method and
must not read sink contents back as state.

Choose an E-only application reference to the emitting abstraction, not
a direct application RW UART reference. Its implementation may hold the
reviewed local transport capability needed for output and readiness checks;
it must not export that capability or accept caller-selected memory targets.
No standalone application DATA object is introduced.

This choice matters for the existing diagnostic: its native UART output
polls a status word with DREAD before DWRITE. Simply removing R from that
same GT would not implement a working write-only transport. Encapsulate
that transport behavior behind the output-only method instead of pretending
the old polling code works with W permission alone.

The provider's exact saved implementation, permitted transport registers,
bounded readiness-wait policy, failure statuses and capability cleanup on
RETURN are prerequisites to normal binding and execution. An unbounded
busy wait is not accepted for this diagnostic. A direct W-only device path
can be considered separately if independently verified; it is not the
chosen application interface. No transport GT or service is installed by
this document.

The sink is a destination dependency. A later FPGA must explicitly bind the
same declared observation interface to its approved local device. Its original
device slot, GT or physical address must not be baked into the portable LUMP.

Retained records must distinguish session start, instance entry, helper
entry/return and method completion. Tie the stream to the prepared artifact
and session outside the application; exact byte framing and sink ABI are an
implementation prerequisite, not newly defined hardware behavior here.

Specify backpressure, bounded buffering, overflow, ordering and delivery
failure before running. Missing or lost records make evidence incomplete.
Silence alone does not prove a hang or an FPGA fault. Observe actual faults
and resets separately, and never treat an output-only interface as proof
of nonblocking or lossless delivery.

If no suitable ordinary sink is available, stop at that named prerequisite.
Do not restore a shared RW application counter to make the test pass.

## 8. Build, check and acceptance boundaries

The later implementation must proceed in visible, separately reviewable units:

1. **Definition:** identify exact source, schema, Thread design, ABI and sink.
   Show the common Thread trust domain and both instance reservations.
2. **Normal packaging and preparation:** compile/save one portable abstraction;
   produce the two explicit localized derivatives through the normal instance
   path; validate code/data allocations and local capability bindings.
   Show every selected artifact and the differences in the IDE.
3. **Bounded offline execution:** execute the exact admitted bytes for the
   sequence above. Retain values, stage records, faults and unexpected
   interruptions. Verify that inspection and continuation do not reinitialize
   state or rebind capabilities.
4. **Review:** stop with either the bounded result or the first exact missing
   mechanism. Do not expand into Lazy conversion or physical operation.

These are implementation specifications, not claims that the units have
already passed. A source-only or host-emulated counter is not an acceptable
substitute for executing the selected Church Machine bytes.

Acceptance means correct placement and observed behavior for cooperating
components in the specified Thread context. It does **not** mean same-Thread
adversarial isolation, purity, arbitrary scheduler safety or universal
portability.

## 9. Portability and the affected diagnostic

Changing the historical diagnostic's DATA model changes its source/contract.
Save the redesign as a new artifact. Preserve the frozen Requester and old
image as historical evidence, with no new success claim attached to them.

Keep the hold on the current Requester-based physical trial and any conversion
that depends on the disputed resident application DATA or `test.Progress`.
Unrelated stateless conversions are not architecturally frozen, but are not
automatically authorized or qualified by this decision.

The later place/time experiment must independently prepare the same frozen
new portable artifact at a later destination, including heap reservations,
local derivative identities and observation-sink binding. Fresh initialization
is not migration of a live instance: resuming old state is a separate contract.

Execution on a distinct identified FPGA, with separate image-replacement and
START authorization and the unchanged compatible FPGA build, remains necessary
for the bounded physical portability claim. No such operation is authorized
by this document.

## 10. Decision record and evidence

| Item | Status |
|---|---|
| Heap-first ordinary application data; no diagnostic-driven resident DATA extension | Accepted architectural direction. |
| Thread confinement; shared trust inside a Thread | Owner-adopted standing direction for all VST/VTS design tasks and implementation artifacts. |
| Same-Thread instance security through current named reservations | Not provided by the inspected mechanisms. |
| CR5 unchanged across ordinary CALL/RETURN; TPERM not a heap-bounds derivation | Current documented/source-level findings, not new physical evidence. |
| Two localized derivatives from one saved abstraction | Supported by the localizer's output model; complete normal-path integration remains to be verified. |
| E-only `Emit(stage, value)` observation interface and destination binding | Selected software interface; exact provider, bounded transport behavior and binding still require verification. |
| Correct counter execution, lifecycle and observation | Not tested by this document. |
| Private-object GT or instance-bounded CALL redesign | Not selected or authorized. |
| Physical portability, adversarial isolation and fail-safe qualification | Not proven by this document. |

Implementation references:

- [Named tuple instances and localization](../../server/named_tuples.py)
- [Thread tuple layout resolution](../../server/thread_tuple_binding.py)
- [ISA reference](../isa_reference.md): CR5, CALL/RETURN and TPERM
- [Hardware CALL](../../hardware/call.py)
- [DREAD checks](../../hardware/dread.py) and
  [DWRITE checks](../../hardware/dwrite.py)
- [Simulator](../../simulator/simulator.js)

The second review's central recommendation is adopted with one qualification:
the absence of a standalone data GT removes that access path, but does not
prove that information or other granted authority cannot cross the Thread
boundary.
