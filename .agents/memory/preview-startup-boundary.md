---
name: Preview startup boundary
description: Keep normal startup lightweight and reconcile routing without mistaking cancellation for malformed Nix.
---

Normal Run should launch only preview services, not the aggregate test workflows.

**Why:** During environment recovery, the previous default launched dozens of
test workflows concurrently. That is avoidable resource contention and can run
tests against shared development state. It did not establish the cause of the
reported Nix context cancellation.

**How to apply:** Retain tests for deliberate invocation. Start the complete
preview service chain before judging forwarding. Managed artifact routing can
use a different public port from the artifact's own port and can rewrite port
mappings; do not force these to match or change the production bind to an
artifact port. A healthy local server is not proof the public preview works.
