---
name: Amoeba read-only reclamation
description: First reclamation step excludes mutable or modified LUMP bodies.
---

Different Namespace slots do not prove disjoint physical storage.

The user approved Namespace-aware physical-range retention on 2026-11-16,
as the proof approach only, without authorizing new inspection grants or RTL.
They subsequently approved SR's bounded read-only inspection design across
both Namespaces, including relevant Thread roots and declared capability-bearing
storage. This is not live provisioning or approval of arbitrary memory access.
They selected object-bounded R views with native SR field restrictions rather
than hardware-enforced subregion views.
**Why:** The approved design keeps object-level hardware bounds and trusts SR
to restrict fields, avoiding extra view objects solely to slice each Thread.

**How to apply:** Reject disallowed in-object reads before issuing DREAD; expose
no arbitrary-offset API and leak no inspection grants. Do not claim hardware
enforces the field restriction or infer missing cross-Namespace bindings.

**Why:** An offline native collector probe retained a same-slot reference but
collected through a different-slot alias to the same range. This was adversarial
fixture provisioning, not evidence that the final image admits that alias.

**How to apply:** Prove overlapping aliases absent for the exact image or
include them in conservative range retention. Scope each reference to its
Namespace; do not equate allocator tickets, zeroing or unpublished descriptors
with revocation. Keep diagnostic counterexamples distinct from safety PASSes.
Use the whole allocation capacity, not just payload length; trusted broad
maintenance views need explicit confinement proof rather than blanket exclusion.
When allocation clears a reused range before returning it, reuse safety must
already hold before that clearing write; checking only before network reception
starts is too late.

Limit the first Amoeba memory-reclamation implementation to read-only LUMPs
that remain true to their compilation. Do not introduce mutable-body
checkpointing as a prerequisite for that first step.

**Why:** The user narrowed the scope on 2026-11-13 to simplify the first
retirement/reload implementation after the missing modified-state custody
contract was identified.

**How to apply:** Preserve the admitted artifact and its validated local
bindings as the reload authority. Retain mutable or modified bodies rather than
discarding their state. Read-only eligibility does not waive executing,
return-frame or suspended-continuation protection. Keep retirement explicit,
preserve Namespace slots and identities, and do not infer permission for
automatic eviction, saved boot replacement, vendor builds or hardware operations.

While Amoeba runs, no USER code executes concurrently.

**Why:** The user explicitly corrected the retirement discussion to rely on
Amoeba's exclusive execution rather than inventing a concurrent execution race.

**How to apply:** Do not add concurrent-USER execution tracking or synchronization
for this step. Distinguish exclusive current execution from retained RETURN and
suspended-Thread continuations, which may still require a body when resumed.
Keep Amoeba's own executing body resident.

Final design review endorses the unchanged read-only, fail-closed scope, not
approval of the shared-pool retirement mechanism.

**Why:** The user's review identified safe invalidation before physical reuse
as the highest-priority gate and warned that exclusive execution must not be
presented as an architectural concurrency guarantee.

**How to apply:** Name and justify the reference-coverage mechanism before
enabling release. Explicitly settle retirement version semantics rather than
silently adding version advancement. Keep executable-LUMP installation and
reuse safety blockers visible inside their respective flow descriptions, not
only in a final gap table. Correlation alone is not tunnel authentication.

The first retirement scope uses single-owner physical allocations; defer
shared-range retirement rather than imply an unspecified ownership protocol.

**Why:** Final review requested an explicit disposition of the ambiguous
“shared physical range, if any” case. The chosen bounded scope preserves the
single shared allocator without adding shared-body retention machinery.

**How to apply:** Keep shared ranges resident in this first loop. Continue to
check references and continuations across both Namespaces for eligible
single-owner allocations. Acceptance tests demonstrate exercised cases but
do not replace the safety argument; select the mechanism in the existing first
gate before claiming its proof obligation is discharged.

The user selected the tracked binding-review candidate as the working baseline,
not the older saved design copies.

**Why:** The older copies do not embody all the approved design decisions.

**How to apply:** Treat this as selection of requirements, not an admitted
image, physical profile, live grants or installation. Preserve saved copies
until the user authorizes replacing them.

The user approved explicit local object-bounded read-only bindings for peer
Threads, with SR's field restrictions and no Namespace switch for inspection.

**Why:** Fetching a GT from a peer object does not select the peer's Namespace;
the design needs a real local access path rather than equal-slot assumptions.

**How to apply:** Account for these aliases in each inspecting Namespace's
table, without duplicating Thread bodies. Keep physical bindings and slot
assignment separate from this design approval; table enlargement and live
provisioning are not authorized.

The user subsequently approved a 32-slot **planning budget** for Boot.Services,
superseding the earlier 16-slot target for this candidate.

**Why:** Explicit peer-Thread views and the retained service inventory exceeded
16 entries before support views were counted.

**How to apply:** Account for support views before claiming the complete design
fits. Do not resize saved/live tables or the other Namespace on this approval.

Separate entry-Thread admission/restore rejection from native inspector coverage.

**Why:** Malformed saved references in the starting Thread can fault while its
homes are restored, before SR executes. A malformed Thread header can prevent
image admission altogether. Neither result exercises SR's own negative branch.

**How to apply:** Assert the actual rejection phase and fault, not merely that
reception never starts. Use a separately justified dormant inspection context
when testing malformed contents inside SR; do not weaken startup checks to
force execution or report early rejection as complete root-inspection coverage.
