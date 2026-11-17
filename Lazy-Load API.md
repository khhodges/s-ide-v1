# Lazy-Load API

**Contract proposal for review — 16 November 2026**

**Ownership approved:** resident SecurityRegulator owns executable installation.
The remaining API and native-mechanism details are still under review.

**Direct reception selected:** see
[the shared UART/Ethernet contract](docs/phase-2/direct-reception-contract.md).
SR reserves final storage through the shared manager before reception, verifies
the received bytes in place, then binds and publishes. Staging-view, copy and
post-receive-allocation sketches below are superseded in direction and require
ABI reconciliation; the direct path is not yet implemented.

Reception is gated on private-custody/reuse proof before its first byte.
In-place verification additionally requires structural receiver write-authority
surrender, drained accepted writes and exclusion of other writers. These are
open proof obligations, not implemented API guarantees.

**Installation evidence selected:** use the existing receiver's protected
completion/ownership and received-byte custody, checked independently against SYSTEM's
pending request. LLI1 is offline tooling only, not a second native installation
record. Delivery-view/handle register sketches below must be reconciled with
the actual receiver before being frozen. This does not prove completed binding
or approve new RTL, grants, placement or physical operations.

Purpose: define the missing native abstraction interfaces before implementing
them, then compile each implementation as a self-describing CLOOMC LUMP.
This is an API proposal, not implemented methods, approved new bindings, or
permission to change ISA/RTL, saved artifacts or live hardware.

The behavioral authority is [Lazy-Load Implementation](Lazy-Load%20Implementation.md).
Namespace/slot identifies the designed LUMP; no separate ID exchange, PassKeys,
general MakeOutform prerequisite or permanent binding-witness table is added.

## 1. Ownership and the bootstrap decision

| Abstraction | Responsibility |
|---|---|
| `ide.Amoeba` | Requests, waiting USERs, explicit retirement choices, completion and resumption |
| `Tunnel` | REQUEST/DELIVER framing and local receive-buffer ownership |
| `ide.PhysicalMemoryManager` | The one shared physical allocator |
| `ide.SecurityRegulator` | Native mechanical binding checks, protected publication and safe retirement |
| `ide.consolidatedMint` | Programmer-visible object lifecycle; delegates executable installation to the same native installation engine |

**Approved bootstrap ownership:** put the mechanical
executable-installation engine in the already-resident SR, callable by the
local Amoeba and authorized Mint. Mint's new InstallLump method delegates to
that engine; it does not duplicate the installer.

This avoids “load Mint by calling the absent Mint,” preserves lazy Mint
residency, and adds no new executable abstraction. Amoeba orchestrates; it
does not contain a second installer. SR's exact private data/service grants,
storage placement and admission checks still need specification and review.
This ownership approval does not approve live grants or every proposed API
detail. Do not duplicate the engine, silently make Mint resident, or use a
host-side bootstrap bypass.

Cold-load call graph under the approved ownership:

```text
admitted Outform miss
  → resident Amoeba.EnsureResident
  → Tunnel.Request
  → Tunnel.PollDelivery
  → Amoeba.HandleDelivery
  → resident SR.InstallLumpM
      → shared PhysicalMemoryManager.CanAllocate / Allocate
      → validate, copy and publish using native private helpers
  → SR.MakeInformM through the verified original-context adapter
  → original USER operation becomes eligible
```

Tunnel's callable code and receive/control path must also be available before
this graph runs. Its residency/Artix7 binding is not yet established by naming
the abstraction. A transport that needs the same unavailable Lazy Load service
would be a second bootstrap cycle.

## 2. Common ABI for new and adapted methods

- DR0 is zero. DR1 is status on ordinary RETURN.
- Inputs are consumed before DR1 is overwritten. Results use DR2/DR3 and
  explicitly declared capability result registers.
- New lifecycle APIs preserve CR5 and restore DR5 on every ordinary return.
  DR4 and DR6–DR15 are scratch; callers must spill live scalar locals.
  Do not assume hardware CALL preserves them.
- Capability inputs/results and RETURN keep masks are explicit. Never retain
  a private pool, Namespace-write or bookkeeping grant in a public result.
