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

For the first heap-first implementation design, choose the Thread as the
confinement unit. Cooperating named instances inside one Thread share a trust
domain; their disjoint reservations are placement, not adversarial isolation.
Mutually distrusting components need separately qualified Thread contexts,
not an invented instance boundary or a per-instance resident data GT.

**Why:** The owner's second review recommended this bounded direction and the
owner then requested a final choice and implementation details. The selected
design accepts the lack of established same-Thread instance confinement rather
than requiring new CALL/RETURN or RTL behavior.

**How to apply:** Use the final Thread-confinement design for the first
diagnostic redesign. Keep portable originals and localized derivatives distinct.
Treat output observation as a separately bound effect; do not turn old UART
status-polling code into a supposedly working W-only device path by deleting R.
This design choice is not implementation, hardware-operation authorization, or
proof that data cannot be exported through other explicitly granted authority.
