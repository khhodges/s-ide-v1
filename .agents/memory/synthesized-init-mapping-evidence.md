---
name: Synthesized initialization mapping evidence
description: Exact source aliases can disappear during synthesis; missing names do not prove initialization or optimization.
---
Treat source-alias lookup as an evidence attempt, not a complete mapping
strategy. A missing synthesized net name proves neither removal nor renaming,
merging, constant propagation, or the startup value of its backing state.

**Why:** A corrected-export check completed synthesis without the earlier
initialization warnings, yet an exact-alias collector could establish explicit
cell initialization for only one of 63 affected live bits. Warning removal and
source register initializers could not close the remaining mapping gap.

**How to apply:** Separate source-bit accounting coverage from verified
connectivity coverage. Require direct cell/pin and explicit INIT evidence, or
independently demonstrated equivalent connectivity, for each affected bit.
Report absent mappings as unresolved. Do not expand a finite approved vendor
check or relaunch automatically to improve coverage.

Do not assume a vendor design object's `NAME` is the source top-module name
after opening a checkpoint. Record actual identity properties before comparing
them, and distinguish project/design object labels from the netlist's top.

**Why:** A read-only inspection opened the expected part and a log-identified
expected netlist, but its uninstrumented NAME-equals-top guard stopped collection.
The actual property value was not recorded, leaving an avoidable evidence gap.

**How to apply:** Use vendor-documented top/netlist metadata for identity checks
and include expected and actual values in every rejection. Offline vendor stubs
must not encode unverified identity-property assumptions as if they were facts.
Also classify bare Tcl exceptions and nonzero exit status independently of
`ERROR:`-prefixed diagnostics; successful report retrieval is not vendor success.

Vivado checkpoint identity must distinguish `current_design.NAME` from
`current_design.TOP`; the fileset's `TOP` may be empty after opening a checkpoint.

**Why:** The observed opened-checkpoint design name was derived from the copied
checkpoint filename, while the design object's TOP retained the correct module.
The source fileset exposed TOP but with an empty value.

**How to apply:** Record all actual metadata, prefer the exposed design TOP for
module identity, and retain checkpoint hash/provenance checks. Do not replace
an absent value with an assumed module name, or reject the correct module
because the new in-memory design label differs.

When wire aliases no longer identify a synthesized register, independently
checked original-cell metadata can establish startup correspondence without
pretending to prove its full transition logic.

**Why:** Actual Q connections and zero INIT were retained alongside explicit
original-cell markers, file paths and line numbers that pointed to the exact
backing-register assignments in the hash-pinned input. A strict wire-name
matcher did not consume that additional evidence.

**How to apply:** Require the full tuple: validated input hash, original-cell
marker, exact source file/assignment line/register bit, actual unique direct Q
driver, and explicit matching INIT. Validate against already established
controls and negative/corrupted metadata cases. Keep the original automated
receipt immutable and report supplemental offline proof separately. Missing
inversion properties remain unknown, not default zero; startup correspondence
is not whole-design or transition equivalence. Missing cells remain unresolved
unless an independent, explicitly scoped irrelevance or correspondence proof
closes their obligations.

Source-state bits need not have physical INIT evidence if a bounded dependency
certificate proves they cannot affect any explicit observation.

**Why:** Upper operand bits can feed wider arithmetic while every consumer
discards their entire possible influence. Register absence alone cannot show
this, but complete bit-level consumer accounting and modular arithmetic can.

**How to apply:** Include all cell consumers, output ports and preserved/debug
observations; fail closed on unsupported logic or bounds. Use a live adjacent
bit as a negative control. Count proved-irrelevant bits separately from physical
zero INIT mappings, preserve historical receipts, and do not extend a source
irrelevance result into whole synthesized-design equivalence or release proof.

Exercise the supervisor's actual preflight policy against the exact staged
guard files, not only stubbed vendor commands.

**Why:** Executable-stage tests can pass while a separate supervisor rejects a
benign word inside a real guard's comment, preventing vendor startup entirely.
Blank assertion messages then hide which policy check failed.

**How to apply:** Distinguish standalone comments from executable Tcl when
scanning reviewed, hash-pinned guards; retain command-denial tests and explicit
failure messages. A pre-vendor stop is not a vendor/design failure and does not
waive a no-automatic-retry authorization boundary.
