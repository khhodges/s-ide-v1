# Amoeba and Flag — Native CLOOMC Release Design

**Status: implementation design for review.**

**Native implementation note:** the first bounded candidate is now described
in [the native build guide](amoeba-flag-native-build.md). It uses two Thread
bindings, eight `(U32, GT)` entries per instance, and dirty-marker fail-stop
publication. These are concrete first-build choices, not new universal ISA
requirements. Native simulator evidence is separate from Namespace admission
or FPGA qualification.

The governing architecture is the
[approved named-instance application design](amoeba-named-instance-application-review.md),
approved on November 18, 2026. This document applies that architecture to
the next release. New method names, layouts, and mechanisms below are proposals,
not additional approvals or claims of completed implementation.

**Target:** native CLOOMC abstractions using the existing ISA. No host-language
service callbacks, new instructions, new GT format, saved-image replacement,
or hardware activation is authorized by this document.

## 1. Application model

Every participating Thread has Amoeba as its execution root and at least one
Flag for communication. Amoeba is the taxi driver: it manages the individual
execution context and its rules. The application chooses the route and
functions performed.

The Thread has two tuple environments, resolved at compile time:

- Data and instance variables in the CR5 data tuple heap.
- Function-abstraction bindings in a second tuple heap.

The second heap's register assignment is not specified here. CR5 must not be
assumed to be unallocated scratch memory; instance and working-state regions
need explicit compiler/build reservations.

Names identify compiled tuple bindings, not runtime string searches. The ISA
already defines the originating Thread across nested calls and checks function
authority. Amoeba uses this foundation; no new origin-token subsystem is needed.

Threads are individuals with distinct names and private state. Identical local
variable names in different Threads do not identify the same instance.

Flag is a **FIFO of variable tuples**, not a Boolean lock or a single-message
mailbox. It does not grant Room ownership.

## 2. Responsibility boundary

| Component | Responsibility |
|---|---|
| Compiler/build | Resolve names, declare tuple schemas, reserve storage, and establish authorized local and communication bindings. |
| Amoeba | Manage instance access and controlled publication of changed state for each individual execution context. |
| Flag | Apply FIFO operations to a named instance through Amoeba. |
| Existing machine | Enforce Thread context, capability authority, CALL/RETURN, and HardFault. |
| Scheduler | Preserve local RTC during a bounded operation; schedule other work after the method returns. |
| Room, when needed | Software exclusive access to shared networked state; separate from FIFO storage. |

Amoeba as root is a software lifecycle requirement, not permission to alter
fixed boot slots or the existing HardFault continuation.

## 3. Proposed public methods

The notation below describes semantics, not guaranteed compiler syntax.
Names compile to bounded numeric references. No method accepts a public
`thread` argument or trusts a caller-provided owner identity.

### Amoeba

| Method | Result | Contract |
|---|---|---|
| `Retrieve(instanceName)` | working tuple view | Resolve the authorized compiled binding and obtain controlled working state. Do not expose unrestricted writes to committed storage. |
| `Save(instanceName, workingTuple)` | status | Validate the working view against its binding and publish the changed state. Report success only when publication succeeds. |

`workingTuple` is a controlled reference to typed working storage, not arbitrary
DATA that can be cast into a GT. Save must reject mismatched instance views.

Initial instances and their bindings are supplied by the build for this release.
Runtime registration, dynamic string lookup, resizing, and instance destruction
are not required by this first interface. Existing Amoeba lifecycle methods
remain separate; these additions must not replace them indiscriminately.

### Flag

| Method | Result | Contract |
|---|---|---|
| `Put(flagName, vars)` | status | Append one complete tuple to the selected FIFO. |
| `Take(flagName)` | vars and status | Return and remove the oldest accepted tuple. |
| `Peek(flagName)` | vars and status | Return the oldest tuple without removing it. |
| `Info(flagName)` | count, capacity, status | Inspect occupancy without changing the FIFO. |

Put and Take are the essential communication pair. Peek and Info are small
inspection methods; neither permits bypassing FIFO order.

These names replace the earlier Raise/Lower proposal, which did not describe
a multi-entry FIFO precisely. No Clear/Flush method is proposed: bulk message
loss must not be hidden in a convenience operation.

### Status convention

All methods use DR1 = 0 for success and nonzero for ordinary failure.
Proposed symbolic statuses are EMPTY, FULL, BAD_BINDING, BAD_TUPLE, and
SAVE_REJECTED; numeric assignments remain to be frozen with the ABI.

