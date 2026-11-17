# Lazy-Load Implementation

**Final-review draft — 16 November 2026**

This document consolidates the agreed direction, proposed end-to-end behavior,
existing abstraction methods and remaining implementation work.
**The complete native loop is not implemented or hardware-qualified.**
The final review endorses the KISS boundaries and fail-closed distinctions,
not the unresolved implementation contracts. Two central blockers are
**unproven safe invalidation before memory reuse** and **missing general
executable-LUMP installation**; these are not peripheral finishing work.
Reviewing this document does not authorize live provisioning, saved-LUMP
replacement, boot-image installation, FPGA programming or ISA/RTL changes.

## 1. Core decisions

**Direct reception selected:** UART first, with Ethernet sharing the same
protected write interface. Reserve private final storage before reception,
verify in place, then let SR bind and publish. See
[the direct-reception contract](docs/phase-2/direct-reception-contract.md).
Older staging/copy sequence descriptions below remain historical implementation
sketches, not the selected next-build sequence. No direct-path RTL or physical
implementation is claimed.

Direct reception inherits §9 gate 1's unresolved private-custody/reuse proof
**before the first received byte**, and adds a write-quiescence gate: receiver
authority must be surrendered and accepted writes drained before in-place
verification. Neither gate is discharged by selecting direct reception.

**Installation evidence resolution:** SR uses existing protected receiver
completion/ownership and stable received bytes, independently matched to SYSTEM's
pending request. The LLI1 proposal is retained for offline tooling only.
This selects the evidence interface, not its final register/grant mapping or
proof that installation/local binding has completed. Receiver fixed destinations
and Namespace-field assumptions remain to be reconciled.

1. **The Namespace and slot uniquely reference the designed LUMP.**
   The IDE already knows that assignment. Lazy Load does not need a separate
   dot.name or LUMP-ID lookup exchange.
2. The exact assigned artifact is required—not an automatic “latest revision.”
   Equal slot numbers in different Namespaces identify independent assignments.
3. The Outform's otherwise-empty four-word slot can be pre-provisioned with
   a short dot.name or a reference ID. “Empty” means no resident body binding,
   not necessarily four zero words. Its exact encoding remains to be specified;
   it does not add a separate ID-discovery step to the tunnel protocol.
4. **Amoeba owns loading and retirement. SR owns conversion checks.**
   MakeInformM never starts Lazy Load.
5. One shared PhysicalMemoryManager serves both Namespaces. Calls are
   serialized and run to completion; the manager does not implement a queue
   or concurrency control itself.
6. Retiring a body frees physical memory while preserving its Namespace slot
   and designed identity. **Retirement is not DESTROY.**
   The slot number is the LUMP's stable ID within its Namespace. Retirement
   changes residency, not that ID; reload binds the same ID to an available
   physical range. General MakeOutformM and rewriting every holder's GT are
   not prerequisites for this slot-based lifecycle.
7. The first retirement implementation covers only **unchanged read-only
   LUMPs with single-owner physical allocations**. Mutable/modified bodies
   and shared physical ranges remain resident; shared-range retirement is
   deferred. Sharing the allocator does not imply sharing each allocated body.
8. PassKeys are removed from this release. No new permanent native identity
   table or retained binding-witness mechanism is introduced by this plan.
9. Keep the KISS boundary: explicit retirement, no automatic LRU eviction,
   compaction, rollback, retry storms or fault-to-success recovery.
10. Successful API RETURN uses DR1=0; returned software rejection uses a
    nonzero status. Architectural HardFault remains a separate outcome.

Slot assignment identifies the intended object. It does **not**, by itself,
prove that its current resident descriptor is complete, current or valid.
Normal capability, generation, integrity and attribute checks remain required.

## 2. Namespace and memory arrangement

- Namespaces: **Boot.Services** and **AliceMallory.Application**, with
  reciprocal references.