- Ordinary failure leaves the selected source GT and caller-owned data
  unchanged. Architectural HardFault has no automatic rollback guarantee.
- All bounds are words unless explicitly described as physical byte addresses.
- Namespace is implicit in the correctly bound local service instance.
  A target slot supplied to a service is a reference, not a new access grant.
  The two Namespaces never share a slot-indexed state table by coincidence.
- Allocation tickets, request numbers and buffer handles are bookkeeping,
  not capabilities, credentials or object identity.
- All mutating installation/retirement entries are privileged service calls.
  Their actual caller/grant admission must be defined natively; a caller-written
  “verified” flag or synthetic context record is not accepted as authority.

Existing methods keep their documented contracts until explicitly adapted.
In particular, existing SR scratch-register usage and legacy Tunnel DR1 payload
returns must not be represented as already conforming to this new ABI.

### Status numbers for the new interfaces

| DR1 | Meaning |
|---|---|
| 0 | OK: the method's documented postcondition is complete |
| 16 | PENDING: original operation remains suspended |
| 17 | NO_MESSAGE: no complete deliverable message is available |
| 18 | NO_SPACE: allocation cannot currently be satisfied |
| 19 | RETAINED: references/continuations prevent retirement |
| 20 | MODIFIED: body differs from the admitted artifact |
| 21 | OUT_OF_SCOPE: mutable or shared physical allocation, or unsupported profile |
| 22 | STALE: wrong session, request, reference generation or completed transaction |
| 23 | INVALID_ARGUMENT: malformed scalar/record input |
| 24 | MISMATCH: wrong Namespace, assignment, artifact or binding |
| 25 | UNAVAILABLE: session/artifact/required service unavailable |
| 26 | BUSY: service or borrowed receive buffer is in use |
| 27 | NULL_SOURCE: no conversion target |
| 28 | NO_BINDING: requested object has no completed resident binding |

These new values avoid reassigning existing SR codes, including version
exhaustion status 1. Existing Allocate/Release HardFault behavior is unchanged.
Normal statuses do not downgrade hardware permission, integrity or context
faults. For InstallLumpM and RetireLumpM, anticipated returned rejection must
occur before persistent mutation; an unexpected failure after mutation faults
closed and never returns success.

## 3. Method numbering and clean binary dispatch

Numbers below are **source method ordinals**, not encoded selector bit patterns.
`CALL CRx, #0` selects the first method; the canonical compiler encodes the
appropriate nonzero dispatch selector. Every callable LUMP is emitted with
its canonical header and method-routing table.

Keep existing ordinals in their current source, including private SR entries.
The current compiled SR has public methods 0–7 and private methods 8–13;
the proposed additions therefore start at **14**, not 8.
Private dispatch entries remain non-public. New callers use declared C-list
PetNames and validated method metadata, not guessed offsets or physical slots.

The proposed expanded `ide.Amoeba` preserves the older loader's 0–2 ordinals.
`ide.AmoebaReadOnly` is a separate candidate: reuse its reviewed bodies and
lessons, not its different method numbering or fixed-block configuration.

## 4. Amoeba API

| Ordinal | Method | Inputs | Successful output / behavior | State |
|---|---|---|---|---|
| 0 | Run | Bound service configuration; trusted event/receive ingress | Serialized service loop; no ordinary “operation completed” RETURN | Adapt existing |
| 1 | EnsureResident | DR2=target slot; DR3=waiting USER index | DR2=slot, DR3=resident words; binding ready, or PENDING with USER retained | Adapt existing |
| 2 | UserStart | Existing configured USER entry authority | Existing startup handoff | Preserve |
| 3 | Retire | DR2=target slot | Record explicit retirement intent; **no physical release** | Adapt candidate |
| 4 | Collect | DR2=target slot | Perform eligible collection through SR; DR2=released words | Adapt candidate |
| 5 | HandleDelivery | CR1=R view of borrowed complete delivery; DR2=buffer handle | Consume matching transaction, install or retain pending state | New |

### EnsureResident

The USER index selects an already-configured Thread, not a caller-created
context. The original GT, operands and uncommitted instruction must have been
captured by the trusted ingress path. A forged software record is rejected.

