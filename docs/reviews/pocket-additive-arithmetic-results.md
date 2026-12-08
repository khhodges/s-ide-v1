# Pocket v1 — Add, Subtract and Negate native test report

**Execution layer:** Native fetched CLOOMC instructions in private simulator RAM,
entered through real E-authorized `CALL` and `RETURN` instructions and real
native `INVALID_OP` (`0xF7000000`) fault traps.

**Scope boundaries:** Covers `calculator.Pocket` methods `Add`, `Subtract` and
`Negate` only. Does **not** qualify `Multiply`, `Divide`, `Display`, v2
extensions, saved/live artifact replacement, Namespace binding, or physical FPGA
execution. No ISA or RTL change was made, and no host `Math` or public helper
dependency is used at runtime.

## Reviewable artifacts in the IDE

- **Native CLOOMC source:** `simulator/cloomc/calculator_pocket_native.cloomc`
  (openable from the IDE **Open File** catalog under `calculator_pocket_native`,
  byte-identical to `scripts/pocket_native_source.js` output; historical
  keyboard outline `simulator/cloomc/Pocket.cloomc` is retained unchanged).
- **This test report:** `/docs/reviews/pocket-additive-arithmetic-results.md`.
- **Native test suite:** `tests/simulator/test_pocket_additive_native.js`.

Reproduce from the project root:

```sh
node tests/simulator/test_pocket_additive_native.js
```

## Measured code and scratch sizes

Executable counts exclude LUMP headers, C-lists, embedded API/source frames,
padding and Thread control/stack storage.

| Method | API index | Wire selector | Code words | With dispatch word | Tuple accesses | Unique scalar scratch words |
|---|---:|---:|---:|---:|---:|---:|
| `Add` | 0 | 1 | 701 | 702 | 123 | 39 |
| `Subtract` | 1 | 2 | 705 | 706 | 125 | 39 |
| `Negate` | 4 | 5 | 261 | 262 | 17 | 8 |
| **Combined additive methods** | — | — | **1,667** | **1,670** | **265** | **39** |
| Full `calculator.Pocket` | 0–5 | 1–6 | 3,827 | 3,833 (ceiling 4,096) | 656 | 78 (ceiling 691) |

- **Algorithmic bound:** `Add` and `Subtract` scan all 209 aligned decimal
  positions from least to most significant with exact decimal carry/borrow,
  maintaining a rolling 11-digit BCD window plus sticky bit and snapshotting at
  every nonzero leading digit so near-cancellation never loses leading digits.
  `Negate` validates the input, preserves canonical positive zero, and flips
  only the mantissa sign bit before canonical R1 re-encoding.
- **Derived register preservation:** None of `Add`, `Subtract` or `Negate`
  modifies any auxiliary capability register. Each method emits and retires
  `RETURNAL #4095` (`0x1f000fff`), preserving all 12 caller CRs (`CR0–CR11`).
  Working data registers stay within `DR1–DR10`; `DR11–DR15` sentinels remain
  unchanged across all normal returns, ordinary errors, and native Hard Faults.
- **Workspace guard:** Thread-local CR5 scalar `native0.active` is set on entry,
  cleared (`0`) on normal return (both status 0 and ordinary nonzero statuses),
  and left set (`1`) on detected integrity Hard Faults; re-entrant entry while
  `active == 1` executes native `HARDFAULT POCKET_WORKSPACE_ACTIVE`.

## Native execution summary

**98 / 98 native checks passed** (maximum observed execution: **24,663** fetched
instructions per call, including fixture `CALL`/`RETURN`).

| Category | Checks | Verified behavior |
|---|---:|---|
| Exact arithmetic | 11 | Zero identities, mixed scales, 10-digit carry (`9999999999 + 1 → 1e10`) and borrow (`1000000000 − 1 → 999999999`) |
| Cancellation | 10 | Exact `a − a` and `a + (−a)` to canonical positive zero (`0x32000000, 0x00000000`), including `1e-99 − 1e-99 → 0`; near-cancellation across 10-digit shifts |
| Signed combinations | 8 | All sign pairings for `Add` and `Subtract`, including `|a| < |b|` and `|a| > |b|` |
| Exponent gaps | 6 | Multi-decade gaps up to the maximum 198-decade gap (`1e99 ± 1e-99`) |
| Rounding ties (ties-to-even) | 13 | Even tie (`1 + 5e-10 → 1`), odd tie (`1.000000001 + 5e-10 → 1.000000002`), tie + sticky, negative ties, subtraction ties, carry past 10 digits, and boundary just below overflow tie |
| Range errors (overflow/underflow) | 7 | Direct and tie-triggered overflow (`DR1 = 4`); cancellation underflow (`DR1 = 5`); verified `DR2/DR3` is not a usable `Decimal10`, `active` is released, and caller CR5 heap is untouched |
| Negate totality | 9 | Canonical zero, both signs, and `±1e-99` / `±9.999999999e99` boundaries return `DR1 = 0` |
| Independent decimal oracle differential | 18 | Deterministic `Add`, `Subtract` and `Negate` vectors compared word-for-word (`word0`, `word1`, `DR1`) against an independent exact `BigInt` decimal reference |
| Caller-owned named value preservation | 3 | Compiled `Set` and collective `Set({...})` callers verify inputs stay unchanged on success and all destinations remain byte-for-byte unchanged on overflow (`DR1 = 4`) and collective underflow (`DR1 = 5`) |
| Native integrity faults | 13 | Single-bit CRC flips, wrong R1 tags (`Binary56`, `Escape`), noncanonical `Decimal10` (negative zero, unnormalized mantissa), and re-entrant `active == 1` execute real `INVALID_OP` (`0xF7000000`) traps with zero retired `RETURN`s |
