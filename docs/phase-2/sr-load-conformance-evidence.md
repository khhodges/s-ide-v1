# Isolated SR source-M LOAD work

## Subsequent authorized tuple SAVE work

The user authorized the complementary CR5.M SAVE path. The wrapper latches
the current Thread and Namespace; mSave verifies the sealed descriptor and
canonical Thread heap before admitting index zero as SR.GTWork. All other
tuple indices fault; ordinary c-list home zero remains protected. Source B
is cleared only in the stored copy, and destination M is consumed on rejection.

Verification: 133 selected RTL tests passed, including twelve new tuple SAVE
cases and a reset-admitted full-core LOAD → SAVE → DREAD → clear sequence.
Simulator tuple LOAD/SAVE and compiled SR suites also passed. Rejection tests
compare all memory to catch unintended Namespace metadata writes.
SR input inspection no longer imports SRWork S/RW. These results do not
qualify a complete target image or establish all-writer publication coverage.

The focused assembler check accepts CR5[0] and rejects ordinary row-zero
destinations. The broad `node simulator/assembler_test.js` run stops at the
existing Lambda compiler direct-CALL rejection (“CALL requires a nonzero
dispatch-table selector”). The same exception was reproduced with the HEAD
assembler and HEAD test loaded in memory; it is not a passing broad suite.

Scope: candidate RTL and faithful simulator only. No saved LUMP replacement,
Namespace provisioning, synthesis, flashing or deployment.

## Implemented

- Ordinary LOAD captures source M and consumes it at acceptance, including
  structural rejection. Direct NULL discard and CR6 context M are excluded.
- The core's preliminary LOAD permission check no longer prevents acceptance
  of an M-assisted instruction; the LOAD engine performs its checks after
  authority has been captured.
- Source M has its own signal, separate from bootstrap elevation.
- M-assisted reads validate source identity/sequence/seal and bounded access.
- Outform values are copied exactly with zero cached body authority and
  without Namespace publication, receiver activation, or Lazy Load.
- NULL values discard destination authority. Invalid Church E/L/S mixtures
  in raw Outform readback are rejected.
- CR5 tuple readback in the simulator uses the existing heap-relative
  coordinate, not a header parsed from tuple data.

## Evidence

Run:

```sh
python3 -m pytest tests/hardware/test_load_source_m.py \
  tests/hardware/test_cr6_load_permission.py \
  hardware/test_load_core_conformance.py \
  hardware/test_save_core_conformance.py \
  tests/hardware/test_save_m_authority.py -q
node simulator/test_load_source_m_tuple.js
node simulator/test_security_regulator.js
```

The RTL group passed 121 cases. The full-core case boots disposable exact bytes,
uses an image-derived authorized M-control recipient, executes compiled CLOOMC
that writes CR5's tuple, reads the Outform back, consumes CR5.M, and clears the
tuple. There are no forced register values, host GT creation during execution,
or debug instruction injection.

The existing `tests/hardware/test_guarded_mload.py` also was checked:
`thread`, `namespace`, and `bad_seal` fail with VERSION. The same three failures
were reproduced using the unmodified HEAD mLoad module in a separate Python
process. They are baseline fixture/descriptor-version reconciliation work,
not counted as passes or fixed by this change.

## Not established

- The full reviewed ten-method SR LUMP and its shared-tuple refactor.
- Full CALL/RETURN, rejection, nested-use and cleanup qualification for every
  SR method.
- General non-CR5 capability-home address reconciliation between simulator
  header-derived homes and hardware cached-base/index reads.
- MakeInformM's approved completed-binding publication invariant.
- Physical hardware acceptance.

The existing eight-method SR candidate still compiles and passes its simulator
tests. That does not certify its older private scratch layout on this RTL.
