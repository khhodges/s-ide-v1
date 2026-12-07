# R1 typed two-word values

**Agreed design; offline codec and native instruction components implemented.
No source-compiler, calculator or physical FPGA integration is claimed.**
This supersedes the earlier eight-ECC-bit Decimal10ECC proposal. The owner
selected three type bits, five error-detection bits and 56 payload bits, including
binary, A–Z typewriter keys and Escape for meanings not yet defined.

**Component implementation update, 2026-12-07:** native instruction emitters
for validation and canonical encoding now pass isolated simulator execution
tests, including real CALL/RETURN and native rejection branches. See
[native R1 evidence and limits](r1-native-validation-evidence.md).
They are not integrated into the source compiler, calculator or FPGA workflow.
The offline codec remains separate and is not a runtime implementation.

## Layout and types

| Word | Bits | Meaning |
|---|---|---|
| 0 | 31–29 | Type |
| 0 | 28–24 | Five-bit check |
| 0 | 23–0 | High 24 payload bits |
| 1 | 31–0 | Low 32 payload bits |

Logical word order is word 0 then word 1. Existing LUMP byte serialization is
unchanged. Width alone does not select the type.

| Tag | Type | Payload |
|---|---|---|
| 000 | Invalid | Never usable; all-zero uninitialized storage is invalid |
| 001 | Decimal10 | Fixed ten-significant-digit decimal |
| 010 | Binary56 | Raw bits; binary arithmetic uses unsigned interpretation |
| 011 | Key | One uppercase A–Z ASCII code in low eight bits; upper 48 zero |
| 100 | String | Zero to seven printable ASCII characters |
| 101 | Escape | Opaque extension payload; meaning not yet defined |
| 110–111 | Reserved | Reject if consumed by R1 |

String characters occupy bytes from most significant to least significant
within the payload. Printable ASCII is 0x20–0x7E. Short strings have trailing
zero bytes; an embedded zero followed by a character is invalid. Seven
characters require no terminator. Empty is a zero payload with the String tag
and its check. Longer or non-ASCII strings are rejected, never truncated.

Escape is a valid type, not permission to interpret unknown data. R1 may
preserve/forward its checked payload without interpreting it. The identifier/data
subdivision and extension-specific validation are **not defined or implemented**.
No extension registry, fetching, code execution, pointer or new authority is
introduced. A numeric/key/text consumer must reject Escape as a type mismatch.

## Decimal10

| Payload bits | Meaning |
|---|---|
| 55–52 | Mantissa sign nibble: 0 positive, 1 negative |
| 51–48 | Exponent sign nibble: 0 positive, 1 negative |
| 47–40 | Two BCD exponent digits, most significant first |
| 39–0 | Ten BCD mantissa digits, most significant first |

For nonzero values, M is a ten-digit integer with nonzero leading digit.
**value = sign × M × 10^(E−9)**, with E from −99 to +99.
Magnitude range is 1 × 10⁻⁹⁹ through 9.999999999 × 10⁹⁹.
This is fixed precision, not fixed point.

All digits must be 0–9; other sign codes are invalid. Zero has a zero payload,
positive signs and zero exponent. Negative zero, negative-zero exponent,
unnormalized nonzero mantissas, NaN and infinity are invalid.
Canonical decimal zero is words **0x32000000, 0x00000000**, not two zero words.

