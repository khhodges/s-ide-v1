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

For official test-configuration repairs, propose one bounded step at a time
for owner review and wait before proceeding to that step. Acceptance of a
larger repair task does not authorize executing all of its steps.

**Why:** The owner explicitly reiterated “propose 1 step at a time for my
review” after receiving the larger repair proposal.

**How to apply:** State the single step's purpose, expected result and whether
it involves inspection, software edits or hardware. Report its result before
proposing the next step; retain separate compilation and physical-operation
consent.
