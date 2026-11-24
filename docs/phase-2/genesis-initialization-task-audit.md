# Initialization task audit and targeted execution

**Later local result:** the nine source bits left unresolved by the reviews
below were subsequently proved observationally irrelevant without another
vendor run. See [the bounded irrelevance certificate](genesis-stash-upper-bit-irrelevance.md).
Current source-startup accounting is 54 physical zero-INIT mappings plus nine
proved-irrelevant source bits; this is not whole-design or release acceptance.

## Scope and authorization

The owner requested an audit of the recent initialization tasks and execution
where still needed. This audit covers those three bounded tasks and their
final-form bitstream parent, not unrelated project tasks.

Existing task-card states were compared with actual retained terminal receipts.
No earlier synthesis or inspection is repeated merely because a card remains
queued. The new targeted work runs directly in the main chat under the
owner's explicit instruction; it does not close the parent task.

## Audit decisions

| Task | Evidence and decision |
| --- | --- |
| #4105 (Final-form FPGA bitstream) | Remains open. Initialization proof is incomplete, and synthesis estimates are not timing, physical-fit or release qualification. |
| #4106 (Check corrected export initialization with Vivado) | The single approved synthesis already completed in 36m27s without the former initialization warnings or abort. The owner cancelled the task card afterward. Do not restart it. |
| #4107 (Resolve the remaining 62 FPGA initialization mappings) | Its work was performed directly: the first inspection failed on the metadata guard, then a separately authorized corrected inspection completed and established 26 of 63 mappings. The owner subsequently cancelled the queued card. Preserve both attempts; do not repeat them. |
| #4108 (Trace the remaining 37 FPGA startup connections) | The needed bounded inspection completed; its retained metadata supported an additional offline source-origin review. Reviewed coverage is now 54 of 63 bits, with nine unresolved. No further run was launched. |

The basis for the current 26/37 split is the completed-inspection receipt
SHA-256 `ebafe552d402add6a243933bfa45e64ba83490f05eb3d4206ba9abb0d1769101`,
not a task-card status. Full prior results are in the
[retained-checkpoint inspection report](genesis-init-connectivity-inspection.md).

## Targeted method

The 37 unresolved bits split into 28 with zero-initialized exact cell-name
candidates and nine stash bits (13–21) without such a candidate.

The new collector:

- Captures real Q, clock, data, clock-enable and reset pins, connected net
  segments, direct driver identities and available cell-origin/inversion
  properties.
- Keeps a cell-name match and zero INIT as diagnostic evidence only.
- Accepts direct source-Q-net correspondence, or a complete source-derived
  transition-pin match with explicit supported polarities and zero startup
  evidence. Missing/ambiguous inputs or inversion metadata remain unresolved.
- Uses the exact corrected local read-back model to derive pin/bit obligations,
  including the CRC offset. Source aliases omitted by read-back cleanup remain
  tied to the backing register through the independently checked emitted
  assignment; absent aliases are explicitly recorded.
- For absent cells, queries a bounded set of known incoming-data aliases and
  fanout observations. It does not infer removal, merging or constants merely
  from absence.
- Preserves all 26 previously established mappings. A new source-correspondent
  nonzero mismatch cannot be hidden by a prior zero result.

Eighteen offline tests passed, including executable Tcl collection, complete
transition correspondence, wrong source bits/pins/clock/enable, duplicate or
ambiguous Q drivers, missing inversion evidence, false constant claims,
unknown/nonzero INIT, prior-evidence preservation and conflict detection,
CRC offsets and forbidden vendor commands. All 111 frozen reference files
were verified unchanged before staging.

## Exact inputs and limits

| Record | SHA-256 |
| --- | --- |
| Corrected Verilog export | `705a042c1562082c4d2de2a6205196091c71a6eb2260364c44a56a164235a6be` |
| Required retained checkpoint | `da18134e33de9d053c4f46df82b64a62885074460a87c3ddcf08a4962330f89f` |
| Targeted control profile | `16ba1a3a7560f7b684c751f1d82b3edb1f8f6882bd46e98b7b40f4a6777fb169` |

One fresh remote session, at most two threads, a 900-second total execution
budget including termination reserve, shared vendor lock, and no automatic
retry or extension. Bounded declared reports only, at most 16 MiB total.

The checkpoint's exact hash is required before vendor startup. Part, design
TOP and physical port checks retain the corrected identity handling. The old
run is inventoried before and after; it is never overwritten.

No synthesis, source/constraint regeneration, implementation, physical
optimization, placement/routing, bitstream/MCS generation, installation,
activation or board communication/programming is authorized.

## Retained operation

Local directory:
`generated-artifacts/genesis-init-qpin-inspection-2026-11-24/`

Owned remote directory:
`/root/church-init-connectivity-20261124T161336Z-16ba1a3a7560`

Owned session: `church-init-connectivity-20261124T161336Z`.

