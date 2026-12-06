# Proposal: Heap-first data for a functional Church Machine

> **Historical proposal.** The confinement decision and implementation
> specification are superseded by the
> [final Thread-confinement design](heap-first-thread-confinement-design.md).
> Retained here as the record reviewed before that decision.

**Status:** Revised after review; not an implementation approval.

**Date:** 2026-12-06

**Scope:** Ordinary application data, its ownership, and the next bounded design step.

**Accepted direction:** Heap-first application data and withdrawal of the
proposed resident DATA extension.

**Still proposed:** The private-state example, its confinement contract, and
the observation interface. Permission to revise this document does not
ratify those mechanisms.

## 1. Recommendation

Use the Lambda Calculus foundation to guide the Church Machine's programming
model all the way down:

> Compute with explicit inputs and results. Keep ordinary application data in
> the Heap accessed through CR5, under an explicit instance and lifetime
> contract. Do not make independently addressable resident shared RW data
> objects the default way to express application state.

Withdraw the proposed addition of ordinary resident DATA members to the
Namespace merely to reproduce the diagnostic's `test.Progress` counter.
That test should follow the architecture, not establish an exception to it.

The revised justification is **confinement**: one identified owner and a
reviewed method-entry path for accessing its state, rather than independently
distributable RW references to application cells.

This is a proposed ownership and access contract, not an established property
of current CR5 use. Physical RAM remains necessary. Private mutable state is
not pure computation, and current mechanisms do not yet establish every
instance boundary this document requests.

## 2. The argument from Lambda Calculus

In pure Lambda Calculus, computation proceeds through expressions, application,
and substitution. There is no primitive operation that changes a shared
variable in place. A function's meaning does not depend on an independently
mutable memory cell that another computation might alter.

This supports **referential transparency**: an expression can be replaced by
its value without changing the program's observable behavior. Reasoning about
a composition can therefore begin with the meanings of its parts rather than
every possible interleaving of their accesses to shared storage.

A stateful problem can still be described functionally:

```text
Step(input, state) -> (output, nextState)
```

This notation makes the state transition explicit in the **specification**.
It does not determine where the bits live or who holds them between calls.
For the example below, the instance retains its state internally; the caller
does not receive a plain state value to modify or replay. This notation is
not a proposed CLOOMC syntax or calling ABI.

Three designs must not be conflated:

| Design | State between applications | What it would establish |
|---|---|---|
| A. Threaded value | Held by the driver and passed as an ordinary value | Argument/result conventions; not necessarily heap use or encapsulation. |
| B. Encapsulated cell | Retained and updated inside the instance's heap reservation | Ownership, lifetime and access confinement, if enforced; not purity. |
| C. Immutable heap values | New values allocated in the heap for successive states | Value semantics plus allocation and reclamation obligations. |

**This revision proposes B for the paper example.** It does not implement C
or claim that B is equivalent to pure Lambda Calculus. A closure and its
environment offer a useful ownership analogy, but in-place mutation of that
environment is outside the pure calculus.

A pure state-transition specification can describe an encapsulated mutable
object. Its implementation still needs an explicit effect and ownership model;
calling the specification functional does not make the whole object pure.

**Capability-controlled effects are not the same as purity.** An RW capability
can limit who may change a cell, but a function reading that cell can still
depend on hidden mutable state. Likewise, moving the same shared mutable
cell behind CR5 would not, by itself, make the computation functional.

## 3. Why not encourage resident shared application data?

Here, “resident shared data” means an independently named application-state
object, reachable through its own RW GT and potentially retained between
otherwise separate computations. It does not mean every byte physically
present in RAM.

Making these objects the convenient default introduces several problems:

| Concern | Standalone shared RW object | Proposed encapsulated heap cell |
|---|---|---|
| Hidden inputs | Results depend on independently changeable contents. | Remains stateful: results depend on the instance's prior state. That state must appear in the method specification. |
| Hidden outputs | Writes change what other users later observe. | Remains mutable: calls affect subsequent calls, but only through the intended instance interface if confinement holds. |
| Ordering | Several writers can interleave. | One sequential owner narrows concurrency; call ordering, callbacks and re-entry still require rules. |
| Lifetime | A separate object needs retention and reset policies. | Bound to an explicit instance lifetime, but release and exhaustion remain obligations. |
| Authority | An independent RW GT can be distributed. | Removes that independent application-cell GT; inherited heap authority still needs confinement. |
| Testing | Prior contents and every writer must be accounted for. | A known instance and entry sequence narrow the problem; initialization and denied accesses still need testing. |
| Portability | Storage identity, contents, sharing and lifetime must be reconstructed. | Fresh instances can use reviewed destination heap reservations; moving a live instance still requires its state and lifetime contract. |

