# Isolated initialization metadata correction — review only

## Result

Prepared a separate, self-contained flat Verilog export that removes only the
six redundant mixed `init` attributes identified by the
[warning investigation](genesis-initialization-warning-review.md).

**No frozen candidate, trial input, design source, production exporter or
constraints were modified. No vendor run, transfer, implementation or hardware
operation occurred. This export is not adopted as a release candidate.**

## Exact change

The review export blanks the attribute line on these six wire aliases:

- `route.result`
- `route.state`
- `runtime.bridge.core.fault_entry.$signal$8`
- `runtime.bridge.core.fault_entry.stash.words`
- `runtime.bridge.peripherals.sd.protocol.$signal$42`
- `runtime.bridge.peripherals.sd.protocol.received_crc`

For each alias, the unknown metadata positions are constant connections, and
the live register initialization is already explicit on the backing register.
The separate original audit establishes the exact backing-register relation.
Removing this redundant alias metadata leaves the register initializers,
memory contents, constant wiring and every other source character unchanged.
Blank lines preserve the original line numbering.

The correction is fail-closed and specific to the exact audited input. It is
not a general instruction to remove all `init` attributes or to replace unknown
values with zeros. It rejects mixed attributes on registers, unknown live-state
metadata, unknown constant connections, contradictory constants, ambiguous
aliases and metadata that does not match its model.

## Identity and files

| Item | SHA-256 |
| --- | --- |
| Original trial export | `3234624c2cf5fa3479a34e6ab5fc61e45d6de8b2463aee619e061ca7490214bf` |
| Corrected review export | `705a042c1562082c4d2de2a6205196091c71a6eb2260364c44a56a164235a6be` |

The isolated workspace directory is:

`generated-artifacts/genesis-init-export-review-2026-11-24/`

It contains:

- `corrected/candidate.v`: the self-contained review deliverable.
- `original/candidate.v`: exact copy of the submitted trial export.
- `correction-manifest.json`: the exact six removed attribute lines and identities.
- `prepare_correction.py` and `test_correction.py`: bounded-scope preparation and tests.
- `check_readback.py` and `readback-comparison.json`: local comparison and evidence.
- `original/` and `corrected/`: local read-back logs, scripts and JSON models.

Generated evidence and Verilog copies remain excluded from Git and deployment.

## Checks and limits

**Eight correction tests passed.** They cover preserving nonzero register
initialization and unrelated metadata, and rejecting unsafe or ambiguous edits.

The first direct local Yosys read-back attempt exceeded its 120-second limit
while processing embedded memory initialization. It was stopped and its log
and script retained as `original/selfcontained-timeout.*`; it was not called a
successful comparison.

The completed comparison used the existing **verifier-only compact-memory
representation**, after independently checking all **39,168 memory words**
against the original self-contained text, including unknown bits. The exact
same six-attribute correction was applied to that verifier representation.
The deliverable remains the self-contained export, not the verifier form.

Both bounded local read-backs passed hierarchy and structural checks. Their
complete JSON output files are **byte-identical**, including logic, memory
parameters and initialized live state. The comparison separately accounts for
**33,981 initialized live bits** at this read-back stage. This count is not the
cleaned state-relation count used in the earlier frozen-RTLIL proof.

A nonzero-initialization positive control passed; three comparison negative
controls rejected changed initialization, changed logic and unknown live
initialization. All 111 frozen reference files and checksum-listed trial
inputs were revalidated unchanged.

These checks establish preservation relative to the **submitted flat export**,
not completion of the still-open whole-design equivalence proof against the
frozen reference.

## Remaining approval boundary

No new Vivado run has checked whether these edits remove the 28 warnings, and
the synthesized flip-flop `INIT` properties have not been audited. The earlier
vendor-process abort anomaly and separate clock/reset warnings remain open.
No resource estimate from the original trial is a new physical-fit or timing
result for this review copy.

Before adoption, a separately authorized bounded vendor check should confirm
the absence of these warnings and inspect the affected synthesized-cell
initialization, with explicit accounting for optimized-away bits. That check,
further equivalence work, implementation and hardware operations are not
authorized by preparation of this review copy.

The owner subsequently accepted and explicitly requested launch of the
[separately bounded vendor check](genesis-corrected-init-vendor-check.md).
Its launch and eventual results are tracked separately; the correction
itself has not been adopted as a release candidate.
