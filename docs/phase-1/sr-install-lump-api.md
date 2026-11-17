# SR.InstallLumpM — installation contract

**API definition for review, 16 November 2026. No implementation or live grants.**

## Selected evidence direction — 16 November 2026

**Subsequent placement decision:** [direct reception](../phase-2/direct-reception-contract.md)
is selected: reserve final memory before reception, verify in place, then bind
and publish through SR. UART is first; Ethernet will share the protected write
interface. References below to staging views, copy-after-receive and allocation
only after full verification are historical sketches, not the selected sequence.
The concrete native ABI still needs adaptation; no RTL implementation is claimed.

The user selected **existing receiver evidence**, independently matched against
SYSTEM's pending request, instead of a second native installation record.
SR must consume protected receiver completion/ownership and stable received
state, not trust identity or digest fields merely because a caller supplies them.

This supersedes the LLI1 native-record proposal in section 2. That layout and
its codec are retained as offline tooling/history only, not a required native
parser, wire format or source of authority. The register/borrow interface and
private-grant sketches below remain provisional until mapped to the actual
receiver interface. No new permanent binding-witness table is approved.

Receiver evidence proves admitted delivery, **not** completed local binding.
SR still owns installation; the shared allocator supplies placement. The
receiver's fixed-destination and Namespace-width assumptions need reconciliation
before this becomes an implementable contract. No RTL changes, synthesis,
live provisioning or physical operations are authorized by this choice.

Resident SecurityRegulator owns this one mechanical installer. Amoeba
orchestrates; consolidated Mint delegates. Neither contains a second installer.
The target is the exact LUMP assigned to a Namespace/slot, not a caller-chosen
address, a newly invented ID or the latest revision of a name.

## 1. Call and return

Source method ordinal **16** is reserved by the current Lazy-Load API draft.
Check the actual method table before implementation; a conflicting merged
definition must fail the contract check, never silently renumber saved callers.

| Register | At entry | At ordinary return |
|---|---|---|
| CR1 | R-only view of the complete, borrowed installation delivery | Same input grant retained; no new capability returned |
| DR2 | Nonzero delivery-buffer handle returned by Tunnel.PollDelivery | On success: installed Namespace slot; on rejection: 0 |
| DR3 | 0, reserved | On success: resident allocation length in words; on rejection: 0 |
| DR1 | Not an input | 0 success; documented nonzero rejection |
| CR5 / DR5 | Caller-owned heap and entry stack position | Preserved/restored |

Other ordinary caller capability registers are not retained by this method:
use the native return keep mask for CR1 only (`RETURNAL #2`), subject to the
architecture's protected-register rules. DR4 and DR6–DR15 are scratch.
Clear private temporary capability/token state on ordinary return.

The caller must preserve the buffer handle across the call; DR2 is overwritten
by the result. Amoeba releases the buffer through Tunnel.ReleaseDelivery after
installation and its remaining reads finish. SR neither releases it nor sends
a network acknowledgement.

This entry performs **installation only**:

- It does not fetch, choose a retirement victim or run an installed method.
- It does not convert a blocked USER's register or resume that USER.
- It does not return an E-GT or a physical-pool grant.
- It does not allocate a different Namespace slot to replace the requested one.
- It does not invoke general MakeOutformM or change hardware versions.

## 2. Historical LLI1 proposal — offline tooling only

This formerly proposed a native decoded delivery view. It is no longer the
selected native interface. Retain the layout for offline tooling, not as a
requirement for Tunnel or SR. Word offsets are zero-based.

| Words | Field | Validation |
|---|---|---|
| 0 | Magic `0x4C4C4931` (`LLI1`) | Exact |
| 1 | Local record schema, 1 | Exact |
| 2 | Total record words | Exactly `32 + payloadWords + planWords`, bounded by the borrowed view |
| 3 | Payload words | Complete canonical LUMP allocation, including its header |
| 4–7 | Requesting Namespace metadata words | Match this local SR configuration and admitted pending request |
| 8 | Target Namespace slot | Configured assigned target, in range; exclude metadata, self-table and starter slots |
| 9 | Expected target generation | In-range, equal to the admitted original reference; no refresh on mismatch |
| 10–11 | Session low/high words | Match the established session and pending request |
| 12 | Request number | Nonzero and equal to the still-pending transaction |
| 13 | Artifact/binding profile discriminator | Explicitly supported profile only |
| 14 | Binding-plan words | Bounded complete plan for this profile |
| 15 | Options | Must be zero for the first contract |
| 16–23 | SHA-256 of the exact incoming payload | Eight big-endian digest words |
| 24–31 | Reserved | Must be zero |
| 32… | Payload, followed immediately by binding plan | No truncated body, overlapping regions or trailing unaccounted words |

