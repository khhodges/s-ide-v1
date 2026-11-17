# Held Outform validity finding

> **Owner clarification:** MakeOutformM must create an Outform from a valid
> Inform, not return unsupported. The reduced-contract assertions below,
> including the Inform status-4 requirement and the claim that the conversion
> branch is a contract mismatch, are superseded. The admission and nonresident
> evidence remains a separate finding, not proof that conversion is impossible.

This is a read-only investigation of the current candidate, not qualification
of MakeOutformM, authorization to change the ISA/RTL, or a live installation.

## Result

The current evidence does not establish general native recognition of an
already-valid **nonresident** Outform. Retaining its exact register value is
possible, but register possession and a descriptor checksum are not sufficient
proof of the requested validity.

This is a bounded finding, not a claim that an unchanged-ISA solution is
impossible. The missing evidence is a qualified native interpretation of the
retained Namespace/slot assignment after the resident descriptor is invalidated.
Do not introduce a new witness table, caller-supplied validity flag, host lookup,
fetch, or token reconstruction to conceal that gap.

## What the existing mechanisms establish

| Observation | Establishes | Does not establish |
|---|---|---|
| Source-M LOAD copies an Outform into a CR | Validated source access, structurally accepted reference bits, zero cached body authority | Target admission, target generation, authenticated artifact identity |
| Descriptor integrity matches | Consistency of location and masked authority words | Cryptographic authenticity, publisher custody, or residency |
| Generation matches a trusted completed descriptor | Agreement with that descriptor's current generation | Original reference provenance or validity of unknown writers |
| Seal-last publication under qualified custody | Completed local binding under the approved publication invariant | Every bootstrap, Mint, installer, or retirement writer has satisfied that invariant |
| Descriptor integrity is invalid | No usable completed-binding proof from that descriptor | Whether the reference is invalid, the object is absent, or publication was interrupted |

The existing integrity function excludes F and G. Flipping either flag leaves
the seal unchanged. F alone cannot turn a descriptor checksum into a proof of
authenticated nonresident identity.

## Nonresident counterexample

The approved publication protocol requires retirement to invalidate the
descriptor before releasing physical storage. The slot still names its designed
artifact. A legitimate held reference can therefore encounter an invalid
resident descriptor.

An unfinished publication also has an invalid descriptor. The reader's
integrity failure cannot distinguish those histories. Requiring a completed
resident descriptor for every MakeOutformM success would silently narrow the
approved already-valid-Outform contract to resident objects.

## Failure classification boundary

- Invalid selector: status 2, without selecting or modifying a caller CR.
- NULL: status 3, unchanged.
- Inform or another unsupported type: status 4, unchanged, with no conversion.
- Generation mismatch against an independently trusted, coherent descriptor:
  status 7 is meaningful as stale.
- Absent, interrupted, corrupt, or otherwise unproven binding: no success.
  Existing status 8 can describe unavailable binding evidence; it must not be
  presented as proof of forgery or definite reference invalidity.
- Unknown authenticity cannot be converted into success by matching type bits,
  slot, version, or checksum.
- Architectural faults remain faults, not caught-and-relabelled status returns.

These are classification constraints, not newly implemented method outcomes.
All normal reduced-operation returns must preserve the exact SR-entry GT and
its cached attributes. CALL/RETURN retention qualification remains separate.

## Current candidate mismatch

The source currently publicly declares MakeOutformM. Its Inform branch edits
the representation and calls the materializer; its already-Outform branch
requires descriptor integrity and generation before returning success.
Neither is qualification of the approved reduced contract. The existing build
rejects installation qualification, but that is not the same as withholding
the method's public export.

No executable source was changed in this investigation. Export containment and
reduced-contract implementation remain outstanding; this report does not mark
the existing validity task complete.

## Evidence inspected and checked

- `hardware/mload.py`
- `hardware/integrity32.py`
- `simulator/cloomc/security_regulator.cloomc`
- `docs/phase-2/sr-local-binding-publication-proposal.md`
- `docs/phase-2/sr-publication-writer-audit.md`
- `docs/phase-2/fixed-profile-installation-proof.md`
- `scripts/build-security-regulator.js`

The preceding admission investigation ran 36 selected cases from
`tests/hardware/test_load_source_m.py` and the one full-core test in
`hardware/test_load_core_conformance.py`; all passed. Those tests establish
inert readback and source validation, not MakeOutformM acceptance.
This investigation additionally evaluated the current integrity function and
confirmed that F/G toggles preserve its value and an all-zero entry is invalid.
No saved LUMPs, Namespace state, image, or hardware were modified.
