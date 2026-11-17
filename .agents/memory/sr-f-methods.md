---
name: SecurityRegulator F methods
description: Separate SetNear and SetFar interfaces and their approval boundary.
---

Use SetNear and SetFar, each taking DR1=n to select the caller's CR[n].
SetNear explicitly selects Near; SetFar explicitly selects Far. Neither
toggles F nor takes a DR2 value argument. DR1 returns common API status.

**Why:** The user selected separate named methods, matching the explicit
SetB/ResetB interface approach.

**How to apply:** Do not reopen names or register selection. Verify F encoding,
permitted targets, caller-register access and mechanism against unchanged
ISA/RTL. Rejection conditions and numeric fault codes remain separate decisions.

Both methods leave the selected caller GT unchanged on returned software
rejection and return a nonzero fault code in DR1. Success sets the requested
Near/Far state and returns DR1=0. HardFault has no rollback guarantee.

**Why:** The user explicitly approved unchanged-GT rejection behavior for
SetNear and SetFar.

**How to apply:** Verify rejection effects without treating this as a decision
about permitted targets, rejection conditions or numeric fault codes.

The user approved the reviewed SetNear implementation direction: update the
authoritative Namespace F to zero, refresh the selected register through the
qualified LOAD path, and reuse SR.GTWork with cleanup before normal return.

**Why:** The user explicitly selected “Agree with SetNear” in the per-method
storage review.

**How to apply:** Preserve the selected GT's entry-time bits and unchanged-GT
returned rejection rule. Do not promise an immediate refresh of every other
cached copy, or rollback after a Namespace write followed by HardFault.
Shared LOAD and layout qualification remain pending.

The user also approved SetFar using the same path with authoritative F set
to one, shared Thread scratch, selected-descriptor refresh, and cleanup before
normal return.

**Why:** The user explicitly selected “Agree with SetFar” at the end of the
ten-method walkthrough.

**How to apply:** Apply the same preservation, rejection, cache-observation
and HardFault boundaries as SetNear. The walkthrough's completion does not
establish implementation, ISA-extension approval or target-build acceptance.
