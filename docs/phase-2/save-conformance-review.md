# SAVE conformance review

Status: the user subsequently authorized isolated SAVE conformance fixes.
The implementation and evidence below supersede the review-only status.
No saved LUMPs, live bindings, bitstreams or physical hardware were changed.

## Implemented and checked

Native SAVE now validates the destination rather than the source's Namespace
descriptor. It accepts NULL/unresolved/stale source values, supports CR11 as
an ordinary destination, clears stored B only, and consumes used M at acceptance
on success or failure. Destination type, permission/domain, generation, seal,
Far state, geometry, bounds and row-zero checks remain enforced. CR6's implicit
M does not grant S.

The wrapper captures the Namespace context and decoded operands; core/register
wiring consumes a mask covering both relevant M bits without clearing unrelated
bits. Canonical header-derived home addressing supports the existing byte-address
profile and the guarded core's word-location descriptor profile.

Evidence:

- 53 native tests across the SAVE conformance, M-authority, immutable-SELF and
  guarded full-core scratch-sequence suites.
- 27 existing simulator SAVE tests passed; simulator execution code did not
  need alteration for these cases.
- The guarded core executes SR's LOAD/SAVE/LOAD/DREAD scratch pattern from
  disposable reset-admitted bytes, with a nonzero destination generation.
  S and RW imports share one object descriptor and read back the saved word.
  This is not execution of the complete compiled SR API.
- Delayed memory response tests and the full-core model required separating
  sequential descriptor-read acknowledgements, preventing a prior response
  from being interpreted as the next descriptor word.

The previous source-admission characterization expectations were replaced with
A.3 conformance expectations. They are historical findings, not tests that
should continue passing after the fix. The table below records that review.

MakeInformM remains unimplemented: safe token inspection is not completed
local-binding evidence. No witness table, implicit fetch or conversion stub
was added.

### Separate output-path dependency found during integration

**Decision:** the user selected “Keep LOAD unchanged” when the corresponding
isolated LOAD fixes were proposed. No LOAD changes are authorized by this work.
The completed SAVE work remains in place; MakeInformM remains incomplete.

The ordinary LOAD wrapper currently drives its M-elevated output to zero;
the core adds boot privilege but not SR's ordinary source-register M grant.
SR's materializer arms CR11.M and uses a capability-home index of 1, while
the existing mLoad path uses the supplied cached base plus the index directly.
For the whole SRWork object that home is word 62, not word 1.

These are corresponding LOAD integration gaps, not reasons to weaken SAVE or
grant an ordinary L alias to SRWork. No LOAD implementation was changed by
this authorization. Qualifying the source-M permission override, its
consumption and canonical home addressing requires separately scoped work.
Outform LOAD rejection, destination-register restrictions and Namespace
validation must remain intact. MakeInformM must establish completed binding
before it attempts to materialize an Inform.

## Recommendation: align with the approved contract, not a new exception

