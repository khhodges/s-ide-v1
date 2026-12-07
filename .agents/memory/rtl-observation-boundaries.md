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
Verify actual target retirement and custody release separately. Do not weaken
those assertions or change the FPGA to accommodate diagnostic logging.

Reusing a replacement run is an explicit scope decision, not proof that two
candidate images are equivalent.

**Why:** The owner accepted a recorded replacement Lazy-run assessment after
the missing historical receipts and exact replacement build inputs had been
disclosed. Repeating a physical operation was not required merely to close
that accepted, narrower assessment.

**How to apply:** When the owner explicitly accepts this basis, preserve the
actual run identities and missing evidence in the outcome. Keep the original
exact candidate unverified unless its own evidence exists. Do not silently
substitute candidates, infer independent register proof from UART text, or
treat acceptance of a report as permission for another board operation.

Establish that a comparison fixture reaches the intended instruction under a
valid, explicit Boot binding and matching memory geometry before interpreting
a reported fault as an engine difference.

**Why:** A bounded return comparison initially rejected its bootstrap under an
incomplete fixture profile. Using the applicable existing full-core reference
profile reached the actual call and exposed a different, genuine return result.

**How to apply:** Keep setup rejection separate from target execution evidence.
Match image binding, address interpretation and memory aperture without changing
the engine. Capture pre-instruction and committed continuation state before
calling a source-level mismatch a runtime result.
