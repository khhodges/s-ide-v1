# Pocket: native validation and value boundary

> **Historical calling-convention proposal.** Follow the current
> [v1 named-value API and possible v2 functions](pocket-api-v1-v2.md).
> The fourteen-key interface and its Set/Get exclusion below are superseded.
> R1 validation principles remain relevant, but the current function signatures,
> caller-owned named values and collective Set need reconciled lowering before
> this register convention can be treated as an implementation contract.

> **Replacement contract for review:**
> [Pocket v1 native execution contract](pocket-v1-execution-contract.md) now
> reconciles those points for the named-value API. The remainder of this file
> is historical analysis, not an additional current contract.

**Design for review, not compiler/runtime implementation.**
Read with the completed [Pocket design](pocket-v1-design.md), which resolves
entry, arithmetic, formatting and lifecycle. This boundary uses the agreed
[R1 typed-value format](r1-typed-values.md). It does not change saved LUMPs,
Namespace designs, bindings, initialization, simulator execution or hardware.

## First native execution milestone

Implement and test typed validation before calculator arithmetic:

1. Receive the original two-word value in registers.
2. Verify CRC over its type and payload without changing those original words.
3. Reject invalid/reserved types.
4. Require the type specified by the consuming operation.
5. Validate canonical payload encoding.
6. Only then consume the value or publish a result.

Rejected checks, types or encodings branch to the existing unconditional
`HARDFAULT` pseudo-instruction. It assembles to 0xF7000000; the simulator
rejects execution of that inline-data word with INVALID_OP. No new opcode,
capability misuse, host exception or ordinary status return substitutes for it.
Reason labels can distinguish CHECK, TYPE and ENCODING in exact compiler
evidence; they do not create new machine fault codes.

An initial execution fixture should validate and return a value unchanged.
It must use the original register words and ordinary fetch/decode/execute,
not call the JavaScript reference codec or simulator fault function as a
shortcut. It is a test fixture, not a new public service or helper dependency.
No such native fixture has been implemented by this document.

## Selected design value-passing convention

This convention is selected for the design under review; it is not an existing
compiler ABI or an owner-approved implementation.

| Purpose | Registers |
|---|---|
| Status on normal return | DR1 |
| First typed argument / first typed result | DR2 = word 0, DR3 = word 1 |
| Second typed argument, where an interface actually declares one | DR4 = word 0, DR5 = word 1 |
| Additional text result chunks | DR4/DR5 and DR6/DR7 |
| Text result length | DR8 |
| Private scratch budget to assess | DR9/DR10 and explicitly reserved CR5 scratch |

Do not add a second argument or public arithmetic method to Pocket simply
because a convention permits it. Existing methods retain their declared
arity; Add/Subtract/Multiply/Divide consume private Y and current X/entry.
Digit takes its declared U32 in DR2; Advance returns its U32 Count in DR2.
They are not silently retyped as Decimal10.

DR11–DR13 are excluded from general scratch: the ISA reference describes their
M-window role. Do not casually overwrite them. No additional general-purpose
capability is required. Never assume that using DR14/DR15 is harmless without
checking the Thread/compiler conventions.

For this design DR1–DR10 are caller-clobbered; result fields are meaningful only
on success and only for the declared method. Pocket lowering must not modify
DR11–DR15; register pressure spills into its reserved CR5 scratch instead.
DR0 remains architectural zero. This is a software convention to implement and
test, not a claim that CALL hardware preserves those registers.

The caller resolves user pet names and passes values, not names, offsets or
heap references. A successful typed result is validated before storing it under
the caller's destination pet name. Input/result overlap in DR2/DR3 is deliberate:
the compiler must preserve live inputs before overwriting them.

