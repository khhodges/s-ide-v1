# Pocket — v1 API and possible v2 extensions

**Current API direction. Documentation only; not implemented compiler syntax or
an executable Pocket LUMP.** This supersedes the keyboard-driven public API in
the earlier Pocket design and source outline. Numeric representation remains
the agreed [R1 Decimal10 format](r1-typed-values.md).

**Approved implementation design:**
[Pocket v1 native execution contract](pocket-v1-execution-contract.md) specifies
the ABI, compiler routing, evaluation order, statuses, Text framing,
heap/workspace budgets and acceptance vectors. The owner approved the design
including all six review clarifications on 2026-12-07. Implementation and
execution remain separate, unproven work.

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
| `Set({name: value, …})` | Evaluate and validate all results before assigning the named values |
| `Get(name) → Decimal10` | Return the named value |
| `Add(a, b) → Decimal10` | Return a + b |
| `Subtract(a, b) → Decimal10` | Return a − b |
| `Multiply(a, b) → Decimal10` | Return a × b |
| `Divide(a, b) → Decimal10` | Return a ÷ b; a zero divisor returns an ordinary numeric error |
| `Negate(value) → Decimal10` | Return the value with its sign reversed |
| `Display(name) → Text` | Return formatted text for a named value |

This is five mathematical functions plus three assignment/read/formatting names;
none of these functions emits output to a device.
Operands can be numeric literals, caller-resolved named values or function
results. A bare name in operand position and Get(name) have the same read
semantics: `Add(price, quantity)` reads the same values as
`Add(Get(price), Get(quantity))`. Get is the explicit spelling of that read,
not a separate lookup mechanism or a requirement around every named operand.
Set/Get name user variables, never private implementation registers.

### Example — proposed source notation

The complete [v1 CLOOMC source example](../../simulator/cloomc/pocket_v1_named_values.cloomc)
is available in the IDE's **Open File Catalog**: search
**pocket_v1_named_values**. It demonstrates all eight function names, both Set
forms and expected results, with caller-owned heap variables. It assumes
intended compiler support; it is not an executable calculator implementation
or a saved LUMP. The catalog's older Pocket source remains historical.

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

### Assignment and failure semantics

For an individual Set, evaluate and validate the input before assigning it.
A failed calculation must not replace the destination's previous value.

For collective Set, **evaluate first, assign second**. Read right-hand-side
named operands from the pre-assignment state and validate every computed result
before changing any destination. No assignment from that Set is visible to
another right-hand side in the same Set.

For example, in `Set({a: f(), b: g()})`, if g returns an ordinary numeric
error, neither a nor b is assigned by the Set. This notation illustrates the
evaluation rule; it does not add f or g to the v1 API or authorize arbitrary
effectful expressions.

This is an evaluation-before-assignment guarantee, **not a transactional
multiword write guarantee**. A native Hard Fault during the later writes may
interrupt an assignment after some words or destinations have changed. No
rollback or atomic commit is promised, and execution must not continue by
treating an interrupted write as a successful Set. A stronger guarantee would
require a separately reviewed mechanism. The same distinction applies to
aggregate heap data: preparing valid results is not atomic publication.

Exact evaluation scheduling, duplicate-destination handling, scratch storage
and lowering remain implementation-contract work before coding; they must
preserve the rules above.

### Numeric errors versus integrity faults

Division by zero is an **ordinary numeric error**, not a native Hard Fault.
Return a nonzero status and no usable numeric result. Nested expressions must
propagate the error instead of continuing with a missing, stale or invalid
result. An enclosing individual Set leaves its destination unchanged; a
collective Set performs no assignments if evaluation returns such an error.
Successful API returns use status zero; exact nonzero codes and their
source-level presentation remain implementation-contract work.

Detected check/type/encoding violations remain native Hard Faults, not ordinary
numeric statuses. Neither this distinction nor the source interface authorizes
host arithmetic fallback, correction or retry.

### Display reads and formats; it does not emit

Display(name) reads the named Decimal10 value and returns its formatted Text.
It does not modify named values, change calculator state, render a screen or
send data to a device. Formatting a supplied value is pure computation;
Display(name) also depends on the mutable named value at the time of its read.
It is therefore a read-and-format operation with no output effect, not a
promise that a name always produces the same Text.

Only a separately and explicitly bound output operation may emit that Text.
No output-device authority is implied by calling Display.

### Boundaries retained

- Decimal10 uses ten significant decimal digits, ties-to-even and the agreed
  type/check encoding. See the R1 specification for range and finite CRC coverage.
- Ordinary numeric errors are distinct from native Hard Fault on detected
  check/type/encoding failures. No host arithmetic fallback is implied.
- Exact lowering, numeric status propagation and declaration/lifetime rules
  require a revised implementation contract before coding, consistent with
  the assignment and error semantics above. No hardware atomicity is promised.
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
a finalized rounding contract. Before implementation, specify the rounding
point and precision, including whether rounding applies to the percentage
amount, the final total or both, and how ties are handled. Ten significant
digits alone do not specify monetary rounding to cents.
Collections mean explicit value inputs, not
enumeration of a runtime name registry. Count would count collection elements,
not mutate the earlier private Counter.

**Recommended order:** everyday calculations, then powers and roots.
Those groups can be a useful stopping point; v1 alone already demonstrates
the functional interface. Scientific and trigonometric functions are a
**separate numerical-accuracy project**, not an automatic continuation or
delivery commitment because they appear in this list. Undertake them only
for a demonstrated user or demonstration need, with accuracy, rounding,
domain errors and angle units specified and tested. Round needs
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
