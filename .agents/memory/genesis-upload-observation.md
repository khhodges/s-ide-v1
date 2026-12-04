---
name: Genesis upload observation
description: Separate bridge heartbeat freshness from transport identity while observing a long in-flight image upload.
---

Do not compare an entire physical-target status object as an identity check.
Compare the observed board UID and bridge session separately from liveness.

**Why:** A long physical Genesis upload was observed to outlast the bridge
heartbeat freshness window. The live flag temporarily changed while the
same transport identity remained and the already-consumed upload completed
successfully. Treating that flag change as a different board caused a false
observer failure.

**How to apply:** After a command has been submitted, retain its ID and
continue read-only reconciliation of its acknowledgement while checking
UID/session. Never retry an uncertain upload because freshness expires.
A real UID/session change remains a stop condition. Require matching READY
and a fresh live target before a subsequent START or other new mutation;
this distinction does not relax command admission or identity checks.
