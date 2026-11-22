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
For each approved RTL step, run at most one capped 120-second test command,
then stop on failure or timeout. Corrections and another attempt require fresh
approval; do not turn a failed step into an unapproved debugging loop.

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

**Approved trust-root and whole-image rule (owner, 2026-11-21):** keep reset ROM
and generic machine policy permanent, but bake no application's root identity or
layout, Boot.Thread location or size, version pair, or image hash into the
bitstream. An authenticated controller operation supplies the exact image and
its root/entry/version metadata at run time. While execution is held, verify
actual RAM and structural rules, bind the metadata atomically, then require a
separate authorized START. Replacing the whole image replaces both Namespaces
and their volatile state; invalid/interrupted installation stays stopped, with
no rollback promise. The owner clarified on 2026-11-22 that the IDE, acting
under their direction as Genesis, supplies the trusted root and entry metadata.
This is the intended trust path, not permission to accept unauthenticated
metadata from image bytes or arbitrary UART senders. The existing IDE-to-board
debug/upload channel does not yet implement this whole-image CSI3 controller
operation. The existing nine-word and fixed-guard checks use a different Boot
ABI from the selected Namespace V2 image.

**Why:** Genesis-directed IDE operation is the owner's chosen source of runtime
Boot metadata; the current debugger and native-image upload are distinct flows
and must not be assumed to provide it.

**How to apply:** Keep the IDE/server-to-board controller as the trust boundary
for root/entry metadata and the exact image. Preserve its authorization and
Genesis direction across the transport; do not map CSI3 payload fields into
Boot authority. Specify and test this control operation separately from the
already-proven standalone runtime-admission top.

**Approved CSI3 image format (owner, 2026-11-22):** use the current Namespace
V2 image for the Genesis-directed whole-image path. The IDE derives root and
Boot.Thread metadata from that exact serialized image and sends it as part of
the Genesis command. Adapt the CSI3 candidate's runtime boot and fault-recovery
ABI to V2; leave the existing legacy Wukong upload path unchanged.

**Why:** The owner selected the current image format and explicitly approved
adapting the runtime core after the existing candidate ABI mismatch was surfaced.

**How to apply:** Read slot membership and descriptor values from the exact
selected image's V2 header and tail table. Keep controller approval as the sole
authorization; RAM hashing and V2 structure checks are correctness checks only.

**Artix7 MMIO set (owner, 2026-11-21: use the previously approved V1 set):**
Artix7 is one resident 4 KiB MMIO region at `0x40000000` with inclusive
word-offset limit `0x3FF`; it consumes no Namespace RAM. V1 reserves byte
offsets for LEDs (`000–00F`), LUMP receiver (`01C–02B`), Button (`030–03F`),
application UART (`040–05F`), Timer (`060–07F`), Ethernet (`100–1FF`), HDMI
text console (`200–2FF`) and expansion (`300–FFF`). Reserved holes must fault;
M-control stays separate at `0xFFFFFF1C`, with no Artix7 alias. The set requires
LEDs, Button, application UART, Timer and receiver; Ethernet and HDMI windows
are reserved without implying implementation. The owner then directed that SD
be added in the reserved expansion area and approved byte offsets `0x300–0x33F`
for its window. Its register ABI remains undecided. The existing proposal is
SPI-mode SDHC with 512-byte single-block transfers and no DMA. Taxi I/O is not a
hardware device; Taxi is an isolated software/simulator demonstration. The
Button device is distinct from physical maintenance authorization.

**Why:** The Artix7 V1 device set was already owner-approved; SD is a subsequent
explicit addition and should consume reserved expansion rather than silently
rewrite V1 offsets. Taxi's name refers to a software demonstration, not a board
peripheral.

**How to apply:** Keep the V1 assignments fixed, use the approved SD subrange,
and define its register ABI and pin/controller implementation before any
hardware change. Do not treat the existing SPI proposal or connected card as
implemented or qualified hardware.

**Owner's testing-first scope (2026-11-21):** testing the architecture is the
only objective at this stage. Avoid work that blocks or could block progress;
defer it until functionality is proven.

**Why:** The owner explicitly prioritized proving the architecture over
completing potentially blocking infrastructure.

The owner confirmed on 2026-11-22 that catalog-dependency cleanup is deferred
and directed: "remain focused on the build."
**Why:** Catalog housekeeping is not important to the owner at this stage and
must not become a prerequisite to architecture/build progress.
**How to apply:** Address functional production-build blockers first; revisit
catalog imports only if they actually prevent the selected build or test.

**How to apply:** Require only the observation and identity needed to test the
functionality under review. Defer broader telemetry, provenance, or qualification
work when it would block that proof, and report deferred items separately. Do not
present an architecture test as final release qualification.

**Implementation scope rule (owner, 2026-11-22):** keep the controller and
bitstream work KISS; do not add hidden cross-checks or duplicate approval gates.
For the final-form whole-image path, explicit IDE approval under Genesis is the
sole authorization, and the IDE automatically supplies metadata from the
selected image as part of that command. Do not add separate metadata approval,
FPGA-side key or cross-reset-freshness checks.

**Why:** The owner explicitly requested simplicity and no hidden cross-checks.

**How to apply:** Make every required validation or authorization step visible
in the protocol contract and obtain approval before adding another gate. Do not
add board-verifiable trust gates to this path. Keep RAM digest and Boot-structure
validation as explicit correctness checks, not additional authorization. Genesis
command automation supplies root/entry metadata without separate user entry.

For incremental architecture tests, distinguish fixture startup, native request
issuance, staged reception, native installation, and original CALL resumption.

**Why:** Combining separately tested components can fail before the intended
path is exercised; harness-driven consumption can also overstate native proof.

**How to apply:** Stop at the first unmet stage and diagnose it without changing
hardware checks. State which actions the core executed and which the harness
drove; a receiver-ready result alone is not an end-to-end Lazy Load result.

Peripheral diagnostics must distinguish capability materialization from an
actual device request before assigning a fault to the peripheral.

**Why:** A disposable native LED probe faulted before its first device request;
correcting the fixture, without changing RTL, allowed native execution to pass.

**How to apply:** Capture the first fault's instruction/address, capability
state and device bus activity together. An empty bus trace does not establish
that the device decoder rejected an operation.

**Blocker reporting rule (owner, 2026-11-22):** explain each hidden dependency
separately and state its consequence for progress.

**Why:** The owner explicitly called these dependencies "hidden dangers to
progress" and required clarity on each one.

**How to apply:** Separate observed failures from hypotheses and untested paths.
State when an approval needs additional files or changes to required behavior;
never describe disabling a required mechanism as successful integration.
