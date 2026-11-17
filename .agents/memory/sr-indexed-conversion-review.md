---
name: SecurityRegulator indexed conversion review
description: Caller-register selection for conversion methods, status policy and Lazy Load boundary.
---

## Current owner clarification — MakeOutformM

MakeOutformM must create an Outform from a valid Inform, not return
“unsupported.” This supersedes the reduced-contract interpretation recorded
below. Treat those reduced-contract passages as historical, not current
acceptance requirements.

**Why:** The owner explicitly corrected the misunderstanding: “The approved
behavour of MakeOutformM should be to create an Outform NOT return
‘unsupported’.”

**How to apply:** Evaluate the existing Inform-to-Outform branch against native
execution and attribute-preservation evidence. Do not remove it merely to
implement the obsolete reduced contract. This clarification does not authorize
ISA/RTL changes, fetching, live installation or flashing, and does not itself
qualify the implementation.

The user approved target-layout-only SR, not dual-format compatibility.

**Why:** Adding a second layout selector would retain configuration machinery
the user wants removed and could interpret a slot against the wrong geometry.

**How to apply:** Qualify ascending target Namespace bytes independently.
Leave the existing simulator layout and saved artifacts untouched; do not
describe target-fixture adaptation as production simulator compatibility.

The user subsequently authorized isolated direct-reception RTL and interface
work, after the target-only reader qualification.

**Why:** InstallLumpM needs protected receiver completion and ownership evidence,
not caller-supplied addresses or a success flag.

**How to apply:** Use isolated test memory; preserve custody/surrender/drain
obligations. This does not authorize live reception, saved binding changes,
vendor builds, flashing or enabling an image before Gates R/W are discharged.

The user approved the receiver responsibility split and requested a separate
review document: SYSTEM supplies expectations, hardware produces observations,
and SR reads/checks them before publication.

**Why:** Receiver verification must not be a caller-written success claim or a
second installation record.

**How to apply:** Preserve this split. The user subsequently directed adoption
of the recommendations: bounded read-only evidence access and explicit SR
inspection custody. Do not infer a live grant, physical address or assigned
Namespace slot from this design approval.

The user deferred the overall fabric/reset/reuse review until a later overall
review, while allowing the recommended isolated design work to proceed.

**Why:** Separate incremental implementation from full-system qualification.

**How to apply:** Track the review as deferred, not passed or waived; do not
enable live reception or unsafe memory reuse on the strength of deferral.

Ending receiver inspection must identify the caller's intended transfer, not
implicitly reuse whichever transfer's Begin arguments happen to remain.

**Why:** A stale End must not close a later hold belonging to the same owner.

**How to apply:** Require fresh complete transfer arguments for End as well as
Begin; a rejected End retains custody. This does not make the native command
channel reentrant or qualify reset/epoch reuse.

The owner approved a build-frozen profile for the first complete native
installation proof, before implementing general binding-plan parsing.

**Why:** One exact compiled artifact and its approved destination assignments
can establish the native receive/link/publish/execute path without accepting
untrusted GT plans or introducing a runtime host identity map.

**How to apply:** Keep the restricted profile explicit; do not claim general
linking, live provisioning or production readiness from that proof.

Preserve the input Outform explicitly across installation and obtain receiver
service authority through genuine E CALLs, including after a RETURN.

**Why:** The return keep mask can clear CR1; restored XR code views are not
equivalent to the gate's admitted E-call-derived view. Weakening the origin
matcher would erase that distinction.

**How to apply:** Reserve other CRs for installer imports, keep CR1 on return,
and re-enter the appropriate service normally for privileged follow-up work.

Receiver custody must distinguish complete Thread views, not just Thread GT
bits, and use the full Namespace identity.

**Why:** Equal GT bits do not establish equal physical views; access through
another cached base or authority word must not inherit transfer custody.

