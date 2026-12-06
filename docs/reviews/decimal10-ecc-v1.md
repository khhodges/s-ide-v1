# Decimal10ECC: intended v1 numeric type

> **SUPERSEDED — historical proposal only. Do not implement the layout below.**
> The owner selected three type bits plus five error-detection bits, including
> an Escape type. The current specification is [R1 typed values](r1-typed-values.md).
> This earlier eight-ECC-bit design is retained only to explain the decision.

**Design contract, not an implemented codec or machine feature.** The owner
requested a fixed ten-significant-digit decimal type with ECC in the eight
previously unused bits, Hard Fault on detected errors, and other meanings for
two-word values when their declared type is different.

## Type and storage are separate

`Decimal10ECC` occupies two 32-bit words. A two-word allocation is **not**
implicitly a Decimal10ECC. Its declared field, parameter or result type selects
the representation and operations.

Another declared type may use two words for text or other data with its own
layout. No string codec is introduced here, and strings do not automatically
inherit decimal ECC. This does not introduce a global memory tag or a change
to Golden Tokens.

All eight check bits are ECC, not a type discriminator. Type information
therefore belongs in the compiler's declarations and interface contracts,
outside this numeric codeword. Without separately defined runtime type
metadata, it is a source/compiler discipline, not hardware dynamic type
enforcement. ECC cannot prove that an arbitrary pair of words was intended
to be a number rather than another type.

## Decimal payload and proposed packing

The payload contains ten BCD mantissa digits, two BCD exponent digits and two
sign nibbles: 14 nibbles, or 56 bits. Each sign is 0 for positive or 1 for
negative. Other sign codes are invalid.

Logical word order is first word followed by second word; this table does not
change the machine's existing byte/word serialization rules.

| Word | Bits | Meaning |
|---|---|---|
| First | 31–24 | Eight ECC check bits over the numeric payload |
| First | 23–20 | Mantissa sign nibble |
| First | 19–16 | Exponent sign nibble |
| First | 15–8 | Two exponent digits, most significant first |
| First | 7–0 | First two mantissa digits |
| Second | 31–0 | Remaining eight mantissa digits |

For nonzero values, the first mantissa digit is 1–9 and all other digits are
0–9. Value = sign × M × 10^(E−9), with the ten-digit integer mantissa M and
scientific exponent E from −99 through +99.

The corresponding magnitude range is 1 × 10⁻⁹⁹ through
9.999999999 × 10⁹⁹. Zero uses zero mantissa, positive signs and zero exponent;
its ECC is generated from that canonical payload. Negative zero, negative
zero exponent, noncanonical encodings, NaN and infinity are not numeric values
in this type.

## ECC and fault policy

Use all eight check bits for a shortened extended-Hamming SECDED code with
56 payload bits and 64 stored bits. The exact parity equations, bit permutation
and syndrome interpretation still need a specified codec and executable
verification before these bytes can be called an interoperable frozen format.

Required behavior:

1. Validate the original complete codeword **before** consuming its numeric
   value. Never regenerate ECC from unchecked input and thereby hide corruption.
2. On any detected ECC error, take the actual CM Hard Fault path. Do not correct,
   retry, substitute zero, return an ordinary DR1 error or merely show an IDE
   warning. This is a detection-only use of a code family capable of correction.
3. Reject an invalid decimal/sign/canonical encoding with Hard Fault even if its
   ECC is consistent. There is no usable numeric result from malformed data.
4. Encode fresh ECC when publishing a successfully computed, valid value. Copies
   and argument/result handling must preserve or verify protection, not silently
   strip it; scratch digit arithmetic is not itself a stored codeword.

The code must at least demonstrate detection of every single- and double-bit
corruption of a valid codeword. Eight ECC bits cannot detect **all possible**
corruption patterns: some larger changes can produce another valid codeword.
This is error detection, not authentication or protection against malicious
rewriting of both payload and ECC.

The compiler/runtime route from a failed typed check to native Hard Fault is
an explicit implementation prerequisite. This document does not establish
that such a checked load/store or software fault trigger already exists, and
does not authorize a new ISA operation or FPGA change. An implementation must
not fake a fault by deliberately misusing unrelated capability authority.

## Arithmetic and interface boundary

Arithmetic uses local digit algorithms, with enough intermediate precision to
round once when producing a Decimal10ECC result. Round-to-nearest, ties-to-even
remains the recommended rounding policy; numeric overflow, underflow and
division-by-zero policy and exact statuses still need explicit review.
The owner's Hard Fault instruction here applies to detected corruption and
malformed numeric encodings; this does not silently decide those separate
arithmetic-domain policies.

Each numeric argument/result occupies a typed pair of words. The exact register
calling convention remains to be finalized; compiler support is intended, not
assumed implemented. User pet names are resolved at the caller, then values
are passed and successful results stored. No runtime PetName, address or heap
reference is added to Pocket's public numeric value boundary.

Private X/Y/Z/T require eight words (32 bytes) in total for numeric storage,
excluding entry state, Count and arithmetic scratch. Their source names remain
internal. The U32 Counter is a different type and is not silently converted to
decimal or claimed to acquire this two-word ECC format.

Two separate stores are not an atomic 64-bit update. A fault or interruption
can tear a write; ECC can detect corruption within its defined coverage, but
does not guarantee detection of every mixed old/new value or provide rollback,
same-Thread isolation or concurrency safety.

## Verification still required

- Freeze and test the exact ECC equations and physical bit mapping.
- Verify canonical zero, signs, exponent bounds and decimal digit validation.
- Exercise all 64 single-bit and all 2,016 double-bit flips for each selected
  valid fixture, rejecting every detected error without correction. Establish
  code-wide coverage from the parity-check matrix, not fixture testing alone.
- Verify that bit-exact valid values survive transfers and that the native
  Hard Fault path is actually entered on rejected codewords.
- Confirm two-word text/other typed values do not acquire decimal semantics.
- Qualify arithmetic, rounding, argument/result transfer and partial writes
  separately. These are proposed checks, not completed execution evidence.