The remote supervisor started at **16:13:54.400321 UTC / 11:13:54.400321
a.m. Eastern** on 24 November 2026. Actual vendor startup was recorded at
**16:13:55.110125 UTC** and confirmed by the observer, with the expected
checkpoint and profile hashes. The outer deadline is approximately
**16:28:54 UTC / 11:28:54 a.m. Eastern**, including termination reserve.

The targeted inspection completed at **16:19:13.038205 UTC / 11:19:13.038205
a.m. Eastern**, after **5 minutes 18.64 seconds**, within its 15-minute limit.
Vendor exit code was `0`, no timeout or error was reported, and there were no
critical warnings or abort signatures. The original run's content inventory was
unchanged, with no residual owned workers requiring termination.

## Terminal evidence and offline review

The immutable terminal receipt's original pin matcher reported **26 verified
bits and 37 unresolved**, not a passing complete audit. The targeted collection
nevertheless obtained actual Q connectivity and explicit source-origin metadata
that the prelaunch pin-name/transition matcher did not interpret.

All eight declared evidence files were independently checked against their
receipt hashes and byte counts. The profile, control payload and exact checkpoint
pin were checked again, and all original 63-bit matcher records were recomputed
from the raw TSV. All 111 frozen reference files remained unchanged.

Terminal receipt SHA-256:
`db97153cd4649175ec0264d67d719ca24bcf71e0cfa9ea523a72b32fc93be837`

### Why the original matcher stopped at 26

- It collected original candidate Q pins for 28 unresolved bits, with direct
  `FDRE` drivers and explicit `INIT=1'b0`.
- Their Q-net names did not match the expected source names.
- All 28 returned empty inversion-property values. These were **not** assumed
  to mean zero.
- Thirteen stash candidates matched the source-derived clock/data/enable/reset
  net relationships, but could not pass that method's inversion checks.
- Fifteen other candidates additionally lacked a direct source data-net alias
  match.
- The remaining nine stash bits had no exact candidate cell.

These limitations remain accurately represented by the original matcher and
receipt. They were not edited or reclassified in place.

### Independent source-origin startup proof

A separate local review used **already collected** metadata; it made **no new
remote connection or vendor run**. Each passing source-origin proof requires:

1. The original source file's exact frozen SHA-256.
2. The cell's explicit `FILE_NAME` and `FILE_NAMES` matching the original
   synthesis input path, protected by the run's pre/post input checks.
3. Explicit `IS_ORIG_CELL=1`, `REF_NAME=FDRE`, `ORIG_REF_NAME=FDRE`, and the exact
   backing-register bit cell name.
4. An explicit `LINE_NUMBER` pointing to a statement that assigns that precise
   backing register in the hash-pinned source.
5. The actual register declaration width and alias-to-backing bit assignment,
   including the CRC offset; a bit-name guess is insufficient.
6. An observed output Q pin, actual connected nets, a unique direct driver
   equal to that pin, and matching explicit cell/metadata `INIT=1'b0`.

This establishes original register-bit identity and startup value. It **does not**
claim equivalence of its complete transition logic, decode empty inversion
properties, or close whole-design behavioral equivalence.

The review reproduced all **26 previously verified positive controls** and
established **28 additional original-cell startup proofs**. Twelve focused
offline tests passed, rejecting missing/false origin markers, wrong files,
wrong source lines/bits, absent cells, ambiguous drivers, unknown/nonzero or
conflicting INIT, CRC offset mistakes and duplicate metadata.

The supplemental report is `source-origin-review.json`; the independent
validator and tests are retained alongside it. The remote controls and receipt
remain unchanged.

### Reviewed coverage

| Source alias | Verified zero | Unresolved |
| --- | ---: | ---: |
| `route.result` | 1 | 0 |
| `route.state` | 3 | 0 |
| `runtime.bridge.core.fault_entry.$signal$8` | 22 | 0 |
| `runtime.bridge.core.fault_entry.stash.words` | 13 | 9 |
| `runtime.bridge.peripherals.sd.protocol.$signal$42` | 7 | 0 |
| `runtime.bridge.peripherals.sd.protocol.received_crc` | 8 | 0 |
| **Total** | **54** | **9** |

No source-correspondent nonzero INIT mismatches were found. The nine unresolved
bits are **stash bits 13–21**. Their absence is not proof of correct constant
propagation, merging, harmless removal or hardware failure.

## Stop boundary

The authorized targeted session and local evidence review have ended. There
was no synthesis, implementation, bitstream generation or board operation.
No further remote inspection was launched.

Full initialization acceptance remains false because nine bits are unresolved.
Another name-only inspection would not address the evidence gap. Closing it
requires an explicit proof of how those nine source bits correspond to, or are
irrelevant in, the synthesized design—not an assumed optimization. The
final-form bitstream task, behavioral equivalence, timing and physical
qualification remain open.
