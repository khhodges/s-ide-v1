# MakeInformM local binding evidence — proposal for approval

Status: approved for isolated implementation and tests. SAVE conformance fixes
provide input inspection; they do not supply this completion evidence.

Implementation checkpoint: `security_regulator.cloomc` now contains private
`_PublishBinding`/`_PublicationCRC` code and MakeInformM descriptor inspection.
The simulator suite executes those instructions and checks every intermediate
descriptor, including a final checksum of zero. This establishes the private
publication primitive in isolated fixtures, not complete receiver admission or
all-writer coverage. The build's installation-qualification mode remains
blocked. Input inspection and result readback now share SR.GTWork through
the separately authorized isolated CR5 tuple SAVE/LOAD paths.

The user subsequently authorized isolated source-M LOAD work, including exact
Outform readback without Lazy Load. That implementation is separate from this
publication invariant. Do not claim an implemented MakeInformM from publication
evidence alone, or enable an image whose writer coverage is unknown.

## Proposed mechanism

Use **protected, seal-last Namespace publication**. Do not add a witness table,
another artifact-ID lookup, new token bits or a new instruction.

The evidence is not “the slot matches” or “a checksum matches.” It is the
following combination:

1. The held reference is interpreted in its established active Namespace.
   SR's private Namespace view must be bound to that Namespace's self-entry,
   not a caller-chosen or peer table.
2. The Namespace-qualified slot retains its exact designed artifact assignment.
   Loading a newer revision or reassigning a slot is not implicit conversion.
3. Only admitted trusted publishers may write descriptors. Bootstrap admission
   establishes initial completed objects; runtime SR installation independently
   matches protected receiver evidence with SYSTEM's pending operation and
   finishes validation, destination binding and ownership bookkeeping first.
4. All absent, reserved and unfinished entries remain integrity-invalid.
   Only the final single-word seal write publishes a completed descriptor.
5. Conversion checks the current descriptor in stored address units, its
   integrity, generation, supported geometry and local-access state. No
   generation refresh or modification of descriptor attributes is permitted.

The integrity calculation is **not cryptographic artifact authentication**.
Protected publisher custody, admitted inputs and the publication invariant
provide that provenance. A valid seal from an unknown writer or a legacy
placeholder is insufficient. The exact candidate must establish these
preconditions before this path is enabled; a caller cannot assert them.

## Avoid accidental validity during publication

Writing zero into the seal is not sufficient: zero can be a valid checksum.
Nor are four descriptor stores atomic.

For a concrete ordered transition from old location/authority `(a,b)` to
new `(c,d)`, choose a temporary seal unequal to all integrity values for:

- `(a,b)` before changing fields;
- `(c,b)` after location changes;
- `(c,d)` after authority changes.

At least one of four distinct 32-bit candidates is unequal to those three
values. Write that invalid seal first, then the planned fields/cache word,
and the correct final seal last. Compute integrity from the stored descriptor
representation, not a normalized byte-address copy.

No competing publisher may interleave another transition for the same slot.
Protected pending/ownership state and actual execution exclusion must enforce
that condition, including interrupt/reentrant paths; CPU count alone does not.
Unknown writer coverage blocks publication. G/F handling must follow the
existing masked-integrity definition; it cannot be used to bypass completion.

An interruption before final publication leaves an invalid entry. An
interruption after it leaves a completely initialized binding whose required
ownership bookkeeping was already committed. Do not report success or release
ownership merely because receipt of bytes completed.

## Required writer coverage

- Candidate bootstrap generator: completed initial bindings versus invalid
  absent entries; no seal-valid empty placeholders.
- SR installer: verified delivery, authorized ownership and local binding
  completed before publication.
- Mint's data creation and destruction, and any other descriptor writer:
  uphold the same invariant. Reusing existing fields does not exempt a writer.
- Retirement: invalidate before release/reuse. This does not replace the
  separate proof that old cached references cannot reach reused physical RAM.

Retirement may leave a stale physical location in an invalid descriptor.
Zero location is not an absence marker; legitimate physical address zero
must remain representable. A slot remains assigned to its designed artifact
while its body is absent.

## MakeInformM outcomes

| Input/state | Required action |
|---|---|
| NULL | Nonzero DR1; retain NULL |
| Valid Inform | DR1=0; retain exact Inform |
| Outform with a committed, current local binding | Materialize Inform from that binding; preserve slot, generation, domain and permissions and SR-entry attributes except representation fields |
| Absent, reserved, partially published, stale or unsupported binding | Nonzero DR1; retain the exact original Outform |

Inspect the held token through qualified SAVE plus data reads. Never LOAD the
unresolved Outform to inspect it, fetch an artifact, invoke Lazy Load, repair
the Namespace or catch an architectural fault as a normal result.

MakeInformM is a reader, not a publisher. Successful conversion must not alter
F/G, the allocation, the descriptor, its generation or the source artifact.
Any remaining materialization-path effects must be qualified before acceptance.

## Acceptance before claiming implementation

Run the actual native publication sequence and interleave conversion at each
observable store boundary, including interruption and stale-generation cases.
Verify rejection until final publication and conversion afterward. Include a
case where the true checksum is zero, nonzero versions, exact attribute
preservation, NULL and retained Inform, and no source mutation or LL on failure.

Also establish the private binding context, all-writer discipline, native
output materialization and exact candidate address profile. Closed test
fixtures demonstrate cases; they do not certify unknown writers or live state.
No live provisioning, synthesis or flashing is part of this proposal.
