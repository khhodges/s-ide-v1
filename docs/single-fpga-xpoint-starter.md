# Single-FPGA Xpoint starter

Status: design draft following owner review, 2026-11-18. No runtime implementation, live bindings or hardware changes are implied.

## Agreed model

One reusable Xpoint abstraction supports many crosspoints. A crosspoint is the directed pair (sender Thread, receiver Thread). Repeating the pair selects the same crosspoint; reversing it selects a different one. There is no independent channel ID and no Namespace slot per pair.

Each Amoeba execution context manages one Thread. Amoeba provides named tuple Read/Write: ordinary data through CR5 and GTs through C-list rows. Names resolve at compile time. The logical tuple is (name, message, GT); the name resolves locations rather than requiring a stored string.

Receiver-side tuple storage contains each pair's state. The receiver has Read authority and the sender Write authority. Selecting a pair is not itself an authority grant. One shared abstraction identity does not entitle a caller to another pair's tuple.

## Proposed logical interface

These are interface descriptions, not new accepted compiler syntax or a register ABI:

```text
Write(receiver, message, GT)   // sender is the actual originating Thread
Read(sender) -> (message, GT) // receiver is the actual originating Thread
```

The peer is an authorized binding, not an unchecked integer supplied as authority. Existing originating-Thread identity determines the caller side; no new identity subsystem or caller-selected self identity is introduced. The implementation must retain full identity/generation checks rather than comparing display names.

At compile/build time, each approved pair resolves to receiver data offsets, a payload capability row and the authorized access path. This is placement/binding information, not a second crosspoint identity. Multiple names for the same pair must not allocate independent crosspoints.

## Storage and authority

For each pair, reserve message storage and a GT row in the receiver's tuple store. Exact message width and tuple layout remain to be specified; do not inherit the historical U32/eight-entry restriction as a generic contract.

Read/Write are logical grants. DATA R/W alone cannot authorize capability LOAD/SAVE. Before coding, map these grants to the supported method and object permissions and show how unrelated tuples remain inaccessible.

CR5 is context-relative: calling Xpoint does not automatically change the sender's CR5 into the receiver's heap. The receiving-store access path needs an explicit authorized binding and existing-ISA verification. No raw receiver-store capability should be returned to application code merely to bypass this requirement.

## Example: three Threads, four crosspoints

| Pair | Receiver-owned tuple |
|---|---|
| A -> B | B's tuple for A |
| C -> B | B's tuple for C |
| B -> A | A's tuple for B |
| A -> C | C's tuple for A |

A -> B called twice is the same crosspoint. B -> A is independent. All four use the same Xpoint abstraction, not four executable Namespace entries. Counts are fixture sizes, not architecture limits. Actual storage and capability-table capacity still apply.

## Tuple publication proposal — requires approval and proof

Message and GT are separate machine writes. Neither ordinary access nor a single FPGA proves atomic tuple publication.

A candidate is a per-pair write-in-progress marker: mark before mutation, write data and capability, and clear only after completion. A reader must reject an incomplete tuple rather than return mixed contents. This proposal is valid only after proving the scheduling/interleaving assumptions, including read-side consistency and writer re-entry. A marker alone is not a mutual-exclusion mechanism.

Retain native stale-GT faults and SAVE/LOAD semantics. No automatic retry, repair, version substitution or hidden host publication. Do not claim this supplies power-loss durability or exactly-once delivery.

## Deliberately separate policies

Amoeba tuple Read is non-consuming and Write replaces contents in the proposed storage interface. These storage operations alone are not message delivery guarantees.

Flag notification, empty/full representation, consuming reads, overwrite versus rejection, and blocking/wake-up rules require separate review. Do not silently adopt Wait/Signal or the old specialised FIFO. Generic Q supplies queued delivery when specified; Xpoint supplies pair identity, binding and access, not an implicit queue.

## Current implementation gap

The native Amoeba candidate currently compares fixed ThreadA/ThreadB identities and selects fixed state/entries rows. The current Flag implements an eight-entry circular FIFO. Neither is this general pair-indexed Xpoint model. Preserve those candidates as historical evidence until replacement is explicitly authorized.

## Verification required before implementation acceptance

- Four pairs above resolve independently, with no per-pair Namespace slot.
- Repeated selection of one directed pair reaches the same tuple.
- Unauthorized pair access and forged caller identity fail under existing authority rules.
- Data offsets and capability rows are independently bounded.
- GT transfer follows native SAVE/LOAD semantics, including stale authority.
- Interruption between message and GT publication cannot yield a mixed successful read.
- Scheduling interleavings and re-entry cannot violate pair isolation.
- Tests execute native services; host fixtures may provision isolated state but may not implement delivery.

## Next review

First settle the concrete receiver-store authority path and Read/Write ABI. Then settle publication and Flag delivery semantics. No network transport, compiler implementation, live migration, synthesis or FPGA flashing is authorized by this draft.
