---
name: Button-free control trust
description: Approved custody and limits for the future development-profile maintenance protocol.
---

The earlier approved development-profile design stores per-board control keys
at the IDE server and verifies them in protected FPGA maintenance logic, with
cross-reset freshness. The server, not the browser or bridge, holds the key.
Server compromise is a control-authority compromise. Initial provisioning and
lost-key recovery require separate authorization.

**Why:** This was the owner's approved trust model for that development profile.

**How to apply:** Preserve it only where that profile is in scope. For the
final-form whole-image path, the later owner decision is explicit IDE approval
under Genesis as the sole authorization; do not carry this FPGA key/freshness
gate into that path.
