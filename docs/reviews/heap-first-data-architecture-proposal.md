# Proposal: Heap-first data for a functional Church Machine

**Status:** Proposed for architectural review; not an implementation approval.  
**Date:** 2026-12-06  
**Scope:** Ordinary application data, its ownership, and the next bounded design step.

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

This is a choice of programming and ownership model. It is not a claim that
physical RAM can disappear, that all existing Church Machine execution is
pure, or that current implementations already enforce the proposed contract.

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

The state transition is explicit. The next computation receives the next
state, rather than discovering an unexplained change in a global variable.
This notation is explanatory, not a proposed CLOOMC syntax or calling ABI.

An implementation can use RAM, allocation, caches, and possibly private
in-place updates. Those mechanisms preserve the functional interpretation
only when their observable behavior matches the agreed value semantics.
Private mutation is not automatically safe: ownership, aliases, lifetime,
and exposure to other computations must be accounted for.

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

| Concern | Effect of a standalone shared RW object |
|---|---|
| Hidden inputs | A result depends on the object's current contents, not just the function's explicit inputs. |
| Hidden outputs | A call can change what a later call observes without returning that change as a value. |
| Ordering | Different access interleavings can produce different results. |
| Lifetime | State can outlive the computation that created or last used it, requiring a separate retention and reset policy. |
| Authority | Each additional RW reference expands the set of computations that can affect that state. |
| Testing | A repeatable test must establish prior contents and account for every writer. |
| Portability | A destination must reconstruct storage identity, contents, lifetime, and sharing relationships as well as executable bindings. |

Capability checks remain important. The objection is not that RW capabilities
are inherently invalid, but that a capability to shared storage should not
substitute for an explicit application data model.

For a fail-safe machine, reducing hidden state also reduces the assumptions
needed to explain a result or investigate a fault. This is an engineering
argument, not a proof of fault freedom.

## 4. Proposed Church Machine interpretation

### Ordinary values and working state

The CR5 Heap is the place for ordinary application data. Heap contents must
have an explicitly identified owner and lifetime. A Thread's physical heap
and an abstraction instance's logical state must not be treated as
interchangeable without a defined relationship.

Data schema and initial values may be described by the portable abstraction.
Concrete heap reservations belong to the reviewed destination context.
Where the existing named-instance mechanism applies, preserve its separation:
source declares schema and initial values; reviewed Thread layouts supply
disjoint instance reservations; private destination copies carry localization.

That existing mechanism is a starting point for review, not evidence that all
CALL, instance, suspension, or migration semantics are already settled.

### Composition and access

Calling an abstraction must not silently give it another instance's heap.
The contract must explain which data context is used on entry and what is
restored on return. This proposal does not introduce new CALL semantics,
implicit CR5 switching, an extra register, or new machine authority.

Cross-Thread communication must be an explicit abstraction with specified
value-transfer, ownership, and waiting behavior. It must not be implemented
by assuming that two CR5 contexts refer to one shared variable.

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

Observation should not force the application to maintain shared writable
instrumentation. For example, a bounded initial test can return its progress
as an ordinary result. A later concurrent test may require separately
reviewed event or message semantics.

Replacing the old counter with heap-based data changes the source and its
contract. It therefore produces a **new artifact identity**. Preserve the old
diagnostic and frozen Requester as historical evidence; do not describe a
redesigned artifact as execution of those unchanged bytes.

Neither the second-FPGA experiment nor additional Lazy conversions should
proceed on the assumption that this issue has already been resolved.

## 6. Proposed first step: one heap-owned value, on paper

**First resolve one single-Thread, single-instance state-transition example.
Do not implement a general data system or modify the diagnostic yet.**

Use an abstract counter only because its transitions are easy to inspect:

```text
Advance(0) -> (result 1, nextState 1)
Advance(1) -> (result 2, nextState 2)
Advance(2) -> (result 3, nextState 3)
```

The computation receives a value and produces a value. The example's driver
explicitly carries `nextState` into the next application. There is no separate
`test.Progress` object and no application RW GT for a shared counter.

Before any implementation, write and approve a short ownership table:

| Question | Required first-step decision |
|---|---|
| Who owns the state? | Identify the abstraction instance and its relationship to the chosen Thread heap. |
| What does CR5 authorize? | Specify the accessible region and how access is bounded; do not infer that the whole heap belongs to every callee. |
| How is the value passed and returned? | Choose existing supported mechanisms, or explicitly identify an unresolved ABI question. |
| What happens across CALL/RETURN? | Specify the data context seen by caller and callee, including restoration and alias restrictions. |
| When is it initialized and released? | Define initial entry, subsequent application, completion, and cleanup without an implicit reset on every bind or read. |
| What can an observer see? | Define the ordinary result and bounded evidence, without a shared application-state write grant. |

Do not assign concrete offsets or invent instruction behavior to fill a gap
in this table. If current mechanisms cannot implement the agreed example,
report the exact missing mechanism for separate review.

### Completion of this first step

The first step is complete when the ownership table and three transitions
can be explained without an independent RW data object, hidden shared state,
or an unspecified data-context change. Record remaining questions explicitly.
No compiler, binding, or physical execution result is claimed by this review.

Only after approval should we propose a small offline implementation:

1. One exact saved abstraction and one explicitly prepared instance.
2. Three bounded applications with inspectable inputs and results.
3. Evidence that heap accesses stay within the reviewed ownership boundary.
4. A later, separate second-instance check for unintended state interference.

Keep progress counters shared by concurrent Threads, queues, migration,
crash persistence, networking, and broad allocator design out of this first
experiment.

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

Approve or revise the **heap-first direction and paper ownership example**.
This proposal is not permission to:

- add resident application DATA entries to the Namespace;
- rewrite saved LUMPs or historical diagnostic images;
- invent aliases, grant capabilities, or share heaps implicitly;
- change ISA/RTL, flash an FPGA, replace an image, or START execution;
- claim functional purity, fail-safe behavior, or universal portability as proven.

The immediate result should be a precise agreement about data, followed by
one separately approved and reviewable implementation—not a broad rebuild.

## References and status of claims

- [CLOOMC foundation](../cloomc-foundation.md), “Lambda Calculus Foundation”:
  project architectural motivation, not proof of implementation purity.
- The owner's heap-first clarification: ordinary application data belongs in
  CR5 Heap, rather than independent resident RW data objects.
- Retained portable Requester trial: demonstrates the diagnostic's packaging
  and destination-binding problems, not completed portable execution.

This document proposes semantics and review boundaries. Implementation and
hardware claims require their own exact, retained evidence.