Check local completion first through SR.InspectBindingM. If already resident,
do not send, allocate or download. If absent, assign one correlated pending
request and call Tunnel.Request. Return PENDING while retaining the USER.
Repeated handling of that pending operation must not send another logical
request. An unavailable transport leaves the operation pending, not completed.

### Retire and Collect

Retire records intent. Collect invokes SR.RetireLumpM only for that intent and
handles RETAINED, MODIFIED and OUT_OF_SCOPE without releasing memory.
There is no automatic victim selection. Candidate selection remains explicit.
Shared physical ranges and modified/mutable bodies stay allocated.

### HandleDelivery

Match the full pending context before installation. Reject stale/duplicate
deliveries without allocation. An unavailable-artifact status retains the USER.
After successful installation, complete conversion and the scheduling handoff
once. The receive-buffer owner releases it after this call stops reading it;
ordinary error paths must not leak ownership.

The USER context handoff is **not** accomplished merely by calling SR with a
copy of a register number. The original-context adapter must be verified:
SR's approved index refers to its caller's CR[n], whereas a blocked USER may
not be that caller. Do not LOAD an Outform from a saved home to bypass this
problem, fabricate protected frames or rewrite arbitrary Thread storage.
This adapter and the native event register map remain explicit ingress gates.

## 5. Tunnel API

Preserve the existing entry names/ordinals 0 Register, 1 Send, 2 Receive,
3 Fault, 4 Fetch, 5 Call. Their partial implementations are not this transport
contract. Register's proposed revised ABI below requires explicit caller
migration in the new candidate; no saved caller is silently rebound.

| Ordinal | Method | Inputs | Ordinary output | State |
|---|---|---|---|---|
| 0 | Register | CR1=R boot/session-setup context | OK: DR2/DR3=low/high words of established IDE-issued session; PENDING/UNAVAILABLE otherwise | Adapt existing |
| 6 | Request | CR1=R request view | OK when the complete REQUEST is accepted for transmission; BUSY/UNAVAILABLE otherwise | New |
| 7 | PollDelivery | None | OK: CR1=R complete delivery view, DR2=handle, DR3=record words; NO_MESSAGE/BUSY otherwise | New |
| 8 | ReleaseDelivery | DR2=borrowed handle | OK when local receive storage is released | New |

Register belongs to trusted transport startup, not each LUMP request. For a
shared receiver, establish one transport session for both Namespace services;
one Namespace must not reset the other's session during ordinary requests.
Reject zero/unestablished or stale setup results. The boot context includes
the configured transport endpoint and existing startup/fault information;
its exact data layout and fresh-setup admission remain part of the wire/storage
freeze. This adds no per-LUMP identity or completion exchange.

Request acceptance does not mean remote receipt or successful installation.
The caller keeps an unsent request pending on BUSY/UNAVAILABLE; no USER-level
instruction replay or automatic repeated network submission is introduced.

PollDelivery exposes only a complete, transport-admitted record. Incomplete
fragments stay private. A returned R view remains stable until ReleaseDelivery;
only one borrowed delivery per receiver is required for the first implementation.
Reject a stale/foreign handle without releasing another transaction's buffer.
The grant must be bounded to this message, not the whole receiver or MMIO.

ReleaseDelivery is a **local method**, not another tunnel message or network
acknowledgement. It must not allow the old borrowed view to read a later
message: the native lifetime/binding mechanism needs verification.

### Logical records

Use one versioned framing format for REQUEST and DELIVER. No extra GET_ID
message. These are required fields, not a claim that an existing wire layout
already implements them:

- **Request:** format version; Namespace metadata words 0–3; target slot;
  source reference generation; session identity; request number.
- **Delivery:** echoed request context; availability/result status;
  artifact profile; exact payload length; exact assigned-artifact validation
  information; payload bytes when available.
- **Pending operation, SYSTEM-private:** request context; configured USER
  identity/version; original uncommitted operation and target; lifecycle phase.
  Reuse admitted protected context rather than inventing a second full register bank.

