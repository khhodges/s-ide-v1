---
name: Full-top simulation budgets
description: Component test duration does not bound received-image and native-core simulation cost
---

Do not infer a full-top hang or architectural fault solely from a component-test
time budget. Preserve real reception, RAM hashing and native execution evidence;
measure phases before considering a larger, explicitly approved cap.

**Why:** A complete receive/hash/native-startup simulation exceeded the usual
120-second cap but passed unchanged under a separately approved longer cap.
Simulator setup was fast; reception and hashing dominated. A held/reset core
still incurs simulation cost while the rest of the design advances clocks.
The established elaboration caches do not eliminate this per-cycle cost.

**How to apply:** Keep flushed stage timings visible in expensive complete-top
checks. Budget the combined path separately from admission-only or bridge-only
tests. A one-run cap exception is not standing permission to lengthen later
runs, and a timeout is neither proof of an RTL defect nor a passing result.
