---
name: RTL observation boundaries
description: Keep diagnostic instruction observations separate from committed flags, effects and successful execution in offline evidence.
---

Do not treat a diagnostic retirement/completion observation as proof that an
instruction succeeded or that its synchronous architectural effects are already
visible.

**Why:** Full-core requester tests exposed both an earlier flags value at the
observation boundary and an observed faulting EXACT with a NULL operand. An
observer that assumes successful comparison can misclassify a correct denial.

**How to apply:** Bind flag sampling to the actual clocked update. Verify
denials using the expected architectural fault and absence of prohibited memory
or register effects, not the mere absence of a diagnostic instruction event.
Keep faulting comparisons separate from valid Boolean results. Correct the
observer rather than weakening a machine check to make evidence pass.

Audit compiler-introduced scratch writes as well as source-level register use
when adding diagnostics around retained completion values.

**Why:** A UART logger never named the completion register in source, but an
immediate comparison lowered through that register and erased success while
the terminal record was still being emitted. A transient success observation
would have missed the error.

**How to apply:** Check lowered operations for implicit clobbers, prefer a
register comparison when preserving the compiler's scratch register, and
observe retained results only after the entire terminal output has completed.
