# Genesis current-source impact and acceptance review

**Date:** 28 November 2026  
**Scope:** local source/test inspection and subsequently approved focused regressions

**Decision status:** review findings, not approval to edit RTL, generate hardware,
run vendor tools, or program a board.

## Summary

The two functional RTL differences from the frozen experimental build are:

1. DREAD now captures its capability input at instruction acceptance.
2. DREAD and DWRITE recognize the M-control device without requiring an ordinary
   Namespace slot number of 13.

These are mechanism changes, not new ISA encodings or a new data type feature.
The reviewed changes preserve other device-view checks. Existing tests address
the central behaviors. The subsequently approved five-file local regression run
passed all 175 tests in 112.71 seconds; this does not close the coverage gaps
identified below. A later approved test-only extension closed the two focused
unit-test gaps: the expanded six-file run passed all 215 tests in 131.92 seconds.

The retained experimental BIT predates these changes and cannot qualify them.
This review did not discover evidence sufficient to declare the current source
ready for a final vendor build.

## 1. DREAD capability capture

### Before and after

The frozen DREAD implementation interpreted the live capability input in later
FSM states. Current code captures that input in `cap_reg` on the start edge and
uses the captured view for subsequent permission, extent, and address decisions.

The same start edge already captures the source/destination register indices,
immediate, indexed offset input, and Namespace authorization predicate.
The core starts an operation only when its native condition is satisfied and
no execution unit is busy.

### Impact

- The operation remains bound to the capability accepted at launch even if the
  register-read mux later changes.
- A later valid capability must not repair an initially invalid request.
- A later invalid or different capability must not redirect or invalidate an
  accepted request.
- The change affects ordinary RAM and other device reads as well as M-control.
- Read results and destination-register selection remain native operations.

This review found no added ISA instruction or change to the operand encoding.
The new captured state must still be checked after conversion and synthesis;
behavioral source inspection does not establish mapping or timing.

## 2. Slot-independent M-control device recognition

### Current recognition

Both leaf units require an Inform capability view with:

- The appropriate R or W right, and no domain encoding in place of those rights.
- Exact base address `M_BIT_PORT`.
- A zero limit: the device is one word.
- Zero effective offset for the special device operation.

DREAD additionally requires the execution/Namespace authorization captured at
acceptance. The core supplies that authorization through its configured or
runtime admission path. DWRITE does not introduce a new reader-style
execution-context gate; it retains its existing exact write-capability model
and separate private boot initialization path.

Removing the `slot_id == 13` comparison does not, by itself, authorize a raw
address, a broad range covering that address, a wrong-rights view, or a wrong
capability type. Computed aliases into the M-device address remain rejected.

Descriptor version/seal admission remains upstream of these units in normal
capability loading. A unit test that directly supplies an already-loaded view
does not establish descriptor authenticity.

### Impact

The device can reside under a different reviewed Namespace binding without
needing a new bitstream solely because its ordinary slot changes. Native
LOAD and the admission path still need to establish the correct capability.

The legacy slot constant remains in the private DWRITE initialization token,
with comments identifying it as a boot-profile detail. This review did not
approve removing that private path, changing its initialization value, granting
workers new M authority, or changing GT semantics.

## 3. Other dependency differences

| File | Classification | Consequence |
| --- | --- | --- |
| `hardware/hw_types.py` | Comments only in the inspected diff | Recorded source identity changes; no executable change shown by that diff. |
| `server/boot_image.py` | Software admission change | The current builder rejects unresolved source-defined tuple programs from boot images. Keep that behavior separate from FPGA gate changes. |

The tuple admission change does not authorize binding or initializing tuple
instances as part of this FPGA review.

## 4. Existing acceptance coverage inspected

No tests were executed during the initial inspection. The following describes assertions and
fixtures found in the current test source.

| Test source | Relevant coverage | Boundary |
| --- | --- | --- |
| `tests/hardware/test_m_control_slot_independence.py` | M-device reads/writes over multiple slots and generations; later capability/input mutation; wrong rights/types/extent; wrapped/nonzero offsets; neighboring aliases; read authorization capture; NULL; private initialization | Unit inputs are injected capability views. The approved test-only extension now asserts exact fault codes and no effects. |
| `tests/hardware/test_dread_acceptance_capture.py` | 40 ordinary-RAM acceptance cases with later hostile/repairing capability, instruction operand and authorization changes; exact faults, addresses, returned data and destinations | New approved unit fixture with a one-cycle RAM response; not descriptor admission, production-top or physical timing evidence. |
| `tests/hardware/test_m_control_gt_identity_path.py` | Reset, real native LOAD, then M read/write; non-13 slots; stale version, bad seal, wrong mapping/rights, ordinary RAM object, wrong executable identity/extent, wrong Namespace generation | Full-core behavioral simulation with disposable fixture configuration, not a Genesis BIT or physical board. Exact expected faults are asserted for denial cases. |
| `tests/hardware/test_dwrite_acceptance_capture.py` | Mutates live capability, payload, index, immediate and private-init data after acceptance; checks exact faults and effects; checks core source-data presentation | DWRITE acceptance coverage, not equivalent DREAD ordinary-memory coverage. One core fixture uses explicit debug setup. |
| `tests/hardware/test_data_access_full_width.py` | Descriptor extent, wide indices, address overflow, rights rejection and broad-range M alias rejection | Does not change the capability input after acceptance. |
| `hardware/test_phase1_rtl_operands.py` | Accepted index/immediate capture and native data offsets | The inspected data-access fixture does not mutate the capability view after acceptance. |
| `hardware/test_genesis_runtime_image.py` | Actual production-top behavioral fixture, image replacement, admitted runtime M-control reads and runtime role changes | Simulation uses scaled clock/UART parameters; it is not equivalence, mapped timing, or exact-BIT physical evidence. |

