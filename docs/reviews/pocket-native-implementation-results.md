# Pocket v1 — native implementation and packaging checkpoint

**Later result:** [bounded source handling and isolated saves](pocket-bounded-source-handling-results.md)
cleared the API and source packaging limits below. Both artifacts pass private
compile/save/reopen routes; no live library release or complete FPGA image is ready.

## Result

The complete example compiles through the public compiler and executes using
native fetched CLOOMC implementations of Add, Subtract, Multiply, Divide,
Negate and Display. It returns **`386.5`**, with the expected named values.

**No complete FPGA image is ready.** Saving/packaging the portable Pocket service
is blocked by its embedded API size. This is the first measured packaging
limit; do not bypass it, discard binding evidence or call the private execution
fixture a saved-LUMP IDE workflow.

## Changes and bounded evidence

- Corrected ordinary simulator RETURN: it no longer replays diagnostic caller
  DR snapshots. No abstraction-name exception or alternate Text ABI exists.
  Protected control, keep-mask processing, M-window writeback and separate
  suspended-context restoration remain separate from the removed replay.
- Eight focused boundary cases passed: all DR1–DR15 and their Thread homes,
  diagnostic shadow present/absent, masks zero/mixed/all, caller identity,
  CR5, flags and STO. Existing valid/invalid M-window writeback gates were
  exercised in an explicitly armed trusted gate fixture, not as application
  authority or physical evidence.
- The full-core RTL comparison passed with matching tested DR1–DR10 results
  and identical executed target instructions. The separately disclosed
  executable-capability-view difference remains; this is not full parity.
- Public compiler lowering accepts an explicitly declared canonical
  `calculator.Pocket E` dependency. Bare arithmetic source functions and named
  Set/Get retain their API. The candidate does not silently claim that a bare
  `Pocket` name supplies a canonical identity.
- Generated native CLOOMC performs validation, arithmetic, normalization,
  ties-to-even rounding and formatting using existing CM instructions.
  JavaScript generates source only; no host calculator runs in the service.
- **37 native cases passed**, including fixed arithmetic/formatting vectors,
  overflow, underflow, division by zero and detected input corruption.
- **132 deterministic exact-rational differential cases passed** across the
  four binary operations. The independent host BigInt reference is test-only.
- Native instructions use DR1–DR10 and CR5 scalar reservations. DR11–DR15
  sentinels remain intact in calculator cases, including integrity rejection.
- The complete publicly compiled example executed six real service calls and
  its outward RETURN: **seven returns, 90,018 fetched steps**, checked Text
  `386.5`, and all seven named fields matched. This is a disposable explicit
  layout in simulator RAM, not saved-library, binding-UI or FPGA evidence.

### Exact digit processing

Add/Subtract scan all **209** permitted aligned digit positions from least to
most significant, carrying/borrowing exactly. An eleven-digit BCD window and
sticky flag retain a snapshot at each nonzero leading digit, so cancellation
does not prematurely discard the true leading result. Multiply uses a bounded
20-position convolution of ten-digit operands. Divide generates eleven
quotient digits with exact two-limb remainder/sticky accounting. Final rounding
is once per native arithmetic call.

These bounded loops use **78 scalar heap words**, below the reviewed 691-word
native ceiling, instead of materializing the proposed three digit arrays.
This is an implementation optimization, not a changed numeric contract.
The combined example fixture uses **102 heap words**, including caller fields,
temporary storage and both active-use markers. Same-Thread code shares authority;
these disjoint reservations are not security isolation.

## Measured limits

| Component | Executable words | Approved ceiling | Heap words |
|---|---:|---:|---:|
| Native calculator, six-entry dispatch included | 3,833 | 4,096 | 78 |
| Example caller, dispatch included | 433 | 512 | 24 |

Executable counts exclude headers, C-lists, API/source frames, padding and
Thread control/stack storage.

The unmodified canonical builder measured:

| Component | API JSON bytes | Tuple relocation sites | Portable framing |
|---|---:|---:|---|
| `calculator.Pocket` | **79,678** | 656 | **Rejected** |
| `example.PocketV1` | 15,213 | 118 | 8,192 words |

The existing content-frame API-length field permits at most **65,535 bytes**.
Pocket exceeds it by **14,143 bytes**. The native code fits its ceiling;
the complete portable representation does not. Even the caller's API-only
framed allocation is 32 KiB. Neither code count is a complete image footprint.

The inert builder writes sources, API JSON and a machine-readable blocked report
under `generated-artifacts/pocket-v1-review`. It deliberately creates **no Pocket
portable binary** when framing fails and no image or installation approval.
It exits with status 2 for this explicit blocker.

## Regression evidence and limitations

Passing focused checks:

```text
node simulator/test_pocket_values_compiler.js                 # 18 checks
node --test tests/simulator/test_pocket_return_native_boundary.js # 8 cases
node --test tests/simulator/test_pocket_return_qualification.js    # 4 cases
node tests/simulator/test_pocket_native.js                    # 37 cases
node tests/simulator/test_pocket_native_differential.js        # 132 cases
node tests/simulator/test_pocket_example_native.js
node simulator/test_return_protected_validation.js
node simulator/test_named_tuples.js
node simulator/test_named_tuple_compiler.js
python3 -m pytest -p no:cacheprovider hardware/test_pocket_return_comparison.py -q
```

The retained legacy PetName characterization still exposes its incompatible
caller-preservation assumptions under an intentionally clobbering stand-in,
now identically with and without a diagnostic shadow. This is not a defect
proved in a saved Abacus service, nor a silent migration of the old frontend.

Eight existing boundary suites were compared against the checked-in engine
using isolated child modules, without checking out or rewriting files.
Their assertion outcomes were unchanged. Seven still fail on existing fixture/
contract issues; the protected RETURN validation suite passes. This includes
existing IRQ/fault/Lazy/Thread coverage, and **does not mean those suites are
clean or that every such runtime path has been newly qualified**.

## Decision required before packaging can continue

The recommended next change is a lossless compact encoding of portable
relocation metadata, retaining every field, site, access condition and identity
check. It must round-trip exactly and be supported consistently by compiler,
save/admission and destination binding readers. Existing saved artifacts must
remain readable and untouched.

That affects the shared portable metadata format, not the ISA, RTL, public
calculator API or Golden Token format. It needs separate review rather than a
hidden calculator-only bypass or merely raising the frame limit.

Until then, normal saved-LUMP IDE verification and exact FPGA image preparation
remain incomplete. No live Namespace, saved LUMP, residency, bitstream or
physical board was changed. Nothing here proves cross-FPGA/time portability.
