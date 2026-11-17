# Completion checks: fixed-profile proof and legacy compatibility

The fixed-profile native loop and its rejection cases passed. The combined
focused run passed 133 tests. After syncing with main, all 11 full-core
installation/conversion cases passed again.

The project-wide completion run did not pass:

| Configured check | Observed failure |
|---|---|
| `wukong-fault-sentinel` | 126 Python tests passed; `test_repeated_reboots_stay_clean` failed at boot NIA 4. The following Node command was not reached. |
| `boot-change-validation` | 71 passed, 18 failed, including factory boot and scheduler cases that never entered their source program. |
| `mint-authority-removal-tests` | A Lambda preservation fixture executed LOAD into protected CR6. |

The Mint fixture was corrected to use a legal working-register mutation while
retaining exact all-CR/M-state preservation assertions and the real CALL/spill
case. Its complete configured command then passed. No protected-register rule
was relaxed.

Representative boot and scheduler failures were checked against an isolated
export of main: both passed there. The old Mint fixture also passed on main.
These are compatibility regressions of this task's accumulated conformance
changes, not unexplained pre-existing failures.

An early-fault trace of the current legacy BootRomHarness shows CHANGE failing
with BOUNDS at NIA 4 and a cleared Namespace capability. The legacy ROM begins
with LOAD CR15, CR15[0]. Its zero-valued path is incompatible with the corrected
rule that loading NULL discards destination authority. The target-profile
reset-admitted installation proof does not exercise that legacy startup path.

Do not make these tests pass by retaining authority in NULL, weakening protected
CR checks, skipping validation, or changing immutable historical LUMPs.
The next decision is bounded legacy boot initialization/fixture alignment so
CHANGE receives an explicit valid Namespace capability, followed by the two
failing configured checks and the native proof regressions.

## Approved compatibility repair

The owner approved bounded legacy boot initialization repair. The first legacy
ROM instruction now loads CR15 from an explicit Inform L Namespace reference
in the temporary bootstrap C-list's reserved row 63. It resolves legacy NS
slot 0's descriptor normally; that descriptor's zero location is not treated
as a GT. The compact LOAD index is encoded as `63 << 4`, not raw 63.

Both legacy bootstrap C-list initializers provide that reference within their
existing 64-word allocation. CHANGE/CALL and the three-instruction sequence
remain intact. Guarded target-profile startup, NULL semantics, saved LUMPs,
Namespace designs and protected-register checks are unchanged.

All 90 cases covering repeated reboot, boot CHANGE and scheduler contracts
passed after the repair. Dedicated regressions check the exact Inform root
before CHANGE and require missing-reference NULL clearing/failure, not fallback.
No production build is qualified by these checks.

## Browser and source-provenance alignment

The browser ROM word, inspector, boot-progress words and read-only assembly
listing now match the revised source ROM. Its display explicitly does not
claim observed hardware execution or a rebuilt/flashed bitstream.

The source DMEM expectation was recomputed independently by the guard, test
helper and bridge helper: 2,696 nonzero words, sentinel low byte `0x88`, 31
nonzero Namespace words and eight nonzero bootstrap C-list words. The reference
SHA is a pre-synthesis source expectation, not artifact provenance. Its former
641-word value was already stale beyond the single added Namespace reference;
no synthesis or flash was performed to refresh this source expectation.

Additional passing checks:

- 32 compact-index, factory-DMEM and current boot/dispatch checks.
- Browser ROM inspection and boot-progress tests (the latter uses a private
  public-method fixture instead of the ambient legacy SelfTest dispatch table).
- `python3 hardware/check_dmem_count.py --check`.

The full `tests/hardware/test_call_dispatch_required.py` suite also contains
eight archived guarded-image cases which fail before CALL, at initial
Namespace admission with BOUNDS. All eight failures were reproduced against
an isolated main export with the same historical evidence, as well as in this
branch. They are not counted as passes or fixed by rewriting the archive. The
historical guard retains its original, unexecuted ROM marker; the legacy
bootstrap repair does not alter that admission contract. This is a remaining
baseline qualification gap, distinct from the passing current-profile proof.
