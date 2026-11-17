---
name: Release without PassKeys
description: Owner removed PassKeys from this release, superseding earlier mandatory-proof designs.
---

PassKeys are excluded from this release, including Mint callers and Mint-to-SR
calls. Remove mandatory PassKey declarations, verifier dependencies and
approval-reference requirements from current release deliverables. Do not
replace them with a differently named credential.

**Why:** The owner explicitly decided, “After a lot of consideration PassKeys
are removed from this release and should be removed.” This supersedes prior
mandatory-PassKey decisions for this release, including the unapproved proposal
for a separate Mint service credential.

**How to apply:** Preserve ordinary capability permissions, executable access,
bounds, version/integrity, ownership checks and SR custody of raw M-control.
Historical saved LUMPs and evidence remain immutable. This release decision
does not authorize disabling unrelated IDE login or hardware-control security,
nor does it solve the separate native local-binding proof for Inform conversion.