**How to apply:** Compare the protected Thread view and Namespace together.
Do not feed the access gate caller-supplied identity fields or truncate the
Namespace identity to fit an older transport.

Bootstrap execution privileges must be authorized explicitly, not normalized
into ordinary service identity.

**Why:** The restored boot XR view differs from the X view reached by an E-only
CALL. Ignoring the extra permission would silently broaden a receiver grant.

**How to apply:** Keep exact admitted-view matching and qualify any bootstrap
exception separately. A receiver bus request must also carry genuine CPU-port
provenance; DMA/debug traffic must not borrow the CPU's current code identity.

The user authorized isolated SAVE conformance fixes after reviewing non-faulting
inspection of an already-held GT.

**Why:** Review found legacy source admission inconsistent with approved A.3;
the user then explicitly authorized isolated RTL/wrapper wiring, SR operand
integration and simulator/native regression work.

**How to apply:** Use A.3 source-as-value rules, not a new M-only exception.
This permission excludes new opcodes, saved-LUMP replacement, live provisioning,
synthesis, flashing and deployment. It does not approve a completed-binding
proof or imply permission for other ISA/RTL changes.

Keep LOAD unchanged for this work.

**Later tuple SAVE authorization (2026-11-17):** The user explicitly selected
“Authorize isolated tuple SAVE work.” CR5.M may authorize SAVE into the
reserved SR.GTWork word, with canonical current-Thread identity and heap
bounds, stored-copy B clearing and acceptance-time M consumption. Ordinary
c-list row zero remains protected. This is not live provisioning permission.

**Why:** Input inspection needs to move a held CR token into data memory;
the approved LOAD-only tuple readback cannot provide that direction.

**Subsequent review disposition:** The user provisionally approved the
isolated LOAD-conformance proposal (ordinary source-M permission elevation,
consumption, and native home-addressing qualification), but explicitly asked
to hold that work while reviewing the remaining SR methods. Do not implement
it during the review or treat provisional agreement as completed qualification.
This updates the earlier refusal below without authorizing new ISA semantics,
live provisioning, synthesis or flashing.

**Later explicit authorization:** After the method review, the user selected
“Authorize isolated native LOAD work.” This releases the hold for source-M
wiring/consumption, CR5 tuple addressing, and exact Outform readback without
Lazy Load. The latter is an explicit semantic extension, not a boot bypass.
Simulator/RTL tests are authorized; saved/live LUMPs, provisioning, synthesis,
flashing and deployment remain excluded. Completed local-binding evidence
still requires its own invariant; neither slot equality nor type edits prove it.

The user approved protected final Namespace publication as MakeInformM's
completed-binding evidence, including isolated implementation and tests.

**Why:** The user selected “Approve publication mechanism” after reviewing
trusted writer custody, invalid intermediate entries and seal-last completion.

**How to apply:** Preserve the exact Namespace-qualified artifact assignment;
validate receiver/pending identity and complete binding/ownership before final
publication. All bootstrap, installer, Mint and retirement writers must uphold
the invariant before enabling their image. Unknown coverage blocks acceptance.
No witness table, extra storage object, live provisioning or physical hardware
authorization follows. Integrity alone is not authentication or reuse safety.

SAVEM's reviewed contract is provisionally accepted for this method-by-method
review, following clarification that its destination-M wiring already exists.

**Why:** The user agreed and requested the next method after asking explicitly
about wiring issues.

**How to apply:** Preserve destination-M-only S override, source-as-value,
stored-copy B clearing and caller preservation responsibility. Acceptance is
not full compiled-method or target-build qualification; hold implementation
changes while the remaining methods are reviewed.

SWITCHM needs no additional temporary-storage object or tuple allocation;
the user agreed to move on on that basis.

**Why:** The user explicitly confirmed “No need to special storage” during
the method review.

**How to apply:** Use existing ISA Thread context storage for suspension and
resumption, not a new software save area. This does not settle the separately
flagged success-versus-failure M-consumption discrepancy or certify the
compiled handoff/return sequence.