- Boot.Services targets **16 slots: 64 words / 256 bytes** for its table.
  Boot.Thread is a separate **256-word / 1 KiB** allocation.
- Only slots **1–2** have fixed roles: Namespace self-entry and starter Thread.
  Slot 0 contains metadata. Other entries are customized per Namespace.
- Each Namespace has its own resident Amoeba and SR executable copies.
- **Artix7** is the agreed hardware security group, including UART, LED,
  Button, Timer, Ethernet, HDMI and M-control. Exact register/grant mapping
  is still an implementation dependency; SR retains exclusive raw M-control.
- The shared PhysicalMemoryManager is the **first physical LUMP in the common
  zone**, not Namespace slot 1.
- Build preparation resolves both Namespace sizes and every initial LUMP
  allocation before supplying the free range. Exclude **all allocated LUMPs**,
  including the manager, plus bookkeeping, reserved regions and alignment.
- A peer reference is not another physical allocation of the peer table.
  Likewise, equal names do not establish shared physical ownership.

The named design fits the 16-slot target, but the fully bound support-grant
layout has not been demonstrated. Do not silently enlarge the table or claim
all remaining slots are free. Existing candidate helper grants must be mapped
to the consolidated design, not copied into it automatically.

## 3. Abstraction responsibilities

| Owner | Responsibility |
|---|---|
| USER Thread | Original operation, exact target GT and resumable context |
| Local Amoeba / SYSTEM service | Pending request, residency decision, tunnel exchange, explicit retirement and scheduling handoff |
| IDE | Resolve the Namespace/slot assignment internally and deliver the exact selected artifact |
| Tunnel | Carry correlated REQUEST/DELIVER messages through the trusted IDE/board connection |
| Shared PhysicalMemoryManager | Reserve and release physical ranges; report available capacity |
| Consolidated Mint | Programmer-visible lifecycle; delegate executable installation to the common resident SR engine |
| SecurityRegulator | Own the resident executable installer; validate/publish local binding and perform conversion without initiating a fetch |

**Approved installation ownership:** resident SR performs executable
installation. Amoeba orchestrates the load and Mint delegates to the same
engine, avoiding a bootstrap dependency on loading Mint first. Exact grants,
the proposed InstallLumpM ABI and its implementation remain under review;
this decision does not make the installer or general executable CREATE exist.

These responsibilities are the target integration, not a claim that every
corresponding method already exists.

## 4. Minimal messaging

Only two application-level message kinds are needed for this first loop:

| Message | Direction | Contents / meaning |
|---|---|---|
| **REQUEST** | SYSTEM → IDE | Supply the LUMP assigned to the requesting Namespace and slot |
| **DELIVER** | IDE → SYSTEM | Matching LUMP bytes and required validation information, or explicit availability/error status |

Both belong to the same correlated transaction. Retain the established
session/request distinction so delayed or duplicate replies cannot satisfy a
different request, reset Thread or reassigned slot.

The earlier target-payload design uses the **four Namespace metadata words
plus the target slot**: five words / 20 bytes. These are not the four words
of the target's Outform slot. Session/request correlation and any necessary
generation information belong to the envelope, not a second identity lookup.
The exact framing, field encoding and native receive interface are unfinished.

There is no separate GET_ID/ID exchange, read-only retirement message,
load-complete acknowledgement or resumed-execution acknowledgement.
Transport framing, complete-message checks, session setup and connection trust
are still required. A request number is not an authentication credential.

**Trust contingency:** this design assumes an authenticated, integrity-protected
IDE/board transport boundary. That boundary has not been demonstrated by the
raw UART candidate. Session/request matching rejects duplicates, reordered
messages and replies from the wrong transaction; by itself it cannot defeat
an adversary who can forge or alter tunnel messages. Do not describe echoed
correlation fields as proof of sender identity or artifact authenticity.

If the IDE or assigned LUMP is unavailable, keep the request pending and the
USER on hold. An availability reply is not successful installation.

