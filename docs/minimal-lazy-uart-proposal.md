# Replacement UART diagnostic scope

The owner explicitly authorized a **locally built replacement diagnostic** after
the previously prepared source could not be recovered. This supersedes the
exact-source and exact revised-image checksum requirements of the earlier plan.
It does not change the default compact image, target bytes, authority policy,
or FPGA.

This replacement is not a recovered copy of the unavailable implementation.
Its format is `church.minimal-lazy-uart-replacement/v2`; its records use `MLU2`.
For run tag `04119a7b2c3d4e5f`, its image SHA-256 is
`4ffdd2cf3c111ae3ae99e77c35342cf7ae1f0532d1f3a8bd5a54728805a9266e`.
The earlier revised-image checksum
`ceab5a9028c05498bf2cd2ec350ae26f282a1617ebfa3a137c8e413400f5c3a6`
does **not** identify this replacement.

## Software-only boundary

- Build and test offline. Do not import the live server, contact a bridge,
  send synthetic events to a live host, or send board commands.
- Leave RTL, bitstreams, ISA, compiler, saved LUMPs, and saved application
  designs unchanged.
- Preserve the original image builder's default bytes and the exact fixed
  target payload and DRX1 packet.
- Add logging using the controller's existing RW MMIO C-list row. No new
  capability, M-control grant, descriptor, or authorization policy is added.
- Use only DR13/DR14 for logging scratch, reloading CR10 from the existing
  capability for each milestone. Do not use DR15 or the target's DR1/DR2 result
  registers for logging.
- Require complete, ordered native output, not a transport acknowledgement
  or a transient completion-register observation.

## Evidence boundary

The offline native checks exercise the existing runtime with newly compiled
software. They are not a physical result and do not authorize deployment,
RAM replacement, START, or Lazy delivery on a real board.

The earlier physical-test evidence remains unchanged. Before any later physical
trial, verify that the console whitespace repair is present on the selected
host, generate and review a new run-tagged candidate, then obtain fresh
RAM-replacement approval and separate START approval. The physical trial remains
open until independently observed native execution and return succeed.

See [the diagnostic guide](minimal-lazy-uart-image.md) for format, build,
verification, and handoff details.
