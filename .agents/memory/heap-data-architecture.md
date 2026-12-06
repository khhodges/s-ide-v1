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