The payload begins with the LUMP header, excluding transport framing or a
file-level CRC prefix. Its digest covers exactly payloadWords 32-bit words
serialized big-endian, before destination-local changes. Do not equate this
field with a differently defined file hash without an explicit conversion.
Arithmetic must be checked for overflow before bounds or address calculation.

The digest is an integrity check, **not sender authentication**. An attacker
who can replace both body and digest must not pass merely because they agree.
Trust in the IDE assignment comes from the admitted transport boundary and
its independent match to the pending Namespace/slot request.

Profile 0 is invalid. Concrete nonzero profile IDs and their binding-plan
encoding must be frozen against the existing canonical LUMP/portable-binding
format before implementing the parser. No new profile is implicitly approved
by this record definition, including experimental ascending-layout artifacts.

An availability/error DELIVER is handled by Amoeba, not passed to InstallLumpM
as an empty executable payload. There is still no GET_ID exchange.

## 3. Admission: what makes the call eligible

The checklist below retains terminology from the superseded record draft.
Preserve the security obligations, but map them to protected receiver state and
SYSTEM pending context; it does not require implementing an LLI1 native parser.

All checks precede allocation/publication:

1. Check the argument is the configured readable delivery view, not NULL,
   an Outform, a caller-created data object or an MMIO grant. Do not LOAD an
   Outform in order to validate it.
2. Check the handle against the receiver's private current borrow state.
   The complete frame must remain stable until the borrower releases it.
   R-only rights do not establish immutability if another writer can still
   change the bytes.
3. Match session, request, Namespace, slot and generation against the separate
   SYSTEM-owned admitted pending operation. A packet cannot attest to itself.
   Check the pending USER has not reset or been replaced.
4. Establish that the pending operation came from the permitted native ingress,
   not a forged caller-supplied frame or a host-only simulator identity map.
5. Reject duplicates, an already-consumed transaction, conflicting publication,
   or an attempt to overwrite a different resident object. Already-resident
   success belongs to InspectBindingM/EnsureResident, not a second install.
6. Validate record geometry, supported profile, canonical LUMP structure,
   method routing, payload digest and the exact assignment admitted by the IDE.
7. Validate destination bindings against that artifact's immutable declarations
   and the admitted destination selection. No permission amplification,
   undeclared imports, arbitrary GT words or interpretation of a short cache
   token as full artifact authority.
8. Use CanAllocate, including record-capacity checks, while holding the same
   exclusive execution route through Allocate.

Only the trusted SYSTEM/Amoeba path and its authorized Mint delegation receive
the delivery/pending authority needed for this operation. An SR E-GT alone,
a valid-shaped record, a request number, or a caller-written “verified” flag
does not supply admission.

These are required **native checks**, not proof that current grants, transport,
protected context access or validation helpers implement them. Finalize those
mechanisms under their existing gates; do not introduce PassKeys or a new
permanent identity-witness table to fill a gap silently.

## 4. SR's required private grants

The existing SR C-list keeps rows 0–5. The following new rows are the proposed
stable compilation interface; they are not live Namespace-slot assignments.

| C-list row | PetName and rights | Purpose / permitted writer |
|---|---|---|
| 0–5 | Existing SELF E, MControl W, SRWork S/RW, Namespace RW, SRConfig R | Preserve names/order; adapt Namespace layout explicitly |
| 6 | `ide.PhysicalMemoryManager E` | Call the shared native allocator |
| 7 | `ide.PhysicalMemoryPool RW` | Populate only the exact range just allocated to this transaction |
| 8 | `ide.LazyLifecycle RW` | Local allocation ownership/tickets and installation phase; authorized lifecycle writer |
| 9 | `ide.LazyPending R` | Independent admitted pending operation; SYSTEM-owned |
| 10 | `ide.LazyDelivery R` | Canonical complete receive view against which CR1 is checked; Tunnel-owned |
| 11 | `ide.LazyDeliveryControl R` | Current borrow handle, frame extent and admission state; Tunnel-owned |

Receiver publication and borrow control must prevent writes/reuse while this
view is held. Pending state must be stable throughout admission and commit.
SR must check these native authorities; it must not trust identical numeric
slot fields in unrelated objects.

Pool base/extent, Namespace layout, supported profiles and record bounds are
build-provisioned configuration, not caller arguments. Convert physical byte
addresses to pool word offsets with alignment, overflow and range checks.
Do not permit installation into the manager, metadata, another LUMP or any
reserved range.

These views require actual, bounded backing objects and permitted writers.
They do **not** imply six extra standalone LUMPs or six approved Namespace
slots. Their exact placement and metadata layouts must fit the now-approved
32-slot Boot.Services planning budget before binding; this does not authorize
resizing saved/live tables or granting unrestricted authority.
Lifecycle ownership/tickets are allocation bookkeeping, not a dot.name table.

## 5. Installation phases and publication boundary

