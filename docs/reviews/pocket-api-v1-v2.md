# Pocket — v1 API and possible v2 extensions

**Current API direction. Documentation only; not implemented compiler syntax or
an executable Pocket LUMP.** This supersedes the keyboard-driven public API in
the earlier Pocket design and source outline. Numeric representation remains
the agreed [R1 Decimal10 format](r1-typed-values.md).

## Principle

Use user pet names and functions. Set values individually or collectively;
calculate by composing functions; assign or display the result.
Users do not operate or address internal X/Y/Z/T registers, press simulated
keys or manage calculator stack-lift flags.

Functions consume values and return values without changing their inputs.
Only Set assigns named values. The arithmetic functions are functional; the
whole interface, including assignment, is not claimed to be pure computation.

Names are resolved by the compiler in the caller's context, not passed as
runtime strings or Heap pointers. Named data belongs in that Thread's CR5 Heap.
The same Pocket arithmetic abstraction can be used with different callers'
variables. Hidden implementation registers or scratch do not own those names.
No automatic CR5 switching or same-Thread machine isolation is implied.

## V1 — the defined interface

There are **eight distinct function names and nine call forms**, because Set
has two forms. The earlier description of nine distinct functions was a counting
error, not a missing ninth function.

| Function | Result / effect |
|---|---|
| `Set(name, value)` | Assign one user-named Decimal10 value |
| `Set({name: value, …})` | Assign several user-named Decimal10 values together |
| `Get(name) → Decimal10` | Return the named value |
| `Add(a, b) → Decimal10` | Return a + b |
| `Subtract(a, b) → Decimal10` | Return a − b |
| `Multiply(a, b) → Decimal10` | Return a × b |
| `Divide(a, b) → Decimal10` | Return a ÷ b |
| `Negate(value) → Decimal10` | Return the value with its sign reversed |
| `Display(name) → Text` | Return formatted text for a named value |

This is five mathematical functions plus three input/output function names.
Operands can be numeric literals, caller-resolved named values or function
results. Get is explicit reading; a named operand can be resolved directly by
the source interface without requiring a written Get around every operand.
Set/Get name user variables, never private implementation registers.

### Example — proposed source notation

```text
Set(price, 125.50)

Set({
    quantity: 3,
    delivery: 10
})

Set(total, Add(Multiply(price, quantity), delivery))

Get(total)        // Decimal10 value 386.5
Display(total)    // Text "386.5"
```

The braces describe collective input, not an implemented runtime dictionary.
Display returns Text; rendering or sending that text is a separate, explicitly
bound output effect, not an implicit device capability.

### Boundaries retained

- Decimal10 uses ten significant decimal digits, ties-to-even and the agreed
  type/check encoding. See the R1 specification for range and finite CRC coverage.
- Ordinary numeric errors are distinct from native Hard Fault on detected
  check/type/encoding failures. No host arithmetic fallback is implied.
- Exact lowering, numeric status propagation, declaration/lifetime rules,
  collective Set evaluation order and failure behavior require a revised
  implementation contract before coding. No hardware atomicity is promised.
- A single Set must not replace its destination with a failed calculation.
  Collective input does not by itself promise a transactional multiword commit.
- Digit/ENTER/stack-control methods and Counter Advance are not part of this
  simplified public API. This does not delete or change standalone heap.counter.
- No public access to internal registers, runtime name registry, new ISA,
  saved-library change, concrete allocation, Namespace binding or hardware action.

## V2 — possible extensions, not committed scope

All additions keep the same value-in/value-out composition and named Set
interface. They are candidates for separate review, not implemented features.

| Area | Candidate functions |
|---|---|
| Everyday calculations | `Percent`, `Abs`, `Round`, `Min`, `Max` |
| Powers and roots | `Square`, `Sqrt`, `Power`, `Reciprocal` |
| Scientific calculations | `Log10`, `Ln`, `Exp` |
| Trigonometry | `Sin`, `Cos`, `Tan`, then their inverse functions |
| Collections of values | `Sum`, `Average`, `Count` |
| Comparisons | `Equal`, `LessThan`, `GreaterThan` |

Proposed usage:

```text
Set(diagonal, Sqrt(Add(Square(width), Square(height))))
Set(total, Add(price, Percent(price, taxRate)))
```

In that example Percent(price, taxRate) means price × taxRate / 100; it is not
a finalized rounding contract. Collections mean explicit value inputs, not
enumeration of a runtime name registry. Count would count collection elements,
not mutate the earlier private Counter.

**Recommended order:** everyday calculations, then powers and roots.
Scientific and trigonometric functions follow only after their accuracy,
rounding, domain errors and angle units are specified and tested. Round needs
an explicit precision parameter contract; comparisons need a defined result
type; collections need a bounded value-passing convention. No new R1 type
assignment or unknown Escape interpretation is authorized by this list.

## Historical material and evidence

- [Earlier private-state design](pocket-v1-design.md): historical keyboard/stack
  contract, not the current public API.
- [Earlier native boundary](pocket-native-value-boundary.md): reusable validation
  analysis; method arities, result conventions and statuses need reconciliation.
- [Source outline guide](calculator-v1-source-outline.md): the catalog source is
  still an unimplemented historical outline, not this API's implementation.

Offline codec evidence proves selected format checks only. It does not prove
these functions, compiler support, portable deployment or FPGA execution.
