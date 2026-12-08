# Pocket v1 — Display formatting and full named-value example test report

**Execution layer:** Native fetched CLOOMC instructions in private simulator RAM,
entered through real E-authorized `CALL` and `RETURN` instructions and real
native `INVALID_OP` (`0xF7000000`) fault traps.

**Scope boundaries:** Covers `calculator.Pocket.Display` (deterministic R1
`Decimal10` formatting and bounded three-chunk R1 `String` Text return),
compiler Text return/liveness/status propagation, and end-to-end native execution
of `simulator/cloomc/pocket_v1_named_values.cloomc` against all six native
`calculator.Pocket` services (`Add`, `Subtract`, `Multiply`, `Divide`, `Negate`,
`Display`). Does **not** add implicit device writes, a display service, keyboard/stack
APIs, v2 extensions, saved/live artifact replacement, Namespace binding, or
physical FPGA execution. No ISA or RTL change was made, and no host `Math` or
host formatting is executed by the calculator at runtime.

## Reviewable artifacts in the IDE

- **Native calculator source:** `simulator/cloomc/calculator_pocket_native.cloomc`
  (openable from the IDE **Open File** catalog under `calculator_pocket_native`,
  byte-identical to `scripts/pocket_native_source.js` output; historical
  keyboard outline `simulator/cloomc/Pocket.cloomc` is retained unchanged).
- **Exact v1 named-value example:** `simulator/cloomc/pocket_v1_named_values.cloomc`
  (openable from the IDE **Open File** catalog under `pocket_v1_named_values`).
- **This test report:** `/docs/reviews/pocket-display-and-example-results.md`.
- **Native test suite:** `tests/simulator/test_pocket_display_and_example_native.js`.
- **Compiler & Text framing suite:** `simulator/test_pocket_values_compiler.js`.
- **IDE browser E2E suite:** `tests/e2e/calculator_outline.spec.js`.

Reproduce from the project root:

```sh
node tests/simulator/test_pocket_display_and_example_native.js
node simulator/test_pocket_values_compiler.js
```

## Measured code and scratch sizes

Executable counts exclude LUMP headers, C-lists, embedded API/source frames,
padding and Thread control/stack storage.

| Component / Method | API index | Wire selector | Code words | With dispatch word | Tuple accesses | Unique scalar scratch words |
|---|---:|---:|---:|---:|---:|---:|
| `calculator.Pocket.Display` | 5 | 6 | 779 | 780 | 163 | 39 |
| Full `calculator.Pocket` (`Add`–`Display`) | 0–5 | 1–6 | 3,827 | 3,833 (ceiling 4,096) | 656 | 78 (ceiling 691) |
| `example.PocketV1` (`Calculate`) | 0 | 1 | 432 | 433 (ceiling 512) | 118 | 24 (14 fields + 9 temps + 1 active) |
| Combined example heap (service + caller) | — | — | — | — | — | **102** (ceiling 743) |

- **No output-device authority or state mutation:** `calculator.Pocket` declares
  only `SELF E`. Every executed `DWRITE` inside `Display` targets `CR5` within
  Pocket's own scratch reservation (`0..77`), with zero device/MMIO writes, zero
  writes to caller named fields or canary words, `RETURNAL #4095` (`0x1f000fff`)
  preserving all 12 caller CRs, and `DR11–DR15` untouched across all normal
  returns and integrity faults.
- **Workspace guard:** Thread-local `native0.active` and `pvstate.active` are
  cleared (`0`) on both normal return (`DR1 = 0`) and ordinary nonzero status
  (`DR1 = 3, 4, 5, 29`), and left set (`1`) on detected integrity Hard Faults;
  re-entrant entry executes native `HARDFAULT POCKET_WORKSPACE_ACTIVE`.

## Exact `Display` formatting and checked Text framing vectors

All unused chunks are canonical empty R1 Strings (`0x82000000, 0x00000000`).
Every used chunk before the last-used chunk contains exactly 7 characters; the
last-used chunk contains 1–7 characters; `DR8` holds the total length (`1..16`).

