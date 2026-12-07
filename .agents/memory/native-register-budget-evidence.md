---
name: Native register-budget evidence
description: Validate register clobbers at rejection boundaries as well as successful return.
---

Test declared register budgets at the native rejection boundary, not only after
a successful RETURN. Inspect pseudo-instruction expansions against the allowed
register set; a convenient comparison spelling need not be flags-only.

**Why:** Native R1 rejection testing exposed a scratch-register write that a
successful boundary return could conceal. Successful arithmetic or preservation
observed only after return is not proof that forbidden registers were untouched
during validation.

**How to apply:** Seed out-of-budget registers with nonzero sentinels, execute
actual fetch/CALL/fault paths, and inspect the rejected-state snapshot before
any return or host restoration. Keep the normal-return convention test too;
the two observations establish different properties. Do not modify ISA behavior
to make a convenience pseudo-instruction satisfy a software register budget.
