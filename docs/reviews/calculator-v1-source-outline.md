# Pocket: source-outline status and current API

**Current direction:** [v1 named-value API and possible v2 functions](pocket-api-v1-v2.md).
Use that document for the public interface: Set individually or collectively,
Get, five arithmetic functions and Display.

**Implementation design for review:**
[v1 native execution contract](pocket-v1-execution-contract.md). This fixes
the proposed native boundary and acceptance criteria, not compiler support.

**Current v1 usage example:** open **pocket_v1_named_values** in the IDE's
**Open File Catalog**, or read the
[CLOOMC source](../../simulator/cloomc/pocket_v1_named_values.cloomc).
It demonstrates the named-value API with explicit ownership, expected results
and failure boundaries. It assumes intended compiler support and is not
executable or saved to the LUMP library.

**Historical outline below:** the catalog's Pocket.cloomc still contains the
earlier unimplemented keyboard/private-stack design. It has not been rewritten
or compiled to implement the current API. Its Set/Get exclusion is superseded;
source availability is not a claim of working support.

**Consolidated design:** [Pocket v1 design for review](pocket-v1-design.md)
now resolves entry capacity, formatting, state transitions, arithmetic algorithms,
statuses and compiler prerequisites. This page is the short source-outline guide.

**Decision:** Pocket owns its private registers; user pet names remain possible
in a compiler source interface that resolves names at the caller and passes
values. These are complementary layers. The former runtime by-reference
PetName/Set/Get outline remains superseded, not the use of user pet names.

**Status: source outline, not executable code.** Open **Open File Catalog**,
search **Pocket**, and choose **Editable source · Pocket**. The source is
`simulator/cloomc/Pocket.cloomc`. No Pocket binary has been compiled or saved,
so it is not an entry in **Open saved LUMP**.

## Ownership and scope

One Pocket abstraction owns X/Y/Z/T, entry state and an integer counter in its
explicitly prepared CR5 heap reservation. These are internal pet-named variables,
not public registers the caller can address through Set/Get.

The compiler must enforce source visibility and localize private heap accesses.
The source facade and numeric value calling convention have a proposed design
in the consolidated contract; this outline does not claim those features work or permit the
facade to bypass private state access.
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
| X, Y, Z, T | Decimal10 | canonical tagged/check-protected zero |
| Entry | bounded DigitBuffer | empty |
| Entering | Bool | false |
| LiftOnEntry | Bool | true |
| Count | U32 | zero |

The source's `private tuples`, Decimal10, DigitBuffer and Text are intended
language/type support, not claims about the current compiler. Decimal10
selects a fixed ten-significant-digit decimal representation in two words:
three type bits, five check bits and 56 payload bits. See
[R1 typed values](r1-typed-values.md) for packing, CRC-5, types, Escape and limits.
Other two-word types may mean strings or other data; width alone is not a type.
The numeric storage is 32 bytes for X/Y/Z/T; the consolidated design specifies
entry/scratch capacities. Concrete offsets and the full emitted reservation
still require compiler layout and spill verification.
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

The next-stage [native validation and value boundary design](pocket-native-value-boundary.md)
defines a proposed register convention, existing Hard Fault lowering route,
normal status codes and a multi-String Display result. It remains a review
design, not implemented compiler support.

Pocket is **stateful**, not a pure value service. The local Decimal10 arithmetic
algorithms are unimplemented. Ellipses deliberately mark missing bodies; they
are not executable methods and no numeric operator is presented as an algorithm.

V1 keeps one abstraction rather than adding an unreviewed Arithmetic service
or helper dependency. Arithmetic implementation belongs inside Pocket; its
constants belong in immutable artifact material, not mutable application state.
There is no host Math fallback or compiler-provided decimal arithmetic claim.

The precision is fixed at ten significant decimal digits. R1 assigns three
type bits, five check bits and 56 payload bits. The isolated reference codec
validates packing and CRC-5 but does not execute inside the Church Machine.
The check detects every single-bit error but misses 35 of 2,016 double-bit
patterns. Escape preserves unknown meanings without interpreting them.
The consolidated design specifies entry/display capacity and return conventions;
native validation/fault branches and arithmetic remain implementation prerequisites.
DR1 is zero on success.
Detected check/type/encoding failures must enter native Hard Fault with
no correction, retry or ordinary status fallback. Round-to-nearest ties-to-even
and nonzero DR1 with unchanged state on division-by-zero/overflow/underflow
are specified with exact Pocket-local statuses in the consolidated design.
Do not silently adopt JavaScript Number semantics or promise HP35 conformance.

Expected input/numeric service errors are detected in scratch before changing
registers or entry state. That does not make the eventual multiword write
atomic: a hardware fault or interruption can leave a partial commit. Existing
capability faults remain faults; no rollback, repair or recovery is promised.

## Not changed

No compiler, arithmetic engine, UI, saved library, standalone heap.counter
revision, Namespace, binding, initialization, simulator or hardware execution.
