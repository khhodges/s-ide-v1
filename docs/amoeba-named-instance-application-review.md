# Amoeba-Mediated Named Instance Application

**Status: approved governing design for all future releases.**

**Approval: November 18, 2026 — KJHH**

> Approved for all future releases 11/18/2026 KJHH

Approval establishes the design rules and review constraints in this document
for all future releases. It does not claim an implemented API or executable
specification. Mechanisms explicitly left undecided, particularly in §§9–10,
remain unresolved; approval does not select those mechanisms or certify an
existing implementation.

This document records the approved software organization for reusable function
abstractions, Thread-local instances, and networked exclusive access. It does
not authorize changes to the ISA, saved Namespace bindings, or hardware.
Examples are conceptual pseudocode, not accepted CLOOMC syntax.

## 1. Purpose and agreed direction

Separate reusable executable code from the persistent state of each instance:

- A function abstraction implements operations.
- Each instance has its own state LUMP and private, standard-sized C-list.
- Amoeba manages the originating Thread's named instance references and saves
  changes to instance state.
- The public function call supplies an instance **name**, not an instance GT.
  Other operation arguments still pass normally.
- The function retrieves and saves directly through Amoeba; its caller does
  not perform the save.
- Local execution follows run-to-completion (RTC).
- Networked shared state uses software `Room.door.enter` and `Room.door.exit`.
- **HardFault overrides all software rules.**

No new instruction or implicit contextual CALL behavior is required by this
organization. The exact software ABI and its implementation still need review.

## 2. Names, instances, and authority

### Taxi model and compile-time tuple environments

Amoeba is the taxi driver: it owns the computation as an execution context,
sets the software rules, and sustains each Thread's individuality. The
passengers choose the route and the functions performed within those rules.
This software ownership does not override ISA authority or HardFault.

The current design uses two tuple heaps:

- A data tuple heap on CR5.
- A tuple heap for function abstractions.

Both are resolved at compile time for this phase. Source-level names therefore
need not imply runtime string lookup or a dynamic global registry. Mutable
instance values remain runtime state; compile-time resolution does not freeze
their values or bypass machine authority checks.

The second heap's register assignment and the exact tuple layouts are not
specified by this clarification. It introduces no new ISA instruction and
does not select the previously discussed Dijkstra-flag proposal.

### Thread-local instance bindings

Conceptually, each Thread has:

```text
Thread.Self.List(name, GT)
```

This associates a local instance name with a capability to its state. It is
not a global registry and is not yet a specified machine storage layout.

The lookup key is:

```text
(originating Thread identity, instance name)
```

By architectural definition, the ISA supplies the originating Thread across
nested calls and checks the function's authority for the requested instance.
Amoeba uses that existing foundation; it does not invent a separate origin
authentication protocol. Entering Queue does not make Queue the instance owner.

Each Thread is an individual with its own name and private instance variables,
managed by Amoeba. Thread names and instance-variable names are distinct:
different Threads may use the same instance-variable name without sharing state.
Namespace context and Thread lifetime remain part of the existing machine
identity rules, not substitutes based on caller-supplied labels.

A name is a selector, not a capability. Authority remains in the GTs and
machine checks. Knowing another Thread's instance name does not grant access.
The software ABI must use the existing ISA-defined identity and authority
correctly, rather than introduce a new identity or authority mechanism.

Authenticated, lifetime-distinct origin is necessary, but is not sufficient
authorization. Origin selects **whose environment** is being consulted;
authority determines **which operation this function may perform on which
instance**. A nested service must not acquire unrestricted access to the
originating Thread's instance list merely because that identity accompanies
the call. See §10.1 for the review finding and unresolved mechanism.

## 3. Local Queue example

The caller invokes:

```text
Queue.Enqueue("PMM.Work", itemGT)
Queue.Dequeue("PMM.Work")
Queue.Peek("PMM.Work")
Queue.GetInfo("PMM.Work")
```

The proposed method family is illustrative; its register signatures and
capacity are not yet fixed.

Internally, the operation has this shape:

```text
Queue.Enqueue(name, itemGT):
    working = Amoeba.Retrieve(name)
    if working.queue is full:
        return FULL
    append itemGT to working.queue
    Amoeba.Save(name, working)
    return SUCCESS
```

