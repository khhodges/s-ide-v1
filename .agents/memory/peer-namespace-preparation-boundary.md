---
name: Peer Namespace preparation boundary
description: Exact bound pair approval versus latest compilation and hardware loading.
---

For peer Namespace preparation, Prepare must consume the exact pair frozen by
explicit Bind. Changes to either design or selected artifact require another
Bind; never silently compile and substitute newer source during Prepare.
Carry the explicit named-design identity as well as its revision hash:
Duplicate can produce identical document bytes without identical design identity.

**Why:** The owner approved this exact two-design snapshot contract for peer
binding. The existing single-Namespace latest-compilation workflow has a
different freshness contract and must not override this approval.

**How to apply:** Preserve both revision identities throughout binding,
preparation and display. Treat successful pair preparation as private evidence,
not application acceptance or permission to extend the installed UART profile,
activate a simulator, synthesize, or program hardware.

## Dormant SYSTEM.Thread

`SYSTEM.Thread` in Boot.Services is intentionally never activated. Its presence
does not require a startup driver or actor.

**Why:** On 2026-12-03 the owner explicitly corrected the review's assumption
that this dormant Thread needed a starting entry.

**How to apply:** Preserve it as an inactive Thread; do not invent a continuation,
rename or delete it, or start it to satisfy preparation. Distinguish valid
allocated Thread storage from authorization or configuration to execute it.

## Preparation handoff

An explicit Prepare handoff must outrank startup preferences in both the IDE
shell and its embedded preparation view until that selection is acknowledged.

**Why:** Independently initialized shell and embedded selectors can each replace
the incoming exact revision with a remembered default. Checking only one layer
does not establish that Prepare will use the bound pair.

**How to apply:** Verify the selected identity after navigation, not just the
redirect URL or successful preparation response. Browser fixtures must use the
real protected-change confirmation and inspect the embedded frame.

Private pair-receipt retirement is authorized independently of LUMP history
retention, including disposable-storage regression tests for that retirement.
Neither saved design may be mutated by this maintenance.

**Why:** The owner explicitly requested conservative private-receipt cleanup
with stale, malformed, linked and concurrent tests; this does not reopen the
separate archive-deletion testing or LUMP history policy.

**How to apply:** Keep cleanup scoped to derived receipts and their unreachable
local snapshots. Preserve retained preparation evidence and exact saved pairs;
do not extend this authorization to deleting historical LUMP binaries.

Keep pair preparation, complete reference resolution, Genesis format admission,
and physical execution as separate claims. Preserve unresolved imports as NULL;
do not invent grants or objects to make a preparation appear complete.

## No upfront simulation block on unbound peer references

Do not block single-Namespace simulation or binding reports because a design
contains an unbound `namespace-reference` row (e.g. `NS[10] Boot.Services`).
Leave the unbound peer slot empty/NULL so no authority is fabricated and any
runtime attempt to use it is caught by the hardware.

**Why:** On 2026-12-13 the owner explicitly rejected upfront peer-reference
blocking during simulation ("Dangling references are caught at runtime by the
hardware — you are applying checks that are not needed and not wanted").

**How to apply:** Never re-add `require_no_unbound_peers` to `design_simulation`,
`namespace_binding_targets`, or `namespace_binding_report`. Keep peer rows
unallocated (NULL) during single-Namespace staging and let runtime hardware
fault checks enforce isolation.

**Why:** The linker can mechanically prepare a pair with unresolved imports.
Preparation success therefore does not establish that the application can run.

**How to apply:** Inspect and report the exact frozen binding rows and format
errors. Review source and localized bytes from the retained inputs, not newer
live catalog artifacts. Missing authority requires a separate design decision,
not an implicit repair during review.
