# Boot.Services — Artix7 devices and incremental Namespace acceptance

**Status: OWNER APPROVED — V1 MMIO**

**Approval date:** 2026-11-18 (11/18/2026)  
**Approved by:** KJHH  
**Approval statement:** “Approved as V1 MMIO on 11/18/2026 KJHH”

This document records the approved next-build hardware interface and acceptance
rules. It does not claim implementation, testing, bitstream qualification or
physical installation. Approval of this document does not authorize FPGA
programming, live activation, or replacement of saved application binaries.

## 1. Scope and layout

Boot.Services is the replacement service Namespace for the next build.
Review and change its entries **one at a time**.

| Slot | Role |
|---|---|
| 0 | Namespace metadata/header |
| 1 | Namespace self-entry |
| 2 | Boot Thread |
| 3 | Artix7 resident hardware/MMIO region |

The owner recalls a 32-slot Namespace with 17 populated slots. That is the
review target, not a verified description of the current saved copy. Reconcile
the remaining inventory explicitly; this document does not authorize silently
resizing, renumbering, deleting or reconstructing the other entries.

Artix7 replaces the individual peripheral entries in the Namespace table.
Device abstractions may still have distinct names and bounded capability
views into that region. Consolidation must preserve required device behavior
and must not grant every caller access to the entire hardware region.

## 2. Proposed Slot 3 extent

| Property | Value |
|---|---|
| Name | Artix7 |
| Policy | Resident hardware / MMIO |
| Base byte address | `0x40000000` |
| Inclusive word-offset limit | `0x000003FF` |
| Extent | 1,024 32-bit register positions / 4 KiB |
| Last aligned register address | `0x40000FFC` |
| Last byte in the region | `0x40000FFF` |
| Namespace RAM allocation for the MMIO window | Zero |

The extent is a proposed device-address reservation, not 4 KiB of ordinary
allocated RAM and not a claim that all positions contain implemented registers.
Before binding, verify the address/limit encoding against the actual ISA and
the selected RTL. Do not confuse byte offsets with word-offset limits.

### Proposed byte-offset allocation

| Offset range | Group | Requirement / status |
|---|---|---|
| `0x000–0x00F` | LEDs | Reserve four positions; implement and document only physically supported LEDs |
| `0x010–0x01B` | Reserved | No assigned device behavior |
| `0x01C–0x02B` | LUMP receiver | Retain demonstrated DATA, STATE, SELECTOR, TRANSACTION/COMMIT addresses |
| `0x02C–0x02F` | Reserved | No assigned device behavior |
| `0x030–0x03F` | Button inputs | Define input polarity, synchronization and any debounce behavior |
| `0x040–0x05F` | Application UART | Define TX, STATUS, RX and any control registers |
| `0x060–0x07F` | Timer | Ticks low/high, time-of-day, alarm compare and alarm control |
| `0x080–0x0FF` | Reserved | M-control is explicitly excluded |
| `0x100–0x1FF` | Ethernet | Reserved control-register window; detailed interface and board support require verification |
| `0x200–0x2FF` | HDMI text console | Reserved control-register window; detailed interface and board connection require verification |
| `0x300–0x33F` | SD | Same Artix7 GT; SPI SDHC register ABI/local RTL approved; local card-model evidence only, not board qualification |
| `0x340–0xFFF` | Expansion | Reserved; no implied implementation |

SD is addressed through the existing Artix7 capability, not a separate
Namespace entry or GT. Its absolute window is `0x40000300–0x4000033F`
(aligned register word offsets `0xC0–0xCF`). The Artix7 base `0x40000000`
and inclusive word-offset limit `0x3FF` already enclose it and do not change.
The owner subsequently selected SPI-mode SDHC with 512-byte single-block
reads/writes, no DMA, bounded timeouts and explicit errors, then approved the
[exact register/completion/error interface](artix7-sd-register-interface.md)
and local RTL implementation on 2026-11-23. Its eight implemented registers
occupy `0x300–0x31F`; `0x320–0x33F` remains reserved and faults.
Local SPI card-model tests are not physical SD qualification.

The receiver's four addresses remain `0x4000001C`, `0x40000020`,
`0x40000024`, and `0x40000028`. The last is transaction/commit, not Button.
The proposed application UART and Button locations require corresponding
binding/source reconciliation; the old addresses must not silently remain in use.

Reserved or unimplemented accesses must fail explicitly according to the
approved machine fault behavior. Do not disguise absent hardware with successful
zero reads, ignored writes, or simulated fallback.

## 3. M-control is a separate special case

Retain architectural M-control at `0xFFFFFF1C`, outside Artix7's ordinary
device window. Do not add an Artix7 alias.

Keep its capability narrowly bounded and separately controlled for SR.
An Artix7 device grant must not confer M-control authority. Its separate
Namespace entry and placement will be reviewed independently; no slot number
is assigned by this document.

## 4. HDMI: first implementation is a text console

The initial objective is an **80-column × 30-row text console**, not a full
colour pixel framebuffer.

- Budget two bytes per character cell: 4,800 bytes of character/attribute data.
- Account separately for font storage, any line buffers and output logic.
- Keep control registers in the HDMI MMIO window.
- Treat display storage as real memory consumption even if it is private
  device-owned FPGA block RAM rather than ordinary Namespace RAM.
- Review storage ownership, access mechanism, bounds and update behavior before
  implementation. No unrestricted display-memory access is implied.
- Identify the capabilities permitted to write the text buffer and control the
  display before implementation. Review display-writer isolation explicitly:
  a functioning text console does not by itself establish a trusted display
  path or prove the origin of what the human sees.
- Verify board connector/pin support, video timing, clock generation, resource
  utilization and timing closure before claiming a working HDMI device.

