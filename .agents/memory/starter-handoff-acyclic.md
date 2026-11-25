---
name: Starter handoff must be acyclic
description: The startup validation chain cannot contain a SelfTest-to-Starter-to-SelfTest cycle.
---

Startup SelfTest hands off once to the selected Starter. The Starter must continue
to its next stage, such as WukongCallHome, and must not call SelfTest back.

**Why:** ELOADCALL is a frame-pushing fused LOAD+CALL in the implemented simulator
and hardware contract. A reciprocal SelfTest/Starter ELOADCALL cycle therefore
grows the protected LIFO until stack overflow; it is not a tail-call loop.

**How to apply:** Keep negative terminal-fault checks in isolated tests, not in
the continuing Starter path. Regressions should verify the handoff never calls
SelfTest again. If the downstream continuation returns, the Starter may branch
to its own entry to rerun checks without growing a reciprocal SelfTest frame.

This startup-cycle rule does not prohibit all endless program execution. The
user clarified that standalone CLOOMC programs with matched special CALL/RETURN
can execute indefinitely; a returning CALL that loops back is not unbounded
nested CALL recursion.

**Why:** A required terminating return or external side-effect guard must not be
invented for standalone workloads; only an unmatched nested cycle grows frames.

**How to apply:** Preserve matched CALL/RETURN flow for looping programs. Keep
the SelfTest/Starter startup rule narrowly scoped to its reciprocal nested-call
pattern; do not generalize it into a ban on infinite loops.