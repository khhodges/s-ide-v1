---
name: Hardware abstraction boundary
description: Approved Artix7/Wukong resource abstraction direction and unused options.
---

The user approved a reusable Artix7 hardware interface with a concrete Wukong
instance bound to its board and machine profile, and requested unused options
including Ethernet.

**Why:** Hardware describes available resources; programmers choose Namespace
membership, Namespace abstractions construct tables, and SecurityRegulator
validates and activates them. Unused features must remain discoverable without
being misrepresented as active resources.

**How to apply:** Separate board support, bitstream implementation, physical
verification and authorized Namespace access. Describe unverified expansion
categories explicitly as unknown, not supported. Resource descriptions grant
no capability and authorize no hardware change.

Artix7's ordinary peripherals belong to one hardware group. The user subsequently
approved treating M-control as a separate architectural security-control case,
outside the ordinary Artix7 MMIO window.

For the next-build Boot.Services design, the user explicitly authorized replacing
the individual MMIO entries with Artix7 at Slot 3, immediately after slots 0–2.

**Why:** The user requested the actual saved layout, not merely a proposed list,
and is reviewing changes one item at a time.

**How to apply:** Preserve unrelated slots and capacity during this step. Do not
invent the combined register range or treat this design edit as binding,
activation, or hardware authorization. This supersedes the older LED-only Slot 3.

**Why:** The user explicitly confirmed “they are all one hardware security group”
after agreeing to distinguish interface organization from capability access.

**How to apply:** Present LED, Button, Timer, UART, Ethernet and HDMI
under Artix7; retain M-control separately at its existing architectural address.
Group membership alone does not
grant every holder full-group RW or supersede SR-only M-control custody.
Actual register mapping and bounded grants remain implementation decisions;
this approval does not authorize ISA/RTL changes or hardware provisioning.

The next-build Artix7 interface must cover all device registers required by
the selected applications, including WukongCallHome's LED and UART accesses.

**Why:** The user explicitly rejected omission of needed devices. The latest
retained demonstration uses an isolated starter top, not the complete Wukong
device interface; its narrower inventory is not the next-build requirement.

**How to apply:** Reconcile application accesses, hardware register mapping,
and capability bindings together. Consolidating Namespace entries must preserve
needed device behavior rather than treating the demonstration's omissions as
approved removals.

Each device driver is to access its registers through its device-control
register region. WukongCallHome is the foundation for LED and UART support
and should be extended with necessary methods such as `SendMessage(vars)`.

**Why:** The owner explicitly specified this driver direction after approving
the MMIO contract, rather than replacing the existing LED/UART foundation.

**How to apply:** Reuse and review WukongCallHome's existing behavior, reconcile
its bindings with the approved map, and review method arguments and semantics
one at a time. The example method name does not settle its ABI, authorize
hardware programming, or waive whole-Namespace regression testing.

Genesis's initial LED integration is a bounded physical-device step, not
adoption of the legacy RGB register ABI or acceptance of the full device set.

**Why:** On 2026-11-22 the owner explicitly approved the two-physical-LED,
one-bit-per-register proposal, separately from later peripherals and saved
application changes.

**How to apply:** Do not reintroduce unsupported RGB channels or silently
adapt saved applications to the new interface. Keep native execution,
whole-Namespace acceptance, and physical pin evidence distinct.

The owner approved consolidating application UART ownership in WukongCallHome,
while retaining Tunnel as a separate transport service that calls the driver.
Only the shared driver should hold the application UART register capability.

**Why:** Both services currently use UART; duplicated raw-register access risks
interleaved diagnostic and transport traffic. Whole-service consolidation is
not required merely because they share a device.

**How to apply:** Review whole-message serialization and coexistence with the
hardware loader/receiver, not just TX-ready polling. This is the agreed target
architecture, not evidence that the saved LUMPs or their bindings implement it.

The owner approved a TX/STATUS-only Genesis UART step before receive routing.
Its byte-level arbitration preserves installer packets but allows them between
application bytes; this is an explicitly accepted interim behavior.

**Why:** On 2026-11-22 the owner approved that bounded proposal with application
RX, host demultiplexing, and whole-message serialization explicitly unresolved.

**How to apply:** Do not call this complete UART or whole-message acceptance,
silently return zero for missing RX, migrate saved applications, or infer that
the earlier shared-driver/message-serialization objective was withdrawn.

The owner subsequently approved typed, escaped application/control framing
and command-specific reply correlation, beginning with an isolated codec.

**Why:** A synthetic host test showed application bytes being mistaken for
READY and a buffered QUERY reply being used as START confirmation.

**How to apply:** Application frame types must be hardware-assigned; QUERY and
unsolicited events cannot confirm START. Correlation IDs are not authorization
or cross-reset freshness gates. Finish already-started output frames on reset.
Do not switch the active bridge before matching FPGA framing is available.