MintM must reuse LOADM for GT readback after writing constructed bits into a
reserved tuple through CR5, rather than introduce a second materialization
mechanism.

**Why:** The user explicitly proposed piggybacking on LOADM and using a reserved
Thread tuple for the preceding data write.

**How to apply:** Keep the reservation until readback completes; map its data
offset to a valid capability-home index and pass the matching source view.
Preserve construction validation and common status propagation. Do not assume
raw DWRITE offsets equal LOAD home indices or claim source-M conformance is
already implemented. Exact call/helper lowering and tuple ABI still need
qualification; this does not authorize a separate privileged load path.

The intended MintM tuple access uses the same CR5 tuple-relative location for
the data write and M-assisted GT readback, with M on CR5 as the LOAD source.

**Why:** The user clarified “CR5[tuple:index]” rather than a separately addressed
scratch capability home.

**How to apply:** Treat identical addressing as the desired contract to
qualify against LOAD semantics, not an effect automatically supplied by M.
Reconcile the existing public LOADM CR1-source ABI with CR5-source internal
reuse; never set CR5.M then assume it authorizes a LOAD through CR1.

The user accepted the corrected MakeOutformM calling sequence: DR1 selects a
working CR in the same Thread, there is no programmer CALL mask, and RETURN
retains the selected result. Unchanged-input guarantees apply after CALL's
defined B clearing.

**Why:** The user corrected the mistaken CALL-mask explanation and agreed to
the restated method exchange.

**How to apply:** Do not invent a separate caller-register bank or retrieval
mechanism. The reviewed conversion direction uses SR.GTWork and proposes
M-assisted exact Outform readback without Lazy Load. The restatement explicitly
left that LOAD semantic extension pending approval and qualification; method
agreement is not evidence of implemented raw-Outform installation.

The user reaffirmed the MakeInformM contract in the method-by-method review:
same-Thread selected-register API, no implicit loading, completed local binding
required, unchanged valid Inform success, NULL/noncompleted binding nonzero,
and SR.GTWork cleanup before normal return.

**Why:** The user explicitly selected “Agree with MakeInformM.”

**How to apply:** Treat behavior as settled, not the still-unspecified native
publication-evidence mechanism or materialization conformance. Do not reopen
these outcome choices merely because implementation remains incomplete.

IncrementVersion's reviewed contract is approved: advance the Namespace
generation with matching integrity, reject exhaustion without wrap, and clear
a validly selected CR on success or returned failure. Invalid selectors leave
candidate registers alone. Reuse SR.GTWork only for input inspection and clear
it before normal return.

**Why:** The user explicitly selected “Agree with IncrementVersion.”

**How to apply:** Do not conflate version advancement with proven physical-range
reuse safety or promise HardFault rollback. The descriptor publication boundary
and target layout remain implementation qualification work.

Every Thread must reserve the GT-construction tuple, and the tuple must be
cleared before RETURN on every normal exit from its use, including returned
errors.

**Why:** The user explicitly required the tuple in every Thread and clearing
before RETURN. The subsequent agreement accepts `SR.GTWork` as the tuple name.

**How to apply:** Initialize the reserved word to zero in new Thread designs,
keep it distinct from ordinary tuple allocation, and retain the resulting GT
in CR1 while clearing its temporary data copy. Cleanup belongs to the reserved
tuple's use, not arbitrary LOADM sources. Do not imply HardFault cleanup or
silently permit nested reuse while the tuple is occupied. This is a review
requirement, not permission to alter existing saved Threads.

**Why:** After the SAVE work, the user explicitly declined the separately
proposed LOAD conformance fixes by selecting “Keep LOAD unchanged.”

**How to apply:** Do not extend SAVE authorization to LOAD or introduce an
ordinary L alias to bypass SR's private workspace boundary. Keep the native
result-materialization dependency explicit; binding-proof design alone does
not establish a working MakeInformM. Revisit LOAD only on new authorization.

