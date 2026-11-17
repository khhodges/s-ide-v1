# Boot.Services: 16-slot design audit

Design-only audit; no saved resize, binding, provisioning or activation.
The target is the agreed consolidated design, not the older saved device rows.

## Inventory and capacity

| Slot | Design entry | Policy |
|---|---|---|
| 0 | Metadata | Format header |
| 1 | Boot.Services | Fixed self-entry |
| 2 | Boot.Thread | Fixed starter; 256 words |
| 3 | Artix7 | Hardware group, including MControl, Ethernet and HDMI |
| 4 | AliceMallory.Application | Reference to the existing resident peer table |
| 5 | ide.Amoeba | Resident executable |
| 6 | ide.SecurityRegulator | Resident executable |
| 7 | ide.SelfTest | Lazy |
| 8 | ide.WukongCallHome | Lazy |
| 9 | ide.Mint | Consolidated, Lazy |
| 10 | ide.CapabilityTest | Lazy |
| 11–15 | Unassigned | Five entries for remaining requirements |

Sixteen entries cost 64 words / 256 bytes. Boot.Thread adds 256 words /
1,024 bytes: 320 words / 1,280 bytes subtotal, excluding every other object.
Each peer-table reference consumes an entry, not another table allocation.
The other Namespace needs its own reciprocal Boot.Services entry.

## Original requirements retained

The original first-test inventory includes Amoeba, SelfTest, WukongCallHome
and CapabilityTest. The later approved resident baseline adds SR; only Amoeba
and SR executable bodies start resident. Mint is retained as the later approved
consolidated lifecycle service. PkVerify is removed for this release.

Both Namespaces have separate local resident Amoeba/SR copies, not one shared
physical executable allocation. Namespace GTs belong in Amoeba's C-list.
The separate Lazy AppSystem LUMP and Alice/Mallory Threads belong to the
application-side audit; Boot must still be able to perform the agreed startup
and explicit cross-Namespace lazy-service route.

Lazy Resolve and Retirement, fresh Mallory attempts, fault evidence retention,
and Boot.Thread's preserved fault continuation remain functional requirements.
Naming a service does not prove those behaviors or determine their storage.

## Dependencies missing from a names-only count

- Consolidated Mint still needs authority over its managed pool. Metadata
  inside that pool removes separate state objects, not the pool itself.
  Exact descriptor placement remains open.
- The current SR candidate needs SRWork and SRConfig. Its two SRWork C-list
  grants name one object, not two. The approved Mint CR5 decision does not
  automatically remove SR's private workspace.
- The current fixed-allocation Amoeba candidate imports AmoebaTargets,
  AmoebaReceiver and AmoebaControl, plus USER/SYSTEM Thread references.
  Map these to the new design explicitly rather than automatically adding
  obsolete helper rows or treating matching slot numbers across roots as proof.
- Artix7 is one agreed design entry. Its bounded register map and grants,
  including receiver/control integration, still require implementation evidence.
- The SR candidate currently documents a descending Namespace descriptor
  view; the saved design is ascending. Shrinking the table does not fix that
  mismatch or establish a valid binding.

## Finding

The agreed named inventory fits 16 slots, leaving five unassigned entries.
A fully bound implementation fit is not yet established. If MintPool, SRWork,
SRConfig and all three Amoeba support imports each require distinct additional
entries, six are needed: one more than available. This is a conditional count,
not a requirement to preserve all six as separate objects.

Resolve that support-object mapping under the 16-slot target before claiming
slots 11–15 are free for arbitrary future allocations. Do not enlarge the
Namespace automatically or remove a required service to conceal a dependency.

Evidence: simulator/examples/amoeba_loader.cloomc;
docs/phase-1/security-regulator-native.md;
docs/phase-1/mint-consolidation-contract.md;
server/namespace_design_v1.py (16-slot schema and four-word entries).

## Follow-through: backing-object mapping

The recommended design below is a mapping proposal, not an implemented binding.
Keep slots 0–10 from the reviewed list. Use the five remaining entries as follows:

