# Pocket v1 — Multiply and Divide native test report

**Execution layer:** Native fetched CLOOMC instructions in private simulator RAM,
entered through real E-authorized `CALL` and `RETURN` instructions and real
native `INVALID_OP` (`0xF7000000`) fault traps.

**Scope boundaries:** Covers `calculator.Pocket` methods `Multiply` and `Divide`
(completing all five v1 arithmetic functions alongside
[Add, Subtract and Negate](pocket-additive-arithmetic-results.md)). Does **not**
qualify `Display`, v2/scientific extensions, saved/live artifact replacement,
Namespace binding, or physical FPGA execution. No ISA or RTL change was made,
and no host `Math` or external arithmetic service is used at runtime.

## Reviewable artifacts in the IDE

- **Native CLOOMC source:** `simulator/cloomc/calculator_pocket_native.cloomc`
  (openable from the IDE **Open File** catalog under `calculator_pocket_native`,
  byte-identical to `scripts/pocket_native_source.js` output; historical
  keyboard outline `simulator/cloomc/Pocket.cloomc` is retained unchanged).
- **This test report:** `/docs/reviews/pocket-multiplicative-arithmetic-results.md`.
- **Native test suite:** `tests/simulator/test_pocket_multiplicative_native.js`.

Reproduce from the project root:

```sh
node tests/simulator/test_pocket_multiplicative_native.js
```

## Measured code and scratch sizes

Executable counts exclude LUMP headers, C-lists, embedded API/source frames,
padding and Thread control/stack storage.

| Method | API index | Wire selector | Code words | With dispatch word | Tuple accesses | Unique scalar scratch words |
|---|---:|---:|---:|---:|---:|---:|
| `Multiply` | 2 | 3 | 651 | 652 | 104 | 34 |
| `Divide` | 3 | 4 | 730 | 731 | 124 | 31 |
| **Combined multiplicative methods** | — | — | **1,381** | **1,383** | **228** | **43** |
| Combined five v1 arithmetic methods (`Add`, `Subtract`, `Multiply`, `Divide`, `Negate`) | 0–4 | 1–5 | 3,048 | 3,053 | 493 | 50 |
| Full `calculator.Pocket` | 0–5 | 1–6 | 3,827 | 3,833 (ceiling 4,096) | 656 | 78 (ceiling 691) |

- **Algorithmic bounds:**
  - `Multiply` runs a bounded 20-position schoolbook convolution over the two
    10-digit BCD operands using bounded repeated addition (at most 9 additions
    per digit pair), streaming exact base-10 digits into a rolling 11-digit BCD
    window plus sticky bit before single ties-to-even rounding and post-round
    exponent range checking.
  - `Divide` validates both operands first, rejects a zero divisor with ordinary
    status `DR1 = 3` (including `0 / 0`), normalizes zero dividends to canonical
    positive zero, unpacks 10-digit mantissas into exact two-limb base-10⁸
    integers (`remHi/remLo`, `denHi/denLo`, no 32-bit overflow), generates 11
    quotient digits (10 retained + 1 guard) via bounded repeated subtraction (at
    most 9 subtractions per digit), records `resultSticky = (rem != 0)`, and
    applies single ties-to-even rounding and post-round range checking.
- **Derived register preservation:** Neither `Multiply` nor `Divide` modifies
  any auxiliary capability register. Each emits and retires `RETURNAL #4095`
  (`0x1f000fff`), preserving all 12 caller CRs (`CR0–CR11`). Working data
  registers stay within `DR1–DR10`; `DR11–DR15` sentinels and caller CR5 heap
  words outside Pocket's scratch remain unchanged across all normal returns,
  ordinary errors, and native Hard Faults.
- **Workspace guard:** Thread-local CR5 scalar `native0.active` is set on entry,
  cleared (`0`) on normal return (both status 0 and ordinary nonzero statuses 3,
  4, 5), and left set (`1`) on detected integrity Hard Faults; re-entrant entry
  while `active == 1` executes native `HARDFAULT POCKET_WORKSPACE_ACTIVE`.

## Exact observed result words, statuses and execution bounds

Representative native execution vectors (fetched instructions include fixture
`CALL`/`RETURN`; all terminating within the bounded watchdog):