Round-to-nearest, ties-to-even is the selected arithmetic direction. Ordinary
division-by-zero, overflow and underflow return nonzero DR1 before state
change. [Pocket's v1 execution contract](pocket-v1-execution-contract.md)
specifies its proposed current local statuses and value boundary; the
[historical design](pocket-v1-design.md) retains algorithm analysis.
This format alone does not impose a global service ABI. No arithmetic,
parsing of decimal text, rounding or calculator operation is implemented here.

## Exact five-bit check

Use polynomial **x⁵ + x² + 1** (full polynomial 0x25, feedback 0x05).
Construct the 59-bit message from type bits followed by payload bits, MSB first,
append five zeros and take the polynomial remainder. Initial state zero,
no reflection, no final XOR. Check bits are excluded from the message.

Validate the check before dispatching on the type, then reject invalid/reserved
types, mismatched expected types and malformed payloads. Never regenerate a
check from unchecked input to hide corruption. Explicit conversions construct
new typed values; changing a tag is not a conversion.

This is **error detection, not correction or authentication**:

- All 64 single-bit errors are detected.
- 1,981 of 2,016 double-bit error patterns are detected.
- 35 double-bit patterns escape the CRC; larger errors can also escape.
- Type/payload validation may reject additional malformed results, but does not
  make the CRC stronger or guarantee rejection of all corruptions.
- A passing check is not a security credential or proof of provenance.

The reference test independently implements a serial CRC recurrence, checks
the linear single-bit syndromes and double-bit syndrome collisions, and
exhausts single/double flips on six fixtures. A concrete undetected double flip
turning one valid binary value into another is tested, not hidden.

## Portable vectors

| Value | Word 0 | Word 1 |
|---|---|---|
| Decimal zero | 0x32000000 | 0x00000000 |
| Binary zero | 0x41000000 | 0x00000000 |
| Binary all ones | 0x4CFFFFFF | 0xFFFFFFFF |
| Key A | 0x71000000 | 0x00000041 |
| String HELLO | 0x9A48454C | 0x4C4F0000 |

## Hard Fault boundary and implementation evidence

At runtime, detected check, type or encoding failures must enter native CM
Hard Fault, without correction, retry, zero substitution or ordinary DR1 fallback.
The isolated Node reference instead throws `TypedValueError` with a diagnostic
code. **A host exception is not a CM Hard Fault**, and the module is not loaded
by the IDE, compiler, simulator or FPGA.

Inspection found an existing assembler `HARDFAULT reason` pseudo-instruction:
it emits fixed word 0xF7000000, an intentionally non-executable inline data word,
not a new opcode or misuse of a capability. The simulator's inline-data decode
enters `fault('INVALID_OP', ...)`. Existing native-fault diagnostic tests exercise
this mechanism. That identified the unchanged-ISA lowering route; the new
native component evidence now tests actual validation branches, but does not
establish physical FPGA qualification. Exact-artifact fault
reason attribution remains distinct from the machine's INVALID_OP fault.

Native validation/encoding fragments are now implemented and tested as described
in the component evidence above. Source-compiler integration and calculator
bodies remain unimplemented; physical FPGA qualification remains unproven.
No ISA/RTL change is authorized.

## Ownership, lifetime and limits

Values belong in the Thread's CR5 Heap under explicit session/instance
reservations, not independently resident RW DATA objects. In the current
Pocket direction, user pet names resolve at the caller, which passes values
and stores results; no persistent X/Y/Z/T or Count is required. The historical
keyboard design's register layout does not define R1 ownership.
CALL does not switch CR5; shared-Thread code remains in one trust domain.
Existing U32 counters are not silently converted to this format.

Checking at consumption boundaries is not continuous RAM monitoring. Two stores
are not an atomic 64-bit update: mixed old/new values may pass the check.
No rollback, same-Thread isolation, concurrency safety, immutable publication,
binding, initialization or hardware qualification follows from the codec.

Reference checks:

    node scripts/test_r1_value_codec.js
    node simulator/test_calculator_outline.js

These are offline/structural evidence only. The separate native component test is:

    node simulator/test_r1_native.js

That executes native instructions in private simulator RAM, not on physical
hardware. Arithmetic still requires separate implementation and qualification.

Verification for this reference implementation also ran
`node simulator/test_hardfault_candidate.js`: the existing trap passed all
16 flag states and no-fall-through/origin checks in the simulator.
`node simulator/test_native_fault_diagnostics.js` passed its initial trap
checks but stopped on its separate assertion that unresolved named CALLs
must fail compilation. This work changes neither that compiler behavior nor
the diagnostic suite; it does not claim a clean full-suite run.
