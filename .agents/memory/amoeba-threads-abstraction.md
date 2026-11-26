---
name: Amoeba threads abstraction
description: Owner's review direction for hiding worker configuration behind threads.runNext.
---

During the 2026-11-26 interface review, the owner specified that Amoeba only needs to connect to one abstraction called `threads`, abstracting workers of any number, through a method such as `runNext`. The owner also clarified that Amoeba can loop over other things, including another Namespace.

**Why:** The saved fixed ThreadA/B/C dependencies expose worker implementation details and constrain Amoeba to a particular application configuration.

The owner subsequently specified that giving another Namespace its turn is a programming task using existing `SWITCH`, and requested a recast of Amoeba around this design.

The owner requires the recast to remain the existing `ide.Amoeba` abstraction as a later saved version, replacing its current version rather than introducing a differently named abstraction.

**Why:** The owner explicitly corrected the separate-candidate framing: “not create a new name, just a later version.”

**How to apply:** Preserve `ide.Amoeba` as the canonical name and preserve older immutable history through the normal revision-save path. Do not invent a parallel dispatcher abstraction. Distinguish advancing the saved abstraction from adopting that revision into an already prepared image or activating hardware.

**How to apply:** Use a composable Amoeba loop rather than making Amoeba the worker registry or binding it to three specific workers. Keep worker configuration behind `threads`, and use existing `SWITCH` for Namespace handoff rather than proposing new machine mechanisms. Exact Thread-manager ABI and instance-store binding still need implementation decisions. The later-version instruction supersedes the earlier candidate-only framing for the saved abstraction; it does not authorize image activation, ISA changes, installation, or hardware operations.

For the initial isolated cooperative-ring profile, use a single local controller
with compile-time instance-name binding and separately reserved private list and
cursor objects. Treat it as a provisioned profile, not delivery of general
Amoeba named-instance initialization or Retrieve/Save.

**Why:** Native scheduling can be qualified without reserving an unowned caller
heap area or claiming an operational initializer that has not been implemented.
The authorized evidence uses disposable initialized Threads; it does not
authorize replacing saved Amoeba or adopting a Namespace image.

**How to apply:** Preserve this distinction when integrating the service:
explicit initialization and adoption need their own review. Do not turn fixture
provisioning into a production fallback or grant workers the private state.

## Simplification requested during capability review

The owner rejected the controller/state/separate-list design as too complex:
“instead CR6 shhould be a lst of threads using thread tuples.”

**Why:** The separate provisioning objects expose more scheduling machinery than
the owner wants for this abstraction.

**How to apply:** Review a CR6 C-list-based Thread-tuple design with the owner
before further implementation. This supersedes treating the provisioned
four-capability profile as the desired final design. Tuple contents, cursor
placement and yield behavior still require agreement; do not infer them.

The owner clarified that `Turn` is a tuple returning a number: an index into
CR6's C-list, whose selected entry holds the Thread GT. The CR6 reference was
explicitly confirmed.

**Why:** This is the owner's simpler selection model, replacing the proposed
separate TurnState/TurnList framing.

**How to apply:** Keep numeric selection distinct from the selected capability.
Use the advancement decision below; do not assume the empty-list convention.

The owner approved advancing `Turn` to the next Thread entry, wrapping after the
last, before executing CHANGE to the selected Thread.

**Why:** The next selection is recorded before the scheduling continuation is suspended.

**How to apply:** Select using the current index, publish its wrapped successor,
then CHANGE. The empty-list convention remains a separate review decision.

The owner confirmed that workers explicitly CHANGE back to the Thread running
Amoeba. The suspended runNext then resumes and RETURNs to Amoeba.

**Why:** Cooperative Thread handoff must be explicit; worker RETURN does not
switch Threads.

**How to apply:** Retain that return behavior in the simplified design. The
provisioning of each worker's return GT still needs agreement.

The owner approved storing each worker's return Thread GT in that worker's own
C-list.

**Why:** The worker can explicitly load its return authority and CHANGE back
without a separate controller capability in the threads service.

**How to apply:** Use the worker's own C-list for the return GT; do not reintroduce
the previous service-level controller binding/check as an assumed requirement.

The owner approved `Turn` as a named data tuple owned by the threads instance,
retaining its numeric index between calls rather than using a separate TurnState
object.

**Why:** Selection state belongs in the tuple model instead of an additional
provisioning object.

**How to apply:** Use explicitly allocated instance tuple storage, never an
unreserved caller-memory scratch word. Exact tuple access and layout remain to
be specified before implementation.

The owner approved a worker list fixed when the instance is built: consecutive
Thread GT rows with build-known first/last worker indices, excluding SELF and
other capabilities.

**Why:** Build-known bounds permit wrapping without a separate TurnListData
capability or runtime list-header read.

**How to apply:** Keep runtime list mutation outside this initial design.
Do not confuse build-time configuration of an instance with authorization to
replace saved artifacts or adopt an image.

The owner approved immediate successful return (`DR1 = 0`) for an empty worker
list, without CHANGE.

**Why:** Amoeba must be able to continue its other work when no workers are configured.

**How to apply:** Keep this no-work case distinct from malformed state or invalid
Thread authority; neither is permission to skip a runtime fault.