`Retrieve` and `Save` are provisional interface names. This pseudocode assumes
successful retrieval and save; a rejected retrieval or save must not report
operation success. HardFault takes the hardware fault path instead.

For Dequeue, the removed item is delivered as a successful result only after
the changed queue has been saved. Empty and full are explicit ordinary results:
they are not inferred from a NULL payload.

The common API convention remains **DR1 = 0 for success, nonzero for ordinary
failure**. HardFault is distinct from an ordinary status return.

### Instance storage

Each Queue instance retains its own C-list and queue bookkeeping, such as
head, tail, and count. The function code is reusable; it does not implicitly
select one global mutable queue.

This replaces the proposal to pass an instance GT in the public call. GTs may
still be used internally through authorized Amoeba operations.

### Save is a real boundary, not a notification

Amoeba must control publication of changed state. Returning unrestricted
write access to committed memory, allowing the function to modify it, and
then saving its GT would not establish this boundary.

A working copy or an equivalent controlled-update mechanism is needed.
The mechanism is **not yet selected**. In particular, this draft does not
promise an atomic multiword save, persistent storage across power loss,
rollback, or crash recovery merely because it uses the word “Save.”

## 4. Telecommunications example: one name, many Threads

```text
Connection A Thread:
    Queue.Enqueue("ReceiveQueue", packetA)

Connection B Thread:
    Queue.Enqueue("ReceiveQueue", packetB)
```

Amoeba resolves these as:

```text
(Thread A, "ReceiveQueue") → A's instance
(Thread B, "ReceiveQueue") → B's instance
```

The same application code and function abstraction serve both connections.
Each Thread has independent persistent instance state without generating
connection-specific names in application code.

On one FPGA the Threads take turns. Across multiple FPGAs, independent
instances may execute in parallel. Identical names do not imply shared state.
Explicitly sharing an instance is a separate authority and synchronization
decision. Code reuse does not itself authorize cross-Namespace physical
sharing of executable LUMPs or mutable state.

## 5. Local run-to-completion

For this phase, normal scheduling must not interleave competing access during
the entire retrieve–modify–save operation, including its nested calls.
Serializing each individual Amoeba method alone is insufficient.

Methods must be bounded and non-yielding within that protected local operation.
No blocking I/O or network wait may occur inside this local RTC region.
Any device interaction included there must have bounded, nonblocking behavior.
These restrictions govern normal execution: an instruction may still HardFault,
and the hardware fault path overrides the region immediately.
RTC must actually be enforced by the execution model, not assumed from a
method's name or source-code style.

This prevents normal scheduling races on one FPGA. It does not provide
network-wide exclusion, fault atomicity, or immunity from HardFault.

## 6. Networked abstraction: Room and its door

A shared networked instance requires exclusive access beyond each FPGA's
local RTC:

```text
Room.door.enter(roomName)
    Retrieve the protected instance through Amoeba
    Apply the operation
    Save changes through Amoeba
Room.door.exit(roomName)
```

These are software operations, not instructions.

- Successful `enter` admits one owning Thread.
- Other contenders wait or receive an explicitly defined non-admission result.
- Ownership covers retrieval, modification, and save.
- Normal `exit` releases ownership after a successful save.
- The authoritative Room serializes admission and release using local RTC.
  A client-local lock cannot protect against other FPGAs.

Waiting need not mean spinning inside a local RTC method: the software waiting
protocol remains to be specified and must allow the owner to make progress.

A Room may protect one shared instance so unrelated instances can proceed
independently; exact lock granularity remains a review choice. The enclosing
network operation can span multiple local RTC calls while Room ownership
remains held.

Repeated messages, owner identity, disconnects, and recovery require an
explicit software protocol. A timeout alone does not prove the old owner
cannot later save. No automatic lease, takeover, or unlock policy is approved
by this draft.

The Room host is a single point of availability and trusted admission authority.
Local RTC on that host does not provide replicated availability or failover.
If ownership may be reassigned while a previous owner can still act, the
save path must reject that previous owner's writes (fencing). A timeout alone
cannot provide this. Ownership generations are one possible software mechanism,
not an approved takeover policy or a proposed GT-format change.

## 7. HardFault is above the software model

**HardFault overrides RTC, Room ownership, and Amoeba's operation sequence.**
Software may not postpone it to reach Save or Exit.

