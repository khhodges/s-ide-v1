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
