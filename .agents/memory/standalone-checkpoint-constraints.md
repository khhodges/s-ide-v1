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
hash before loading it into a fresh checkpoint copy. Physical-only deferred
constraints are insufficient unless original timing context is independently
established. Inspect the checkpoint archive and original complete constraint set;
do not assume clocks or exceptions were retained.
Keep all approved checks, report actual versus expected properties, and do
not interpret this setup failure as fit, timing or a hardware defect.

Reconcile the complete original setup, including explicitly configured DRC
policy, rather than repairing checkpoint context one missing property at a time.

**Why:** Restoring the retained physical XDC passed every pin check, but the
next guard failed because the original project explicitly raised required rule
severities to Error while the standalone runner assumed that policy was a
checkpoint-retained tool default. In the observed standalone Vivado 2026.1
session, both required rules were enabled at Critical Warning before restoring
the original stronger Error policy.

**How to apply:** Log enabled state and severity independently for each rule;
restore only the original stronger policy, never weaken it. Test from an
initially incomplete standalone context, not preconfigured fixture defaults.
Audit clocks, exceptions and configuration properties in the same setup pass.
An unlogged combined condition cannot prove which property differed.

Restoring project context for BIT generation must include the original board
voltage and configuration properties, not only pin bindings and DRC policy.

**Why:** A synthesis checkpoint and its deferred physical XDC are not a promise
that every original project/session property is restored.

**How to apply:** Derive restorations from the exact original, hash-verified
constraints; log actual values before and after. Restoring the exact original
clock and exceptions is not permission to invent different periods, duplicate
clock objects, add exceptions or weaken checks to obtain an experimental BIT.

Clock fixtures must start without unproven timing context.

**Why:** A standalone checkpoint archive had no XDC section, yet the offline
fixture supplied clock objects without ever loading the original clock
declaration. Physical/DRC/configuration checks passed in the vendor run, then
the board-clock collection cardinality failed before optimization. A subsequent
actual query confirmed an empty clock collection before reading the unchanged
original XDCs and the expected primary/generated clocks afterward.

**How to apply:** Restore the complete original constraint set when needed and
log actual clock collections before checking cardinality. A failed “exactly one”
check alone does not distinguish missing clocks from duplicates. An empty XDC
archive inventory does not prove the contents of binary checkpoint members.

Vendor logs echo Tcl source, including unexecuted success-marker statements.

**Why:** A substring match found a marker in the echoed script after a Tcl
failure; a later missing-artifact assertion then obscured the original error.

**How to apply:** Require exact executed output lines, a zero vendor exit
status and expected artifacts together. Preserve the first real Tcl/vendor
error as primary evidence; report missing downstream artifacts separately.
