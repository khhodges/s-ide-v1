---
name: Final-form bitstream goal
description: The next bitstream must define the FPGA in its final form; all software changes through whole-image replacement or Lazy Load, never a new bit.
---
The owner's stated goal (2026-11-21): the bit stream must define the FPGA in its
final (perfect) form and allow software replacement, first as a total image for
all future applications and second for individual changes using Lazy Load.

**Why:** I had framed the hardware freeze as gated by final software and final
lazy-LUMP hashes. The owner rejected that framing twice ("we are still
miscommunicating"). The 2026-11-10 plan and the recommendation to flash the
accepted FPGA configuration first, then load applications after reset, already
point the same way.

**How to apply:** Hardware holds mechanisms and machine rules only: memory
geometry, devices, MMIO map, and the receive/verify/install rules. Any
per-application value in RTL (a LUMP's length, header or hash, or the set of
lazy-loadable slots) conflicts with this goal. Surface it as a design conflict
for the owner's decision; do not accept it as given, and do not choose the
redesign unasked. Never say a hardware freeze must wait for final software.
Fixed Boot-foundation words in the bit are acceptable only if the owner
confirms them as a permanent trust root.

Related: `docs/phase-2/cooperative-retry/four-week-release-plan.md` holds the
8 December 2026 release-decision target, the calendar, and the same rule (one
BIT; LUMP revisions are software inputs, not elaboration constants). Its first
action is a shared-runtime contract plus an executable acceptance harness. Check
it before telling the owner there is no schedule data.