This table is architectural analysis, not a measured result. Neither one
Thread nor the absence of an independent data GT proves non-interference.
Threading a plain value can remove callee-hidden state, but moves custody,
replay, lifetime and transfer responsibilities to the caller.

Capability checks remain important. The objection is not that RW capabilities
are inherently invalid, but that a capability to shared storage should not
substitute for an explicit application data model.

For a fail-safe machine, confining state and making transitions explicit can
reduce the assumptions needed to explain a result or investigate a fault.
That is the argument here, not a claim to have eliminated mutable state or
proved fault freedom.

## 4. Proposed Church Machine interpretation

### Ordinary values and working state

The CR5 Heap is the place for ordinary application data. It is physically a
zone of a Thread. Heap contents must have an explicitly identified logical
owner and lifetime; the Thread's entire heap is not synonymous with one
abstraction instance.

**Local instance, for this proposal:** one explicitly named state context of
an exact saved abstraction, reserved within a specified Thread context.

Several named instances of the same abstraction may occupy disjoint
reservations in one Thread. Thus an abstraction/Thread pair alone does not
identify every instance. This is a local working definition, not a new
global instance-identity scheme or a claim of runtime isolation.

Data schema and initial values may be described by the portable abstraction.
Concrete heap reservations belong to the reviewed destination context.
Where the existing named-instance mechanism applies, preserve its separation:
source declares schema and initial values; reviewed Thread layouts supply
disjoint instance reservations; private destination copies carry localization.

The existing mechanism is defined operationally in
[named tuple instances](../../server/named_tuples.py), particularly
`validate_instances`, `reserve`, and `localize`. It validates exact artifact
associations and reservations, then localizes declared accesses into
CR5-relative instruction offsets in a private derivative.

**Disjoint reservations are a placement property, not per-instance runtime
bounds.** That mechanism does not by itself select a narrower CR5 at entry
or stop another instruction with the same broad CR5 from addressing a
neighboring reservation.

### Composition and access

The desired contract is that an instance's state is reachable only through
its reviewed methods. It must explain the authority held on entry, during a
nested call, and after return.

The current [ISA reference](../isa_reference.md) states that CALL/RETURN
leave CR5 descriptor words unchanged. The inspected
[hardware CALL path](../../hardware/call.py) and
[simulator](../../simulator/simulator.js) do not install an instance-private
CR5 on ordinary CALL. M-bit boundary changes do not create such a boundary.

Consequently, the combination of unchanged CR5, adversarial same-Thread
callees, and machine-enforced per-instance isolation is **not established**.
Compiler-selected offsets alone are not capability enforcement. This
document neither resolves that gap by convention nor authorizes new CALL
semantics, implicit CR5 switching, an extra register, or new authority.

The documented TPERM attenuation reduces GT permission bits, not the heap
subrange of that identity. A supported reduced-bounds heap derivation has
not been established by this review. If such a mechanism is proposed as
the answer, its exact operation and runtime checks must be identified.

Cross-Thread communication must be an explicit abstraction with specified
value-transfer, ownership, and waiting behavior. It must not be implemented
by assuming that two CR5 contexts refer to one shared variable.

Ordinary entries from different Threads carry their respective Thread heap
contexts; entering the same executable does not itself select shared
instance state. Any exceptional sharing must be explicit, not inferred.

### Shared services

Heap-first confines shared mutation; it does not prove that all system
services are stateless. A service may have its own owning Thread, reached
through a reviewed communication interface. If an implementation instead
requires a shared mutable queue or mailbox, that is a separate exception
requiring an explicitly identified owner, access paths, lifetime and
architectural sign-off. Such storage is not automatically necessary for
every communication mechanism.

This proposal grants no abstraction permission to create those exceptions.
SecurityRegulator ownership was suggested in review; it is not a ratified
rule or an assignment made by this document.

### Effects and architectural storage

I/O, protected Thread context, Namespace structures, and compiler/runtime
implementation storage are separate concerns. This proposal does not remove
their existing capabilities or classify a device register as ordinary pure
application data. Any changes to those interfaces require their own review.

“Heap-first” also does not mean “every value is temporary.” Longer-lived
logical state needs an explicit representation and ownership contract, not
an accidental lifetime created by leaving a writable Namespace object behind.
Persistence and task migration remain separate design questions.

## 5. Consequence for the current diagnostic

