---
name: Ascending-v1 candidate boundary
description: Keep new-format Namespace review and approval separate from Header V2 publication and activation.
---

Genesis explicitly confirmed the pictured Phase 1 256-slot design as the target
for implementation and verification on 2026-10-17. The reviewed slot map and
scope are in `docs/reviews/phase1-baseline/approved-target-namespace.md`.

**Why:** Historical saved-Namespace tests had been used to mark IDE-03 Complete,
but they did not exercise the intended Phase 1 design. This was a target mismatch,
not a reason to migrate the approved design back to the old layout.

**How to apply:** Tie acceptance to the pictured Phase 1 profile (metadata 0,
self 1, entry Thread 2, UART 8, selected CapabilityTest boot 10; all Resident).
Keep old-profile evidence historical, and keep internal seals subordinate to
approved UI intent. Design confirmation is not installation or hardware consent.

Ascending-v1 image review may create only a separate, exact-hash-bound
profile-approval record. That record is not a historical LUMP approval and
never authorizes installation, simulator activation, or hardware programming.
Every future installer must require its own explicit authorization and retain
the profile-specific byte validator; historical Header V2 publishers must
reject ascending-v1 images.

The user subsequently approved a separate guarded loader for the exact New
Layout trial. This does not authorize synthesis, flashing, publishing, or
creating installation evidence from a version label.

**Why:** The explicit approval expanded loader scope only; the existing board's
compatible installed binary was still unestablished.

**How to apply:** Keep runtime-memory replacement consent and installed-target
evidence separate from candidate/profile approval. Never fabricate an approval
record to turn an offline model result into hardware admission.

**Why:** Structurally valid private candidates are not evidence of hardware
certification or permission to replace the currently published image.

**How to apply:** Keep candidate generation, profile review, installation,
activation, and hardware programming as distinct gates. Bind review to exact
candidate bytes and fail closed when routing those bytes through legacy paths.

New build options must not hide or prohibit the existing IDE design, ADD, Save,
and inspection views. Unfinished LUMPs may be added as non-executable design
placements independently of build-format acceptance.

**Why:** The user explicitly rejected replacing the working Namespace editor
with a fixed new-layout display when it prevented adding unfinished ide.Mint.
Safety gates belong at image preparation, installation and execution, not at
ordinary design editing.

**How to apply:** Reuse the existing design workspace across build options.
Keep historical layout snapshots secondary and clearly separate from editable
state; never present their fixed membership or full-source sizes as a live build.

Restoring access to the old table is not sufficient: the main editable table
must itself show the new four-word metadata header at slot 0, self at slot 1,
entry Thread at slot 2 and the new member slots. ADD/Save must operate on that
same new-format design, not leave the new layout as a static text reference.

**Why:** The user explicitly corrected an attempted fix that merely unhid the
old editor while leaving the new header and slots in a separate display.

**How to apply:** Persist the new-format draft separately from installed image
authority until installation is explicitly approved. Keep older views available
without allowing them to overwrite or impersonate the selected new-format draft.

Preserve the original working table's renderer, columns, controls, popups and
interactions. A new simplified editable table is not an acceptable substitute,
even if it displays the correct new slots and supports ADD/Save.

**Why:** The user rejected the replacement as "nothing like the prior table
that worked." The request is a data/geometry adaptation, not a redesign.

**How to apply:** Change the original table's data adapter and format-dependent
header/slot interpretation. Verify feature parity against the original view,
including version, type, F/G, limit, sequence, integrity and Source controls.

Keep the Phase 1 design separate from the earlier 64-slot ascending draft and
from installed Namespace state.

**Why:** Adding the approved 256-slot-default layout must not migrate or erase
earlier design work, and view selection is not authorization to install an image.

**How to apply:** Reuse the original table controls with profile-specific draft
storage, capacity and table-only limits; preserve unsaved edits across view changes.

The user approved a separate Genesis V2 trial profile as a design direction on
2026-11-25. This is not approval to implement the conversion, add service
contexts or grants, generate or prepare an image, publish, install, start, alter
RTL, or flash hardware. Keep the original saved designs and canonical binaries
unchanged, with any proposed runtime remapping explicitly visible.

**Why:** The user chose a separate trial profile rather than silently converting
the approved saved layout. Compatibility and missing service bindings remain
subjects for review, not permission to invent dependencies.

