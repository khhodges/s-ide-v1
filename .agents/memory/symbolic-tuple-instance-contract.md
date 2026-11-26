---
name: Symbolic tuple instance contract
description: Approved extension for source-defined scalar tuples with explicit per-instance destination reservations.
---

The owner approved extending Thread layouts with explicit local-instance reservations for IDE-authored tuples.

Use the declared abstraction names as reservation prefixes (for example `ide.threads.Turn`), not invented `first`/`second` owners. An explicitly named additional instance remains qualified under its abstraction.

Source owns schema and initial values; reviewed Thread layouts own disjoint concrete offsets. Bind an exact saved executable/schema to each named local instance and resolve accesses only in separate private destination-local copies. No contextual CALL changes, runtime name registry, or extra machine authority.

**Why:** A single Thread-wide unqualified tuple-name list cannot distinguish two local instances that both declare Turn. The owner clarified that dot-names avoid the naming conflict and explicitly required abstraction names rather than first/second labels.

**How to apply:** Require explicit binding and reviewed preparation of fresh simulator reservations. Initialize once; reject stale or mismatched contexts rather than resetting or repairing them. Keep saved artifacts, drafts, boot installation and hardware unchanged.

The separately approved native root-Amoeba startup interface does not authorize
automatic initialization of IDE local instances. Preserve that existing native
startup behavior without emitting two authoritative tuple contracts for one
source or silently adopting its Thread-wide reservations for a local instance.

**Why:** Native root startup and explicit IDE instance preparation have different
initialization and destination-review boundaries.

**How to apply:** Keep each source on its explicit contract path; ordinary
local-instance artifacts remain unresolved until their exact destination is
reviewed. Compatibility must not introduce guessed offsets or reset heap values.