The diagnostic's `test.Progress` is a standalone two-word RAM object, referenced
through an independent RW GT. It was a convenient observation mechanism, but
it is not the model this proposal recommends promoting into the IDE.

A replacement test should distinguish:

- the application's own values and state;
- the observer's evidence that execution occurred;
- any genuine communication between application tasks.

Observation should not force the application to maintain shared readable
and writable instrumentation. A returned result alone is insufficient:
a faulting or hanging computation may never return.

**Proposed observation interface:** an output-only event sink, preferably a
reviewed device interface with application W permission and no application
R permission. The diagnostic emits bounded stage records during execution;
the observer retains them outside the application's state. No application
readback or read-modify-write progress cell is introduced.

This is an effect, not pure computation, and no new device GT is granted by
this proposal. Its availability, ordering, backpressure, overflow, delivery
loss and fault behavior need review. Write-only access does not by itself
make the sink nonblocking or unable to influence execution.

Retained events can show progress up to the last delivered record. Silence
alone cannot distinguish a hang, fault, delivery failure, or unexecuted
stage. Fault/reset evidence and observation continuity must remain separate;
incomplete delivery must not be reported as complete execution evidence.

Replacing the old counter with heap-based data changes the source and its
contract. It therefore produces a **new artifact identity**. Preserve the old
diagnostic and frozen Requester as historical evidence; do not describe a
redesigned artifact as execution of those unchanged bytes.

Hold revisions and trials that carry the disputed resident application DATA
objects or depend on `test.Progress`. The current Requester-based
second-FPGA trial falls within that hold. This is not a blanket hold on Lazy
conversion: an independently scoped conversion with no affected application
data may proceed under its own approvals and evidence requirements. This
review has not established which queued conversions meet that condition.

## 6. Proposed first step: private heap state and confinement, on paper

**Review two named instances in one Thread and one nested CALL to a second
abstraction before proposing implementation.** The example uses Reading B:
state remains in each instance's heap reservation between applications.
It does not use caller-carried state or allocate a fresh immutable value
on every application.

Use two named instances of the same counter abstraction, `Counter.Left`
and `Counter.Right`, plus a helper abstraction. These are paper labels,
not newly declared or authorized canonical objects. Each counter starts
at zero in its own proposed reservation.

```text
Enter Left.Advance:
    Left state: 0 -> 1
    CALL Helper.Check with ordinary argument 1; receive ordinary result 1
    return result 1

Enter Left.Advance again:
    Left state: 1 -> 2
    return result 2

Enter Right.Advance:
    Right state: 0 -> 1
    return result 1

Expected retained state: Left = 2; Right = 1
```

Each method's specification exposes its state transition for reasoning.
The application caller sees ordinary results, not the private state value
or a separate RW capability with which to reset or replay that state.
How an existing entry path selects the intended instance is part of the
paper obligation, not an assumed supported instruction.

The sequence is a **desired result**, not evidence that the current machine
enforces it. Add the following negative cases to the same paper review:

| Attempt | Required confinement outcome |
|---|---|
| Left directly reads or writes Right's reservation | Denied by an identified enforcement mechanism, not merely absent from generated source. |
| Helper uses inherited CR5 to read or write either counter's reservation | Denied under the proposed private-state contract; broad Thread bounds alone are insufficient. |
| Application caller attempts to replace the counter's retained state | No plain state argument or independent data GT permits the change; any remaining CR5 access must also be addressed. |
| Re-entry occurs while an operation is incomplete | Explicitly allowed with defined semantics or prevented by an identified mechanism; no assumed sequentiality argument. |

Before implementation, complete an ownership and lifecycle table:

| Question | Required paper decision |
|---|---|
| Identity and owner | Exact abstraction, named local instance, owning Thread context, and reviewed reservation. |
| Entry and return | Actual data authority before entry, inside each counter, inside Helper, and after RETURN; distinguish descriptor preservation from context restoration. |
| Access enforcement | The check that would reject each negative case, and whether it exists today. |
| Initialization | Who initializes once and when; binding, inspection and repeated method entry must not silently reset live state. |
| Lifetime and release | Whether state can be released before Thread completion; if not, say it remains reserved. Do not assume reclamation. |
| Exhaustion | Required behavior when allocation or stack/heap space is exhausted. Choose an existing defined failure path or leave an explicit blocker; no silent growth, overlap or invented retry. |
| Interrupted operation | State and observable results after a fault or interruption; do not imply rollback or atomicity without a mechanism. |
| Observation | Stage records and final results, with explicit sink and delivery-failure semantics. |