| Phase | Allowed work | Observable result |
|---|---|---|
| Preflight | Read/validate delivery and pending context; capacity check; temporary scratch only | No persistent allocation/binding change |
| Reserved | Allocate once; retain private address/ticket and target ownership | Target not executable or resumable |
| Populated | Copy and validate the complete object; perform authorized destination-local binding | Target still not executable or resumable |
| Published | Commit complete descriptor and lifecycle ownership; read back and verify | Completed binding available to subsequent checks |
| Returned | DR1=0, DR2=slot, DR3=resident words | Caller may proceed to conversion, not assume USER execution already occurred |

Preserve original portable/saved bytes. Materialize only the destination copy
using the existing compiler/loader boundary. Do not require every lazy import
to become resident, do not recursively fetch dependencies from SR, and do not
reinterpret general MakeOutformM as a prerequisite for writing declared
unresolved references into a destination image.

The descriptor's physical base/limit must describe the installed range;
its generation must match the admitted local reference under the agreed
lifecycle rule, not be silently advanced. Build the correct integrity fields
and confirm exact read-back. Namespace publication and lifecycle completion
must not expose a partial binding; four stores are not automatically atomic.
The exclusive execution/publication mechanism must be demonstrated natively.

Keep the source transaction and required artifact validation evidence until
conversion/completion has consumed them. No extra identity exchange or
permanent ID witness table is required by this API.

## 6. Ordinary statuses and mutation guarantees

| DR1 | Meaning | Required result |
|---|---|---|
| 0 | OK | Exactly one complete matching installation, confirmed by read-back |
| 18 | NO_SPACE | No allocation, descriptor or ownership mutation |
| 21 | OUT_OF_SCOPE | Unsupported artifact/binding profile; no installation |
| 22 | STALE | Wrong/consumed request, replaced USER/reference or stale handle; no installation |
| 23 | INVALID_ARGUMENT | Invalid CR1 form/rights, reserved DR3, geometry or fields; no installation |
| 24 | MISMATCH | Wrong Namespace/assignment, failed payload validation or conflicting binding; no installation |
| 25 | UNAVAILABLE | Required transport admission/session evidence unavailable; no installation |
| 26 | BUSY | Receiver or installation ownership unavailable; no installation |

On every ordinary rejection, DR2=DR3=0, CR1 is retained, DR5 restored and
private temporary state cleared. Preflight scratch writes are allowed; they
are not a persistent allocation or publication.

After reservation begins, unexpected validation/write/read-back failures take
the established HardFault path. Do not return a normal rejection that falsely
implies no state changed, silently free an unverified allocation, retry the
installation, or promise automatic cleanup. No USER resumes from that result.

## 7. Required private implementation blocks

These are responsibilities inside the one SR implementation, not new public
abstractions or new hardware instructions:

- Admit the borrowed view and pending operation.
- Decode bounds/profile and validate the exact source image.
- Validate destination binding declarations and selection.
- Reserve one physical allocation.
- Copy and materialize the destination image.
- Publish and confirm the complete local descriptor/ownership.
- Clear temporary state and return the declared ABI.

The implementations may share existing private SR/validation code. Do not
create a second installer in Mint or Amoeba, replace these blocks with host
callbacks, or mark a HARDFAULT/NOT_IMPLEMENTED body as a completed installer.

## 8. Native acceptance before a usable LUMP

- Valid delivery installs exact bytes/bindings and returns the promised slot/size.
- Wrong Namespace, generation, reset USER, stale handle and duplicate delivery
  cannot allocate, overwrite a target or complete another request.
- A forged R-only object or copied “verified” flag cannot impersonate receiver
  and pending authority.
- A truncated/overflowing record, wrong digest, unsupported profile or elevated
  binding permissions is rejected before mutation.
- NO_SPACE includes allocator-record exhaustion, without catching a HardFault.
- A receiver cannot mutate/reuse the borrowed frame during validation/copy.
- Injected interruption after reservation never exposes partial execution.
- CALL/RETURN preserves CR5/DR5, returns only the declared source capability,
  clears temporary authority and uses canonical method-table dispatch.
- Mint delegation and direct Amoeba calls use the same engine, including
  installing Mint while its body is absent.

Clean compilation is necessary, not proof of admission, installation or safe
publication. The missing context, transport, profile/binding and publication
mechanisms remain explicit dependencies. This contract adds no live grants,
runtime methods, ISA/RTL changes or new executable artifact.

## 9. Implemented codec boundary

`simulator/lazy-install-record.js` now encodes/decodes this local record for
offline tooling only. It requires explicit capacity and
supported profiles, checks exact lengths/reserved fields/target ranges and
payload digest, and returns immutable copies of decoded words.

It does not authenticate the sender, admit pending context, bind an object or
implement native SR execution. Its test explicitly demonstrates that replacing
both payload and digest can satisfy the codec; transport/pending authority
must still reject an unauthorized replacement. Tests:
`node simulator/test_lazy_install_record.js`.
