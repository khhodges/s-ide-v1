# Calculator v1: CLOOMC source outline

**Status: source outline only.** This follows the owner's request to outline the
first version while assuming compiler support is intended. It is not a
successfully compiled abstraction, saved LUMP or execution result.

Open **Open File Catalog**, search **Calculator**, and select
**Editable source · Calculator**. The source is
`simulator/cloomc/Calculator.cloomc`. It is intentionally not listed in
**Open saved LUMP**: no binary was created.

## One abstraction, caller-owned data

`Calculator` contains shared behavior, no fixed X/Y/Z/T variables, display
buffer, implicit stack, persistent scratch or global register set.

Each `PetName` parameter represents a binding supplied by the caller to its own
declared variable. `heap[name]` is proposed source notation for accessing that
binding through the actual Thread CR5 heap. It is not a global runtime name
registry, arbitrary address or newly granted authority.

Bindings must retain their owning context when passed through Calculator calls;
they must not be rebound against Calculator's frame. Different live caller
frames can use the same local spelling without naming the same cell. A caller
may explicitly pass the same binding when sharing is intended.

Callers own reservations, initialization and lifetime. Calculator does not
allocate missing variables, initialize state on entry, or retain bindings after
return. Access to an expired binding must be rejected before it can affect a
reused cell. The precise compiler representation and validation of those
bindings are required language-support work, not behavior already established.

Normal CALL/RETURN does not switch CR5. All cooperating calls inside the same
Thread share its heap trust domain; frame/variable distinctions do not establish
adversarial isolation.

## Minimal method set

| Method | Effect |
|---|---|
| `Set(name, value)` | Write a validated number to the caller-bound variable. |
| `Get(name)` | Return the variable's value without changing it. |
| `Add(destination, left, right)` | Write left + right to destination. |
| `Subtract(destination, left, right)` | Write left − right to destination. |
| `Multiply(destination, left, right)` | Write left × right to destination. |
| `Divide(destination, left, right)` | Write checked, rounded left ÷ right to destination. |
| `Negate(name)` | Change the sign of the named variable in place. |
| `Advance(name)` | Explicit Counter feature: add one and return the updated value. |

Arithmetic reads its operands completely before writing. Destination may be the
same binding as either input. Otherwise inputs remain unchanged. No automatic
stack movement, hidden counting, calculator-global selection or helper call
occurs. Advance uses the same simple increment behavior as the reviewed Counter,
but proposes Number arithmetic rather than claiming its U32 implementation has
already been generalized.

## Intended compiler support, not implemented here

- Typed caller bindings (`PetName`), checked decimal values (`Number`), and
  binding-preserving `heap[name]` accesses.
- Per-invocation temporaries and validation of readable/writable bindings.
- One defined decimal precision, representation, exponent/range and rounding
  rule. None is silently selected by this outline.
- A defined multiword argument/result convention where needed. Number is not
  assumed to fit in one 32-bit data register.
- DR1 zero on normal completion, defined nonzero service statuses on invalid
  bindings or numeric failures, and no destination write on those failures.
  Exact status codes and numeric rules remain to be specified before lowering.
- Existing capability faults remain the machine's fault behavior. The outline
  does not promise recovery from hardware faults, transactional rollback after
  interruption, or same-Thread concurrent access safety.

This is an explicit outline of the intended source-language contract. A parser
accepting its text would not establish that these semantics were implemented.
No host calculator, JavaScript Math fallback, new external service, ISA change,
compiler extension, binary publication, binding or execution is included.
