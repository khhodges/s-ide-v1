---
name: Amoeba threads abstraction
description: Owner-approved tuple-based Thread turns, explicit yielding, and Amoeba identity boundaries.
---

## Amoeba composition and identity

The owner specified that Amoeba connects to one abstraction named `threads`,
hiding any worker count behind `runNext`. Amoeba can loop over other work,
including giving another Namespace its turn using existing SWITCH.

Any Amoeba recast must remain `ide.Amoeba` as a later saved revision, not a
parallel abstraction with a different name.

**Why:** Fixed ThreadA/B/C dependencies expose application configuration. The
owner explicitly corrected the separate-name proposal: “not create a new name,
just a later version.”

**How to apply:** Keep worker configuration behind threads and preserve immutable
Amoeba history when an authorized save occurs. A saved revision is not approval
to adopt it into a prepared image, activate hardware or change ISA/RTL.

## Simplified Thread-tuple design

During the capability-by-capability review on 2026-11-26, the owner rejected the
four-binding controller/state/separate-list design as too complex. Their
replacement direction was: “instead CR6 shhould be a lst of threads using thread
tuples.” They explicitly confirmed CR6 means its C-list.

The owner approved these rules:

- Worker GTs occupy consecutive build-fixed rows of the service's own C-list;
  SELF and other capabilities are outside the worker range.
- `Turn` is an instance-owned named data tuple returning a numeric C-list index,
  not a GT and not a separate TurnState object.
- Select using the current Turn, publish its wrapped successor, then CHANGE.
- Each worker explicitly CHANGEs back to the Thread running Amoeba, using a
  return Thread GT in the worker's own C-list. The suspended runNext resumes and
  RETURNs to Amoeba; worker RETURN does not switch Threads.
- An empty worker list immediately returns success, DR1 = 0, without CHANGE.
- The service does not need the former controller capability or identity check.

**Why:** The owner wants ordinary tuple-based selection without separate
controller, cursor-object, list-object and header-read provisioning machinery.
Recording the successor before CHANGE preserves the next selection while the
service is suspended.

**How to apply:** Treat this as superseding the earlier four-capability profile.
Reserve actual instance tuple storage explicitly; never borrow an unowned caller
scratch word. Distinct instances on one Thread need distinct tuple allocations.
Keep malformed state and invalid authority as faults, not successful empty work.
Do not add runtime list mutation, implicit preemption or automatic worker return.

## Evidence and adoption boundary

Disposable initialized Thread fixtures qualify native scheduling, not an
operational Mint/Amoeba initializer or general Retrieve/Save service.

**Why:** Initializing test memory is not delivery of production allocation,
binding, save or adoption.

**How to apply:** Keep native source/test changes distinct from saved-artifact
replacement, live Namespace bindings, prepared-image adoption, ISA/RTL changes
and hardware operations. Those require their own authorization and evidence.

IDE usability must be checked with the real trusted leaf hierarchy, not only
privately provisioned execution fixtures.

**Why:** Invented worker capability names passed native fixtures but failed in
the user's IDE because they claimed foreign leaves without trusted definitions.

**How to apply:** Use configured Thread PetNames for IDE-facing source and test
the actual compiler endpoint's ownership gate. Do not weaken leaf ownership
policy to admit test names. Report compilation, destination binding, tuple
initialization and native execution as distinct checks.

The owner requires the tuple-store API to be programmable in the IDE using
symbolic names, rather than requiring external helper scripts or numeric heap
offsets.

**Why:** The Turn review exposed that a named profile outside the IDE still
leaves the actual program using raw heap access.

**How to apply:** Treat IDE-authored symbolic tuples as the product requirement.
On 2026-11-26 the owner explicitly directed “Fix the compiler then the source”
after reviewing `tuples { Turn: U32 = 1; }` and named DREAD/DWRITE access.
That authorizes the compiler/source conversion, not guessed destination
reservations, implicit initialization, ISA changes or replacement of saved designs.
Keep the broader reviewed Thread-instance preparation workflow distinct from
successful compilation of portable source.

## Approved Thread-self tuple notation

The owner agreed on 2026-11-26 to `thread.self.Turn` in named DREAD/DWRITE
operands. `thread.self` selects the originating Thread's tuple environment,
not the currently executing abstraction's SELF. Its root Amoeba owns setup and
initializes new tuple state once; ordinary accesses do not reset it.

**Why:** The owner proposed this notation after reviewing Amoeba-owned setup
and explicitly accepted the distinction between Thread identity and executable
SELF, including the consequence that this denotes one Turn per Thread.

**How to apply:** Resolve the symbolic reference against that Thread's tuple
environment while retaining normal CR5 authority checks. Multiple independent
instances on one Thread require explicit instance qualification; its precise
syntax remains undecided. This design agreement does not by itself certify
runtime provisioning or authorize saved-design replacement or hardware changes.

Thread tuple initialization belongs to fresh native Amoeba root execution,
not host writes during compile or ordinary request handling. Existing Threads
resume their saved continuation; do not restart the root to resolve a tuple.

**Why:** The owner assigned setup to each Thread's root Amoeba, while repeated
calls must retain Turn. Host-seeded fixtures alone previously obscured the
missing operational setup.

**How to apply:** Keep protected fresh-Thread priming, native tuple initialization
and later reads/writes distinct. Compile against the selected approved layout,
without approving drafts, aliasing unlike tuple names or changing runtime
values. Preserve existing actor tuples when adding a controller's Turn.