The user approved simplifying trusted SR code by keeping configuration and
scratch data within its own LUMP, using M rather than duplicate permission
views, and preserving CR10 unless it is the selected output.

**Why:** The user considers SR trusted code whose addressing, temporary
authority and scratch-use obligations should be proof-tested, not multiplied
into independent support objects.

**How to apply:** This authorizes candidate SR code changes, not a claim that
embedded WORDs already have valid native capability-home addressing. Verify
those paths and call isolation before eliminating the old dependencies.
Keep data separate from executed instructions. This does not override the
explicit unchanged-LOAD decision or authorize live provisioning.

For the method-by-method SR review, the user permits M-authorized operations
and Thread-local temporary data rather than requiring private SR scratch.

**Why:** The user explicitly directed that each method can use the M-bit to
bypass user checks and the Thread for temporary data.

**How to apply:** Review each method's exact permission elevation, register
contract and tuple workspace individually. This supersedes assuming all SR
temporary data must stay inside its LUMP. Thread-writable scratch is temporary
working data, not independent binding evidence. M only bypasses the checks
defined by existing instruction semantics; do not infer new LOAD semantics,
blanket validity bypass, or a new tuple ABI.

The proposed MakeOutformM alternative uses DR1=n to select the caller's CR[n]
for in-place conversion, not the regulator's own CR[n].

The [common API return policy](api-return-status.md) applies independently of
whether this indexed conversion alternative is adopted; numeric codes remain
unspecified. Its scope is every API, not just SecurityRegulator.

**Why:** The user explicitly confirmed caller-context targeting when asked to
distinguish it from the callee's register context.

**How to apply:** Evaluate against existing CALL/RETURN and protected-register
mechanisms before replacing the earlier CR1 convention. The confirmation is
not evidence that arbitrary caller-register access works, nor approval to catch
ISA hard faults as software status or change ISA/RTL. Do not extend this
alternative to other methods without a decision.

**Why (status policy):** The user explicitly requested a standard DR1 return
policy with HardFault excepted.

**How to apply:** Consume DR1 inputs before writing status, retain GT result
destinations, and never reinterpret this software convention as authorization
to catch or downgrade an architectural HardFault.

A returned software rejection leaves the selected caller GT unchanged and
returns a nonzero fault code in DR1. Success replaces it with the Outform and
returns DR1=0. HardFault has no rollback guarantee under this decision.

The original Inform-to-Outform success requirement above was superseded by
the reduced contract below; it must not be used to authorize installation.

**Why:** The user explicitly approved leaving the GT unchanged on rejection.

**How to apply:** Verify rejection paths do not modify the selected GT; keep
that guarantee separate from architectural HardFault handling and from the
still-unverified caller-register access mechanism.

Lazy Load belongs to the original request, not SR's MakeInformM conversion.

**Why:** The user clarified ownership when the conversion-interface question
appeared to imply that SR would initiate Lazy Load.

**How to apply:** Keep register selection and mechanical conversion separate
from loading. Do not introduce an implicit SR fetch. The separately approved
missing-binding return rule below now settles that outcome.

MakeInformM's register signature is approved: DR1=n selects the caller's
CR[n] containing the original Outform; success converts that register in place
to Inform, with DR1 then carrying common API status.

**Why:** After separating the register question from Lazy Load, the user
explicitly agreed to the register signature.

**How to apply:** Do not reopen the register selection. Verify feasibility
against unchanged ISA/RTL; signature approval alone does not settle allowed
registers or all conversion failure effects.

MakeInformM also leaves the selected Outform GT unchanged on a returned
software rejection, with nonzero DR1 status. Success replaces it with the
Inform and returns DR1=0; HardFault carries no rollback guarantee.

**Why:** The user explicitly approved matching MakeOutformM's rejection rule.

