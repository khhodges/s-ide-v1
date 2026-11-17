# Consolidated Mint storage contract

## Scope and status

Design review for one Mint abstraction, before isolated native implementation.
This document does not authorize publication, live Namespace binding, hardware
programming, new instructions, or RTL changes. Existing saved revisions remain
unchanged. The current editable Mint/Cleaner sources are not evidence that this
new layout is implemented.

## Approved: persistent metadata inside the pool

The common memory zone has one shared allocation authority and authoritative
record set across both Namespaces. Local Amoeba instances request memory;
they must not maintain independent free lists/cursors for the same physical
pool. The user proposed first-come, first-served request handling; its exact
ordering, queue and scheduling mechanism remain to be specified.

The user selected a distinct shared PhysicalMemoryManager for the demonstration,
superseding the proposal that Mint itself owns the physical allocator.
It is the first LUMP in the common memory zone. One Namespace or the other
calls it, one call at a time, running to completion before another caller enters.
Sharing means one authoritative physical allocation state, not independent
allocators with identical code. Keep local Amoeba/SR copies separate as agreed.

Mint remains the consolidated object-lifecycle abstraction and uses the shared
physical allocator rather than introducing a competing physical free list.
Physical allocation records belong to PhysicalMemoryManager; Namespace-slot
and generation bookkeeping remain distinct lifecycle concerns.
Allocation must exclude every already-allocated LUMP in the common zone,
including the first LUMP, PhysicalMemoryManager itself. The bitstream/image
build resolves all Namespace sizes and initial allocations first, then supplies
the common free-space address range to the manager. The build, not a runtime
scan or zero-word test, establishes initial free-space authority. Account
for each complete allocated extent, not just its currently populated words.
An absent/lazy body does not make an already-reserved range free. Additional
bookkeeping and non-LUMP reserved ranges are also excluded.
Resolve table sizes, Thread allocations, resident bodies, any pre-reserved lazy
destinations, allocator metadata and alignment before emitting the range.
Unknown sizes, overlaps or out-of-bounds placement must block the final layout,
not produce a guessed free boundary. Runtime allocations and releases update
the manager's records after initialization from that exact built layout.
The address units, endpoint convention and delivery fields remain to be
specified together; no concrete addresses are approved by this design rule.
The demonstration does not require a concurrent request queue or interleaved
allocator mutations. Entry serialization, bounded completion and actual
cross-Namespace call/return bindings still require native verification.
Run-to-completion is a normal execution rule, not a rollback promise on faults.

Allocation records must distinguish the requesting Namespace and object,
not just a Namespace-local slot number. Reserve a destination before handing
it to a loader; a second request must not allocate the reserved range again.
Request order is separate from the free-block selection policy and does not
by itself solve fragmentation, duplicate loads, retirement or interrupted
reservations. The native cross-Namespace service route remains unimplemented.

Reserve a region of the common managed memory pool for allocator bookkeeping.
Do not create separate MintState or CleanerState LUMPs for these records.
Mint's retained records include allocation ownership, free-slot bookkeeping,
and generation history needed after a slot is released.

The region is excluded from every allocation and from every capability issued
for an allocated object. A name or software convention is not access protection:
the issued object's actual address and limit must exclude metadata. Initialize
the region explicitly; zero-filled RAM alone does not establish ownership or
never-used slot history.

Calculate metadata capacity from the supported Namespace slots and allocation
records, including any header and alignment. Account for it once as reserved
pool memory, not as caller-allocatable space or an extra Namespace object.
The exact record encoding, size, placement and provisioning are not yet approved.

## Approved: CR5 workspace

Use the current Thread's heap for temporary Mint working data, not persistent
allocator authority. CR5 is not a switch to a
Mint-owned Thread.

Approved software convention:

1. The programmer reserves a bounded working region in the Thread heap.
2. Each invocation takes a disjoint frame within that region. Nested calls
   must not overwrite an outer invocation's frame.
3. Preserve the caller's heap pointer on normal return. Check available
   workspace before changing allocator state; never infer free space from zeros.
4. Determine the required frame size from actual native register spills and
   temporary words rather than approving an arbitrary workspace size now.
5. Do not place retained allocator authority or raw
   privileged result-construction state in caller-readable heap storage.

This is an approved design convention, not an existing enforced allocator ABI.
The exact pointer arithmetic and error behavior need native verification.
HardFault does not imply normal-return cleanup or a rollback.

## Release decision: no PassKeys

PassKeys are removed from this release by explicit owner decision. There is no
client PassKey argument, verifier service dependency, approval-reference storage,
Mint-to-SR credential, or proposed SR PassKey gate. Earlier mandatory-PassKey
proposals are superseded for this release, not silently reintroduced under a
different name.

Ordinary capability checks remain: executable access, object permissions,
bounds, version, integrity, allocation ownership and privileged M custody.
Removing PassKeys is not approval to remove those checks.

Mint uses its own Namespace RW capability. Raw M-control remains with
SecurityRegulator. The native MakeInformM local-binding proof remains unresolved;
matching slot numbers, host identity maps and type-bit changes do not establish
it. Consolidation must not silently implement a substitute conversion.

### Mint-to-SecurityRegulator boundary

Do not add the previously proposed PassKey verification gate to the native SR
candidate. Capability provisioning still determines who can invoke SR; this
decision does not grant an SR capability to every caller.

Mint retains allocation, cleanup and Namespace publication policy; SR performs
the authorized machine operation. No new constructor or allocation policy is
assigned to SR. Raw M-control never moves into Mint as a shortcut.

## Implementation acceptance plan

- Consolidate executable helpers as internal Mint routines without new ISA
  encodings; do not simply relabel separately executing helper services.
- Check pool geometry before writes, including metadata exclusion, allocated
  object bounds and separation from code, Threads and the Namespace table.
- Preserve allocation ownership and generation history across CREATE/DESTROY
  and calls from different caller Threads.
- Test workspace bounds, nested-frame non-overlap and normal-return restoration.
- Require no PassKey, verifier call or approval-reference dependency. Ensure
  caller-controlled workspace cannot supply authoritative allocator records.
- Exercise native code in disposable fixtures, without host substitutions for
  allocation, verification or GT construction.
- Treat conversion methods as blocked until their separate native mechanism is
  approved and tested; never report them as completed.
- Measure the resulting executable, metadata and workspace separately before
  finalizing Boot.Services sizes and bindings.