Authority failures that the ISA defines as HardFault stay HardFault. They must
not be caught and disguised as ordinary statuses. Invalid outputs on failure
must not be presented as returned messages.

## 4. Variable tuple and GT contract

Each Flag has a fixed, compile-time-declared tuple schema. A minimal example is:

```text
Notification = (message: U32, payload: GT)
```

Different Flag declarations may use other bounded schemas; variable-sized
objects can be referenced by GT rather than copied into an unbounded entry.

Data fields and capability fields remain distinct:

- Data values use the data tuple representation.
- GT values use authorized capability storage and LOAD/SAVE paths.
- Each instance retains its own private standard-sized C-list.
- No conversion of untrusted numeric DATA into usable authority.
- NULL is a valid payload; it does not mean EMPTY.

The capacity must fit both the data allocation and the available C-list rows.
Reserved identity/import rows count against that capacity. The currently
observed header has an 8-bit C-list count, so total rows cannot exceed 255;
that is a format limit, not an approval of a particular queue capacity.

**GT transport decision:** the owner selected existing ISA behavior for this
build. SAVE clears B in the stored copy;
ordinary LOAD can resolve Outforms; M-assisted reads have their own validation
rules. This design does not promise exact transport of every GT kind and
condition. The native build guide records the supported behavior and tests;
do not silently alter the ISA or grant raw M to Amoeba.

## 5. Proposed FIFO layout and operations

A bounded ring is the proposed implementation:

```text
Fixed schema: capacity C, data fields per entry, GT fields per entry
Mutable state: head, count, entry tuples
Append index: (head + count) modulo C
```

The schema and capacity are not ordinary caller-writable metadata.
For a nonempty queue, head identifies the next tuple returned. Count is
between zero and C. Use bounded arithmetic consistent with the chosen capacity.

### Put

1. Retrieve the authorized Flag instance through Amoeba.
2. If full, return FULL without changing committed state.
3. Write the complete incoming tuple at the append index in working state.
4. Increase working count.
5. Save through Amoeba, then report success.

### Take

1. Retrieve the authorized Flag instance through Amoeba.
2. If empty, return EMPTY without changing committed state.
3. Read the oldest tuple into controlled result storage.
4. Advance working head, decrease count, and remove retained queue references
   from the consumed entry through the authorized storage path.
5. Save through Amoeba, then expose the successful result.

Removing a stored GT does not revoke copies already held elsewhere.
Peek performs only the authorized read; Info reads the validated occupancy.

FIFO order is the order of **successful acceptance at the destination**.
There is no total network-wide ordering of requests emitted on different hosts.

## 6. Amoeba save boundary: implementation gate

The agreed requirement is controlled publication, not “write live state and
notify Amoeba afterward.” The exact mechanism remains undecided.

A candidate is reserved working storage plus a validated publication step.
Before choosing it, demonstrate:

- functions cannot modify committed state through the returned working view;
- working views cannot be substituted between instances;
- nested calls cannot overwrite another active operation's working region;
- GT copies follow the approved transport and authority rules;
- readers never accept mixed old/new tuples during ordinary execution;
- interrupted publication has an explicit fail-stop or recovery contract.

Do not claim atomic multiword commit, transactional rollback, or durability
across power loss merely because this interface is named Save. Native proof
of the chosen boundary is required before this release is considered runnable.

## 7. Communication between individual Threads

The public interface remains name-based. A proposed build-time communication
binding gives a sender a restricted endpoint for a receiver's Flag:

```text
Producer's compiled environment:
    Outbox → authorized Put endpoint for Consumer.Inbox

Consumer's compiled environment:
    Inbox  → own FIFO, with Take/Peek/Info access
```

Application code:

```text
Producer:
    Flag.Put(Outbox, (messageCode, payloadGT))

Consumer:
    result = Flag.Take(Inbox)
    if result.status == SUCCESS:
        process(result.vars)
```

The explicit endpoint binding is a **proposal requiring review**. It does not
make the sender become the receiver or grant access to the receiver's other
private variables. Name matching alone must never route or authorize a send.

The native implementation must show how the restricted endpoint maps to
existing GT and method authority without exposing owner-only operations.
If the current machinery cannot express that binding, stop and identify the
gap; do not substitute arbitrary Thread arguments or host callbacks.

## 8. Examples

### Independent connections