**How to apply:** Keep this guarantee distinct from selecting which conditions
are returnable failures versus HardFault and from the original request's Lazy
Load responsibility.

If MakeInformM finds no valid local binding, return the exact same Outform GT
in caller CR[n], with nonzero DR1 under the common status convention. The
numeric code remains unassigned; missing binding alone does not cause HardFault.

**Why:** When asked about the missing-binding outcome, the user specified
“Return the same Outform GT”.

**How to apply:** Preserve the GT exactly; do not clear it to NULL, reconstruct
it, or initiate Lazy Load. IncrementVersion's NULL-on-failure rule does not
extend to this method. Other architectural HardFaults remain separate.

An object may be unfinished when MakeInformM is requested.

**Why:** The user supplied this example to explain retaining the same Outform
when conversion cannot yet produce an Inform.

**How to apply:** Preserve the reference without claiming readiness. Do not
infer that SR must finish the object, wait, or initiate Lazy Load.

If MakeInformM receives an already-valid Inform in caller CR[n], return that
established Inform unchanged with DR1=0.

**Why:** Asked about an already-valid Inform input, the user answered “Return
the established inform”.

**How to apply:** Treat the already-achieved form as success, not a wrong-form
rejection. Do not extend this to stale or otherwise invalid GTs, reconstruct
the GT, or silently refresh its version.

If MakeOutformM receives an already-valid Outform, return that exact Outform
unchanged with DR1=0.

**Why:** Asked about an already-valid Outform input, the user approved
“Success + Outform GT”.

**How to apply:** Treat the already-achieved form as success. Preserve validity
checks; do not silently refresh stale references or infer that the indexed
caller-register mechanism has been verified.

MakeInformM and MakeOutformM return NULL unchanged with a nonzero DR1 fault
code when the selected input GT is NULL; the numeric code remains unassigned.

**Why:** Asked how both conversion methods should handle NULL, the user chose
“Return NULL and fault code”.

**How to apply:** Do not HardFault solely for NULL conversion input, report
success, construct a reference, or initiate Lazy Load. Other architectural
HardFaults remain separate.

MakeInformM and MakeOutformM preserve permissions, type, B, F and other GT
attributes; only the representation fields required for the form conversion
may change. If preservation is impossible, return failure with the source
GT unchanged.

**Why:** Asked whether conversions preserve permissions exactly, the user
extended the requirement to “including typer, b f etc”.

**How to apply:** Treat attribute preservation as settled, not a future B/F
policy question. Verify exact representation mapping against unchanged ISA/RTL;
do not silently add/remove authority, refresh stale identities, or claim the
implementation mechanism has already been proven.

MakeOutformM converts only the selected GT, leaving the local object, Namespace
binding and other GT holders unchanged. It does not release local storage.

**Why:** The user approved leaving the object and binding intact when asked
whether conversion should also release storage.

**How to apply:** Keep reclamation a separate lifecycle operation; do not
couple conversion to eviction, unbinding or changes to other references.

For SR methods targeting caller CR[n], permitted indices are 0–4 and 7–10.
CR5, CR6 and CR11–CR15 are excluded.

**Why:** The user specified “n<5 or (>6 and <11)” when asked about permitted
caller registers.

**How to apply:** Use `0 <= n < 5 || 6 < n < 11`; do not reopen the permitted
range. Caller-context access and result preservation still need implementation
verification. The user clarified that updating the Namespace version and
making the code meet its contract are the task, not further approval questions.

Conversion attribute preservation is measured at SR entry, after CALL's
architectural B clearing. Do not recover the pre-CALL B value.

**Why:** The user explicitly agreed after the CALL behavior was explained,
also approving omission of redundant ResetB.

**How to apply:** Preserve the B value received by SR (normally zero after
CALL). Do not treat pre-CALL B preservation as an implementation blocker or
change ISA/RTL to restore it.

