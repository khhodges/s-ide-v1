---
name: Official IDE promotion boundary
description: The official working IDE and the approved boundary between development experiments and official saved work.
---

The user wants lab.cloomc.org to be the official working IDE for editing,
loading the dual-Namespace image, and testing subsequent LUMP improvements.
Use explicit promotion of selected saved designs and exact dependencies, not
a shared live development/production library.

**Why:** The official site's missing saved designs blocked the guided hardware
workflow. The user chose explicit promotion rather than having development
saves change official work.

**How to apply:** Preserve peer references, exact selected binaries and saved
source companions. Keep unfinished entries explicit. Official saves must remain
durable across publishes; neither publishing code nor importing a saved design
authorizes compilation, binding, image transfer, execution or FPGA programming.
Guide the user through deliberate promotion and hardware actions rather than
performing those actions silently.

## Publication parity requirement

On 2026-12-03 the owner stated: “There should be NO DRIFT between the IDE and a
new publication.” A new publication must preserve the exact saved IDE snapshot,
including Namespace assignments, selected LUMP revisions, and saved source.
Merely confirming that the same binary exists in both libraries is insufficient.

**Why:** The official Amoeba2 row lacked its artifact selection while the
development row retained it, even though the matching binary existed on both
sites. Code-only publishing with a separate restored library does not establish
saved-state parity.

**How to apply:** Treat exact saved-state parity as a publication acceptance
requirement, not a reason to manually repair one row and declare publishing
correct. This supersedes the earlier allowance for a new publication to retain
a differing official design snapshot. It does not authorize continuous live
sync, silently overwriting official-only changes, compiling newer revisions,
or including unsaved browser drafts. Review conflicts explicitly before any
replacement; keep hardware actions separate.

For official test-configuration repairs, propose one bounded step at a time
for owner review and wait before proceeding to that step. Acceptance of a
larger repair task does not authorize executing all of its steps.

**Why:** The owner explicitly reiterated “propose 1 step at a time for my
review” after receiving the larger repair proposal.

**How to apply:** State the single step's purpose, expected result and whether
it involves inspection, software edits or hardware. Report its result before
proposing the next step; retain separate compilation and physical-operation
consent.

## Intentional ActorManager removal

Keep ActorManager removed from the official AliceMallory.Application Namespace
unless the owner explicitly changes that decision.

**Why:** On 2026-12-03, after being told the placement was absent from the saved
official design but its library LUMPs remained intact, the owner chose “Keep it
removed.”

**How to apply:** Do not restore it as an accidental-deletion repair or silently
reintroduce it from an older development snapshot during publication
reconciliation. Preserve the saved LUMPs and existing slot numbers; this choice
does not authorize deleting library history or filling empty slots.