The XC7A100T's total block RAM is shared with the Church Machine and other
devices. Raw device capacity is not an available-memory budget. No external
RAM, framebuffer, double buffering or graphics mode is assumed or authorized.

Ethernet packet buffers likewise require a separate memory and bandwidth
budget; its MMIO reservation does not provide packet storage.

## 5. Preserve application requirements

WukongCallHome requires LED writes, UART TX writes and UART STATUS reads.
It must work through the new device map and reviewed capability bindings.
Button support is an additional owner requirement; the examined
WukongCallHome source itself does not read Button.

WukongCallHome is an LED/UART regression check, not an acceptance test for
Button, Timer, receiver, Ethernet or HDMI. Each other included device requires
its own execution checks within the whole-Namespace run, in addition to its
unit and boundary tests. "WukongCallHome passes" must not be reported as proof
that the entire device map works.

The November 11 combined demonstration bitstream is a bounded receiver/loader
demonstration, not the complete next-build peripheral baseline. Its missing
LED/application-UART bank is not approval to omit required devices.

For each device, freeze an interface table covering register address, width,
permissions, reset value, read/write side effects and unsupported operations.
Reconcile it with the abstraction API, compiled code and capability views.

## 6. Mandatory whole-Namespace gate after EVERY device addition

**A passing device unit test alone is insufficient.**

After adding or changing a device abstraction, test the entire exact candidate
Boot.Services Namespace, including all previously accepted devices, before
moving to the next device. No parallel unreviewed device additions.

### Required gate

1. **Verify the starting inventory:** before extending the design, reconcile
   the owner's reviewed 32-slot/17-populated inventory against the actual saved
   Namespace. Record every difference for owner resolution. Do not silently
   resize, renumber or force the saved design to match the recalled counts.
   An unresolved baseline blocks advancement.
2. **Freeze the candidate:** record the Namespace document and slot table,
   exact LUMP identities/revisions, bindings, register map, RTL source identity
   and relevant test configuration.
3. **Reconcile byte offsets, word indices and decoder addresses:** for every
   device group, enumerate its exact aligned register addresses, byte offsets
   from the Artix7 base, word indices, and applicable capability bases/limits.
   Check these against the ISA's address calculation and bound comparisons
   and the selected RTL decoder before binding. For example, Timer's byte
   reservation `0x060–0x07F` contains eight aligned positions at offsets
   `0x060, 0x064, …, 0x07C`, corresponding to Artix7 word indices
   `0x18–0x1F`; this does not imply all eight registers are implemented.
   Record which positions are implemented and which remain reserved.
4. **Audit every moved-address reference:** enumerate references in the
   candidate's source, exact compiled LUMPs and capability bindings to the
   relocated UART/Button interfaces. Prove that the selected candidate uses
   the reviewed new addresses; a passing access at a new address alone is
   insufficient. A stale reference can hit a reserved hole or a different
   live device, especially receiver commit at `0x40000028`. Preserve historical
   binaries; corrections require explicitly selected replacement artifacts,
   not rewriting history.
5. **Check structure and authority:** validate slots 0–3, geometry, residency,
   bounds, alignment, non-overlapping device definitions, protected M-control,
   and every required application/device reference.
6. **Test the new device:** cover reset state, normal operations, boundaries,
   prohibited accesses, invalid/reserved offsets and device-specific side
   effects. Verify that unused hardware is not advertised as working.
   Explicitly test the receiver/Button boundary: transaction/commit at
   `0x40000028`, rejection of accesses into the reserved gap
   `0x4000002C–0x4000002F`, and the Button group beginning at `0x40000030`.
   Include misaligned accesses and prove rejected accesses cannot commit a
   receiver transaction or trigger another device's side effects.
7. **Run whole-Namespace execution:** boot the complete candidate; exercise
   the Boot Thread, required services and all included device abstractions.
   Include WukongCallHome's LED and UART sequence and separate execution
   checks for every other included device. Record device-by-device coverage;
   neither one application's success nor isolated unit tests close this gate.
8. **Run regression and interference checks:** repeat previously accepted
   device tests and relevant scheduler, fault and capability-isolation checks.
   Specifically test shared UART receiver/application arbitration: neither
   byte loss nor protocol interleaving may be hidden.
9. **Check resource impact:** report total and incremental FPGA logic, block
   RAM, clocks and timing as applicable. Include HDMI/Ethernet backing storage.
10. **Record the outcome:** pass, fail or blocked, with exact evidence and
   limitations. A failure or missing required device blocks acceptance; do not
   relabel the incomplete candidate as a fully tested Namespace.

Use isolated test copies, never destructive tests on the user's saved designs.
Simulator results establish software evidence; RTL results establish modeled
hardware behavior. Neither alone proves the physical device works.

Physical acceptance requires the exact bitstream identity, board identity and
appropriate observable I/O evidence. Build and programming actions require
separate authorization. Until physical checks are authorized and performed,
label that portion **pending**, not passed.

## 7. Review and approval

Approval accepts:

- The proposed Artix7 4 KiB window and group reservations.
- Separate architectural M-control, with no Artix7 alias.
- Required LEDs, Button, application UART, Timer and receiver support.
- Ethernet and HDMI interface reservations, without claiming implementation.
- Text-console HDMI first, with separately accounted display storage.
- Whole-Namespace regression testing after every device abstraction addition.
- One-at-a-time review and explicit evidence before advancement.

Approval does **not** certify the current saved Namespace, authorize hardware
programming, or approve unspecified register semantics and application rewrites.
Those details remain subject to their individual reviews.

**Owner decision:** Approved as V1 MMIO on 2026-11-18 by KJHH.

**Implementation state:** Not authorized by this document alone.
