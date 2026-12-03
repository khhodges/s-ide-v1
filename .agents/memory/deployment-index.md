---
name: Deployment and serving lessons
description: Primary routing, relay hosting, packaging, and serving-process verification.
---

- [Primary publish ownership](primary-publish-vs-static-artifact.md): nested production artifacts can bypass the main Flask service.
- [Relay hosting](relay-hosting-decision.md): user-approved Reserved VM hosting boundary.
- [Merged server runtime](merged-server-runtime.md): confirm changed Python code reaches the serving process.
- [Release candidate completeness](release-candidate-completeness.md): validate packaged runtime assets, not only builds.
- [Development relay](wukong-dev-production-relay.md): distinguish the local preview from the physical board's production bridge.

## Failed-publish runtime evidence

During an in-flight publish, deployment metadata and build history can still
describe the previous successful version. Scope startup logs to the attempted
revision once it becomes available; do not attribute nearby background jobs
from unfiltered logs to the new server.

**Why:** An unsuccessful Promote attempt exposed the old successful build until
the attempt terminated. Revision filtering then excluded scheduler output that
had appeared to demonstrate application startup.

**How to apply:** Gunicorn's master-level “Listening” message proves only that
the listening socket exists, not that a worker imported the application or can
answer HTTP. Verify the exact production entry point and readiness response
before recommending another publish.

Arm diagnostic watchdogs only in the worker after fork, never in Gunicorn's
master before worker creation.

**Why:** In the isolated production-launch test, a pre-fork
`faulthandler.dump_traceback_later` watchdog left the child waiting when it
attempted to replace the inherited watchdog. Moving the timer after fork
allowed the application to initialize and answer readiness requests.

**How to apply:** Keep master diagnostics to synchronous stage messages;
schedule and cancel timed worker stack dumps around import and the first
readiness request. Stack traces must omit local variable values.

Confirm diagnostics are selected by the current deployment command before
attributing new failures to an instrumented build.

**Why:** A later Promote attempt had no diagnostic markers, and the current
deployment command no longer selected the diagnostic module. The cause of that
configuration loss was not established.

**How to apply:** Check the actual launch configuration and its isolated startup
test, then require runtime markers from the new attempt. A past configuration
update or a successful old build is not evidence that diagnostics ran.

## Storage failure diagnostics

Keep official-library storage failures in single-line, operation-specific
records with exception types and bounded frame locations only.

**Why:** Production telemetry retained only the beginning of multiline storage
tracebacks, hiding whether failures occurred during bucket discovery or index
reads. Raw SDK exception messages can also contain sensitive URLs.

**How to apply:** Preserve fail-closed behavior and existing storage operations;
never log exception messages, source lines, local values, object names or data.
Diagnostics do not authorize storage writes, fallback storage or retry policies.

Use an explicitly configured existing bucket for the official saved library;
do not fall back to automatic default-bucket discovery.

**Why:** The owner approved explicit bucket selection after production
diagnostics located connection failures in the SDK's default-bucket lookup.
Bucket selection must not silently redirect official saved work.

**How to apply:** Keep the bucket ID in production configuration, not project
memory. Missing configuration must fail before storage access. Changing bucket
selection never authorizes creating a replacement bucket or migrating data.

## Preview verification across services

Verify API access through the actual preview origin, not only the local backend.

**Why:** A stopped root-path artifact service produced external 502 responses
while the backend and Development Image proxy both answered locally. Restarting
only those healthy services could not repair the user-visible failure.

**How to apply:** Compare local and external requests, inspect the artifact that
owns the failing path, and start that managed workflow. Use the grouped Run
workflow when bringing up the entire IDE. Do not rewrite working review data to
fix a routing failure.

## Repeated canonical API decoding

Reuse only the pure mechanical decoding of exact API and instruction inputs;
do not cache file authenticity, admission decisions, or mutable binding objects.

**Why:** Repeated catalog inspection launched a new Node decoder for the same
unchanged contract each time. This made production startup requests take tens
of seconds, although they eventually returned HTTP 200.

**How to apply:** Keep reuse bounded and process-local, coalesce concurrent
identical decodes, return a private result to every caller, and revalidate when
decoder inputs change. Continue reading and authenticating the selected bytes
through the normal path. Check that both editor and Namespace loading finish
in a real browser; HTTP success alone is insufficient.

## Metadata startup versus admission

Metadata-only startup reads must not trigger full library or image admission.
Retain exact selected-body checks where startup actually serves those bytes;
keep full validation at preparation and configuration-operation boundaries.

**Why:** Pure-decoder caching did not remove the first cold library scan, and
two independent startup extractors each invoked full saved-config validation
just to obtain Namespace table geometry. Fixing only one left the cold decode
cost in place.

**How to apply:** Measure fresh imports against realistic disposable copies,
count catalog/decoder calls across the whole import, and verify real server
readiness. Reuse approval data only within one scan, not as a durable trust
cache; later operations must observe changed bytes and revoked approvals.
