# PocketLab — IDE review and first exact-image qualification

## Current result

**PocketLab exists as a separate, editable Namespace in the development IDE.**
Its exact saved inputs, placements, source, C-lists, named calls and missing heap
bindings are inspectable. **It is not yet a qualified FPGA application.**

The normal private simulation image completed three boot steps, then HardFaulted
on the first unresolved caller CR5 tuple access. No arithmetic result or physical
FPGA success is claimed.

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

### Failed qualification

| Program | Required private words | Unresolved tuple accesses |
| --- | ---: | ---: |
| example.PocketV1 | 24 | 118 |
| calculator.Pocket | 78 | 656 |
| Total | 102 | 774 |

Those are **requirements**, not initialized destination reservations. Successful
C-list/method binding does not allocate or initialize them.

The unchanged private image hash was:

`2e3d5ad78ee7f4c080c839d0c8dfdb20964f26b4225f59f082d08ac8be1056f2`

Replay stopped after four observed steps: three boot steps, then `INVALID_OP`
on the first source instruction in example.PocketV1. The exact admitted word,
saved destination derivative and authenticated source relocation contract all
correlate that instruction with the unresolved `pvstate.active` DREAD at binary
word offset 2. The instruction is the intentional unbound-relocation trap,
not a measured arithmetic or ECC failure.

This is the missing connection between the existing local-instance/Thread
reservation mechanism and ordinary Namespace preparation. Native source tests
that explicitly localized tuples did not establish that this image path worked.
This result does not establish a simulator or RTL defect.

## Next bounded implementation

Connect the reviewed Thread/local-instance reservations to the normal Namespace
binding and fresh-Thread image path:

1. Pin explicit caller and calculator instance reservations to their exact selected
   artifacts within Boot.Thread's CR5 context.
2. Validate disjoint placement and capacity, and initialize source-declared values
   once in a fresh Thread. Do not add standalone resident RW application DATA.
3. Use the existing tuple localizer on private destination derivatives; preserve
   immutable canonical inputs and bind snapshots to the complete Thread plan.
4. Show the concrete reservations and initialized bytes in the IDE.
5. Replay the exact newly prepared image. The first acceptance condition is that
   it passes the observed entry trap without any fixture patch or host repair.

Then qualify the complete named-value result, ordinary error paths, integrity
faults, startup/return flow and an explicitly reviewed output observation path.
Do not assume that correcting this first incompatibility certifies everything
after it. Only a passing candidate should proceed to FPGA loading review.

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