**How to apply:** Propose one bounded next step for review at a time. Distinguish
the SYSTEM Thread context from the executable SYSTEM role, and seek explicit
approval before moving from read-only review into implementation or activation.

For the separate Genesis V2 trial, the user approved Boot-owned service
architecture on 2026-11-25: Boot.Services owns receiver access and publication
through its SYSTEM/SecurityRegulator pair; an application-local SYSTEM context
relays requests through explicitly configured shared state and peer bindings.
This approves architecture only, not implementation or newly provisioned grants.

**Why:** Application code must not be assumed to inherit Boot's admitted
receiver authority. The user chose an explicit relay rather than silently
duplicating privileged services in the application.

**How to apply:** Review the mailbox, cross-Namespace transfer/return,
reservation, publication and requester-resumption bindings before implementing.
Rely on automatic transactional state preservation; a reciprocal SWITCH
restores the matching SYSTEM continuation. The mailbox communicates between
contexts, not as a substitute for preservation, and RETURN alone does not
switch back. Do not claim the proposed path is executable evidence. Preserve
the selected tuple-store Amoeba; any Genesis loader must be separately
identified and explicitly adopted.

The user clarified on 2026-11-25: "All slots have the same role there is no
special significance beyond slots 0, 1 & 2." This supersedes treating the
earlier trial slot-13 MControl placement approval as a required mapping.

**Why:** The agent incorrectly promoted a fixed-slot implementation check into
an architectural placement requirement. Ordinary slot numbers do not grant
M-control or service roles.

**How to apply:** Keep M-control write authority private to trusted switching
code, but do not force saved MControl slot 14 to slot 13. Classify checks that
require an ordinary slot number as implementation mismatches to review, not
authority to change the saved layout. No implementation or hardware change
is authorized by this clarification.

The user subsequently explicitly approved the bounded slot-independent
M-control implementation correction and focused offline tests.

**Why:** This is a narrow exception to the preceding read-only review scope,
not approval to resume the full bitstream or image-delivery work.

**How to apply:** Local source/RTL edits and offline tests are authorized for
this correction only. Preserve the saved designs and existing service
authority boundaries. Image generation, synthesis, publishing, installation
and flashing still require separate approval.

The user approved the revised identity-aware relay binding design on
2026-11-25, as design only. Each binding must distinguish the full GT in its
Namespace context, generation and grant permissions from ordinary placement
and the values or object to which it resolves. Names and addresses are not
substitutes for issued identities.

**Why:** The user requires each GT's unique identity to define MMIO values and
M-bit access controls. Slot independence must not discard identity authority,
and a saved design must not be presented as an installed trial Namespace.

**How to apply:** Keep M-control writes private to Boot switching/regulator
code and the Application relay; a write replaces all 16 M bits, not an invented
SWITCH-only subset. Boot read grants retain admitted execution-context checks;
no Application read or receiver-port grant was proposed. Boot loader/SR alone
hold receiver access. Each side's request/reply alias is a distinct local GT
with directional W/R rights over an eight-word buffer. SR alone holds five
separate four-word descriptor RW grants, distinct from the target executable
GTs; neither SR nor the loader receives arbitrary table-wide publication
authority. Reciprocal peers and explicit requester Thread S grants remain
identity-bound. New full GT values remain unissued until separately approved
localization and provisioning. Payload reservations, SR private configuration,
service binaries and startup continuations still
require review. This approval authorizes no implementation, saved-design
edits, compilation, image preparation, publication or hardware commands.

The user subsequently approved the trial's data-and-view representation on
2026-11-25, again as design only: one explicit data category, with owned raw RAM
storage or a bounded view of exact existing storage.

**Why:** Existing MMIO, LUMP and peer-reference representations must not be
misused to conceal shared RAM or descriptor authority. A view must not create
a second allocation or silently follow a different named target.

**How to apply:** Boot owns two separately declared, zero-initialized eight-word
buffers. Its request reader and reply writer occupy proposed rows 16 and 17;
Application views at its rows 16 and 17 grant the relay W and R respectively.
Count the sixteen allocated words once against Boot's capacity. Each view has
its own Namespace-qualified GT and generation; directional rights belong in
the actual configured recipient GTs/C-lists, not merely descriptive labels.
The five Boot descriptor views reference exact Application entries, allocate
no body, and give SR RW over four words each. Resolve addresses from the exact
target layout and frozen inputs, using explicit word offsets and counts.
Bounds do not replace SR's publication policy. No implementation, allocation,
GT issuance or image generation was authorized by approving this design.

