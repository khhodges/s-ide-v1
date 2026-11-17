# Held-GT inspection boundary for MakeInformM

## Finding

**Subsequent status:** the authorized isolated SAVE fixes have addressed the
source-inspection and wrapper issues below for the tested profiles. See
[implementation evidence](save-conformance-review.md#implemented-and-checked).
The following findings describe the pre-fix behavior. Completed local-binding
proof and MakeInformM acceptance are still outstanding.

The current native SR selector saves the selected CR into private scratch
before examining its token words. That is not a non-faulting inspection path
for an Outform whose Namespace entry is missing, incomplete or stale.

`hardware/msave.py` checks the source's Namespace bounds, version and integrity
even with accepted source M authority. M does not currently waive those checks.
Consequently the primitive can HardFault before SR can classify the input or
return a nonzero status with its original Outform retained.

This is separate from choosing completed-binding evidence. Supplying a correct
proof later in the method does not repair an unsafe first inspection step.

## Native evidence

`hardware/test_sr_outform_save_boundary.py` runs the existing mSave FSM with
seal checking enabled, an M-authorized Outform source and a valid bound S
scratch destination. It changes no RTL and does not use a host resolver.

| Source descriptor | Observed result |
|---|---|
| Zero location/authority and invalid seal | SEAL fault; no scratch write |
| Consistent seal but different generation | VERSION fault; no scratch write |
| Zero location/authority and consistent seal/generation | Exact token stored; no installed body supplied by the fixture |

All three cases pass. These are boundary tests, not MakeInformM acceptance.
The last case is a control: successful SAVE checks descriptor consistency, not
installation completion. It cannot substitute for the requested binding proof.
Zero is a valid physical base, not an absence marker. The control demonstrates
that SAVE never verifies a body in this fixture; it does not define a rule for
rejecting objects at address zero.

## What this rules out

- SAVE first, then test for missing binding: SAVE can fault first.
- Treat successful SAVE or a consistent descriptor seal as installation proof:
  the placeholder control disproves that inference.
- LOAD an unresolved Outform just to inspect it: the separate native mLoad
  boundary test shows rejection, not a normal unresolved return.
- Read a saved Thread home and assume it equals the currently held argument:
  that requires proven freshness and correspondence. The protected CALL frame
  is not a general snapshot of all current argument CRs.
- Use a simulator identity map, caller-supplied raw token or type-bit edit as
  a substitute for inspection and completed-binding evidence.

This is not a proof that no possible unchanged-ISA program can meet the
contract. It establishes that the current SR selector cannot do so for the
tested cases, and that no replacement inspection path has yet been qualified.

## Proposed next review — not authorized implementation

**Review outcome:** the user authorized review. The
[SAVE conformance review](save-conformance-review.md) found that A.3 already
defines destination-authorized value storage. The M-only exception suggested
below is superseded by that recommendation, not approved for implementation.
Two additional wrapper tests expose the ordinary-source M and CR11 restrictions.

Review whether M-authorized SAVE should support raw inspection of a held GT
into a valid S destination without first resolving the source's Namespace
descriptor. Preserve destination protection, row-zero immutability and bounds;
do not add a LOAD bypass or make the copied token confer new authority.

This would change current native instruction behavior and is therefore
outside the existing no-ISA/RTL-change authorization. Review must explicitly
settle NULL, Outform, Inform, B handling, source M consumption and destination
custody before any implementation. Do not silently weaken ordinary SAVE.

If that review is not authorized, retain the existing instruction semantics
and keep MakeInformM incomplete unless another existing native path is proved.
No success-returning stub or exception-to-status recovery is an acceptable
substitute. Even an approved raw-inspection path would not settle the separate
completed-binding publication proof.