| Operation | Operand A | Operand B | Expected | `DR1` | Result `word0` | Result `word1` | Fetched steps |
|---|---|---|---|---:|---|---|---:|
| `Multiply` | `125.5` | `3` | `376.5` | 0 | `0x38000237` | `0x65000000` | 20,764 |
| `Divide` | `386.5` | `2` | `193.25` | 0 | `0x20000219` | `0x32500000` | 4,796 |
| `Multiply` | `0` | `-1` | `0` (canonical `+0`) | 0 | `0x32000000` | `0x00000000` | 20,649 |
| `Divide` | `0` | `-1` | `0` (canonical `+0`) | 0 | `0x32000000` | `0x00000000` | 2,795 |
| `Divide` | `1` | `3` | `0.3333333333` | 0 | `0x33010133` | `0x33333333` | 5,266 |
| `Divide` | `2` | `3` | `0.6666666667` | 0 | `0x2d010166` | `0x66666667` | 6,092 |
| `Divide` | `1` | `7` | `0.1428571429` | 0 | `0x29010114` | `0x28571429` | 5,645 |
| `Multiply` | `2.000000001` | `5` | `10` (even tie) | 0 | `0x3e000110` | `0x00000000` | 20,857 |
| `Multiply` | `2.000000003` | `5` | `10.00000002` (odd tie) | 0 | `0x34000110` | `0x00000002` | 20,874 |
| `Multiply` | `1.000000001` | `1.500000001` | `1.500000003` (tie + sticky) | 0 | `0x2b000015` | `0x00000003` | 21,009 |
| `Multiply` | `1.000000001` | `9.99999999` | `10` (carry past 10 digits) | 0 | `0x3e000110` | `0x00000000` | 24,780 |
| `Divide` | `2.000000001` | `2` | `1` (even tie) | 0 | `0x23000010` | `0x00000000` | 4,508 |
| `Divide` | `2.000000003` | `2` | `1.000000002` (odd tie) | 0 | `0x29000010` | `0x00000002` | 4,551 |
| `Divide` | `2000000000` | `1999999999` | `1.000000001` (tie + sticky) | 0 | `0x26000010` | `0x00000001` | 4,466 |
| `Multiply` | `1.000000001e-50` | `9.99999999e-50` | `1e-99` (post-round rescue) | 0 | `0x23019910` | `0x00000000` | 24,821 |
| `Divide` | `9.999999999e49` | `1e-50` | `9.999999999e99` | 0 | `0x3d009999` | `0x99999999` | 7,150 |
| `Divide` | `1e-49` | `1e50` | `1e-99` | 0 | `0x23019910` | `0x00000000` | 4,340 |
| `Multiply` | `9.999999999e99` | `10` | overflow | 4 | *(unusable)* | *(unusable)* | 19,793 |
| `Multiply` | `1.000000001e50` | `9.99999999e49` | post-round overflow | 4 | *(unusable)* | *(unusable)* | 23,916 |
| `Multiply` | `1e-99` | `0.1` | underflow | 5 | *(unusable)* | *(unusable)* | 19,742 |
| `Divide` | `9.999999999e99` | `0.1` | overflow | 4 | *(unusable)* | *(unusable)* | 6,175 |
| `Divide` | `1e-99` | `10` | underflow | 5 | *(unusable)* | *(unusable)* | 3,420 |
| `Divide` | `1` | `0` | divide by zero | 3 | *(unusable)* | *(unusable)* | 1,898 |
| `Divide` | `0` | `0` | divide by zero | 3 | *(unusable)* | *(unusable)* | 1,897 |

## Native execution summary

**146 / 146 native checks passed** (maximum observed execution: **29,503**
fetched instructions for `Multiply`, **7,150** for `Divide`, including fixture
`CALL`/`RETURN`).

| Category | Checks | Verified behavior |
|---|---:|---|
| Exact products and quotients | 12 | `125.5 × 3 = 376.5`, `386.5 ÷ 2 = 193.25`, powers of 10, terminating binary fractions (`1/8`, `1/16`), and 10-digit identity operations |
| Signed combinations | 8 | All four sign pairings for both `Multiply` and `Divide` |
| Signed zero normalization | 9 | `0 × (−1)`, `(−1) × 0`, `0 × (−9.999999999e99)`, `0 ÷ (−1)`, `0 ÷ 1e-99`, etc. all yield canonical positive zero (`0x32000000, 0x00000000`) |
| Repeating quotients | 12 | `1/3`, `2/3`, `−1/3`, `−2/3`, `1/7`, `22/7`, `1/9`, `8/9`, `1/6`, `5/6`, `1/11`, `1/13` verified to exact R1 words |
| Rounding ties (ties-to-even) | 13 | Even ties, odd ties, negative ties, tie + sticky on even last digit (`1.000000001 × 1.500000001 → 1.500000003`; `2000000000 ÷ 1999999999 → 1.000000001`), and carry past 10 digits |
| Extreme exponents | 10 | `1e99 × 1e-99 = 1`, `1e50 × 1e49 = 1e99`, `1e-50 × 1e-49 = 1e-99`, post-round underflow rescue (`1.000000001e-50 × 9.99999999e-50 → 1e-99`), and `±99` division boundaries |
| Range failures (overflow/underflow) | 15 | Direct and post-round overflow (`DR1 = 4`) and underflow (`DR1 = 5`) for both `Multiply` and `Divide`; verified `DR2/DR3` is not a usable `Decimal10`, `active` is released, and caller CR5 heap is untouched |
| Zero divisor | 5 | `1 ÷ 0`, `−1 ÷ 0`, `0 ÷ 0`, `9.999999999e99 ÷ 0`, `1e-99 ÷ 0` return ordinary status `DR1 = 3` with unusable `DR2/DR3` and released `active` |
| Independent exact-rational oracle differential | 40 | 20 deterministic `Multiply` and 20 deterministic `Divide` vectors compared word-for-word (`word0`, `word1`, `DR1`) against an independent exact-rational `BigInt` reference |
| Caller `Set` preservation and nested-error short-circuiting | 7 | Compiled callers verify `Set(total, Add(Multiply(price, quantity), delivery))`, individual and collective `Set` divide-by-zero (`DR1 = 3`), overflow (`DR1 = 4`), underflow (`DR1 = 5`) leaving all destinations unchanged, and left-to-right short-circuiting (`Add(Divide(a, 0), Multiply(big, big))` and collective `Set({ d1: Divide(a, 0), d2: Multiply(big, big) })` return `3`, not `4`) |
| Native integrity faults | 15 | Single-bit CRC flips, wrong R1 tags (`Binary56`, `Escape`), noncanonical `Decimal10` (negative zero, unnormalized mantissa), corrupt dividend with zero divisor (`Divide(badCrc, 0)` faults before divide-by-zero), and re-entrant `active == 1` execute real `INVALID_OP` (`0xF7000000`) traps with zero retired `RETURN`s |
