---
name: Heap-first application data
description: Ordinary application data belongs in the CR5 Heap, not independent resident RW data objects.
---

The owner states that Lambda Calculus is purely functional and the Church
Machine all the way down should not encourage resident data. The Heap accessed
through CR5 is the place for ordinary application data, not independent Golden
Tokens with R/W permissions for separate data objects.

**Why:** The owner rejected adding ordinary resident RAM data members to the
Namespace merely to reproduce a diagnostic's standalone progress counter.
That diagnostic shortcut must not define the architecture.

**How to apply:** Review application state against its heap and instance
ownership before proposing storage or binding extensions. Do not turn a
missing standalone DATA path into a feature requirement. Cross-Thread state
access needs an explicitly reviewed abstraction, not an assumed shared CR5
heap or an invented per-value RW GT. A heap-based source/contract revision
is a new artifact, not proof that a previously frozen artifact was unchanged.
This principle does not itself authorize code changes, I/O rebinding, removal
of existing capabilities, hardware operations, or claims of completed
functional or portability qualification.

Distinguish explicit state-transition specifications from private mutable
representations. A caller-carried value, an encapsulated heap cell, and newly
allocated immutable heap values are different designs; an example must choose
which it specifies and what that example can establish.

**Why:** The owner's review identified that the proposal's driver-carried
counter did not exercise the heap ownership promised by its title. Private
heap state is an encapsulation argument, not by itself a claim of purity.

**How to apply:** State representation and ownership explicitly in paper
examples. Do not label encapsulated mutation pure, or treat a value-passing
example as evidence of heap isolation. Shared-service ownership and new machine
authority remain unapproved.

The original first-experiment framing was superseded when the owner adopted
the final direction project-wide. The standing policy now lives in
[project instructions](../../replit.md#standing-vstvts-data-and-confinement-direction);
the implementation specification is the
[final design](../../docs/reviews/heap-first-thread-confinement-design.md).

**Why:** The owner explicitly extended the selected direction to all VST/VTS
design tasks and implementation artifacts on 2026-12-06. Do not retain the
earlier first-test-only scope.

**How to apply:** Consult the standing project policy and final design for new
or revised VST/VTS work. The bounded diagnostic example is not a universal ABI.
Scope adoption does not rewrite historical artifacts or provide operational
authorization.

The owner clarified the Counter naming contract: use `heap.counter`, with
`heap` resolved at runtime to the active Thread's CR5 context.

**Why:** A fixed global Counter/data identity would lose the contextual heap
meaning the owner explicitly requires for the portable abstraction.

**How to apply:** Follow the contextual-name clarification in the final design.
Keep relative-offset preparation separate from runtime CR5 context; do not
infer same-Thread instance selection from this name or claim compiler support
without verifying it.

IDE-delivered portable abstractions must be discoverable by their dot-name
and open in the editor, not only in a separate read-only evidence view.
Distinguish editable source catalog access from an actual saved-library entry
in the **Open saved LUMP** picker; the former does not satisfy the latter.

**Why:** The owner repeatedly tried to open Counter through the normal catalog;
an isolated packaging report did not meet that practical IDE-review need.
The owner then used Open saved LUMP and still could not find it.

**How to apply:** Preserve immutable packaging evidence separately from editable
source access. Verify the actual requested picker and editor opening before
describing an abstraction as available there. Library-only saving does not
authorize Namespace assignment, binding, installation or execution.

Keep the current Counter limited to its requested heap increment and return
behavior. Do not add helper dependencies or unreviewed future examples.

**Why:** The owner explicitly rejected the missing diagnostic helper as
unnecessary complication and instructed removal of unreviewed example material,
not expansion into possible future tests.

**How to apply:** Change the current source and saved revision together; retain
immutable history as clearly historical. Do not broaden the implementation or
add speculative options without review.

The owner selected Pocket-owned private registers, then explicitly confirmed
combining those hidden registers with a user-pet-name source interface. These
are complementary layers, not mutually exclusive calculator designs.

**Why:** The owner asked why hidden X/Y/Z/T could not coexist with user pet
names and confirmed the explanation that names are resolved at the caller,
input values are passed to Pocket and returned results are stored by the caller.
The earlier forced choice between names and hidden registers was too restrictive.
The owner subsequently challenged the removal of `Set(name, value)` as input:
retain that source-level requirement alongside hidden calculator registers.
Removing runtime name lookup does not authorize removing the named input interface.

**How to apply:** Keep one simple everyday calculator abstraction. Resolve
user pet names at the call site, not through runtime PetName lookup or passed
heap references. Pocket's private CR5 state remains an implementation detail
within an explicit Thread reservation/session lifetime. Source privacy is not
same-Thread machine isolation; CALL does not switch CR5. Numeric representation,
value ABI and lowering remain design work, not proven compiler/runtime support.
Do not treat the fourteen-key-method outline as authority to drop the owner's
named value input. Its precise lowering must be reconciled in the design rather
than replaced with a keyboard-only interface.

The owner's subsequent direction is a simplified functional named-value API:
Set individually or collectively, Get, Add/Subtract/Multiply/Divide/Negate,
and Display. V2 functions are possibilities, not approved implementation scope.
The earlier keyboard-driven public interface is superseded; hidden registers
must not determine what the user can express.

**Why:** The owner requested the API first after the design incorrectly removed
Set(name, value), then requested documentation showing v1 and v2.

**How to apply:** Keep arithmetic value-in/value-out and names caller-resolved.
Reconcile lowering before implementation; do not automatically inherit the old
key-method state machine or claim source/compiler support already exists.

The owner approved the latest Pocket native execution design, including all
six review clarifications, on 2026-12-07.

**Why:** After reviewing the clarified contract, the owner instructed proceeding
with that latest design. Do not reopen the earlier keyboard-only direction or
mistake adoption of the design for working calculator or hardware evidence.

**How to apply:** Use the approved
[execution contract](../../docs/reviews/pocket-v1-execution-contract.md) as the
implementation baseline. Its resource ceilings are planning limits, not measured
fit; maintain the separate implementation, saved-artifact and physical-operation
approval/evidence boundaries.

The owner requested a fixed ten-significant-digit decimal representation with
type and error protection sharing the eight spare bits of two words, and Hard
Fault on detected corruption. Two words may have other meanings, such as strings.
For R1 the owner selected eight types: three type bits plus five error-detection
bits, leaving 56 payload bits. The owner subsequently approved proceeding with
the proposed format, including Escape, as a bounded specification/outline and
isolated reference-codec step, not live calculator or hardware integration.
The owner also requires binary and A–Z typewriter keys among the R1 types.
An Escape type is also required for meanings not yet defined; its detailed
extension encoding remains open.
Do not assume a key encoding, binary numeric interpretation, or fill the
remaining type slots without review.

**Why:** The owner corrected the premature all-eight-bits ECC assumption,
required agreement on the split first, and then selected eight types with
five error-detection bits as sufficient for R1. The owner explicitly requested
an escape type to accommodate something as yet unknown.

**How to apply:** Use the agreed 3+5 allocation in subsequent R1 design work;
keep reference-codec evidence separate from native validation, compiler
lowering and calculator execution. Include the type bits in the protected data.
Do not claim five
check bits provide SECDED across a 64-bit value or detect all double-bit errors.
Reject detected corruption without correction/retry; disclose finite
coverage and distinguish it from authentication. Isolated codec or native
simulator evidence must not be presented as public compiler acceptance,
calculator execution or physical FPGA qualification. No ISA or FPGA change
is authorized.
