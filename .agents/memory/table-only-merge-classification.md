---
name: Table-only preparation merge boundary
description: Setup success for reviewed preparation is not certification of an image release.
---

A reviewed table-only Namespace may intentionally differ from the retained
image. Only independently verified, unrelated catalog additions may preserve
that preparation during setup; image-affecting code or evidence changes still
need normal admission.

**Why:** An SR-related merge exposed an older, intentional Alice/Mallory
table-only/image separation. Investigation also found hardware and Namespace
code changes in that merge, so treating the whole merge as unrelated would
have bypassed the very policy boundary the fix was meant to preserve.

**How to apply:** Distinguish preparation preservation from release readiness.
Check all merge parents and working bytes, not only changed filenames. Never
rewrite image provenance or rebuild an image just to clear setup. A fail-closed
mixed merge may legitimately remain blocked after improving classification.
Include active synthesis inputs outside the hardware directory when classifying
policy changes; checking all parents is insufficient if an input is omitted.
