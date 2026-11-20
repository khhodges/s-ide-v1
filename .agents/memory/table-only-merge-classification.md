---
name: Table-only preparation merge boundary
description: Setup success for reviewed preparation is not certification of an image release.
---

Environment setup success is separate from image admission, as explicitly
approved by the owner on 2026-11-20. Failed or unavailable admission must remain
visible and block selection replay and publication, but not environment setup.

**Why:** A retained, reviewed table-only Namespace intentionally differs from
the older image; coupling these statuses repeatedly reported successful code
merges as setup failures.

**How to apply:** Never interpret setup success as image approval. Keep standalone
admission checks fail-closed; do not regenerate images, rewrite provenance, or
change saved selections merely to clear setup. This supersedes the earlier
requirement that failed image admission also fail environment setup.

Within image admission, only independently verified, unrelated catalog additions
may preserve reviewed preparation; image-affecting code or evidence changes
still need normal admission.

**Why:** An SR-related merge exposed an older, intentional Alice/Mallory
table-only/image separation. Investigation also found hardware and Namespace
code changes in that merge, so treating the whole merge as unrelated would
have bypassed the very policy boundary the fix was meant to preserve.

**How to apply:** Distinguish preparation preservation from release readiness.
Check all merge parents and working bytes, not only changed filenames. Never
rewrite image provenance or rebuild an image just to clear setup. A fail-closed
mixed merge may legitimately remain blocked for image admission after improving classification.
Include active synthesis inputs outside the hardware directory when classifying
policy changes; checking all parents is insufficient if an input is omitted.

The workspace may contain hydrated Git LFS evidence while Git stores only
its pointer. A clean Git status does not imply identical raw blob bytes.
**Why:** Setup rejected an unchanged hydrated FPGA synthesis artifact as
tampered evidence.
**How to apply:** Verify hydrated bytes against the committed LFS SHA-256 and
size; never replace the artifact with pointer text or skip evidence checks.

Use a positive catalog-only exception, not an expanding list of sensitive paths.
**Why:** Both Verilog inputs and root build launchers were missed by directory
classification. Build tools can consume arbitrary filenames; unknown inputs
must require ordinary admission even when this also rejects benign mixed changes.

Run admission classification before environment-local selection replays.
**Why:** A rejected merge previously imported the live server and started
background services before reporting its evidence failure.
**How to apply:** Keep rejection side-effect-free; do not bypass validation or
rewrite retained artifacts merely to obtain a successful setup result.

Historical LUMP aliases may be verified as repository evidence without becoming
approved selected artifacts.
**Why:** The repository intentionally retains committed sibling alias chains;
blanket rejection prevents setup from reaching the actual image-admission check.
**How to apply:** Verify each committed link and its tracked terminal bytes,
reject escapes and cycles, and retain regular-file requirements for selected
admission evidence. Alias verification is not permission to certify a stale image.
