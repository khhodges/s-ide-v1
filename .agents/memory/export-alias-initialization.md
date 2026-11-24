---
name: Exported alias initialization
description: Distinguish unknown alias metadata from real unknown state and vendor-retained initialization.
---

Do not infer unknown live startup state solely from a mixed vector `init`
attribute, or infer correct synthesized startup state from explicit source
initializers alone.

**Why:** Optimization can replace parts of a vector with constants while
leaving unknown metadata in those positions. Vivado can then reject the
vector-valued metadata when translating scalar cells, even though the
remaining source registers have explicit initialization. Source semantics and
retained vendor-cell properties are different evidence obligations.

**How to apply:** Trace each unknown metadata bit to a constant or real state,
preserve explicit register initialization, and reject genuine unknown live
state in controls. Any export correction needs behavioral checks and a
separately authorized vendor-cell initialization audit. Never globally remove
initialization metadata merely to suppress warnings. Keep internal vendor
abort messages visible even when the parent run reports success.