The earlier 20-byte Namespace/slot target payload remains intact. Correlation
belongs in the envelope. The existing session design uses a 64-bit session and
32-bit non-reused request number; the complete packet layout, byte order,
fragmentation, setup and trust admission must be frozen before transport code.
Neither a request number nor a sender-provided “validated” bit authenticates data.

## 6. Shared PhysicalMemoryManager API

| Ordinal | Method | Inputs | Successful outputs | State |
|---|---|---|---|---|
| 0 | Allocate | DR2=requested words | DR2=physical byte address, DR3=ticket | Existing |
| 1 | Release | DR2=physical byte address, DR3=ticket | No payload | Existing |
| 2 | GetInfo | None | DR2=free words, DR3=largest free block | Existing |
| 3 | CanAllocate | DR2=requested words | DR2=requested words preserved; DR3=selected record capacity words; no reservation | Implemented and tested offline; saved LUMP unchanged |

CanAllocate checks the same whole-record/remaining-suffix policy as Allocate,
including availability of a metadata record. It returns NO_SPACE without
mutation, not an allocation HardFault to be caught as flow control.
No scan-induced compaction, splitting, coalescing or automatic retirement.

Its result is not a lease. Keep the execution route exclusive from the
successful capacity check through Allocate; otherwise recheck. GetInfo alone
does not guarantee a satisfiable allocation. Existing Allocate and Release
retain their fail-closed handling of malformed state, exhaustion and bad tickets.

## 7. SR API

Keep existing public methods 0 LOADM, 1 SAVEM, 2 SWITCHM, 3 MintM, 4 SetB,
5 IncrementVersion, 6 SetNear, 7 SetFar, and private entries 8–13 unchanged
in ordering. Align the new candidate's Namespace access to the intended
ascending layout; the current descending helper is not a compatible binding.

| Ordinal | Method | Inputs | Successful outputs | State |
|---|---|---|---|---|
| 14 | MakeInformM | DR1=n, caller's selected CR[n] | Exact Inform retained or converted in CR[n]; DR1=0 | Missing, approved behavior |
| 15 | InspectBindingM | DR2=slot; DR3=expected generation | DR2=resident words; DR3=current generation | Proposed |
| 16 | InstallLumpM | CR1=R complete borrowed delivery; DR2=buffer handle; DR3=0 | DR2=installed slot; DR3=resident words; original CR1 retained, no new capability | Detailed contract defined; native body pending |
| 17 | RetireLumpM | DR2=slot with explicit local retirement intent | DR2=released physical capacity in words | Proposed resident engine |

### MakeInformM

Allowed n: 0–4 and 7–10. Keep protected indices excluded.
Valid Inform is retained; NULL returns NULL_SOURCE unchanged; absent/unfinished
binding returns NO_BINDING unchanged. Invalid selector returns the existing
selector-error convention. Preserve permissions and SR-entry attributes
except necessary representation changes. No fetch, new identity, latest-revision
substitution, slot-number guess across Namespaces or raw type-edit shortcut.
This method does not publish a descriptor or release memory.

### InspectBindingM

Read-only check of the designed slot's completed local binding. Return
NO_BINDING for absence/incompletion and STALE/MISMATCH for the corresponding
reference failure. An all-zero descriptor, plausible address or cache token
is not a completed-binding proof. The native check's actual evidence is still
to be specified; this API does not introduce a permanent identity table.

### InstallLumpM — SR-owned common executable-installation engine

The provisional interface, private grants, admission ordering, return mask,
phase boundaries and rejection guarantees are defined in
[SR.InstallLumpM installation contract](docs/phase-1/sr-install-lump-api.md).
The buffer handle is an explicit DR2 input so SR can check ownership against
the receiver's independent state. Callers must preserve it for local buffer
release because success overwrites DR2 with the installed slot.

Accept only the complete borrowed delivery associated with an admitted pending
operation in this Namespace. Do not accept a raw caller-chosen physical address,
arbitrary GT bits, “trusted” flag or unrelated allocation ticket.

Perform preflight identity/profile/layout checks and capacity checks before
mutation. Then Allocate through the shared manager, populate and validate the
full image, record physical ownership, and publish the complete descriptor.
No executable grant or eligible USER may observe partial installation.
Keep required transaction evidence through subsequent conversion.