Do not assume M-authorized DATA readback can install every GT representation.
The existing Outform LOAD path rejects or resolves/promotes an Outform, rather
than simply returning it unchanged.

**Why:** Native SR implementation reached this concrete conflict with the
approved no-Lazy-Load conversion contract. Successful Inform construction is
not evidence that Outform materialization works.

**How to apply:** Verify the current native type path before implementing
conversion. Do not substitute host GT manufacture, silent promotion, or RTL
changes for the approved unchanged-ISA native implementation.

Keep conversion feasibility evidence separate from conversion acceptance.
An ingress test that rejects Outform installation without writes proves
containment, not the required software-status failure or successful conversion.

**Why:** The unchanged-ISA investigation reached a blocker before result
installation; passing helper and ingress tests cannot certify absent methods.

**How to apply:** Retain explicit unimplemented acceptance cases when reporting
the conflict. Do not expose partial conversion methods as the full approved
pair, or use privileged microcode/debug interfaces as programmer instructions.

The user approved a reduced MakeOutformM contract on 2026-11-16: Inform inputs
return unsupported operation with the exact input retained; only an already-valid
Outform succeeds unchanged. NULL and invalid selectors still return failures.
All SR-entry attributes, including representation, remain unchanged on normal
returns. MakeInformM's contract was not revised.

**Why:** The user chose the reduced contract rather than deferring the original
conversion pair after reviewing the unavailable native Outform installation path.

**How to apply:** Do not implement Inform-to-Outform success or change ingress
rules under this approval. Keep MakeOutformM unexported until native Outform
validity and real CALL/RETURN retention are proven. No host manufacture, lazy
fetch, live installation or ISA/RTL changes were authorized.

Use canonical dot.name as the identity key for native MakeInform local binding.

**Why:** The user explicitly selected dot.name rather than local slot identity
when resolving the remaining native conversion design.

**How to apply:** Obtain the name from trusted metadata associated with the
held Outform and match a completed binding in the active Namespace. Preserve
the reference's revision constraints and reject stale/reused bindings. This
choice alone does not approve a private witness table, additional slots,
implicit Lazy Load, or a caller-supplied name as authority.

For this native conversion design, dot.name is pre-provisioned in the
otherwise-empty four-word slot referenced by the Outform GT.

**Why:** The user explicitly identified that slot as the source of the name,
correcting the assumption that SR needed a separate identity lookup table.

**How to apply:** Treat the slot as identity-bearing before residency, not
zero-filled free space. The user permits a short dot.name to fit directly in
16 bytes, or the IDE to keep an ID referring to the required LUMP. An exact
artifact ID is therefore an allowed design choice; do not silently substitute
the older cache token or resolve it to a newer revision. The exact native
encoding and retention protocol still require specification. Name/ID presence
alone does not establish that local binding has completed.

For the current iteration, use IDE tunnel delivery instead of introducing
retained native binding records. The Namespace-qualified slot uniquely names
the designed LUMP, so REQUEST asks for it directly and DELIVER supplies it;
there is no separate ID-discovery exchange.

**Why:** The user explicitly preferred avoiding another mechanism at this
stage and selected tunnel delivery from the IDE, then explicitly corrected
the unnecessary ID round trip. This sets aside the unapproved metadata
proposal, not a permanent ban on future designs.

**How to apply:** Distinguish the unique designed slot assignment from proof
of a completed/current resident binding. Correlate replies with the requesting Namespace and
original reference; do not claim a raw UART helper implements the protocol,
or substitute a simulator-only host map for native message consumption.
No new storage mechanism, PassKeys or ISA/RTL changes are implied.

Describe the full residency cycle, not only loading: retire an eligible body,
release its physical range for another LUMP, and reload via the original slot.

**Why:** The user explicitly identified memory release for an alternative LUMP
as the missing second half of the end-to-end loop.

