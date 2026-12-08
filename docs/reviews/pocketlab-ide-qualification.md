# PocketLab — IDE review and first exact-image qualification

## Current result

**PocketLab now binds explicit CR5 heap reservations in Boot.Thread and completes
its full native Pocket calculation in private simulation.** **It is not yet a
qualified FPGA application.**

With explicit `heapReservations` on Boot.Thread (caller words 0–23, calculator
words 24–101), the newly prepared private image (`a27157e914ae923c8b3cb96c245b9ce2ba706b74fb91340bf657505785d324c8`)
cleared the entry tuple trap, executed 90,018 steps across all six native
calculator calls (`Multiply`, `Add`, `Subtract`, `Divide`, `Negate`, `Display`),
produced all seven expected R1 Decimal10 values in Boot.Thread's CR5 heap
(`125.5`, `3`, `10`, `386.5`, `376.5`, `193.25`, `-10`), and returned `DR1 = 0`
with Display text `386.5` (`DR8 = 5`).

At step 90,018 (PC 222 of `example.PocketV1`), `RETURNAL #0` hit
`STACK_UNDERFLOW` because `example.PocketV1` is the boot-entry LUMP returning
through Boot.Thread's root sentinel frame (`NIA=0x7FFF`). Startup/return
continuation and an explicitly reviewed physical output path still remain to be
qualified before FPGA loading. No physical upload, reset, START or bitstream
change occurred.

## Review it in the IDE

1. Open the Namespace Designer and select **PocketLab**.
2. Inspect the four configured members and their placements in the table.
3. Use **Switch → Memory Glass** for the selected Namespace's saved layout.
   Proposed/saved locations are not a live FPGA RAM readback.
4. Use **Open assigned LUMP** for either program's exact saved source and portable
   disassembly. This opens the canonical input, not a substituted compilation.
5. Use **Inspect saved bindings** to read existing binding evidence without saving,
   rebinding or running. The C-list windows show method selectors, source files,
   unresolved CR5 heap requirements and expandable private schemas.
6. **Inspect exact bound / original LUMP** compares the destination derivative with
   its immutable original. Portable originals still contain unresolved placeholders
   by design; the destination's remaining tuple placeholders are the execution gap.

Do not treat Prepare or Load as evidence that the application passed its test.
There is no passing PocketLab image release or physical-run result.

## Exact selected inputs

| Member | Role | Selection |
| --- | --- | --- |
| Boot.NS | Namespace table/self | Structural member at slot 1 |
| Boot.Thread | Entry Thread | 1,024-word configured allocation at slot 2 |
| example.PocketV1 | Selected boot program | `example.PocketV1.1.dca1d286.lump`, revision 1, slot 3 |
| calculator.Pocket | Native calculator service | `calculator.Pocket.1.cb5251ef.lump`, revision 1, slot 4 |

Source binary SHA-256 values:

- example.PocketV1:
  `89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36`
- calculator.Pocket:
  `a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544`

These revisions are now **selected/assigned in the PocketLab design**, even though
their library records have no single global `ns_slot`. They are not installed on
the FPGA. A library's null slot must not be read as proof that no saved design
references that artifact.

Both programs are Resident in this initial review copy. No Lazy loader was added,
and this is not a maximum-Lazy qualification. No other Namespace's residency was
changed. The API-only authoring allocation is 45 KiB including table and Thread;
the private image's address space is 64 KiB. Full/Compact companions remain linked
to the original library revisions, not copied into independently resident DATA.

## What passed and what failed

### Passed

- Normal copy, save and explicit binding used the exact selected saved inputs.
  No recompilation, handwritten destination GTs or hidden source substitution.
- Caller SELF, calculator reference, calculator SELF and all six named calls
  resolved for this destination.
- A real browser selected PocketLab, inspected both heap reports, and opened
  the assigned caller source with an exact SHA-256 match. Read-only inspection
  attempted no mutation request.
- Normal prepare/approve/activate admitted a **private simulation only** image.
  Its returned bytes matched the reviewed image hash.
- Original Namespace documents, existing library/approval records and installed
  boot-image snapshots were preserved. Only the new PocketLab design, its private
  binding derivatives and private simulation evidence were added.

### Heap-binding qualification result

| Program | Thread reservation | Initialized words | Localized tuple accesses |
| --- | --- | ---: | ---: |
| example.PocketV1 | Boot.Thread CR5 words 0–23 | 24 | 118 |
| calculator.Pocket | Boot.Thread CR5 words 24–101 | 78 | 656 |
| Total | Boot.Thread (962 heap words) | 102 | 774 |

Those reservations are explicitly declared in PocketLab's saved design under
`Boot.Thread.heapReservations`, validated for disjointness and native immediate
bounds (`<= 1024`), localized into private binding derivatives without modifying
the immutable library `.lump` files, and initialized only during fresh Thread
image preparation.

The newly prepared private image hash is:

`a27157e914ae923c8b3cb96c245b9ce2ba706b74fb91340bf657505785d324c8`

Replay results on the unchanged private image:

- **Cleared the entry trap:** all 774 tuple accesses executed against Boot.Thread's
  CR5 heap without an unbound-relocation fault.
- **Native arithmetic & Display passed:** 6 native calculator calls returned
  cleanly, `DR1 = 0`, all seven CR5 named values (`pv0`–`pv6`) matched their exact
  expected R1 Decimal10 words (`125.5`, `3`, `10`, `386.5`, `376.5`, `193.25`,
  `-10`), and Display returned `386.5` (`DR8 = 5`).
- **Remaining boot-return gap:** after completing `Calculate`, boot-entry
  `example.PocketV1` executed `RETURNAL #0` at PC 222 and hit `STACK_UNDERFLOW`
  returning through Boot.Thread's root sentinel frame (`NIA=0x7FFF`).

## Next bounded step

Before FPGA loading review, qualify:

1. **Startup/return continuation:** decide how a boot-entry Pocket run terminates
   or hands off (instead of returning past Boot.Thread's root sentinel frame).
2. **Observable output path:** review and bind an explicit E-only output path so
   `386.5` (and error status) can be observed on physical hardware without adding
   standalone resident RW application DATA.
3. **Negative paths:** qualify ordinary error propagation and R1 integrity fault
   paths on the real Namespace image.

## Evidence and checks

Retained local evidence: `generated-artifacts/pocketlab/` contains creation and
binding receipts, source schemas, browser screenshots/checks, the private image
record and the first-fault/source-correlation report. The failed private image
was not presented as a loadable FPGA release.

- 16 focused Python binding/copy tests passed.
- Namespace duplication, binding-window layout, save-path and progressive-binding
  JavaScript checks passed.
- The broader Namespace-status JavaScript check throws a missing `root.alert`
  error in its fixture. The identical failure was reproduced against the unchanged
  version; it was not hidden or repaired here.

No hardware command, upload, START, reset, bitstream synthesis or flash occurred.
No second-FPGA portability, maximum-Lazy behavior or virtualization claim is
established by this first failing image test.
