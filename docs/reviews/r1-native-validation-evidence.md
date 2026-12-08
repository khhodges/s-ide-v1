# R1 native checks — implementation and simulator evidence

**Implemented component, 2026-12-07. Native CM instruction execution in private
simulator RAM; not physical FPGA qualification or a working Pocket calculator.**

## What now exists

The native R1 emitter produces ordinary CM instruction fragments for:

- Checking an original two-word value: CRC first, expected supported type,
  then canonical payload validation. A valid value returns bit-for-bit unchanged.
- Encoding an explicitly constructed canonical typed candidate: require a
  zero check field, validate its type/payload, compute the check in native
  instructions and insert only that field.

Both operations support the existing Decimal10, Binary56, Key, String and
opaque Escape types. No new type, extension interpretation, service, grant or
ISA operation was added. Escape remains opaque and is rejected by Decimal10
consumers as a type mismatch.

The encoder is **not a repair operation** for received values. Received values
must use validation on their original words; do not clear their checks and
reseal them. Candidate construction belongs to trusted numeric/compiler code.
This step does not implement decimal arithmetic, parsing, rounding or Display.

The JavaScript emitter constructs instruction text only. It does not decode
runtime inputs or compute runtime checks/results. There are no simulator
callbacks for R1 validation and no host numeric fallback. This document records
isolated native component evidence only; source-compiler and calculator
integration are covered by separate test suites and evidence.

## Reproduce and inspect

Run from the project root:

```sh
node scripts/test_r1_value_codec.js
node simulator/test_r1_native.js
```

Implementation: `simulator/r1_native.js`.
Native harness: `simulator/test_r1_native.js`.
The offline codec is a separate reference, not the runtime implementation.

Inspect the generated Decimal10 validation source without executing it:

```sh
node -e "console.log(require('./simulator/r1_native').emitR1Validation({expectedType:1}).source)"
```

Fragments are embedded inside a caller's native method; they are not separately
published helper LUMPs. Each embedded occurrence needs a distinct label prefix.
DR2/DR3 carry original word 0/word 1. Validation preserves both; canonical
encoding changes only word 0's five-bit check field after successful validation.
The fragment uses DR4–DR10 and NZCV, with **zero heap scratch words**. It writes
no application heap data, changes no CR and introduces no hidden state.
Its caller supplies ordinary status/RETURN code and must follow the
[approved Pocket convention](pocket-v1-execution-contract.md).

The generator rejects missing/unsupported expected types and unsafe label
prefixes. Tests also assemble two differently prefixed fragments together.
Nothing is wired into live Namespace preparation or saved-library publication.

## How native rejection was proved

The harness installs test artifacts only in disposable simulator memory through
the existing isolated capability fixture. It uses canonical method-table
prefixes, ordinary instruction fetch/decode, a real E-authorized CALL, protected
Thread frame storage and actual RETURN on success.

It does not replace fetch, CALL/RETURN, instruction handlers or the native fault
routine. Offline code constructs test inputs/expectations and fixture capability
admission; it never supplies the R1 validation outcome.

CHECK, TYPE and ENCODING paths each branch to an actual `HARDFAULT` word
(0xF7000000). Rejection assertions require:

- The real simulator fault event is INVALID_OP at that exact native trap address.
- Original DR2/DR3 remain unchanged, including on encoder rejection.
- No RETURN retires and no success status is written.
- The caller continuation does not execute; another step cannot fall through.
- DR11–DR15 sentinels are unchanged, including before any rejected call returns.
- CR5 authority and its heap bytes remain unchanged.

CHECK/TYPE/ENCODING are source/branch attribution, **not new architectural fault
codes**. Actual physical-board trap behavior remains a separate qualification.

One implementation hazard was found and removed: immediate MCMP assembly uses
DR15. These fragments instead use register comparisons or flag-setting ISUB
with architectural zero as destination, preserving the approved scratch budget.
No assembler or simulator semantics were changed.

## Recorded native results

The completed native run reported:

| Measurement | Result |
|---|---|
| Native trials | 650 |
| Normal returns | 109 |
| Executed native Hard Faults | 541 |
| Single-bit mutation coverage | Six fixtures × all 64 bit positions |
| Double-bit check rejections executed natively | 64 distributed cases |
| CRC-escaping double-bit cases executed natively | All 35 for the selected Binary56-zero fixture |
| Largest observed instruction count | 1,092, including fixture CALL/continuation |
| Native fragment execution watchdog | 4,096 instructions; not a proven tight bound |
| Native heap scratch usage | 0 words |

Valid tests cover canonical zero, both signs, exponent and mantissa boundaries,
the example's total, Binary56 extremes, A/Z keys, empty/full/padded Strings and
opaque Escape. Both native validation and native encoding are exercised.

Malformed tests carry freshly valid CRCs to ensure payload validation actually
runs: illegal sign/BCD nibbles, unnormalized mantissas, negative zero,
noncanonical exponents, bad key ranges/high bits, invalid printable characters
and embedded String padding gaps. Unsupported/wrong tags and combined bad-check/
bad-type cases verify rejection order. Selected success/rejection cases also
run under all 16 initial NZCV combinations.

### Code size

Counts include native fragment plus the test method's status/RETURN instructions,
but exclude the one-word method table, header, C-list, embedded API/source and
alignment. They are **not complete saved LUMP or installed-image sizes**.

| Expected type | Validation words | Canonical encoding words |
|---|---|---|
| Decimal10 | 102 | 103 |
| Binary56 | 46 | 47 |
| Key | 56 | 57 |
| String | 73 | 74 |
| Escape | 46 | 47 |

These component measurements do not prove that the full calculator fits its
691-word native workspace or executable-code planning ceilings.

## Integrity limits remain visible

An independent serial oracle exhausts all 2,016 double-bit patterns for the
selected fixture: 1,981 fail the CRC, 35 pass it. The native suite executes the
64 distributed rejected-check samples and every one of those 35 escaped-check
cases; it does **not** claim 2,016 native double-flip runs. A later type gate may
reject a CRC-escaping pattern that changes the tag.

A concrete payload-only miss passes the complete native Binary56 validator:
flip payload bits 0 and 31 of Binary56 zero. It returns changed words
**0x41000000, 0x80000001** instead of **0x41000000, 0x00000000**.
This is intentionally tested as an undetected change, not hidden as a success
of the protection scheme. Five check bits are not authentication, correction,
continuous memory monitoring or a guarantee against torn writes.

## Other checks and boundaries

The offline codec tests, existing unconditional Hard Fault/IDE attribution
tests, historical calculator-outline structural tests and current v1-example
structural tests passed. These provide distinct, limited evidence, not a
complete project-suite or FPGA pass.

The suite is registered as `r1-native-value-tests` in the existing test runner
and explicitly classified as script-only. The global workflow/runner sync guard
currently fails on pre-existing registry drift, including a missing
method-dispatch-gate registration and unrelated suites without matching
workflows. Those mismatches also exist in the baseline; this work does not repair
them or claim a passing aggregate runner. Run the direct commands above.

No saved binaries, source example, Pocket arithmetic methods, live design,
bindings, boot images, RTL or physical board state were changed. There is no new
public helper dependency, and no calculator execution, cross-FPGA portability
or hardware qualification claim.
