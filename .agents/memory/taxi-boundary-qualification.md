---
name: Taxi boundary qualification
description: Approved simulator correction scope and limits of taxi isolation evidence.
---

The owner approved investigating and correcting the existing CR5 data-access
boundary when the native taxi fixture exposed a saved-frame escape.

**Why:** A passing functional queue demo cannot substitute for passenger isolation.
Cached heap bounds, not the enclosing Thread allocation, govern task data access.

**How to apply:** Keep this correction within existing ISA semantics. RTL source
inspection and operand tests do not certify physical hardware. Complete the
exhaustive state inventory and portable demonstration verification before
claiming the taxi foundation accepted; live adoption and hardware changes remain
outside this approval.