Return NO_SPACE without allocation when preflight cannot satisfy the request.
Return STALE/MISMATCH/INVALID_ARGUMENT before mutation where those conditions
can be checked. Unexpected failure after reservation/publication begins faults
closed; no automatic rollback, silent leak recovery or successful partial result.
Duplicate completion cannot allocate or publish twice.

The transport trust boundary, exact artifact validation, destination
materialization and publication evidence are implementation obligations, not
host callbacks hidden behind this method name.

### RetireLumpM — proposed exclusive mechanical retirement

**Selected safety approach:** the user approved
[Namespace-aware physical-range retention](docs/phase-2/range-retention-contract.md).
Compare the whole released allocation, including slack, against complete
Namespace-qualified reference coverage. The native inspection access and
custody proof remain unresolved; selecting the approach does not implement it.

The [SR bounded inspection design](docs/phase-2/sr-root-inspection-design.md)
records the approved cross-Namespace read-only scope. It introduces no public
read-memory method or additional method ordinal; native view bindings and
complete coverage remain implementation dependencies.

Inspection uses object-bounded R views with native SR field restrictions.
Private helpers must reject an in-object but disallowed field before reading;
there is no public arbitrary-offset inspection API or new subregion object.

Verify explicit intent, unchanged read-only single-owner eligibility, complete
root/continuation coverage, current local binding and exact allocation ownership.
Check both Namespaces' relevant references. Return RETAINED/MODIFIED/OUT_OF_SCOPE
before mutation when not eligible.

Only after the gate-1 safety mechanism has been selected and justified may
the method transition residency and call Release with its privately retained
address/ticket. Preserve the designed slot identity. No general MakeOutformM
or rewriting every holder is a prerequisite. The current bounded candidate
preserves versions; the integrated version contract must be closed explicitly.

The required reference proof and the Release call must share the exclusive
execution window. A prior “safe” flag supplied by the caller is insufficient.

## 8. Consolidated Mint API

| Ordinal | Method | Contract | State |
|---|---|---|---|
| 0 | CREATE | DR2=power-of-two words OR 4; DR3=3; CR4=NULL; returns DATA RW in CR1 | Existing DATA slice |
| 1 | DESTROY | CR2=exact target GT; returns CR1=NULL; not retirement | Existing |
| 2 | MakeOutform | Existing explicit unsupported entry; not a Lazy Load prerequisite | Preserve, do not count as implemented |
| 3 | MakeInform | Existing explicit unsupported wrapper entry; must not be treated as SR.MakeInformM's indexed ABI | Preserve until wrapper contract reconciled |
| 4 | InstallLump | CR1=R borrowed delivery, DR2=buffer handle, DR3=0; returns DR2=slot, DR3=resident words and retains input CR1 | Proposed thin delegation to SR.InstallLumpM |

Retain the working DATA ABI and its three-word CR5 scratch frame. Do not
silently change CREATE into an overloaded executable installer.
Mint.InstallLump must delegate to the same resident engine, not repeat its
allocation/publication logic or grant arbitrary callers privileged admission.

The load path for Mint itself goes directly through the resident engine.
The general program-facing conversion wrappers are not required to complete
the slot-based Lazy Load loop; their separate ABI must be settled before replacing
their explicit unsupported bodies.

## 9. Grants and storage dependencies to bind, not assume

| Consumer | Required authority under this proposal |
|---|---|
| Amoeba | Local SR E, Tunnel E, configured USER/SYSTEM Thread authority and private pending-state storage |
| Tunnel | Artix7's admitted transport/control views and bounded receive storage; no Namespace publication authority |
| SR | Existing private M-control/work/Namespace/configuration views; additional shared-manager E and bounded pool/bookkeeping authority to specify for the SR-owned resident engine |
| PhysicalMemoryManager | Its existing private state RW and pool RW views |
| Mint | Existing DATA lifecycle grants plus local SR E for the delegating installation entry |

The proposed exact SR import rows are listed in the
[installation contract](docs/phase-1/sr-install-lump-api.md). Receive-view
admission, borrow control and pending context use independent native grants;
a caller-supplied verification flag is not sufficient.