```text
ConnectionA: Flag.Take(Receive)
ConnectionB: Flag.Take(Receive)
```

Receive resolves to distinct private instances. Both use the same function
code and schema, with separate FIFO state.

### Ordered messages

```text
Put(Outbox, (10, GT_A)) → SUCCESS
Put(Outbox, (20, NULL)) → SUCCESS

Take(Inbox) → SUCCESS, (10, GT_A)
Take(Inbox) → SUCCESS, (20, NULL)
Take(Inbox) → EMPTY
```

`GT_A` here denotes the value delivered under the agreed machine transport
contract, not a promise to preserve bits that the ISA changes.

### Computation through function bindings

```text
input = Flag.Take(Inbox)
if input.status == SUCCESS:
    output = BoundFunction(input.vars)
    Flag.Put(Outbox, output)
```

This illustrates function application, not a complete reliable pipeline.
If Outbox is FULL after Take, the application must retain the pending output
and retry later rather than discard it or take another input blindly.
Take, processing, and Put are not one distributed transaction.

## 9. RTC, network extension, and HardFault

The entire local mutation, including nested Retrieve and Save calls, runs
without normal scheduling interleaving. Methods are bounded and do not spin,
block on I/O, or wait for the network inside RTC. EMPTY and FULL return control
to the application and scheduler.

For the next release, first qualify two communicating Threads within one
Namespace using explicit bindings. Cross-Namespace and cross-FPGA delivery
require separate binding/transport evidence; this local demonstration is not
proof of distributed delivery.

Shared networked state uses software Room entry/exit when needed. Room,
transport, retransmission, fencing, and duplicate suppression are not additional
Flag or Amoeba methods silently included in this implementation scope.

**HardFault overrides RTC and all software rules.** A fault can interrupt
Retrieve, tuple mutation, Save, or result delivery. Do not automatically retry,
unlock, roll back, resume a faulted operation, or claim exactly-once delivery.
A successful save followed by lost result delivery remains an ambiguous outcome
until an explicit protocol resolves it.

## 10. CLOOMC implementation boundary

Implement the service bodies as native CLOOMC methods compiled by the existing
compiler and LUMP builder. Use ordinary CALL/RETURN and existing authorized
data/capability operations.

The build must freeze:

- method numbers, input/output registers, result tuple representation;
- DR1 statuses and method clobber/preservation rules;
- compiled name/reference encoding and checks;
- both tuple layouts, reserved working storage, and private C-list capacity;
- imports and authorized communication endpoint bindings;
- the selected GT transport and save-publication mechanisms.

Do not assume a function-heap register, invent a new opcode, or directly
mutate protected execution registers. Examples in this document are interface
notation, not evidence the current compiler accepts tuple-return syntax.

Host tooling may compile and provision disposable fixtures and drive instruction
execution. It must not perform the FIFO, save, endpoint routing, or application
computation in place of the native abstractions.

## 11. Required acceptance evidence

1. Two Threads use the same local Flag name with independent state.
2. Nested function calls retain the ISA-defined Thread context and authority.
3. Put/Take preserve accepted order through ring wraparound.
4. EMPTY and FULL do not change committed state; NULL payload is distinguishable.
5. Message and GT fields are returned from the same accepted tuple.
6. Peek is non-consuming; Info agrees with committed occupancy.
7. Unauthorized endpoints cannot inspect or consume another Thread's FIFO.
8. The authorized producer reaches only its declared destination.
9. Reused Thread lifetimes do not accidentally inherit old instance bindings.
10. Fault injection at mutation/publication boundaries establishes the stated
    save behavior, without assuming rollback or success from partial writes.
11. Real compiled native calls execute the service; no host service dispatch.
12. Exact saved candidate bytes match the qualified source/build evidence
    before any later installation proposal.

Tests for GT transport must cover each admitted category and the explicitly
rejected cases, including B handling, Outforms, NULL and stale Inform values.

## 12. Review decisions before coding

The architecture is agreed; the following implementation proposals are not:

1. Approve method names Retrieve/Save and Put/Take/Peek/Info.
2. Select the first tuple schema and capacity.
3. Select the restricted sender-endpoint binding.
4. Resolve GT transport and controlled publication using the existing ISA.
5. Freeze the register/tuple ABI and local demonstration profile.

This document scopes a native implementation; it does not authorize deployment,
hardware changes, or claim that the remaining mechanisms are already available.
