# Direct LUMP reception — selected direction

16 November 2026. UART first; Ethernet reuses the protected destination-write
interface but adds its own transport obligations (see below). The user approved
proceeding with this direction. This document
records the design and proposes implementation obligations; it is not evidence
of implemented RTL, a frozen register ABI or authorization for physical operations.

**Subsequent isolated authorization and evidence:** the user authorized isolated
receiver RTL/interface work. The [isolated RTL report](direct-reception-isolated-rtl.md)
documents the write window, drain/exclusion boundary, actual-RAM SHA pipeline,
byte ingress and protected-context access-gate candidates. No live UART FIFO
adapter, native MMIO integration, live application
receive path or complete Gate R/W proof is implied by those component tests.

## Selected architecture

```
SYSTEM pending request
    → establish private/reuse-safe free-pool custody before destructive clearing
    → SR obtains private reservation from shared PhysicalMemoryManager
    → trusted receiver ownership binds that reservation to the transfer
    → prove private custody/reuse safety before enabling any payload write
    → UART / future Ethernet writes payload into the reserved final allocation
    → surrender receiver write authority and acknowledge drained writes
    → verify the write-quiescent received bytes in place
    → SR applies validated local bindings and final integrity
    → SR publishes the complete Namespace entry
    → existing scheduler may resume the pending USER
```

SR remains the only executable installer. Mint delegates; Amoeba orchestrates.
Namespace/slot identifies the designed artifact; no ID-discovery exchange,
PassKeys or permanent native binding-witness table is introduced.

Use protected receiver evidence plus independent SYSTEM pending context, not
the superseded LLI1 native record. Received headers, checksums or addresses do
not authorize themselves.

There is one active LUMP transfer across both transports. Neither a second
transport nor a second Namespace creates a separate physical allocation pool.
Small framing/packet FIFOs are permitted; no complete-LUMP staging copy is
required. In-place hashing reads back the write-quiescent reserved range;
it must not verify bytes that another actor can modify. Allocator clearing and
local-binding writes are not eliminated by this design.

## Inherited blockers and exclusive-execution contingency

**Gate R — private custody before reception.** This direction inherits and does
not discharge the memory-reuse proof obligation in
[Lazy-Load Implementation §9 gate 1 and §10](../../Lazy-Load%20Implementation.md).
Before the first payload byte can land, prove the range private and inaccessible
under stale or retained authority. For recycled storage, the unresolved reuse
mechanism must establish this first. Reservation and an unpublished descriptor
are not substitutes for that proof.

Allocate itself clears memory before returning. For recycled ranges the reuse
proof must precede that first destructive clearing write, not just reception;
it must be maintained by the admitted release/free-pool invariant.

The [root-coverage investigation](direct-reception-root-coverage.md) reproduces
a same-range/different-slot alias missed by the bounded native collector.
This is a conditional counterexample, not a claim that the final image contains
that alias. Gate R remains open until overlapping authority is excluded or
handled by complete reference coverage.

The approved approach is [Namespace-aware physical-range
retention](range-retention-contract.md), not slot-only comparison. Its native
inventory, inspection and custody dependencies remain unresolved.

**Gate W — write-authority surrender before verification.** The receiver's
permission to write this allocation must be structurally revoked at the memory
access boundary, with acknowledgement that all previously accepted writes have
completed or been safely cancelled, before hashing starts. A stopped sender,
software flag, timeout or receiver-idle indication alone is insufficient.
Late/duplicate writes from the **current** transfer as well as prior transfers
must remain unable to reach the range. The concrete native enforcement and
acknowledgement mechanism is still to be selected and proven.

The first safety argument is conditional on a serialized, exclusive
reserve-through-publish window: no USER, reentrant handler or unrelated writer
may touch the allocation. This is an explicit proof contingency, not evidence
that the existing scheduler enforces it or authorization to change scheduling.
One active transfer does not imply exclusive execution, and CPU serialization
alone does not exclude DMA, debug or other memory masters. If concurrent Thread
execution is retained, equivalent per-range exclusion must be established
explicitly rather than assuming this contingency still holds.