These are a proposed dependency inventory, not live grants. Do not add a
standalone storage LUMP or new Namespace slot for every view, and do not
pretend a view is available merely because it has a PetName. Prove backing
ranges, bounds and isolation within the 16-slot design before binding.

Physical allocation ownership/tickets and transient pending state are required
bookkeeping, not a new dot.name/ID witness table. Exact expanded layouts and
ownership must be settled before writers are implemented; do not retrofit the
current DATA-only arrays by guessing compatible fields.

Original-context capture/restore and root traversal are protected execution
interfaces, not generic writable data records. No synthetic home/frame grants,
raw simulator setters or extra shadow register bank are authorized here.

## 10. Compilation and implementation sequence

1. **Ownership selected: resident SR.** Freeze the public API names/ordinals,
   register contracts, admission and new status meanings through API review.
2. **Close native contracts.** Select/prove reuse safety, settle version
   semantics, context handoff, local-binding evidence and transport trust.
   Concrete private layouts and exact wire format must accompany their writers.
3. **Write real CLOOMC bodies**, starting with independent pieces such as
   capacity preflight and framing/ownership. Preserve existing saved LUMPs.
   Do not generate success stubs or install placeholder artifacts.
4. **Compile each candidate separately** with the actual project compiler and
   canonical builder. Validate declared PetNames, rights, method tables,
   selectors, all labels and embedded API metadata. Treat unresolved imports
   as portable binding requirements, not permission to run unbound code.
5. **Compile the connected callers** against those exact method definitions;
   check no call points to private entries, retired fused opcodes or stale
   selectors. Named calls use the approved indexed CR6 CALL lowering.
6. **Verify exact binary execution** through real CALL/RETURN: statuses,
   register/heap preservation, bounded grants, failure non-mutation and the
   specific lifecycle behavior. Clean compilation is not behavior acceptance.
7. **Run integrated acceptance** from the Implementation document, including
   load-A/retire-A/reuse-for-B/reload-A, stale replies, protected roots and two
   Namespaces. The reuse test demonstrates cases; it does not replace the proof.

**Exit condition:** every method required by this loop has a real implementation,
clean canonical compilation, matching caller metadata and its native acceptance
evidence. General unsupported methods outside this loop remain explicitly
unsupported and are never counted as completed.

The current hardware `OUTFORM_UNAUTH` boundary is unchanged. If ingress,
original-context restoration, invalidation or materialization needs an ISA/RTL
change, stop for separate review. This API document does not authorize one.

## 11. Present review status

Implementation has begun: native CanAllocate and its simulator/RTL checks are
present. `simulator/lazy-install-record.js` retains the historical LLI1 codec
for offline tooling only. Its parsing/digest checks are not native SR admission
and it is not the selected native delivery interface.

`node scripts/build-lazy-load-candidates.js` compiles the source candidates and
emits raw canonical words, API metadata and provenance under the ignored
`generated-artifacts/next-bitstream-candidates/` directory. It reports missing
methods and compilation errors explicitly and never claims bitstream readiness.
Standalone source encoding and IDE permission acceptance are reported separately.
The audit now checks the trusted hierarchy policy as well. The programmer
approved the exact trusted definition `"ide.Artix7.UART": ["R", "W"]`;
it is configured in this workspace's environment-local hierarchy. Other
environments must carry that explicitly approved definition too; it is not
inferred from the source name or supplied by the candidate builder.
The Tunnel candidate now declares the programmer-approved `ide.Tunnel` and
imports the bounded `ide.Artix7.UART` view. This source naming approval does
not establish a live binding, another Namespace slot or whole-Artix7 access.

This is the full proposed public method set for the missing integration, plus
the preserved APIs it depends on. It exposes rather than conceals the remaining
mechanism/interface decisions. **It is not yet a frozen, implementation-ready
ABI:** installer ownership is settled; protected-context adaptation, wire/storage layout,
completed-binding evidence and reuse safety require closure.

Writing the original document did not implement these APIs. Subsequent code
work is identified above; the remaining methods are not made complete by
compiling the existing candidates. No new saved LUMP, live binding or installed
image is claimed.