| Fault point | What may be concluded |
|---|---|
| Before Save | The operation did not complete successfully; retained-state safety depends on the working-state mechanism. |
| During Save | Completion or all-or-nothing publication cannot be assumed without a specified save implementation. |
| After Save, before Exit | State may be saved while Room ownership remains held. |
| After Save, before reply delivery | The caller may not know whether its operation committed. |

HardFault implies neither rollback nor automatic unlock. It does not authorize
resuming the faulted operation. Hardware fault handling remains authoritative;
subsequent software must handle the resulting state under a separately defined
policy. Network retries must not silently duplicate a successful operation.

## 8. Relationship to lambda calculus

### 8.1 Abstraction and application

The untyped lambda calculus has three term forms:

```text
t ::= x | λx.t | t t
```

They represent variables, abstraction, and application. Its central reduction
rule is capture-avoiding substitution:

```text
(λx.e) v  →β  e[x := v]
```

The design follows the separation of a reusable function from its arguments:

```text
Enqueue = λname. λitem. body(name, item)

Enqueue "PMM.Work" itemGT
```

Applying the function binds `name` and `item` to the supplied values. It does
not require another copy of the function body for each queue.

The displayed `body` includes software effects and is therefore not, as
written, a pure lambda-calculus term. The connection is structural; it is not
a claim that Church specified this particular object, capability, or locking API.

### 8.2 Environments explain Thread-local names

An environment-based evaluator represents bindings using an environment.
For this design, write the instance environment as:

```text
Γτ(name) = instance GT
```

Here `τ` is the originating Thread identity. Thus:

```text
ΓA("ReceiveQueue") ≠ ΓB("ReceiveQueue")
```

is entirely consistent: one textual name can have different bindings in
different environments.

This is analogous to scoped variable binding, but the instance name passed as
a string is an application-level lookup key, not itself a lambda-bound
variable. The originating Thread context is an additional software environment;
ordinary beta-reduction does not automatically supply it.

Here `τ` comes from the ISA-defined originating Thread, as clarified in §2.
The ISA also provides the function-authority checks. These are machine
semantics beyond pure beta-reduction, not missing mechanisms to add to the
architecture. Amoeba associates the Thread's private named variables with
that existing context.

### 8.3 Model state explicitly

Pure lambda calculus has no primitive mutable store, GT permission check,
network lock, or HardFault. To describe this system accurately, introduce an
explicit store `Σ` and result:

```text
applyOperation(τ, name, arguments, Σ) = (result, Σ')
```

Conceptually:

```text
instance = Γτ(name)
workingState = retrieve(Σ, instance)
(result, changedState) = operation(arguments, workingState)
Σ' = save(Σ, instance, changedState)
```

This state-transformer model separates the computation of a new value from
publication of that value. It can be represented using functions and encoded
pairs, but that mathematical representation alone does not implement safe
memory publication.

A pure queue transition can be written:

```text
enqueue(item, Q) = (SUCCESS, Q followed by item)   if space exists
enqueue(item, Q) = (FULL, Q)                     otherwise
dequeue([])     = (EMPTY, [])
dequeue(x::xs)  = (SUCCESS(x), xs)
```

`EMPTY` and `SUCCESS(NULL)` are distinct results. These equations specify
abstract queue behavior, not bit-preserving GT transport on the machine.

### 8.4 Authority, locking, and faults are additional semantics

Capability validation determines whether an operation is permitted. Room
adds exclusive ownership of shared state. HardFault adds an overriding
termination/transfer path. None follows from beta-reduction alone.

In particular, the confluence property of pure lambda calculus is **not**
a proof that mutable networked operations are race-free. That claim requires
the RTC and Room protocols, and proofs or tests of their actual implementation.

The Curry–Howard correspondence also does not make an executable capability
grant a proof of all application invariants. A typed specification could
express preconditions and results, but such a formal proof is not supplied here.

### 8.5 Relationship to the existing architecture document

See [Lambda Calculus Reference Architecture](lambda-calculus-architecture.md)
for the project's earlier hardware correspondence discussion. This review
document uses the mathematical distinctions above explicitly and does not
adopt historical instruction examples or boot layouts as current authority.
It does not require the ISA's instruction named LAMBDA or revive retired
instructions.

## 9. Unresolved implementation contracts

These are review points, not permission to expand the ISA:

