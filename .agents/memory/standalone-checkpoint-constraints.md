---
name: Standalone checkpoint context
description: Deferred implementation XDC and executed log markers when reopening Vivado checkpoints outside their original project.
---

A standalone synthesis checkpoint must not be assumed to restore every
implementation constraint from its original project context.

**Why:** The vendor synthesis log explicitly deferred physical constraints to
a generated implementation XDC. A project-context check had passed, but a
checkpoint-only implementation runner omitted that file and failed its first
pin/standard check before optimization.

**How to apply:** Inspect the retained deferred-XDC evidence and pin its exact
hash before loading it into a fresh checkpoint copy. Prefer that retained
physical-only context over unnecessarily reloading clocks and exceptions.
Keep all approved checks, report actual versus expected properties, and do
not interpret this setup failure as fit, timing or a hardware defect.

Reconcile the complete original setup, including explicitly configured DRC
policy, rather than repairing checkpoint context one missing property at a time.

**Why:** Restoring the retained physical XDC passed every pin check, but the
next guard failed because the original project explicitly raised required rule
severities to Error while the standalone runner assumed that policy was a
checkpoint-retained tool default.

**How to apply:** Log enabled state and severity independently for each rule;
restore only the original stronger policy, never weaken it. Test from an
initially incomplete standalone context, not preconfigured fixture defaults.
Audit clocks, exceptions and configuration properties in the same setup pass.
An unlogged combined condition cannot prove which property differed.

Vendor logs echo Tcl source, including unexecuted success-marker statements.

**Why:** A substring match found a marker in the echoed script after a Tcl
failure; a later missing-artifact assertion then obscured the original error.

**How to apply:** Require exact executed output lines, a zero vendor exit
status and expected artifacts together. Preserve the first real Tcl/vendor
error as primary evidence; report missing downstream artifacts separately.