## 5. First half: request, install and resume

> **Inline blocker — executable installation:** this is a modelled sequence,
> not an executable happy path. `ide.consolidatedMint.CREATE` currently creates
> DATA RW objects only. The authorized primitive that installs and publishes
> the executable LUMP needed by step 6 does not yet exist in that module.
> Passing DATA lifecycle tests cannot establish this half of Lazy Load.

1. **Encounter the Outform.** Preserve the original GT, operands, Namespace,
   Thread and instruction location. For CALL, suspend before committing CALL:
   no callee frame, callee-context installation or advance past that CALL.
   Do not treat an architectural HardFault as this resumable event.
2. **Accept the pending operation.** Amoeba retains one pending request for
   the blocked USER, with the original reference and correlation context.
   Other eligible USER Threads may proceed; while Amoeba executes, USER code
   does not execute concurrently.
3. **Check residency first.** If the same designed object already has a valid,
   completed local binding, use it without an IDE exchange or new allocation.
   Another holder's remaining Outform does not require another download.
4. **REQUEST the assigned LUMP.** Send Namespace plus slot once. The IDE
   resolves its existing assignment internally and returns DELIVER.
5. **Validate delivery and ensure capacity.** Accept only the complete,
   correlated artifact for that assignment. If space is insufficient, use
   the explicit retirement sequence below before allocating. Do not invoke
   Allocate, catch its HardFault and reinterpret that fault as “try eviction.”
6. **Allocate and install.** Obtain a suitable range from the shared manager.
   Copy/validate the full object and perform authorized local binding.
   Recheck the original request before publication. No USER execution or
   executable grant may observe a partially installed object.
7. **Publish and convert.** The authorized writer completes the descriptor.
   SR verifies the completed binding belongs to the original reference and
   current generation, then converts the selected Outform to Inform.
   Preserve SR-entry attributes apart from necessary representation fields.
   Keep the transaction's evidence through this handoff, without adding a
   permanent binding-witness table.
8. **Resume normally.** Make the USER eligible. When selected, execute its
   original suspended instruction with ordinary capability checks. Do not
   replay preceding instructions, skip the operation or resume a HardFault.
9. **Close once.** Release pending-request ownership after the conversion and
   scheduling handoff. Duplicate replies must not allocate, publish or execute
   twice. The installed LUMP remains resident until explicitly retired.

## 6. Second half: retire A, use the space for B, reload A

> **Inline blocker — safe memory reuse, highest priority:** no general
> invalidation mechanism has yet been established for the shared-pool loop.
> PhysicalMemoryManager.Release must remain unreachable until all authority
> that could reach A's old physical range is either proven absent or safely
> invalidated. Descriptor replacement, a proposed version change, or an
> acceptance-test name is not that proof. This section is not approval to
> release memory under an assumed invalidation mechanism.
> The mechanism is to be selected in §9 gate 1 before the §10 proof obligation
> can be discharged.

```text
Access absent B → hold USER → REQUEST B → DELIVER B
                                            |
                                    Enough suitable space?
                                      /             \
                                    yes              no
                                     |                |
                                     |       Select eligible A
                                     |       Protect continuations
                                     |       Remove resident access
                                     |       Keep A's Namespace slot
                                     |       Release A's physical range
                                      \              /
                                       Allocate B
                                       Install and bind B
                                       Convert and resume

Later access to A → REQUEST A → allocate available space → reload and resume
```

### Retirement sequence

1. **Select A explicitly.** It must be read-only and unchanged from its
   admitted artifact. Do not select a modified body to make space.
2. **Check continued use.** Protect executing service code, RETURN frames and
   suspended continuations across both Namespaces. Exclusive Amoeba execution
   removes concurrent USER execution, not the need to protect retained
   continuations. Shared physical ranges are outside this first retirement
   scope and must remain allocated; their ownership/retention mechanism is
   deferred. Single-owner allocations still require all relevant reference
   and continuation checks.
