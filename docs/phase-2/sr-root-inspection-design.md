# SR bounded read-only root inspection

## Approved scope

On 16 November 2026 the user approved the **design scope** for SR to inspect
both Namespaces' relevant roots read-only. This supports the approved
[range-retention contract](range-retention-contract.md).

The user also approved **object-bounded read-only views with SR-enforced field
restrictions**. Hardware bounds the object; native SR code restricts which
fields the inspection operation reads. Do not add separate view objects solely
to split a Thread into header, homes and frame subregions.

This is an internal responsibility of the proposed RetireLumpM operation,
not a new public memory-reading API. No new method ordinal, permanent witness
table, final Namespace slot number, live grant, ISA instruction or RTL change is selected.
The current SR candidate does not implement this inspection.

The user subsequently approved **explicit local object-bounded R bindings for
peer Threads**. Each local SR's candidate view inventory names its peer objects
without changing the active Namespace. These are aliases of existing bodies,
not duplicate Thread allocations. The tracked candidate records three needed
views in Boot.Services and one in AliceMallory.Application, conditional on the
listed Thread membership. Physical bindings and local slot numbers remain
unassigned. This approval does not enlarge either table or provision grants.

The [saved-view inventory audit](sr-root-view-inventory-audit.md) now identifies
the six declared table/Thread views and the older saved-copy discrepancies.
Its findings are not native bindings or a complete root inventory.

## Access and evidence map

| Subject | Permitted inspection | Existing evidence / remaining dependency |
|---|---|---|
| Active Namespace | Validated table entries and table geometry | Current SR has Namespace RW and a configured table extent; inspection must use reads only |
| Other Namespace | Its own validated entries and geometry, under its own identity | Current SR imports do not establish this access; an actual native view binding is required |
| Each participating Thread | Header, protected stack indicator, capability homes and live protected frame chain | Bounded collector demonstrates native reads of explicitly provisioned Thread views; complete two-Namespace membership/bindings remain unproved |
| Declared capability-bearing objects | Fields needed to classify retained authority, under the object's admitted schema | No general heap scan is implemented; identify each relevant class or prove its exclusion |
| Live resolved registers/caches | Their effective extent, or proof of discard before inspection | Neither a raw saved GT nor a fresh Namespace lookup establishes this; hardware DREAD uses cached base/limit |
| Maintenance grants and memory masters | Custody, confinement and exclusion evidence | Not exempt merely because held by SYSTEM; receiver surrender remains Gate W |

The current `SRConfig` extent describes the active table, not a complete
cross-Namespace root roster. A caller-supplied list cannot establish completeness.
Root membership must be justified against the exact admitted Namespace/Thread
design and actual execution state. Build metadata may specify expected
membership, but is not a substitute for native access or current-state evidence.

### Concrete table-layout dependency

The current SR `_Descriptor` computes the table word offset as
`tableWords - 4 - 4 * slot` (descending). The existing
[Boot.Services design audit](../phase-1/boot-services-16-slot-audit.md) flags a
saved ascending-design/native-descending mismatch. Do not assume these represent
interchangeable physical layouts or silently select a new execution profile.
The exact admitted image must establish table origin, extent, entry order and
address units for **each** inspection view before using that lookup.

For example, a 16-slot table occupies 64 words: slot 1 is at word offset 56 in
that descending formula, versus offset 4 in an ascending table. A valid-looking
entry at the wrong offset is not evidence for the requested slot. This is a
layout-check example, not an approved placement or format change.

## Native read discipline

1. Establish the candidate's whole physical allocation from protected ownership
   state, and enter the already-required exclusive inspection/retirement window.
2. Validate the identity, bounds and permissions of each private inspection view
   against the admitted binding for its Namespace. Never accept an arbitrary
   caller buffer as a verified Namespace or Thread.
3. Read reference words as **data** through those views. Do not LOAD an inspected
   Outform, resolve it through Lazy Load, or use type-bit changes to manufacture
   an Inform. Loading a separately admitted inspection view is not loading the
   reference under examination.
4. Interpret each reference with its owning Namespace and restore context.
   Never reuse the active Namespace's extent or slot interpretation for its peer.
5. Derive the effective physical extent or a justified exclusion, then apply
   checked byte-range overlap against the whole allocation. Unknown origin,
   stale unresolved cache provenance or incomplete coverage cannot produce CLEAR.
6. Keep inspection and the subsequent validated retirement in the same exclusive
   sequence. Returning a scalar “clear” to an untrusted caller must not grant
   permission to invoke Release.

No debug read, simulator identity dictionary, raw caller-supplied address or
hidden host resolver may supply a missing native access path. Read-only design
approval does not authorize a SWITCH/CHANGE or scheduler alteration to obtain
that access.

