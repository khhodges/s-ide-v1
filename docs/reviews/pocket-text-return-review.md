# Pocket Text return — review, not implementation

**Follow-on bounded comparison completed:** see
[the measured results](pocket-return-comparison-results.md).
RTL preserved the callee's DR1–DR10, while the simulator restored DR4–DR10.
No engine correction or replacement ABI was implemented. The review below
records the rationale and alternatives considered before that comparison.

## Conclusion

**Keep the reviewed source API, including `Display(name) → Text`. Do not change
the Text transport or machine RETURN behavior on the evidence collected so far.**

First establish the intended ordinary data-register return contract. The
observed restriction is demonstrated in the simulator; it has not been
established as a hardware or normative ISA restriction. A new transport could
otherwise conceal a simulator/RTL mismatch.

This review changes no compiler, simulator, RTL, saved LUMP, Namespace binding,
image, residency policy or physical board. The alternatives below are proposals,
not adopted interfaces or qualified implementations.

## What was checked

1. `simulator/simulator.js`, ordinary CALL-return path:
   when its frame has `savedDRs`, it leaves callee DR1–DR3 in place and restores
   DR4–DR15 from the caller snapshot.
2. The existing compiler checkpoint's real native simulator fixture:
   a service produces checked String chunks and length, but the caller loses
   DR4–DR8 at RETURN and rejects the resulting Text framing.
3. `hardware/ret.py`, including the protected-frame pop/commit path:
   the inspected return interface has capability, continuation and flags
   restoration, but no analogous data-register restoration interface.
4. `hardware/core.py`, return wiring and data-register write selection:
   the inspected wiring restores return flags; no corresponding RETURN-driven
   DR4–DR15 restoration path was identified.
5. `docs/isa_reference.md`, data-register and RETURN sections:
   RETURN's keep mask concerns capability registers. Those mask bits do not
   establish a configurable DR result width.

Items 3–5 are a source review, not a complete RTL proof, simulated-core test,
bitstream provenance check or physical observation. They justify investigating
a discrepancy; they do not establish which implementation is authoritative.

**Correction to the previous checkpoint's interpretation:** the simulator
failure is real, but it does not by itself prove that the reviewed Text ABI
requires an architectural redesign.

## What must stay unchanged at the source level

- `Set(name, value)` and collective `Set({...})` remain supported requirements.
- Names remain compile-time selectors in the caller's context.
- Arithmetic remains value-in/value-out; only Set changes user-named values.
- `Display(name)` formats a value and returns Text. It does not acquire a
  device, write to a console or become a keyboard/register interface.
- Text remains at most 16 printable characters for Decimal10, packed into
  three checked R1 String pairs with canonical empty/padding rules.
- Detected corruption/type/encoding errors Hard Fault, without repair.
- Ordinary data remains within the explicitly prepared Thread CR5 context.
  No independent resident RW DATA object or per-value RW Golden Token.
- CALL/RETURN does not select an instance-specific CR5.

## Options

### A. Retain the reviewed register result, if the intended return contract permits it

Return status in DR1, three checked String pairs in DR2–DR7 and length in DR8,
as already designed. Preserve live caller values explicitly before calls.

**Advantages:** no public API change, new output buffer, pointer, additional
capability or arithmetic-service method. Matches the reviewed caller-clobbered
working-register convention.

**Unresolved condition:** establish that the intended machine contract allows
these outputs across ordinary CALL/RETURN, and identify why the simulator
restores them. If that restoration is a simulator defect, correcting it would
be a separately reviewed alignment change with its own regression scope—not
permission to redefine hardware semantics.

**Recommendation:** investigate this option first. Do not assume either the
simulator or the inspected RTL is correct solely because it exists.

### B. Explicit prepared CR5 Text result slot, if narrow register returns are intended

Use a seven-word record in an explicitly reserved part of the current Thread's
CR5 heap: six words for the three checked String pairs, one raw bounded length.
The caller and callee receive the same symbolic result-slot requirement through
preparation; destination-relative offsets occur only in localized derivatives.
Normal return carries status in DR1. The caller then reads and validates the
complete record before accepting a Text value.