1. **Thread-local lookup:** name representation, scope, missing-name behavior,
   and instance creation, using existing ISA-defined originating-Thread and
   authority semantics. Do not redesign that machine foundation.
2. **Amoeba ABI:** retrieval/save inputs, results, access permissions, and
   how working state is isolated from committed state.
3. **Instance layout:** standard C-list capacity, bookkeeping, initialization,
   and compatibility between an instance and its function abstraction.
4. **GT transport:** existing SAVE clears B; ordinary LOAD may resolve
   Outforms; M-assisted reads have their own validation rules. The generic
   queue must not claim unrestricted exact preservation without resolving this.
5. **RTC enforcement:** the complete local call chain and its boundedness.
6. **Room protocol:** ownership identity, admission, waiting, release,
   duplicate requests, and fault/disconnection handling.
7. **Save and reply failures:** distinguish saved state from confirmed delivery;
   define behavior without assuming rollback or automatic retry.

## 10. Review findings — mechanisms remain undecided

These approved findings refine the requirements; they do not select an ABI, working-copy
scheme, ownership token, takeover protocol, or retry mechanism.

### 10.1 Clarification: use ISA-defined origin and authority

For `Thread A → Queue → Service S → Amoeba`, the ISA defines the originating
Thread and checks function authority. The earlier review treated this as a
missing architectural mechanism; the owner's clarification supersedes that
interpretation. No new origin token or delegated-authority subsystem is
required by this design.

Amoeba manages each individual Thread's own named private instance variables.
It must use existing machine checks, not replace them with name matching or
grant unrestricted access merely because a name is known. Reusing a Thread
slot must respect existing lifetime rules when managing instance bindings.

The implementation task is to map the Amoeba interface onto that foundation
and verify its use. This architectural clarification is not evidence that
the new Amoeba methods have already been implemented or tested. Controlled
publication through Save remains a separate software responsibility.

### 10.2 Local RTC constrains method content

The entire retrieve–modify–save call chain must satisfy the local RTC contract.
No normal yield, blocking I/O, or network wait may be hidden in a nested call.
Network waiting must occur outside such a local region under a separately
defined protocol; Room ownership can remain held across those regions.

This does not prohibit HardFault or require its deferral. HardFault interrupts
the operation regardless of its position in the chain, as specified in §7.

### 10.3 Room authority and stale owners

One authoritative Room provides a simple serialization point, but also a
failure and trust boundary. Replication, host replacement, and automatic
recovery are not implicit features of that design.

If reassignment is introduced, fencing must be checked where changes are
actually saved—not only when a request enters the Room. Otherwise a delayed
previous owner could publish after a new owner has been admitted.
The correct response to loss of the authoritative host remains unspecified;
this draft grants no permission to take over solely because a timer expired.

### 10.4 One operation context, three distinct identities

A possible simplification is a common software operation context containing:

| Component | Distinguishes | Required check |
|---|---|---|
| Originating Thread identity and generation | Different Thread lifetimes, including Namespace context | Reject access based on an obsolete or substituted origin. |
| Room ownership generation | Different grants of exclusive ownership | Reject writes from an owner whose grant is no longer valid. |
| Request ID, scoped to its origin | A new operation versus a retry of the same operation | Recognize a repeated committed request rather than executing it again. |

This is a candidate organization, not a wire format or a change to the 32-bit
GT. The components have different lifetimes and must not be collapsed into
one generation counter without a demonstrated protocol.

A generation token alone cannot provide retry idempotency. Duplicate handling
requires retained commit/result information, an operation that is explicitly
idempotent, or another specified mechanism. If commit records are used, their
relationship to state publication and their retention period must be defined;
a lost reply must not turn an already committed Enqueue into a second Enqueue.
No exactly-once guarantee is established here.

The implementation priority is Thread-local instance management and the save
boundary, using existing ISA identity and authority. Network ownership fencing
and retry identity remain separate software contracts, not reasons to redesign
the local machine foundation.

## 11. Review summary

> Reusable function abstractions operate on named instances. Amoeba resolves
> each name in the originating Thread's environment and controls state saves.
> Local operations use RTC; shared networked operations use software Room
> entry and exit. HardFault overrides every software convention. No ISA
> changes are proposed.

The lambda-calculus foundation is abstraction, binding, and application.
Mutable state, authority, synchronization, and fault behavior are explicit
extensions whose implementation must be validated separately.