3. **Remove usable resident access before freeing.** Use the authorized
   lifecycle path to leave A nonresident while retaining its slot assignment.
   Old Inform GTs or cached contexts must not retain access to reused memory.
   Merely overwriting descriptor words is not proof of safe invalidation.
4. **Release A.** Call PhysicalMemoryManager.Release with its physical byte
   address and exact allocation ticket. Do not call Mint DESTROY: A's slot
   and identity must survive.
5. **Allocate B.** Reuse available capacity if it fits. B retains its own slot;
   it does not take A's slot. No splitting, compaction or coalescing is assumed.
6. **Reload A later.** The same Namespace/slot still selects the same artifact.
   The normal REQUEST/DELIVER path reloads it wherever space is available,
   not necessarily at its former physical address.

For this unchanged read-only scope, the IDE already holds the reloadable
artifact. **No body upload or custody acknowledgement is needed.**
Mutable/modified retirement is outside this first implementation; a later
extension must secure durable custody before releasing changed contents.

If no eligible retirement provides sufficient capacity, do not free protected
objects or report success. Use the established resource-failure path.

### Version semantics and the existing candidate

The bounded `ide.AmoebaReadOnly` candidate does **not** increment a slot's
version during retirement/reload. `Retire` records intent without freeing;
`Collect` checks retained references and may refuse reclamation;
`PublishDescriptor` writes the preconfigured location and its integrity value,
preserving version/identity fields. Its approach relies on conservative
retention rather than blanket revocation of every existing Inform.

That is the concrete candidate baseline, not proof that its reference coverage
is sufficient for the new two-Namespace shared-pool system. The final contract
must explicitly settle whether this unchanged-version approach is retained and
prove that no old resolved authority survives reuse. If it cannot, stop for
design review; do not silently introduce a version increment or claim that
preserving designed identity automatically invalidates old physical access.

### Exclusive-execution contingency

The protection argument is conditional on serialized SYSTEM/Amoeba execution
and no concurrent USER execution during its lifecycle operations. The manager
also depends on callers providing serialization. Neither condition is a
general architectural concurrency guarantee.

The exclusive execution window must cover the relevant root checks, binding
transition and physical-release decision. Saved RETURN frames and suspended
continuations still matter even when no USER is currently executing. Adding
parallel execution, reentrant lifecycle handlers or another asynchronous writer
requires a new argument for reference coverage and publication/release ordering
before reuse is enabled.

## 7. Conversion and failure contract

| Condition | Required outcome |
|---|---|
| Valid Inform passed to MakeInformM | Retain exact Inform; DR1=0 |
| Valid Outform with completed local binding | Convert that selected GT; preserve entry attributes; DR1=0 |
| NULL | Retain NULL; nonzero DR1 |
| Missing or unfinished local binding | Retain exact Outform; nonzero DR1; no SR-initiated fetch |
| IDE/artifact unavailable | Outer request remains pending; USER stays on hold |
| Wrong-context, stale or duplicate reply | No allocation/publication/resumption based on that reply |
| Wrong artifact or failed validation | Reject; do not expose partially installed authority |
| Interrupted installation | No partial grant or resume; no automatic rollback is assumed |
| Protected or modified retirement candidate | Keep its body allocated |
| Architectural HardFault | Preserve the established fault behavior, not success or automatic retry |

For SR's indexed conversion contract, DR1 selects the caller's CR[n].
Allowed indices are **0–4 and 7–10**; protected registers are excluded.
On return DR1 becomes status. Attribute preservation is measured at SR entry,
after CALL's architectural B clearing; no pre-CALL B recovery is required.
F is shared Namespace authority, not a token bit to rewrite.

The exact native completed-binding evidence/read interface remains unresolved.
An IDE response, matching numeric slots, the old 32-bit cache token, or a type-bit
edit alone is not implementation evidence of a completed conversion.