| Slot | Proposed use | Reason |
|---|---|---|
| 11 | Mint managed pool | Includes its reserved persistent metadata; not another executable |
| 12 | SR private workspace | One object with the existing separate S and RW grants |
| 13 | Amoeba target-capability table | Keeps per-target bounded grants, not unrestricted pool access |
| 14–15 | Reserved pending Artix7 transport mapping | Not advertised as freely allocatable yet |

SRConfig contains only the Namespace-table extent. For the ascending design,
derive that extent from validated Namespace metadata through SR's existing
Namespace capability instead of provisioning a separate configuration object.
The emitted metadata carries slotCount in its header; 16 slots means 64 words.
Native SR must validate the format, count and accessible extent and use
ascending slot addressing before this proposal can replace its existing
descending/config-backed implementation. Do not simply remove the import.

AmoebaReceiver and AmoebaControl are transport-facing imports, not an excuse
to add a second hardware group beside Artix7. Map their intended operations
under Artix7, but do not bind both names to the same raw GT and assume success:
the current source uses zero-relative register offsets, and the CLA1 transport
is explicitly not the installed CLP1/CSI1 hardware. Exact register/transport
mapping and rights are still missing. Retain 14–15 as contingency rather than
claiming they are either necessary extra hardware entries or proven free slots.
MControl must remain exclusively held by SR under the agreed custody rule.

The Amoeba SYSTEM Thread reference can target Boot.Thread where that is the
intended local service context. Its old single-USER loop is not the approved
multi-Thread, cross-Namespace scheduler. Do not substitute a foreign Thread's
slot number in the Boot table or create duplicate application Threads to make
that fixture bind.

### Additional saved-design blocker

The current design validator rejects kind=namespace outside slot 1, and the
projector treats every Namespace row as the local self-table at address zero.
Consequently the proposed peer row cannot yet be saved as a genuine distinct
Namespace reference with this schema. A peer-reference representation and
destination-aware projection/binding are required; disguising it as ordinary
data or removing the validator alone would not implement reciprocity.

### Updated conclusion

Latest demonstration decision: PhysicalMemoryManager is one shared service,
placed as the first LUMP in the common zone. It serves either Namespace
exclusively and runs each call to completion. It replaces the proposal that
Mint itself owns physical allocation; Mint remains consolidated for lifecycle
operations. Both Namespace inventories need an explicit binding to this
service, without allocating two independent managers.

For Boot.Services, slot 13 is the proposed PhysicalMemoryManager reference
instead of the provisional AmoebaTargets object. This fits the same 16-slot
budget only after the old fixed-target loader is replaced by the validated
on-demand allocation/binding path. This is not a claim that the current loader
can discard its Targets import today. Common-zone physical placement is
independent of the manager's Namespace slot number.

Every allocated LUMP, including the first LUMP (PhysicalMemoryManager), must
be excluded from further allocation across its complete allocated extent.
The build resolves all Namespace sizes and existing allocations, then supplies
the common free-space address range. Do not infer free memory at runtime from
empty slots or zero-filled bodies. Unresolved sizes or overlapping allocations
block the final range. Its exact address units, endpoint convention and binding
fields remain to be defined.
Bookkeeping and other reserved ranges are excluded as well.
The manager's startup availability cannot depend on
allocating its own initial storage through an unavailable instance of itself.
Exact startup placement and cross-root execution bindings remain to be specified.

Subsequent direction: both local Amoebas request space from one shared allocator
for the common memory pool. First-come, first-served is the proposed request
order, not a second independent allocation policy per Namespace. The proposed
on-demand destination grant can replace AmoebaTargets only after its native
binding/issuance path is implemented and tested; slot 13 remains provisional.
See mint-consolidation-contract.md for shared allocation ownership.

Sixteen slots remain the target: eleven listed positions including metadata,
three proposed backing entries, and two reserved transport contingencies.
No requirement to grow the table has been established. Neither native SR
metadata-derived geometry, Artix7 transport integration, nor peer-reference
binding is implemented by this audit. These are the concrete next changes
before a fully bound design can be claimed.
