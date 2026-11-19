---
name: Native menu focus
description: Browser fragment navigation can interrupt Target selection independently of polling
---

Do not diagnose a blinking native dropdown solely by testing selected values or guarding value assignments.

**Why:** A real mouse-open Target menu lost focus synchronously during delayed startup's location.hash assignment. Programmatic selectOption checks passed and missed the fault. The browser's fragment navigation itself moved focus; no explicit focus() call was involved.

**How to apply:** Capture focusout stacks and hold startup requests until a native menu is open when reproducing this class of failure. Shell route bookkeeping must preserve control focus while retaining history and route notifications. Do not confuse selecting Simulator with proving a program executed successfully.
