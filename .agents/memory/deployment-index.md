---
name: Deployment and serving lessons
description: Primary routing, relay hosting, packaging, and serving-process verification.
---

- [Primary publish ownership](primary-publish-vs-static-artifact.md): nested production artifacts can bypass the main Flask service.
- [Relay hosting](relay-hosting-decision.md): user-approved Reserved VM hosting boundary.
- [Merged server runtime](merged-server-runtime.md): confirm changed Python code reaches the serving process.
- [Release candidate completeness](release-candidate-completeness.md): validate packaged runtime assets, not only builds.
- [Development relay](wukong-dev-production-relay.md): distinguish the local preview from the physical board's production bridge.

## Preview verification across services

Verify API access through the actual preview origin, not only the local backend.

**Why:** A stopped root-path artifact service produced external 502 responses
while the backend and Development Image proxy both answered locally. Restarting
only those healthy services could not repair the user-visible failure.

**How to apply:** Compare local and external requests, inspect the artifact that
owns the failing path, and start that managed workflow. Use the grouped Run
workflow when bringing up the entire IDE. Do not rewrite working review data to
fix a routing failure.