**Register liveness is software's responsibility.** CALL/RETURN does not save
and restore DRs. The RETURN keep mask controls selected CR descriptors, not
DR results, and does not restore old capabilities. Compiler lowering must
declare clobbers, preserve live caller values explicitly and derive the required
CR keep mask from actual usage. Bare RETURN is not assumed safe for caller CRs.
This document does not assign a universal hardcoded mask.

## Display cannot fit in one R1 String

One R1 String holds seven characters. A full Decimal10 display can require
16, for example `-9.999999999E+99`. Returning one String would truncate valid
results and is therefore not acceptable.

Selected bounded Text result:

- Three individually checked R1 String chunks in DR2/DR3, DR4/DR5, DR6/DR7.
- DR8 contains the total character count, at most 21.
- All unused chunks are canonical empty Strings with valid tags/checks.
- Concatenated chunk lengths must equal DR8; earlier chunks are full whenever
  a later chunk is nonempty. Reject inconsistent result framing.
- No exported heap pointer, shared display object, extra display state,
  callback or implicit output-device authority.

This is a Text value convention composed of existing String values, not a new
three-bit type assignment. Pocket's consolidated contract limits Entry to 20
characters and formatted X to 16; 21 is the transport ceiling. Compiler support
and native execution still require separate implementation and qualification.

## Failures and state changes

Selected design normal statuses are local to Pocket, not new global machine fault codes:

| DR1 | Meaning |
|---|---|
| 0 | Success |
| 1 | Invalid ordinary input, such as Digit outside 0–9 |
| 2 | Entry capacity exceeded |
| 3 | Division by zero |
| 4 | Numeric overflow |
| 5 | Numeric underflow |
| 6 | Counter overflow |

On nonzero status the caller must not consume result registers. The callee must
leave calculator registers, entry state, flags and Count unchanged on these
normal service failures. Scratch may change. This means Pocket's entry/lift
state flags, not an invented promise about preserving architectural NZCV.

Detected corruption is never one of these normal statuses. A native Hard Fault
does not produce a successful return and does not promise rollback.

Validate every operand a transition consumes or preserves into a new state
before beginning its stores. Compute the transition in scratch, generate checks
for valid new values and then commit. Recheck a loaded value when next consumed;
do not retain hidden trusted status across calls. Multiword commits can tear,
and the five-bit code cannot guarantee detecting every mixed old/new value.

## Confinement and portability

Pocket's private X/Y/Z/T and scratch belong to an explicitly prepared Thread
CR5 reservation, initialized once per fresh session. CALL does not select
another heap. Source visibility is not same-Thread machine isolation; calls
must be serialized within the agreed trust domain.

Portable artifacts must not embed destination addresses or hand-inserted GTs.
Actual placement/binding and native execution evidence remain separate from
this convention and from the offline reference codec.

## Required acceptance evidence

- Bit-identical return of valid Decimal10 zero, signed/range-boundary values,
  Binary56, Key and String when the declared fixture permits that type.
- Escape can pass unchanged through an explicitly opaque boundary, but fails
  a numeric consumer's expected-type check. No extension interpretation.
- Every single-bit mutation of each fixture reaches native Hard Fault before
  result publication; double-bit tests report the known CRC limitations honestly.
- Malformed payloads with recomputed valid CRC, unsupported tags and wrong
  expected types fault through actual executed validation branches.
- No fall-through from a rejected branch into a result or commit.
- Native CALL/RETURN proves result words survive and live caller values are
  preserved by emitted software, not a simulator-only register snapshot.
- Display chunk tests cover empty, 7/8/14/15/16-character boundaries, unused
  chunks and mismatched length. No truncation or heap reference export.
- Normal error cases preserve Pocket state; corruption tests make no rollback
  or physical FPGA qualification claim.

## Current boundary

The consolidated design completes the design stage for review. Its explicit
compiler/runtime prerequisites are not implemented by these documents. The
public fourteen-method key interface has no Decimal10 argument or numeric-X
accessor: the pair convention must not silently add Set/Get or name access.
No runtime implementation is claimed.