## 8. Where the methods are coded today

All paths below are relative to the project root.

| Abstraction / methods | Source | Current status |
|---|---|---|
| `ide.PhysicalMemoryManager`: `Allocate`, `Release`, `GetInfo`, `CanAllocate` | `simulator/cloomc/physical_memory_manager.cloomc` | Native implementation; new read-only capacity preflight verified in simulator and RTL |
| `ide.AmoebaReadOnly`: `EnsureResident`, `Retire`, `Collect` | `simulator/examples/amoeba_readonly_lifecycle.cloomc` | Native bounded lifecycle candidate: one reusable block, selected equal-sized targets and private configuration; not integrated with the shared manager |
| `ide.AmoebaReadOnly` helpers: `Select`, `OpenImage`, `CloseImage`, `CheckDescriptor`, `PublishDescriptor`, `CheckRoots` | Same lifecycle source | Candidate-specific support methods, not the final shared-pool integration |
| `ide.Amoeba`: `Run`, `EnsureResident` | `simulator/examples/amoeba_loader.cloomc` | Earlier fixed-allocation loader; no retirement or allocator reuse |
| `ide.AmoebaStartup`: `Start` | `simulator/cloomc/amoeba_startup.cloomc` | Startup/application handoff, not the complete loading service |
| `ide.consolidatedMint`: `CREATE`, `DESTROY` | `simulator/cloomc/ide.consolidatedMint.cloomc` | Implemented DATA lifecycle using the shared manager |
| `ide.consolidatedMint`: `MakeOutform`, `MakeInform` | Same consolidated source | Explicit faulting placeholders, not completed conversions |
| `Tunnel`: `Register`, `Send`, `Receive`, `Fault` | `simulator/cloomc/Tunnel.cloomc` | Partial raw UART operations; not a complete framed transport |
| `Tunnel`: `Fetch`, `Call` | Same Tunnel source | Explicit NOT_IMPLEMENTED outcomes; no complete artifact fetch or remote call |
| `ide.SecurityRegulator`: `LOADM`, `SAVEM`, `SWITCHM`, `MintM`, `SetB`, `IncrementVersion`, `SetNear`, `SetFar` | `simulator/cloomc/security_regulator.cloomc` | Native helper candidate; complete cross-Namespace qualification is not established |
| SR `MakeInformM`, `MakeOutformM` | Not exported in the SR source | Required conversion contracts, not implemented methods |

### Existing allocator ABI

| Method | Input | Successful output |
|---|---|---|
| Allocate | DR2=requested words | DR1=0, DR2=physical byte address, DR3=allocation ticket |
| Release | DR2=physical byte address, DR3=ticket | DR1=0 |
| GetInfo | None | DR1=0, DR2=free words, DR3=largest free block |
| CanAllocate | DR2=requested words | DR1=0 if possible, 18 if no space; DR2 preserved, DR3=selected capacity or 0; no mutation |

Tickets prevent stale release after reuse; they are bookkeeping, not PassKeys.
The allocator reuses whole released records or allocates from the remaining
suffix. No splitting/coalescing is implemented. Free-word totals do not
guarantee an allocation: block size and record capacity also matter.
Malformed requests and exhaustion currently HardFault.

### Existing consolidated Mint scope

- CREATE currently supports DATA RW, not general executable LUMP installation.
- DESTROY identifies the target by **CR2 GT**, not a caller-supplied slot.
- Three caller-reserved CR5 heap words preserve scalar locals across allocator
  calls; normal return clears the frame and restores DR5.
- Persistent bookkeeping and the one-word result materialization view are
  grants into reserved backing storage, not separate MintCleaner executables.
- No MintCleaner or PassKey dependency.
- Previously verified: standalone compilation and **eight isolated RTL tests**.
  Compiled default allocation was **1,024 words / 4 KiB**; this is not a claim
  about every embedded-source/export profile or a live installed image.
