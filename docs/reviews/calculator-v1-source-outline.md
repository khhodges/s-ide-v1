# Pocket v1: private-state CLOOMC outline

**Decision:** The owner selected Pocket-owned private registers instead of
caller-owned named variables. This supersedes the earlier Calculator outline
and its Set/Get and by-reference PetName interface.

**Status: source outline, not executable code.** Open **Open File Catalog**,
search **Pocket**, and choose **Editable source · Pocket**. The source is
`simulator/cloomc/Pocket.cloomc`. No Pocket binary has been compiled or saved,
so it is not an entry in **Open saved LUMP**.

## Ownership and scope

One Pocket abstraction owns X/Y/Z/T, entry state and an integer counter in its
explicitly prepared CR5 heap reservation. These are internal pet-named variables,
not public registers the caller can address through Set/Get.

The compiler must enforce source visibility and localize private heap accesses.
No PetName parameter, runtime name lookup, caller-offset validation status or
forwarded frame-identity mechanism is required by this interface.

V1 selects one Pocket instance per prepared Thread session. Preparation
initializes its state once; opening, inspecting, calling, or continuing it must
not initialize it again. The session owns its lifetime. Teardown/reuse needs
the normal reviewed Thread lifecycle and is not implemented by this outline.

Code in the same Thread still shares CR5 authority. Private source names and
keys do not prevent hostile same-Thread memory access. Stronger separation
would require separately qualified Thread confinement, not a source modifier.
CALL/RETURN does not switch CR5. Calls on the instance must be serialized;
re-entrant independent stacks and concurrent multiword updates are not promised.

## Internal state

| Private field | Intended type | Fresh-session value |
|---|---|---|
| X, Y, Z, T | Number | zero |
| Entry | bounded DigitBuffer | empty |
| Entering | Bool | false |
| LiftOnEntry | Bool | true |
| Count | U32 | zero |

The source's `private tuples`, Number, DigitBuffer and Text are intended
language/type support, not claims about the current compiler.
No concrete sizes or offsets can be certified before their layouts are defined.
There are no independently resident application DATA objects or per-field RW GTs.

## Public interface and transitions

The defined key set is digits 0–9, decimal point, ENTER, +, −, ×, ÷, CHS,
CLx, CLR, swap and roll-down, plus read-only Display and explicit Counter Advance.
STO/RCL, EEX and scientific functions are outside this v1.

- **Digit / DecimalPoint:** start or extend Entry. Starting entry lifts the stack
  only when LiftOnEntry is true. A digit outside 0–9 or entry capacity failure
  is a service error before any state change; a repeated point is a no-op.
- **Enter:** convert the entry if present, then lift the stack while retaining X.
  Suppress stack lift for the next new entry.
- **Add / Subtract / Multiply / Divide:** compute from Y and the current X
  value (parsing Entry into scratch if active). On success replace X with the
  result, move old Z to Y and old T to Z, retain T, clear/end entry and enable
  next-entry lift. Arithmetic and input checks precede the commit.
- **ChangeSign:** toggle entry sign during entry; otherwise change X's sign.
  Do not move the stack.
- **ClearEntry:** clear X/Entry and end entry, preserving Y/Z/T; suppress the
  next-entry lift.
- **ClearAll:** clear X/Y/Z/T and entry state; enable next-entry lift.
- **Swap / RollDown:** convert any entry before the indicated register movement,
  end entry and enable next-entry lift.
- **Display:** return entry text while entering; otherwise return a formatted
  view of X. It neither maintains a second display value nor mutates state.
- **Advance:** increment private U32 Count and return it, independently of
  calculator keys and stack state. At U32 maximum return overflow without
  modification. All other methods, including ClearAll, leave Count unchanged;
  a new explicitly prepared session initializes it.

Expected review sequence: digits 1, 2, ENTER, digit 3, Add, Display produces 15,
with Y/Z/T zero. This is a proposed acceptance expectation, not an execution result.
Inspection must not change any field; Advance changes only Count.

## Arithmetic and failure boundary

Pocket is **stateful**, not a pure value service. The local Number arithmetic
algorithms are unimplemented. Ellipses deliberately mark missing bodies; they
are not executable methods and no numeric operator is presented as an algorithm.

V1 keeps one abstraction rather than adding an unreviewed Arithmetic service
or helper dependency. Arithmetic implementation belongs inside Pocket; its
constants belong in immutable artifact material, not mutable application state.
There is no host Math fallback or compiler-provided decimal arithmetic claim.

Before lowering, define one decimal precision, exponent/range, encoding,
rounding and underflow policy, entry/display capacity and return convention.
Specify exact nonzero DR1 service statuses for invalid input, division by zero,
numeric overflow and any defined underflow failure. DR1 is zero on success.
Do not silently adopt JavaScript Number semantics or promise HP35 conformance.

Expected input/numeric service errors are detected in scratch before changing
registers or entry state. That does not make the eventual multiword write
atomic: a hardware fault or interruption can leave a partial commit. Existing
capability faults remain faults; no rollback, repair or recovery is promised.

## Not changed

No compiler, arithmetic engine, UI, saved library, standalone heap.counter
revision, Namespace, binding, initialization, simulator or hardware execution.