This is a proposed private ABI change, not an implementation detail that may
be silently substituted into the current register contract.

Required rules before adoption:

- The slot belongs to the prepared Thread/session, not a global service.
  No runtime PetName lookup, new RW GT, automatic CR5 switch or absolute address.
- Cooperating code shares that Thread's trust domain. A reservation supplies
  placement, not machine-enforced isolation between instances.
- One explicitly prepared workspace is serialized, as in current v1.
  Nested/overlapping use needs distinct live reservations or remains unsupported;
  a hidden global "last result" is unacceptable.
- The callee completes the result before publishing status zero.
  On nonzero status, the caller must not consume a stale record. Hard Fault
  does not promise rollback or atomicity of seven stores.
- The caller validates checks, types, canonical bytes, packing and total length.
  An old or partially changed record cannot be accepted merely because it exists.
- A source Text value retained beyond the next slot reuse must be copied into
  its own caller-owned live storage. Do not expose a mutable borrowed slot as
  though it were an immutable retained value.
- Outward `Calculate() → Text` needs the same explicit result-slot agreement
  with its own caller. Solving only `Pocket.Display → Calculate` is incomplete.
- Recompute liveness, heap reservations, driver size and exact localized-byte
  evidence. The current 426-word measurement does not qualify this alternative.

**Advantages:** can accommodate a genuinely narrow register-return convention
using ordinary heap reads/writes and existing CR5 authority.

**Costs:** changes the private ABI and its preparation/lifetime contract.
Requires explicit approval and qualification; it must not become a backdoor
for shared resident application data.

### Not recommended

- Returning a pointer/new RW capability to a resident String object:
  introduces authority and lifetime machinery not needed for this bounded v1.
- Repeated "next chunk" calls:
  adds sequencing/state and changes the reviewed functional interface.
- Using RETURN keep-mask bits to preserve DR4–DR8:
  those bits control capabilities, not data-register restoration.
- Replacing CALL with LAMBDA:
  changes boundary/context semantics rather than resolving the result ABI.
- Host-side formatting or a hidden simulator output channel:
  would not qualify the native calculator.
- Shortening output to seven characters, truncating it, or making Display emit
  to a device:
  changes the agreed formatting or introduces a separately bound output effect.
- Inlining Display alone:
  may remove one boundary, but does not solve outward Text return from Calculate.

## Proposed first controlled check

No interface implementation should precede this check:

1. Identify the authoritative ordinary DR CALL/RETURN rule from the maintained
   architecture and applicable owner decisions, distinguishing it from CR masks
   and Thread suspension/restoration.
2. Use a minimal ordinary CALL where the callee writes distinct sentinels into
   DR1–DR10; observe immediately before and after RETURN. Exclude interrupts,
   CHANGE and host restoration. Check capabilities and CR5 separately.
3. Compare the unchanged simulator path with the applicable RTL execution path,
   using the same authored instructions/encodings and equivalent valid setup.
   Report mismatches without translating instructions or changing either engine.
4. If an installed-FPGA claim is needed later, identify its exact bitstream and
   obtain separate physical-test authorization. Source/RTL agreement alone does
   not certify the installed board.

Successful comparison establishes a bounded register-return behavior, not a
working calculator, complete simulator/FPGA parity, or portability through
time and space. A disagreement remains a reported blocker until its intended
resolution is reviewed.

After that result, adopt A if the intended contract supports it; otherwise
review B explicitly. The unresolved canonical Pocket dependency is independent
and must also be resolved before public compilation/admission is successful.

## Evidence and scope

The [compiler checkpoint](pocket-compiler-review-checkpoint.md) records the
426-word driver, 650 native R1 trials, thirteen compiler test groups and the
real simulator Text-return failure. Those results are unchanged by this review.
No new execution or hardware evidence was created here.
