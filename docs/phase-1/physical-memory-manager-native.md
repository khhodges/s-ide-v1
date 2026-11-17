# PhysicalMemoryManager: native demonstration core

Source: `simulator/cloomc/physical_memory_manager.cloomc`.
Build helper: `simulator/physical-memory-layout.js`.
Test: `node simulator/test_physical_memory_manager.js`.

This is executable native allocator code, not a host allocator hidden behind
a method name. It is an isolated demonstration core, not a saved LUMP, installed
manager, integrated bitstream build or completed two-Namespace execution path.

## Small interface

| Selector | Method | Inputs | Outputs on successful RETURN |
|---|---|---|---|
| 0 | Allocate | DR2 requested words | DR2 physical byte address, DR3 allocation ticket |
| 1 | Release | DR2 physical byte address, DR3 ticket | DR1 status |
| 2 | GetInfo | None | DR2 free words, DR3 largest free block |
| 3 | CanAllocate | DR2 requested words | DR2 request preserved, DR3 selected capacity; DR1=0 if possible, 18 if no space |

DR1=0 means successful return. Allocate/Release retain native HARDFAULT for
invalid requests, exhaustion and malformed state. CanAllocate returns 18 for
ordinary capacity shortage and still faults on invalid requests/state.
CR5/DR5 are preserved. Tickets are monotonic
bookkeeping identifiers, not secrets, PassKeys, Namespace slots or authorization.
They prevent an old release from matching a reused address; they never wrap.
Only callers with explicitly provisioned service access may invoke this trusted
physical allocator. Object authority must be invalidated before reuse.

**Deliberate interface boundary:** unlike the earlier method proposal, this core
returns a physical range reference rather than constructing a GT. Mint/SR must
establish the destination-local object binding and GT. This code does not solve
Outform identity proof, grant callers arbitrary object authority, or implement
the original MakeInformM task.

## Allocation policy

Calls must be serialized by the surrounding execution route; native code does
not implement a queue, mutex or scheduler. Scan released records for the first
fitting block, otherwise allocate from the unused suffix. Reuse a released block
whole, clearing its full capacity before return. The caller may bind the
requested number of words; excess capacity remains reserved in that record.
No splitting or coalescing is claimed. Free words can therefore exceed the
largest available block, and finite record capacity can exhaust before RAM.
GetInfo reports physical free space, not a guarantee that an allocation-record
slot is available.

CanAllocate mirrors the allocation selection without writes or reservation,
including record availability, whole-block reuse, pool bounds and ticket
availability for the selected allocation. Keep execution exclusive through
the subsequent Allocate; preflight is not a lease. Native simulator tests
cover non-mutation and record exhaustion. The byte-addressed RTL suite in
`tests/hardware/test_consolidated_mint.py` also exercises success and NO_SPACE
through actual CALL/RETURN, alongside the existing Mint lifecycle cases.

Reserve before clearing; failed/interrupted operations do not return a range.
No rollback or persistent recovery is implemented or claimed. Zero ticket is
never releasable; a reused record's old ticket is retired before it becomes live.

## Build preparation

All addresses in the helper are physical bytes, with exclusive ends, aligned
to four bytes. All allocation sizes in the native core are words.

`preparePhysicalMemory({commonStart, commonEnd, allocations, recordCapacity})`
accepts fully resolved initial extents, rejects unknown sizes, overlaps and
zone-crossing allocations, requires the manager first in the common zone and
enough reserved metadata, then emits one free suffix and initial state words.
Every allocated LUMP and reserved range must appear in the input inventory.
Gaps before the free suffix remain reserved rather than being silently reclaimed.
Namespace/Thread size resolution is an upstream build responsibility: this helper
does not discover missing objects, resize designs, or read the live server.

Native C-list: SELF E, PhysicalMemoryState RW, PhysicalMemoryPool RW.
These are two backing views, not two more executables. Provision the pool view
over exactly the build-emitted free range and the state view over reserved
metadata outside it. State is six words followed by four words per record:

```
0 header/reserved
1 bump cursor (word offset)
2 pool extent (words)
3 pool base (physical bytes)
4 record capacity
5 next ticket (initially 1)
6... records: offsetWords, capacityWords, ticket, status
```

Record status: 0 unused, 1 allocated, 2 released. State is trusted private data.
Do not initialize an independent copy per Namespace.

## Evidence and remaining integration

Tests compile the source and execute real CALL/RETURN and LOAD/DREAD/DWRITE
instructions in private simulator RAM. They cover build exclusions, reservation,
clearing, release/reuse, stale and duplicate release, exhaustion, heap-pointer
preservation and free-space reporting. The fixture uses the existing simulator's
word-addressed descriptors while reporting physical byte addresses.

This is not evidence of byte-addressed RTL parity, cross-Namespace shared-code
bindings, entry serialization, the actual image-builder hookup, fault-cut
durability or live hardware. Those remain explicit integration work.
