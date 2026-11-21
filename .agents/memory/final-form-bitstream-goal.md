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

**Working cadence (owner, 2026-11-21: "take it in minimal steps so I can manage
details and costs"):** run the bitstream plan one step at a time in the main
chat. Before each step say what it involves (chat only, edits plus short local
test, longer run, or build host/board). After it, stop with one screen of
result. Ask before editing sources, running tests over about two minutes, or
using the build host or board. Each step needs the owner's approval first.

**Step 1 finding (inferred classification, read from source):** the candidate
RTL is a function of three constructor inputs (prepared image words, derived
Boot binding, lazy records). Only four groups are application-derived: the lazy
table, one hash engine per distinct lazy length, the Boot trust-root values
copied from one image (9 words, two GTs, 18-bit version guard), and, when the
configured form is used, the SecurityRegulator M-control recipient identity.
The whole-image path already takes its digest from the host at run time. The
candidate top does not wire the recipient list (legacy slot-5 gate remains).

**Two-Namespace support must be flexible, not rigid (owner, 2026-11-21):** the
owner's reply to the memory/aperture options. Sizes and placement of both
Namespaces are image values; hardware must not fix equal halves or any single
partition. The owner clarified that one Namespace may be small with the rest
used by independent LUMPs, or may use the full memory; with two Namespaces, each
may have its own size and any remainder may hold independent LUMPs. Reset
admission that requires the root header to span the whole core, and
hardware-fixed halves, both conflict with this requirement. The current header
encodes Namespace extent as a power-of-two exponent. The owner confirmed this
power-of-two rule, allowing any such size up to the maximum. The owner also
confirmed the documented 128 KiB allocation plus 16 KiB staging ceiling as
permanent. The 14 Nov test-candidate document already says "not fixed equal
Namespace partitions".

**Step 3 delivery-path finding (2026-11-21):** direct reception into the reserved
final LUMP allocation was already approved on 16 November; a complete-LUMP
staging copy is not the selected path. The expected length and digest come from
the admitted SYSTEM assignment at run time, not the sender or application-
specific RTL constants. Gates R (private custody before reception/clearing) and
W (revoke all writers and drain accepted writes before hashing) remain open.
Isolated receiver RTL/tests are not live RAM/UART integration or proof of either
whole-system safety gate.

**Open conflict for the trust-root step:** the install-time comparison of nine
baked words pins the root's slot count and Boot.Thread location, size and
versions for every image. That is a rigid root layout and works against the
flexibility rule.