During hashing the range admits **no writes**. After verification, only SR's
validated localization/final-integrity writes are permitted through publication;
receiver authority stays surrendered. Thus the verified incoming bytes cannot
change between hashing and binding except for those authorized transformations.
Both gates remain open: tests demonstrate cases but do not alone discharge these
proof obligations or authorize direct reception into application storage.

## Proposed safety obligations for implementation

1. Obtain exact expected artifact length and integrity from the admitted
   assignment. Reserve sufficient physical memory before receiving its payload.
   Ordinary lack of memory must not trigger automatic unsafe eviction.
2. Establish private custody of the reservation. An unpublished Namespace
   descriptor alone is not proof that no USER or retained GT can access it.
   Previously released storage must already satisfy Gate R before the first
   received byte. Exclusive custody continues through publication.
3. Trusted service setup latches destination base, bounds, allocator ownership
   and the pending transfer identity. Wire messages cannot choose the destination,
   enlarge the range or retarget an accepted transfer.
4. Every accepted write is checked against that frozen allocation and expected
   payload extent, including alignment, overflow, partial final words and
   outstanding memory requests. Exclude every other object and reserved region.
5. Match transfer/session ownership and the admitted Namespace/reference.
   Reconcile the existing Namespace96 receiver interface with the full four-word
   handoff metadata explicitly; never silently truncate or invent a mapping.
6. After exact payload completion, surrender receiver write authority and
   acknowledge drained/cancelled accepted writes as required by Gate W.
   Verify the expected digest over the write-quiescent received representation
   before localization; exclude every other writer throughout this interval.
   No new sender-supplied digest may replace the trusted expected value.
7. SR validates the artifact/profile/imports, applies local bindings and final
   integrity, then publishes the complete descriptor. No execution, successful
   conversion or USER resumption is permitted merely because reception finished.
8. On failure/cancellation, revoke transfer writes and drain/acknowledge accepted
   memory operations **before** releasing or reusing the allocation. Reject late
   replies belonging to the prior transfer. A hard fault does not imply rollback
   or automatic release; unresolved ownership must remain unavailable.

These obligations still require concrete native grant, register, allocator
ticket, cancellation acknowledgement and reset contracts. They are not new
public abstraction method ordinals.

## Existing code and required changes

The retained receiver is staging-only: it uses the fixed 16 KiB bank at
`0x20000`, bounded counters and a read/consume/copy interface. Its existing
Namespace/Thread/transaction ownership, framing and integrity mechanisms are
starting points, not proof of direct reception.

The direct path needs a trusted bounded write window into allocation RAM,
matching memory arbitration, variable transfer limits, in-place verification
and completion/cancellation semantics. Fixed executable destinations in the
old receiver table cannot dictate dynamic allocator placement.

Keep the staged implementation and its evidence as a regression reference.
Do not alter a frozen diagnostic package. The old staging bank is not
automatically added to the allocator's free pool.

Ethernet additionally needs the board-appropriate GMII/MII implementation,
packet integrity, flow control and duplicate/loss handling. The legacy RGMII
controller is not a substitute. UART implementation does not qualify Ethernet.

## Bounded next implementation proposal

Subject to separate RTL authorization, implement and locally test the shared
write-window/ownership machinery, then connect the UART path. No opcode change,
Ethernet MAC implementation, synthesis, vendor build, installation, live grant
or board programming is included.
This proposal is not permission to bypass Gates R/W; isolated component tests
do not establish safe direct reception into the final application.

Acceptance must cover minimum/large allocations, exact boundary writes,
oversized/wrapped addresses, caller input changes after acceptance, wrong
Namespace/owner/session, truncated/bad-digest data, memory backpressure,
cancel-with-write-pending, stale replies after reuse and no premature publication.
Also cover current-transfer writes after surrender, writes delayed in memory
arbitration, attempted competing writes during hashing and between verification
and binding, reentrant access, and inability of wire traffic to re-enable the
write window. Verify the pre-first-byte custody gate independently of publication.
Those are required checks, not reported test results.

The native SR binding-evidence/conversion task remains incomplete. Transfer
completion does not alone establish an existing completed local binding.
