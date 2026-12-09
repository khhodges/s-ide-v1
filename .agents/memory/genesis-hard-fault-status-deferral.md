---
name: Genesis Hard Fault status bit deferral
description: Owner deferred adding a read-only catastrophic-fault bit to Genesis QUERY replies and IDE status UI until the next bitstream revision.
---

Adding a read-only catastrophic-fault status bit to Genesis `REPLY` frames and surfacing explicit `QUERY` Hard Fault status in the IDE status panel are deferred until the next bitstream revision (owner decision, 2026-12-09).

**Why:** Keeping the current `genesis-framed-v1` FPGA build and host/IDE tooling unchanged avoids diverging from the deployed bitstream before the next bitstream cycle begins.

**How to apply:** Do not modify Genesis RTL, framing codec, bridge `QUERY` handling, or IDE status panel Hard Fault reporting until the owner opens the next bitstream revision. When that revision begins, revisit the reviewed minimal design: keep the 11-byte version-1 `REPLY` frame, expose `fault_catastrophic` read-only on bit 7 (`0x80`) of `state` during `RUNNING`, preserve no automatic `QUERY`, and keep the legacy debugger disabled.
