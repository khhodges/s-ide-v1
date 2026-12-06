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

The owner narrowed the calculator direction to one simple v1 abstraction for
everyday needs, rather than separate SlideRule and Pocket implementations.
In Set(name, value), name is a user pet name, not a fixed Calculator-owned
X/Y/Z/T field. Many caller/stack levels can share the Calculator abstraction
while remaining responsible for their own variables in the Thread's CR5 heap.

**Why:** The owner rejected unnecessary complexity, proposed Set(name, value)
instead of keys and ENTER, then explicitly corrected the fixed-register
interpretation. HP35 is reference material, not a required RPN storage model.

**How to apply:** Separate shared calculator code from caller-owned named data.
Specify explicit caller/frame bindings and storage lifetime; do not invent
automatic CR5 switching, global mutable registers, a runtime name registry,
or same-Thread security isolation. Numeric representation remains a design
question, not an approved decimal implementation.
