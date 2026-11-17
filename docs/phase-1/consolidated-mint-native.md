# ide.consolidatedMint

Open **simulator/cloomc/ide.consolidatedMint.cloomc** using the IDE source-file
picker. Its declared identity is `ide.consolidatedMint`; the old `ide.Mint`
source and saved revisions remain unchanged.

This is one standalone native CLOOMC module, not a wrapper around MintCleaner.
It contains the slot-selection, generation-history, descriptor construction,
publication/read-back, exact target checking, invalidation and cleanup code.
Physical allocation/release use the separate shared PhysicalMemoryManager.
There is no competing internal physical allocator and no PassKey dependency.

## ABI

- CREATE: DR2 = power-of-two word count OR 4, DR3 = 3 (DATA RW).
  CR4 must be NULL for this no-source DATA slice. CR1 returns the DATA RW GT.
- DESTROY: CR2 is the target GT; no scalar slot argument is accepted.
  It finds and verifies the exact owned local object before invalidation.
  CR1 returns NULL.
- Successful RETURN uses DR1=0. Invalid inputs or failed invariants HARDFAULT.
- MakeOutform and MakeInform remain explicitly faulting unsupported methods.
  Consolidation does not solve their outstanding native identity/binding proof.

Each implemented call uses three programmer-reserved CR5 heap words starting at
entry DR5. It checks the last word before persistent mutation, advances DR5
while active and clears/restores the frame on normal return. Only scalar locals
(size, slot and physical address) are spilled across allocator calls.
Private raw token materialization is not placed in caller-accessible heap.
RTL CALL does not preserve the allocator caller's working scalar registers;
the explicit spills are necessary and tested.

## Bindings, not additional executable modules

| C-list row | Grant | Purpose |
|---|---|---|
| 0 | SELF E | Local executable identity |
| 1 | ide.MintBookkeeping RW | Reserved common-pool metadata view |
| 2 | ide.MintResult L | One-word view of the final word of that same metadata |
| 3 | ide.Namespace RW | Exact active ascending Namespace table |
| 4 | ide.PhysicalMemoryManager E | Shared allocation service |

Rows 1 and 2 describe grants into one reserved backing allocation, not separate
MintState/MintScratch LUMPs. The result view is an explicit native LOAD authority,
not raw M-control. Ordinary machine checks validate materialized Inform GTs;
this does not grant arbitrary Outform construction or bypass SR custody of M.

Bookkeeping is a power-of-two, header-sized allocation. Word 1 is the ticket
table offset, word 2 the local Namespace slot count, word 3 free-slot queue
cursor, word 4 queue end, word 5 reserved, and word 6 the history-table offset.
Queue entries begin at word 7. History and ticket tables each have slotCount
words. The final word is the private result location. Queue, history, tickets
and result must be disjoint. Native guards check these boundaries and the local
Namespace count before mutations. Never queue fixed slots 1–2 or non-owned slots.

History uses the retained existing format: bits 0–8 generation, bit 9 explicitly
never-used, bit 10 reserved/live. Build preparation supplies history; zero or
empty descriptors are not proof of a never-used slot. Physical allocator
tickets are stored by local slot after successful allocation and cleared after
release. This metadata view must belong to the same local Namespace as row 3;
it must not be shared across roots merely because slot numbers match.

Run-to-completion and serialized shared-manager calls remain required.
HardFault may abandon a reservation; no rollback or recovery is added.

## Verification and limits

`node simulator/test_consolidated_mint.js` checks standalone compilation,
dependencies, unresolved-method faults and canonical binary construction.

`python3 -m pytest tests/hardware/test_consolidated_mint.py -q` runs unchanged
compiled instruction words in byte-addressed ChurchCore RTL simulation:
CREATE, write/read, GT-only DESTROY, reuse, stale/NULL rejection, heap restoration,
and invalid layout/fixed-slot rejection. Memory and code writes are bounded to
disposable fixture regions. It uses the real native PhysicalMemoryManager,
not a host allocation or verification callback.

The source is generated reproducibly from the reviewed native Mint bodies by
`node scripts/build_consolidated_mint_source.js`; no generator or source include
is needed to open, edit or compile the emitted file. Regeneration overwrites
that candidate file deliberately; it never writes saved LUMPs.

Not yet established: saved-artifact acceptance, live bindings, cross-Namespace
service routing, hardware operation, general object CREATE modes or conversion
completion. The extra metadata views must be reconciled with the 16-slot design
before claiming that design is fully bound. No live save/install is performed.
