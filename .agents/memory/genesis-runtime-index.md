---
name: Genesis runtime and upload boundaries
description: Genesis upload reconciliation, IDE restart, serial stream startup, and physical Lazy qualification rules.
---

- [Genesis upload observation](genesis-upload-observation.md) — long uploads can outlast heartbeat freshness; reconcile the same command without confusing liveness with identity.
- [Genesis IDE restart](genesis-ide-restart-boundary.md) — exact retained-image reload, READY then START; never legacy debugger fallback or implicit catalog substitution.
- [Genesis stream startup](genesis-stream-startup.md) — a fresh serial handle can join active native traffic mid-frame; capture first, never infer an FPGA fault from initial decoder rejection.
- [Physical free-running Lazy qualification](free-running-lazy-qualification.md) — fixed-target CALL resumption and worker progress passed physically; fault paths and general loader policy remain separate.
- [Genesis Hard Fault status bit deferral](genesis-hard-fault-status-deferral.md) — owner deferred read-only Hard Fault QUERY bit and IDE status display until the next bitstream revision.