**How to apply:** Retain slot identity on retirement; do not substitute DESTROY.
Honor the existing first-step restriction to unchanged read-only bodies and
protect continuations. No save/retirement messages are needed for those bodies
when the IDE retains their exact artifacts. Safe invalidation must precede
physical reuse; do not present that native mechanism as already implemented.

Do not list general MakeOutformM or rewriting every holder's GT as a
prerequisite for the slot-based Lazy Load/retirement loop.

**Why:** The user explicitly corrected that blocker: “The slot number is the
ID on the LUMP.” Its identity survives retirement and reload.

**How to apply:** Model changes to residency under the retained
Namespace-qualified slot, not creation of a new identity. Keep verification
of absence handling, completed binding and stale physical-access prevention
separate; the correction does not prove those native paths work or authorize
ISA/RTL changes.

Resident SecurityRegulator owns the single executable-LUMP installation
engine; Amoeba orchestrates and consolidated Mint delegates to it.

**Why:** The user chose SR explicitly to avoid bootstrapping lazy Mint by
calling the absent Mint, while keeping the existing resident-service scope.

**How to apply:** Do not implement a second installer in Amoeba, make Mint
resident implicitly, or substitute a host installer. This settles ownership,
not exact grants, storage layout, admission rules, native mechanism proofs,
live provisioning or approval of every draft API.

The user approved `ide.Tunnel` and `ide.Artix7.UART` as the Tunnel candidate's
canonical abstraction and bounded UART-view identities.

**Why:** These exact names were explicitly confirmed after the compiler
rejected legacy shorthand. The approval was for candidate source identities,
not deployment or hardware authority.

**How to apply:** Do not interpret the UART-view name as a whole-Artix7
register-bank grant, another Namespace slot, or proof of a live binding.
Keep saved artifacts unchanged unless separately authorized.

The user separately approved the exact trusted UART permission definition
`ide.Artix7.UART: ["R", "W"]`.

**Why:** The IDE rejected the nested leaf despite successful standalone source
encoding; name approval alone had not established its trusted permissions.

**How to apply:** Keep IDE ownership at `ide` and preserve other definitions.
This approval covers only the UART view's declared R/W rights, not the entire
Artix7 register bank, physical bounds, Namespace slot creation or live hardware
provisioning. The hierarchy is environment-local, not a saved-LUMP mutation.

Native installation uses existing receiver evidence, independently checked
against SYSTEM's pending request, rather than a second LLI1 installation record.

**Why:** The user selected receiver evidence when resolving overlapping native
interfaces. A copied identity/digest record must not become its own authority.

**How to apply:** Keep LLI1 as offline tooling, not a native parser prerequisite.
Reconcile protected receiver completion/ownership and stable staging with SR
before freezing its register/grant ABI. This does not certify completed local
binding, fix destination/Namespace-width mismatches, authorize a permanent
witness table, or permit RTL/physical changes.

The user selected direct reception into the final allocation: UART first,
Ethernet using the same protected destination-write interface.

**Why:** Whole-LUMP staging has a fixed capacity that can be smaller than a
valid delivered artifact. After discussing shared UART/Ethernet reception,
the user explicitly agreed to proceed with that direction.

**How to apply:** Preserve the selected architecture without treating it as
blanket RTL or physical authorization. Settle private reservation, bounded receiver write authority,
verification-before-publication and cancellation-before-release first. Do not
assume an unpublished descriptor alone makes the reserved memory inaccessible.

Direct reception inherits the unresolved reuse/private-custody gate before
the first byte and adds write-authority surrender before in-place verification.

**Why:** The user's review highlighted stale authority reaching untrusted
received bytes and late writes changing the bytes between hashing and binding.

**How to apply:** Require structural receiver write revocation and drained
accepted operations, including late writes from the current transfer. Exclude
all writers during hashing; allow only validated SR transformations afterward.
State exclusive execution as a conditional proof assumption, not a property
implied by one active transfer or CPU serialization. Do not count bounded
tests or the selected direction as discharge of either proof obligation.
