---
name: Taxi boundary qualification
description: Approved simulator correction scope, what the isolated taxi evidence does and does not prove, and how its denial probes must be built.
---

The owner approved investigating and correcting the existing CR5 data-access
boundary when the native taxi fixture exposed a saved-frame escape. That approval
is the only one on record; it covers the simulator's cached-descriptor check for
DREAD/DWRITE, not any ISA, Golden Token, saved-image, bitstream or hardware change.

**Why:** A passing functional queue demo cannot substitute for passenger isolation.
Cached heap bounds, not the enclosing Thread allocation, govern task data access.
RTL source inspection and operand tests do not certify physical hardware.

**How to apply:**
- The taxi foundation is complete for isolated simulator scope. Live adoption,
  Lazy Load/Resolve, IDE command routing and exact-image RTL or board qualification
  are separate stages that each need their own approval.
- WORD cannot execute (27 payload bits, faults as inline data). A denial probe for
  CR12-CR15 must compile a legal instruction and re-encode its register field, assert
  the exact fault type and the faulting abstraction, and have a positive control.
- The shared simulator's per-step evidence capture limits speed, so the browser
  laboratory time-slices; do not treat that cost as part of the taxi work.
- The suite-sync guard already fails on the committed state for unrelated suites, so
  the taxi suite is script-only and docs give direct `node` commands. Do not "fix" the
  unrelated failures as part of taxi work.
- Never package stale generated files: the packager clears and rebuilds the artifacts
  directory and the verifier judges the archive by its own shipped code.