The initial suggestion of an M-only raw-token inspection exception is withdrawn.
The latest approved source rule in
[ISA A.3](../phase-1/01-isa/instruction-set.md#a3-savem--m-assisted-golden-token-save)
already makes the source GT a **value**, not authority for the write.
Ordinary destination-authorized SAVE must not acquire source-B, source-version
or source-residency admission merely because the value is an unresolved GT.

Use that contract as the target. Do not add an opcode, private raw-read API,
new M privilege, or general LOAD bypass. Ordinary valid destination S can
support SR's scratch inspection; M is not required just because source B=0.
Register-operand access remains distinct from the token's bits.

## Pre-fix differences identified by review

| Area | Current evidence | Required disposition |
|---|---|---|
| Source admission | RTL mSave checks source B, slot bounds, generation and seal; simulator treats source as a value | Remove source-descriptor admission from SAVE; validate the destination instead |
| Source M | RTL wrapper forwards it only for CR12–CR15; core supplies only those bits | Keep isolated-register access explicit; do not invent ordinary-source M as the inspection solution |
| Destination working register | RTL wrapper permits only CR0–CR6; current SR uses CR11 | Qualify CR11 as an ordinary S-authorized working destination in the isolated implementation proposal; do not silently broaden isolated-register access |
| Destination permission | RTL requires destination B and S, without a destination-M input; simulator uses S or accepted destination M | Apply A.3 destination S / explicit M rule, not an extra destination-B authorization condition; retain destination validity checks |
| Destination geometry | RTL mSave writes cached base + index × 4 bytes; simulator finds canonical c-list homes from the object header except for CR6's established c-list view | Agree and test canonical home addressing in byte/word units; do not apply a source-lookup removal while leaving the wrong destination address |
| Stored B | RTL primitive writes the supplied token word without explicit B clearing; simulator clears stored bit 31 | Store `source.word0 & 0x7fffffff`; preserve source GT and every other stored field |
| M lifetime | RTL wrapper consumes isolated source M only on success; simulator consumes selected M at acceptance | Capture authority at acceptance and consume used single-use M on success or failure under A.1; keep CR6's execution-context exception |
| F | Legacy RTL source M bypasses its Far-destination check | Do not introduce a SAVE-time F override or mutate F; apply explicit Near/Far policy and ordinary destination validation |

These are implementation differences, not permission to weaken destination
identity, generation, integrity, bounds, NULL-destination or protected-home
checks. The stored source may be NULL; a NULL destination is not write authority.

### Native characterization

Five cases in `hardware/test_sr_outform_save_boundary.py` pass against the
unchanged implementation:

1. Primitive source seal failure prevents a scratch write.
2. Primitive source generation mismatch prevents a scratch write.
3. A consistent descriptor permits copying without body validation.
4. The wrapper rejects the proposed SR CR11 destination before a memory access.
5. Supplying source M to the wrapper for ordinary CR1 does not bypass its
   legacy source-B gate, even with an otherwise valid CR6 S destination.

The first three are primitive-level tests; they do not establish that the SR
instruction sequence can reach that primitive with its current operands.
The latter two make that distinction explicit. These tests characterize drift;
they are not the desired conformance expectations or MakeInformM acceptance.

## Proposed isolated implementation boundary

If authorized, make one coherent SAVE-only change across its native primitive,
wrapper, necessary core/register M plumbing, SR scratch operand integration,
and matching simulator tests. The proposed ordinary destination route includes
CR11 under valid S or explicitly accepted destination M; CR12–CR15 access must
not be generalized by that change.

1. Capture register selectors, full index, source token, destination context
   and relevant M authority at acceptance. Later inputs cannot change the write.
2. Apply protected row-zero rejection and register-operand restrictions.
   Consume applicable used M on failed as well as successful operations;
   do not import that lifetime into the source GT's B.
3. Authorize the destination through S or its explicit M override, preserving
   the CR6 exception. Validate the destination and resolve its canonical home.
   Reading the header internally for S-authorized geometry must not require
   or confer an ordinary R grant.
4. Reject invalid destination geometry, overflow, bounds, stale/invalid
   destination authority and protected homes before a destination write.
5. Copy the captured token with stored B cleared. Do not read its named
   Namespace descriptor, fetch its object, change its generation or invoke LL.
6. Complete through the real memory handshake. Preserve the source GT and
   cached object attributes; only the applicable M state is consumed.

Instruction-level rejection must not write the destination. This does not
promise rollback after a bus effect, reset or architectural HardFault.

### Acceptance matrix for that work

- NULL, Inform and Outform values; source B=0/1; source slot missing, stale,
  outside the local table or represented by an unfinished descriptor.
  These source properties must not cause source admission reads or faults.
- Valid ordinary S destination with no source M; explicit destination-M
  operation; unauthorized destination with neither S nor M.
- Source CR12–CR15 without/with their accepted M; ordinary sources must not
  require M merely to copy the value.
- NULL/stale/invalid destination, row zero, last valid home, out-of-range and
  overflowing indices, malformed header and derived-address overflow.
- Exact stored B clearing and preservation of every other source field;
  no source GT mutation, unintended neighboring write or M leakage.
- Delayed memory responses and changing live operands/M after acceptance.
- Success and pre-write failure M consumption, including simultaneous source
  and destination use and the CR6 exception.
- Real SR scratch sequence through the wrapper/full core, not only a direct
  primitive call; simulator/native agreement on canonical home addresses.

Run the existing SAVE regressions too, but classify legacy source-admission
expectations against A.3 rather than preserving them as normative requirements.
Do not disable seal checking to obtain passing tests.

## Effect on the current candidate

This can establish a safe input-inspection mechanism. It does **not** prove
completed local binding, make MakeInformM complete, resolve the Namespace
table-order discrepancy, or qualify the full next bitstream.

The existing support budget conservatively counts SRWork S and RW separately.
Canonical home addressing may allow both grants to share one descriptor and
backing allocation; prove that before reducing the count. Keep the current
27-entry planning allowance and five contingency entries unchanged meanwhile.

No saved LUMPs, Namespace copies, live grants, synthesis, flashing or deployment
are included. Implementation needs separate authorization because the original
task excluded RTL changes, even though the target semantics are already stated
in A.3.