The owner approved receive-boundary rules only on 2026-11-22: QUERY, START,
FINISH and ABORT act only after exact valid frame closure. START retains
READY/epoch/initialization checks; FINISH success means verified READY; ABORT
remains installation abort, not a running-software halt.

**Why:** A header-triggered action would precede detection of a malformed
outer frame. Whole-image buffering would defeat the approved streaming path.

**How to apply:** BEGIN is the explicit provisional exception: a validated
header plus lifecycle acceptance may stop old execution, advance the epoch
and stream metadata/digest/the exact image into held installation RAM before
closure. A later error leaves execution stopped with no rollback. Require
exact closure, separate FINISH verification and separate START. Preserve the
two-second inter-byte gap timeout, explicit overflow failure, and retained
request/command/epoch outcome attribution. This rules approval does not authorize
RX implementation, tests or active protocol cutover. Do not add another
authorization gate.

The owner subsequently approved controller-directed UART BREAK as the
FPGA command-receive recovery direction only.

**Why:** A latched decoder failure needs an explicit new-stream boundary.
Port reopening and host buffer clearing do not establish one at the FPGA;
BREAK is distinguishable from valid escaped byte traffic.

**How to apply:** The controller stops its writer and cancels/drains queued
transmissions before BREAK. Qualified low followed by clean idle-high may clear
only UART receive/parser state, then a fresh correlated QUERY discovers state.
Preserve epoch, watchdog configuration and execution state: failed installations
stay failed; running software is not rebooted; captured TX frames finish.
Recovery is not an automatic retry or another authorization gate. Exact timing,
physical adapter BREAK delivery, and recovery of a separately failed host
receive decoder are unqualified. Direction approval authorizes no implementation,
tests, active cutover or board work.

The owner agreed to text-console HDMI first and requires the full Namespace
to be tested after each device abstraction is added, one device at a time.

**Why:** Device-only tests do not establish that the combined Namespace still
works. The owner requested a Markdown contract for approval before proceeding.

**How to apply:** Use `docs/reviews/boot-services-artix-device-approval.md` as
the owner-approved device-map and acceptance contract (approved 2026-11-18).
Preserve whole-Namespace regression gates and separately identify software,
RTL and physical evidence. Document approval does not authorize implementation,
FPGA programming, live activation, or replacement of saved application binaries.

The proposed single Artix7 MMIO interface must include named Ethernet and HDMI
groups, alongside UART and the other ordinary peripherals.

**Why:** The user explicitly requested Ethernet and HDMI while reviewing the
consolidated hardware object.

**How to apply:** Include them in the interface inventory without inventing
register offsets or sizes. Existing Ethernet code and historical Display
reservations do not establish a complete mapped, installed device interface.
The V1 MMIO approval subsequently established the overall reservation at
base 0x40000000 with inclusive word-offset limit 0x3FF (4 KiB, zero RAM cost).
Individual group implementation and installed-bitstream evidence remain separate.

Artix7's information dialog should show its defined device map, not blank
generic MMIO editing inputs. Important missing configuration must remain visible.

**Why:** The owner approved removing the draft-fields editor but explicitly
required that important missing information not be hidden.

**How to apply:** Surface missing or mismatched Namespace address/limit values
as a concise notice outside collapsed sections. Keep reserved and pending device
definitions explicit; viewing the map must not silently update the saved entry.

Known Artix7 address/limit values belong to the hardware definition, not manual
user input. Resolve omitted fields from the approved V1 definition during
Namespace preparation; reject conflicting explicit values instead of replacing them.

**Why:** The owner rejected the “configuration incomplete” warning for already
defined hardware and authorized fixing the definition-to-Namespace connection.

**How to apply:** Reading may resolve omitted fields without writing the file;
normal draft save persists them. Preserve separate hardware binding/activation
approval and do not assume that other named hardware has this same map.

The user identified the board's memory-extension slot as an **SD slot**, not
an external RAM socket.

**Why:** This was clarified during the transaction-Thread memory review.

**How to apply:** Treat it as user-reported storage hardware when discussing
backing-store architecture. Do not count SD capacity as resident RAM or infer
that an SD controller or Thread backing-store service exists in the bitstream.

The user approved a named abstraction for each SD card, using `ide.SD#`
notation, with Info, ReadBlocks, WriteBlocks and Sync as a **Phase 2 objective**.
See `docs/phase-2/sd-storage-abstraction.md` for the agreed responsibilities.

**Why:** The user approved the minimal storage interface and explicitly placed
it in Phase 2, separate from Thread/object lifecycle policy above the driver.

**How to apply:** Keep this out of Phase 1 completion gates. Detailed ABI,
card-to-name binding and suffix interpretation still require review; approval
of the objective does not establish an implemented or qualified storage service.