- Existing saved Mint revisions were not replaced by creating this source.

## 9. Missing integration and release gates

The review recommends the following priority order. Version semantics are a
dependency of the first safety argument, not permission to implement retirement
before settling them.

1. Name the memory-reuse safety mechanism and demonstrate its coverage.
   **Approach selected:** [Namespace-aware physical-range retention](docs/phase-2/range-retention-contract.md).
   **Coverage still open:** exact root inventory, native inspection authority,
   cached-reference handling and justified maintenance-view custody.
2. Implement and verify general executable-LUMP installation.
3. Close the retirement/reload version contract explicitly.
4. Establish Outform ingress and safe suspension without relabeling HardFault.
5. Implement tunnel framing and prove its trust/correlation boundary.

Transport work may be staged later, but trusted delivery is still a prerequisite
for accepting real external messages; it is not optional at integration.

| Gap | What must be demonstrated |
|---|---|
| Outform event ingress | Safe suspension before the original operation commits, under the authorized ISA/RTL scope |
| Tunnel transport | Framed REQUEST/DELIVER, correlation, trusted message admission, complete native receive and unavailable-delivery behavior |
| Amoeba adaptation | Replace the fixed/single-block candidate assumptions with shared-manager calls without preserving obsolete helper tables automatically |
| General LUMP installation | Native authorized destination grants, complete artifact validation and publication; DATA CREATE is insufficient |
| SR conversion | Exact completed-binding evidence, selected-register update and unchanged-source rejection |
| Retirement | Safe removal of live/cached authority and continuation protection before physical reuse |
| Namespace binding | Actual two-Namespace service grants and support storage fit the agreed layout |
| Resumption | Original operation runs once after admitted completion, with normal checks |

**Current hardware boundary:** native Outform LOAD fails closed with
`OUTFORM_UNAUTH`; even M-authorized LOAD is not a raw Outform installation
primitive. The desired suspend/resume path cannot be claimed by relabeling
that fault. If completion requires ISA/RTL changes, stop for separate review.

**Scope correction:** general MakeOutformM is not a blocker or prerequisite
for this loop. The retained Namespace slot is the LUMP ID across absence,
residency, retirement and reload. The lifecycle must implement safe changes
to that slot's resident binding, not manufacture a new identity or rewrite
every holder into an Outform. The independent requirement to prevent stale
physical access before reuse remains; this correction does not claim that
the runtime absence/resumption or invalidation paths have been verified.

## 10. Verification and final-review checklist

### Existing focused checks

```sh
node simulator/test_physical_memory_manager.js
node simulator/test_consolidated_mint.js
python3 -m pytest tests/hardware/test_consolidated_mint.py -q
node simulator/test_amoeba_readonly_lifecycle.js
node simulator/test_security_regulator.js
node simulator/test_lazy_install_record.js
node scripts/test_lazy_load_candidate_build.js
```

These cover their respective components/candidates. They are not a passing
end-to-end integration result, and were not all rerun for this document-only
consolidation.

Subsequent implementation checks passed for native CanAllocate and the
decoded installation-record codec. The Mint/allocator RTL suite now has ten
passing cases, including preflight success/NO_SPACE. Existing SR and bounded
read-only Amoeba checks also passed. These are component results, not native
end-to-end acceptance.

All seven current sources pass standalone source encoding. That is not
equivalent to IDE compilation: the audit now also runs the trusted hierarchy
permission policy. The programmer-approved trusted definition
`"ide.Artix7.UART": ["R", "W"]` is now configured in this workspace,
clearing the missing-definition rejection. This environment-local configuration
is separate from compiled artifacts and physical bindings.
Tunnel declares the approved `ide.Tunnel` and bounded `ide.Artix7.UART` import;
these names do not establish its new-design hardware binding.
It emits no binary for a failed source and explicitly reports
`readyForBitstream: false`. The codec performs structure/digest checks only,
not transport authentication or native SR admission.