The ordinary-memory “other object” full-core case is useful evidence that a
non-device GT does not become M authority. It does not replace a deliberate
post-acceptance capability-mutation test for an ordinary DREAD.

## 5. Local acceptance gaps and subsequent status

### A. Ordinary DREAD acceptance mutation — focused gap closed

The owner separately authorized a focused regression covering:

- Accept an ordinary RAM capability, then change its live base, rights, extent
  and source index.
- Verify the original accepted address, destination and value, with one
  completion and no unintended device operation.
- Accept NULL, missing-R, and out-of-bounds requests, then present valid live
  inputs. Assert the exact expected fault and no memory/register/M-bit effects.
- Include index/offset overflow and a hostile later M-device view.

This would test the general effect of the new capture, not only its M-device
special case.

Implemented in `tests/hardware/test_dread_acceptance_capture.py`: 24 valid
cases (four accepted operand/destination combinations times six hostile later
views), plus 16 invalid cases (eight exact rejection cases times two later
valid RAM/M views). All 40 passed. DR0 indexing and destination suppression
are included. No RTL edits were required.

### B. Exact unit denial reasons — focused gap closed

Tighten the M-device unit denial matrix to assert each expected fault code
according to actual branch precedence, rather than merely accepting any fault.
Do not change machine behavior or normalize distinct fault codes to satisfy
the tests. Full-core exact-fault assertions should remain independent.

The approved update made the common denial helper require the exact expected
fault. Existing cases now distinguish `PERM_S` for M aliases/unauthorized
device views, `BOUNDS` for nonzero/wide offsets, and `NULL_CAP` for a zero
capability. All passed without changing machine behavior.

### C. Repeatable release selection

The four `tests/hardware/` files listed above are not explicitly named in the
inspected `scripts/run-all-tests.sh` or `.replit`. This is a visibility gap in
those two entry points, not proof that no other runner can discover them.

Before a new candidate is accepted, identify the exact release command that
runs the required cases and retains its results. Do not silently bypass the
separate official image-test configuration work.

### D. Structural and production integration

A later authorized verification step should include structural conversion of
the actual production top, checking for acceptance/read-mux combinational loops
and consistent clock/reset context. Run the matching production Genesis
runtime/image, build-independence, lazy-load/reuse and full-wrapper regressions.

Those checks are not performed or claimed here. A new source candidate needs
new evidence; the old build's positive slack does not transfer to it.

## 6. Approved focused regression result

The owner subsequently approved running the existing focused regressions,
without changing their assertions or the RTL. Executed command:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_m_control_slot_independence.py \
  tests/hardware/test_m_control_gt_identity_path.py \
  tests/hardware/test_dwrite_acceptance_capture.py \
  tests/hardware/test_data_access_full_width.py \
  hardware/test_phase1_rtl_operands.py -q
```

**Result:** `175 passed in 112.71s (0:01:52)`, exit status 0.

This run performed local behavioral simulation, not export of a release
candidate, vendor synthesis, installation, or board programming. No RTL or test
edits were made. The working tree was clean immediately after the run. No
frozen source inventory was captured for this run, so it is a current-workspace
regression result, not a reproducible release-candidate qualification bundle.

After reporting that result, obtain the next authorization for the focused
test additions and broader conversion/integration checks. Any observed failure
is evidence to investigate, not permission to relax guards or change the RTL.

### Subsequent approved test-only extension

The owner approved the two test changes described in sections 5A and 5B. The
expanded command added `tests/hardware/test_dread_acceptance_capture.py` to the
five files above, using the same Python environment flags and pytest options.

**Result:** `215 passed in 131.92s (0:02:11)`, exit status 0.

Only the new DREAD test and existing M-control unit test were edited for this
extension, alongside this report. Unrelated pre-existing cache/generated-UI
changes were left untouched. RTL, constraints, release configuration, saved
designs, images and board state were not changed by this work.

The next proposed bounded check is the existing production Genesis runtime
image simulation, with separate owner approval. Structural conversion,
vendor implementation and physical acceptance remain separate gates.

## 7. Release boundary

Even a passing focused run would not close whole-design equivalence, the exact
hardware image/lazy-load lifecycle, external SD timing and polarity, final
source freeze, or three repeated physical acceptance runs.

Task #4105 (Final-form FPGA bitstream) remains open. This report records the
inspection and approved local test results, including the two authorized
test-definition changes. No RTL, constraints, saved designs, images or hardware
were changed by this work.

See the [retained-build qualification audit](genesis-read-only-qualification-audit-2026-11-28.md)
for the old BIT's hashes, provenance checks and implementation results.