| Input | Formatted Text | `DR8` | Chunk 0 (`DR2/DR3`) | Chunk 1 (`DR4/DR5`) | Chunk 2 (`DR6/DR7`) | Fetched steps |
|---|---|---:|---|---|---|---:|
| `0` | `0` | 1 | `0x9e300000 0x00000000` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 3,871 |
| `-10` | `-10` | 3 | `0x952d3130 0x00000000` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,523 |
| `386.5` | `386.5` | 5 | `0x9d333836 0x2e350000` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,646 |
| `376.5` | `376.5` | 5 | `0x97333736 0x2e350000` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,628 |
| `193.25` | `193.25` | 6 | `0x99313933 0x2e323500` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,508 |
| `1e-5` | `1E-05` | 5 | `0x8e31452d 0x30350000` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,529 |
| `0.0001` | `0.0001` | 6 | `0x97302e30 0x30303100` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,576 |
| `-0.0001234567899` | `-0.0001234567899` | 16 | `0x862d302e 0x30303031` | `0x95323334 0x35363738` | `0x99393900 0x00000000` | 5,136 |
| `1000000000` | `1000000000` | 10 | `0x81313030 0x30303030` | `0x8d303030 0x00000000` | `0x82000000 0x00000000` | 5,254 |
| `1e10` | `1E+10` | 5 | `0x8931452b 0x31300000` | `0x82000000 0x00000000` | `0x82000000 0x00000000` | 4,414 |
| `-9.999999999e99` | `-9.999999999E+99` | 16 | `0x8f2d392e 0x39393939` | `0x86393939 0x3939452b` | `0x99393900 0x00000000` | 5,335 |
| `-9.999999999e-99` | `-9.999999999E-99` | 16 | `0x8f2d392e 0x39393939` | `0x98393939 0x3939452d` | `0x99393900 0x00000000` | 5,297 |

## Exact v1 named-value example execution (`example.PocketV1.Calculate`)

Executed untouched `simulator/cloomc/pocket_v1_named_values.cloomc` against
compiled `calculator_pocket_native.cloomc` with diagnostic call-stack shadows
removed:

- **Status:** `DR1 = 0` (`Success`)
- **Returned Text:** `"386.5"` (`DR8 = 5`, chunks `["386.5", "", ""]`)
- **Execution:** **90,018** fetched instructions, **7** `RETURN`s (6 native
  Pocket services + outward caller), **0** faults, **0** non-CR5 writes

| Named value | Role | Observed Decimal10 | Exact CR5 words |
|---|---|---|---|
| `price` | Input | `125.5` | `0x34000212 0x55000000` |
| `quantity` | Input | `3` | `0x24000030 0x00000000` |
| `delivery` | Input | `10` | `0x3e000110 0x00000000` |
| `total` | Result | `386.5` | `0x31000238 0x65000000` |
| `goodsOnly` | Intermediate | `376.5` | `0x38000237 0x65000000` |
| `halfTotal` | Intermediate | `193.25` | `0x20000219 0x32500000` |
| `deliveryCredit` | Intermediate | `-10` | `0x29100110 0x00000000` |

### Ordinary error evidence (review-only failure case)

Appending `Set({goodsOnly: 7, halfTotal: Divide(total, 0)})` before `return Display(total)`:

- **Status:** `DR1 = 3` (`Division by zero`)
- **Returned Text:** none (unusable on ordinary error)
- **Preserved destinations:** `goodsOnly = 376.5` and `halfTotal = 193.25` remain
  byte-for-byte unchanged; all seven named values retain their pre-failure state;
  both `pvstate.active` and `native0.active` are released (`0`).
- **Execution:** **84,385** fetched instructions, **0** faults, **0** non-CR5 writes.

## Native execution summary

**82 / 82 native checks passed** (maximum `Display` execution: **5,335** fetched
instructions including fixture `CALL`/`RETURN`).

| Category | Checks | Verified behavior |
|---|---:|---|
| Canonical zero, signs and trimming | 15 | `0`, `-0`, `0.000`, signed integers/decimals, trailing-zero trimming, and exact `386.5` contract words |
| Fixed vs scientific boundaries | 28 | Exponents `-99`, `-5`, `-4`, `-3..-1`, `0..9`, `10`, `+99` including 16-char fixed `-0.0001234567899` and scientific `-9.999999999E±99` |
| Text length and chunk packing (1–16) | 16 | Every length 1 through 16 including chunk seams 7, 8, 14, 15, 16; canonical empty unused chunks (`0x82000000 0x00000000`) |
| No state mutation / no output effect | 1 | Repeated `Display` calls perform zero non-CR5 writes and preserve unrelated heap words |
| Native integrity faults on `Display` | 11 | Single-bit CRC flips, wrong R1 tags (`Binary56`, `String`, `Escape`), noncanonical `Decimal10`, and re-entrant `active == 1` trap via `INVALID_OP` (`0xF7000000`) with zero `RETURN`s |
| Compiler Text return, liveness and status | 9 | Compiled callers across lengths 1–16 with shadows removed preserve unrelated named fields and propagate ordinary/unexpected statuses (`3`, `29`) |
| Full v1 example success and failure | 2 | Untouched `pocket_v1_named_values.cloomc` returns `"386.5"` with all 7 named values exact; `Divide(total, 0)` returns `Division by zero` leaving destinations unchanged |
