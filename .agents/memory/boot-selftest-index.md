---
name: Boot residency and SelfTest boundaries
description: Boot resident manifest rules, namespace reissue generation, private runtime state isolation, SelfTest caller-return flow, dynamic allocation, and status evidence.
---

- [boot_resident manifest-only](boot-resident-manifest-only.md) — generator reads boot_resident from manifest.json only; sidecar-only flag = NS descriptor with zero-filled body
- [Namespace reissue generation](boot-entry-generation-minting.md) — every GT minted for a reused slot must inherit the live/retained Word-1 sequence
- [Boot test private runtime state](boot-test-private-runtime-state.md) — LUMP isolation must include every boot-regeneration persistence input, including saved config
- [SelfTest caller-return flow](selftest-next-lightningbolt.md) — no Next capability; CapabilityTest calls SelfTest and WukongCallHome, with CHANGE to Thread.2 each iteration.
- [SelfTest dynamic allocation](selftest-dynamic-allocation.md) — SelfTest authority comes from one active manifest+NS binding; size, slot, sequence, and resident layout are never legacy constants
- [SelfTest status evidence](selftest-status-evidence.md) — discarded DR0 failure writes can mask test failures; inspect branch evidence independently of DR1 return status
- [Starter handoff must be acyclic](starter-handoff-acyclic.md) — startup SelfTest hands off once; Starter must continue onward, never call SelfTest back
- [Three-LUMP resident profile](three-lump-resident-profile.md) — boot core is an explicit fixed-map policy; manifest history never selects live resident executables
- [CapabilityTest Namespace slot](capabilitytest-namespace-slot.md) — CapabilityTest stays at NS[10]; UART_DEV stays at NS[2] with hardware address/limit semantics
- [CapabilityTest SAVE intent](capabilitytest-save-intent.md) — preserve the authorized write/readback test; diagnostic grants do not authorize live provisioning.