## Thread geometry and bounded reads

Use the existing supported Thread layout; do not assume every Thread is 256
words. Current layout evidence identifies:

- Header at word 0 and protected stack indicator at word 17.
- Twelve saved capability homes at `[bodyWords - 12, bodyWords)`.
- A stack zone preceding those homes, whose extent comes from the validated
  header and whose live chain is checked against the protected indicator.

Validate supported size, zone separation, pointer bounds, frame-pair structure
and termination before following frame contents. Reject malformed geometry;
do not walk outside the validated stack or classify arbitrary heap words as
return frames. CR12–CR15 are runtime registers, not four additional saved homes;
their relevant authority needs its own coverage argument.

DREAD's object bound and the inspector's permitted field offsets are distinct
constraints. An R capability for an entire Thread is **not** hardware-enforced
access to just its header/homes/frames. The selected design uses private,
object-bounded R views and enforces the inspection read-set in native SR code.
Its proof must account for that broader trusted authority; it must not claim
sub-object hardware bounds. The existing active-Namespace RW import remains a
separate, broader authority, not evidence that an R-only view already exists.
Missing cross-Namespace view bindings remain explicit dependencies; this choice
does not silently create aliases, widen grants or establish a slot-budget fit.

For declared queue/heap/C-list storage, define its schema-specific bounded
reference fields before inspection. Do not grant generic heap-reading access
under the name of root inspection.

### Required native field guard

Each data read must satisfy both the admitted object's hardware bounds and
the native field rule **before** the read instruction is executed:

| Read class | Native field rule |
|---|---|
| Namespace entry | Validate the view's Namespace, table order/extent and slot; derive the four entry offsets with checked arithmetic |
| Thread header | Read only word 0 after validating the admitted Thread view and its extent; validate the supported header/layout before using it |
| Protected indicator | Read only word 17 after validating the Thread geometry; reject invalid indicator encoding before walking frames |
| Capability home | Read only one of the twelve validated tail homes; derive the offset internally, not from an arbitrary caller offset |
| Protected frame | Both words must lie in the validated live frame chain and stack zone; validate each frame/companion before following the next |
| Declared capability storage | Use the admitted schema's reference-field offsets, validated record count and checked strides |
| Any other field | No inspection read; fail closed rather than falling back to an unrestricted DREAD |

Validate fetched contents before using them to derive further reads. Object
identity, Namespace provenance, read class and offsets must come from the
validated inspection operation, not caller-supplied “trusted” or “allowed”
flags. Keep any helpers private: no new public `(object, offset)` read method.

This guard does not make an incomplete root inventory complete. In particular,
forbidding arbitrary heap reads is not proof that all heap-held authority is
irrelevant; unclassified storage still prevents CLEAR.

## Outputs and side effects

Expose only the retirement status already being designed, not raw GT words,
Thread contents, addresses or a transferable “proof” object. Internal diagnostic
evidence must not become a USER-readable root dump.

Inspection must not mutate Namespace descriptors, inspected Threads, capability
stores, allocator records or payload memory. Ordinary scratch/register effects
must obey the SR calling convention and must not leak inspection grants on
return. Any scratch or grant custody interrupted by a HardFault must remain
fail-closed; no rollback or successful collection is inferred.

RETAINED preserves the allocation. Missing evidence or malformed state stops
collection under the native fault contract. CLEAR is permitted only after all
reference classes and maintenance exclusions have been established, not merely
after this read loop finishes.

## Verification obligations

Before claiming implementation, observe the native read set: every read must
belong to a validated view and permitted field/record. Test wrong Namespace,
forged inspection view, mismatched extent, unsupported Thread geometry, invalid
frame links, out-of-schema offsets, missing Threads, and attempted grant leakage.
Include the existing different-slot alias counterexample and the cross-Namespace
range cases; a host-computed overlap result cannot implement the native check.

Test the distinction between hardware and software bounds explicitly: provision
an isolated object-wide R view, attempt an in-object but disallowed heap/data
offset through the native inspection path, and require rejection **before a
data read is issued**. Also test boundary offsets, arithmetic wrap, malformed
frame links into the heap, schema-count overflow and caller-supplied offsets.
An out-of-object fault alone does not test the approved SR field restriction.
Read tracing may observe the native implementation; it must not supply its
permission decision or filter disallowed reads after they have happened.

This document records source-inspected capabilities and design requirements,
not new test results. Gate R, cached-authority coverage and native MakeInformM
binding evidence remain incomplete. The next implementation input is the exact
admitted root/view inventory and its realizable native bindings; no additional
inspection permission needs to be inferred from this document.