The user approved the service contract direction on 2026-11-25, limited to
responsibilities and ordering: Application relay Request; Boot loader Receive;
SR InstallLumpM; Boot loader Release; Application relay Resume. These are
descriptive roles, not adopted method numbers or a completed register ABI.

**Why:** Selected saved services and local installation candidates are not
interchangeable. Preserve the tuple-store Amoeba; a new loader and revised SR
need explicit adoption rather than silently repurposing saved abstractions.

**How to apply:** Boot derives the expected artifact and digest from trusted
configuration and requires an owned fresh reservation, never an Application
supplied address as an allocation grant. SR checks exact transfer evidence and
completed framing/verification, inspects and localizes, and publishes through
the bounded descriptor view with seal last. Boot must acknowledge inspection
completion and custody release before replying and reciprocally switching.
The relay resumes the matching continuation, not a replacement CALL, using
Application-local authority rather than a Boot-local GT. Transfer identifiers
are correlation, not credentials. Use DR1 status and no silent retry or
substitution. Exact mailbox fields, registers, return masks, local target
resolution, startup and reservation/configuration bindings were not approved
by this direction. No implementation or hardware authority was granted.

The user selected explicit pre-call loading for the separate trial on
2026-11-25. Transparent loading/resumption of an unchanged caller's Outform
CALL is not this trial's acceptance target.

**Why:** This is the narrower demonstration the user chose after being told
that direct Outform CALL faults and that the relay proposal does not supply
an authenticated fault-to-loader/resumption bridge.

**How to apply:** Design Relay.Request to run in the requester Thread through
an ordinary CALL. Its outbound SWITCH saves that Thread's continuation.
Boot entry Thread 2 runs the loader/SR service; Application entry Thread 2
dispatches the reply by CHANGE to the requester, which resumes inside its
original relay call. Resolve and return the Application-local target there
before the caller's explicitly authored target CALL. No cross-Thread CR/DR
copying, forged frames or replay of a faulted CALL. The proposed CR1 result
requires RETURNAL #2, not the earlier status-only request mask. This selection
approves loading behavior only, not the entire numeric ABI or new startup
bindings. Exact trial caller adoption remains a separate review.
Preserve original saved callers and Amoeba. No implementation,
compilation, image generation, provisioning or hardware work was authorized.

The user approved the closed-trial requester validation condition on
2026-11-25, as design only, rather than requiring general Namespace validation
for this explicit pre-call demonstration.

**Why:** Existing TPERM EXACT compares the complete 32-bit GT word, not resolved
location/bounds or an independent Namespace identity. Equality to protected
CR12 alone cannot distinguish colliding requester identities across Namespaces.

**How to apply:** Freeze the two admitted Namespace configurations. Each allowed
requester identity must identify a valid Application Thread and no valid Thread
in the other admitted Namespace; no extra Namespace/Thread contexts may be
created during this trial. This is not global uniqueness for all Thread GTs:
entry Thread 2 identities can coincide because they are not allowed requesters.
Relay uses separately configured identity-only references matching CR12's
architectural form, not its S grants or masked caller data. LOAD and EXACT
derive the requester selector; caller DR3 is not identity proof. Reject an
unmatched identity before mailbox writes/SWITCH. Correlate replies with the
requester's preserved request state. Do not generalize this scheme to arbitrary
Namespace creation or qualify a colliding configuration. No implementation,
test execution, GT issuance, saved-design changes or hardware work was
authorized by this design choice.

Subsequent explicit approval permits test-only local fixtures and offline
requester validation execution, including the proposed closed-fixture condition.

**Why:** The user authorized checking existing LOAD/EXACT behavior and the
restricted configuration condition without implementing the production relay.

**How to apply:** Keep these fixtures disposable and in memory; do not inject
architectural registers or mistake the test-only condition for installed image
admission logic. No RTL/production-source edits, saved-design changes, candidate
generation, synthesis, provisioning, publishing or hardware commands are
authorized by this test approval.

The user subsequently approved the consolidated explicit pre-call ABI,
including the additional eight-word private RelayWork record, on 2026-11-25.
See [Genesis trial ABI](genesis-trial-abi.md) for the authoritative consolidated
design. Its numeric fields/registers supersede the earlier unapproved drafts;
implementation, selected startup/binary adoption and physical operations remain
outside this approval.