Do not assign concrete offsets, derive a capability by assumption, or invent
instruction behavior to complete this table.

### Completion and permitted stopping outcome

The paper step must produce the two-instance transitions, nested-call
authority table, negative cases, lifecycle decisions and observation
requirements. Each claim must be marked as supported by a named mechanism,
proposed, or unresolved.

It may legitimately conclude **blocked: no established same-Thread
instance-confinement mechanism**. That completes the investigation, not
acceptance of the confinement claim. A positive paper decision requires
an identified mechanism for the required denials; disjoint layout or
well-behaved example code is insufficient.

Only after review should an implementation or a narrowly scoped mechanism
proposal be authorized. Any later offline implementation must include both
instances and the nested-call negative cases from the start, not defer
non-interference until after a successful counter demonstration.

Cross-Thread shared counters, queue implementation, migration, crash
persistence, networking and broad allocator redesign remain outside this
first step. Listing lifetime and exhaustion obligations does not authorize
implementing those broader systems.

## 7. Relationship to virtualization of time and space

The intended separation is:

```text
Portable meaning: code + declared data schema + explicit inputs and results
Destination realization: reviewed heap placement + local capability bindings
Observed execution: results tied to the exact artifact and destination context
```

Heap-first data can reduce dependence on separately provisioned global state.
It does not itself prove location independence or execution at a later time.
Those claims still require preservation of meaning, identity, initialization,
lifetime, and observable results at independently prepared destinations.

The eventual portability trial must freeze the architecture-correct artifact,
bind it independently later, and observe execution on a distinct identified
FPGA. An offline heap example, or two Namespaces on one FPGA, cannot substitute
for that evidence.

## 8. Requested decision and limits

Approve or revise the **private-state paper example and confinement contract**.
The direction and withdrawal of resident DATA support have been accepted;
the immediate remaining decision concerns the proposed private-state
example and its enforcement questions.
This proposal is not permission to:

- add resident application DATA entries to the Namespace;
- rewrite saved LUMPs or historical diagnostic images;
- invent aliases, grant capabilities, or share heaps implicitly;
- change ISA/RTL, flash an FPGA, replace an image, or START execution;
- claim functional purity, fail-safe behavior, or universal portability as proven.

The immediate result should be a precise agreement or an exact architectural
blocker, followed only by separately approved work—not a broad rebuild.

## References and status of claims

- [CLOOMC foundation](../cloomc-foundation.md), “Lambda Calculus Foundation”:
  project architectural motivation, not proof of implementation purity.
- [ISA reference](../isa_reference.md), capability registers, CALL/RETURN
  and TPERM attenuation: current documented descriptor and permission rules.
  Unrelated historical wording in that document is not adopted here.
- [Named tuple instances](../../server/named_tuples.py),
  `validate_instances`, `reserve`, and `localize`: exact-source reservation
  checks and destination instruction localization, not per-instance
  hardware bounds.
- [Thread tuple layout resolution](../../server/thread_tuple_binding.py):
  selected Thread reservations and geometry, not a new entry mechanism.
- [Hardware CALL](../../hardware/call.py) and
  [simulator](../../simulator/simulator.js): inspected implementation paths;
  no new execution or physical evidence was collected for this revision.
- The owner's heap-first clarification and review of 2026-12-06: accepted
  direction, distinction between value passing and private mutation, and
  requested paper non-interference and observation checks.
- Retained portable Requester trial: demonstrates the diagnostic's packaging
  and destination-binding problems, not completed portable execution.

| Claim | Status in this revision |
|---|---|
| Heap-first direction; no diagnostic-driven resident DATA extension | Accepted direction. |
| Private mutable state is not pure Lambda Calculus storage | Semantic distinction, not an execution result. |
| Ordinary CALL/RETURN do not select a narrower instance CR5 | Current documented behavior and inspected source paths. |
| Named reservations localize accesses but do not themselves supply per-instance runtime fences | Source-level finding. |
| Reduced-bounds heap derivation solves the entry problem | Not established; must not be assumed. |
| Encapsulated cell, two-instance example and output-only event sink | Proposed; not implementation approval. |
| All required cross-instance accesses are denied | Unproven; the paper step must identify enforcement or report a blocker. |
| Shared-service owner or SecurityRegulator responsibility | Unassigned; requires separate architectural agreement. |
| Unaffected queued Lazy conversions exist | Not checked against the queue; no blanket freeze or automatic clearance. |

This document separates accepted direction, proposed semantics, inspected
mechanisms and unresolved claims. Implementation and hardware qualification
require their own exact, retained evidence.