### Required integrated acceptance

- [ ] Cold REQUEST/DELIVER installs the exact assigned LUMP and resumes once.
- [ ] Already-resident Outform conversion does not download or allocate again.
- [ ] Valid Inform, NULL and unfinished binding follow the conversion contract.
- [ ] Wrong artifact, stale/duplicate reply and reused slot cannot grant access.
- [ ] Equal slot numbers in the two Namespaces remain distinct.
- [ ] Retire A, install B, then reload A at a different address.
- [ ] Old references cannot access B through A's released physical range.
      This test demonstrates the property for the exercised cases; it does
      not by itself discharge the §10 memory-reuse proof obligation.
- [ ] Executing bodies, RETURN frames and suspended continuations are protected.
- [ ] Modified/mutable bodies are not retired.
- [ ] Capacity failure does not become automatic unsafe eviction or rollback.
- [ ] Native execution uses exact compiled bytes, not host identity-map or
      instruction-translation substitutes.

### Review disposition

The supplied final review supports the fail-closed behavior, residency check
before network exchange, retirement/DESTROY separation, unchanged read-only
scope, and distinction between success, software rejection and HardFault.
It does **not** approve the unresolved methods or release gates.

| Review concern | Disposition in this revision |
|---|---|
| Unspecified invalidation before memory reuse | Promoted to an inline blocker in §6 and highest-priority gate; no new mechanism selected |
| Retirement version semantics | Documented the unchanged-version candidate and its retention-based approach; generalization remains unapproved |
| Exclusivity mistaken for architectural concurrency safety | Added explicit execution/serialization contingencies and re-review triggers |
| Correlation mistaken for transport authentication | Separated transaction matching from the assumed trusted transport boundary |
| DATA CREATE mistaken for executable installation | Promoted missing executable installation to an inline blocker in §5 |

Before approving memory release, the safety argument must:

- Enumerate every source of resolved access to the old physical range in both
  Namespaces, including live/saved CRs, caches and retained continuations.
- Show which references force retention and which can be invalidated by the
  named native mechanism, including how omitted reference classes are excluded.
  The mechanism is to be selected in §9 gate 1, not assumed by this obligation.
- Establish the ordering from exclusive checks through descriptor transition
  to Release, with no surviving access or intervening unaccounted writer.
- State the version behavior and demonstrate retire-A/reuse-for-B/reload-A
  without old A authority reaching B, using exact native execution.

These are proof obligations, not a new implementation or test PASS.
Confirm the behavior and ownership before treating remaining interfaces as
approved contracts. Wire layout, completed-binding proof, safe invalidation
and hardware ingress remain explicit gates.

**No full native end-to-end completion, live binding, installation or physical
hardware acceptance is claimed.**

## Supporting documents

- [Proposed Lazy-Load API](Lazy-Load%20API.md) — method ownership, source ordinals,
  register contracts, status codes, dependencies and compilation plan; pending
  review, not implemented or a substitute for the safety gates.
- [SR.InstallLumpM contract](docs/phase-1/sr-install-lump-api.md) — concrete
  input/return record, private grants, native admission and publication phases;
  no implementation or live bindings.
- [Detailed Outform loop](docs/phase-1/outform-tunnel-loop.md)
- [PhysicalMemoryManager](docs/phase-1/physical-memory-manager-native.md)
- [Consolidated Mint](docs/phase-1/consolidated-mint-native.md)
- [Native SecurityRegulator](docs/phase-1/security-regulator-native.md)
- [Boot.Services 16-slot audit](docs/phase-1/boot-services-16-slot-audit.md)

Earlier ID-before-fetch proposals are superseded by this slot-based
REQUEST/DELIVER design. Historical candidate layouts remain evidence of their
own tests, not approval to copy those layouts into the final build.
