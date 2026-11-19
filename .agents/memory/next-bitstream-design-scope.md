---
name: Next bitstream design scope
description: Approved separate planning view and three-view Switch loop.
---
## Review cadence and scope

Lead the review and correction of the two Namespace builds one item at a time.
Only pursue work that blocks the agreed dual-Namespace build.

**Why:** The owner explicitly requested “1/1 we will review and correct these
builds, you lead - no non blocking side tracks”.

**How to apply:** Present a concrete current-versus-required discrepancy and
its bounded correction; do not expand into unrelated SR completeness, legacy
cleanup, or optional follow-ups. Keep draft corrections distinct from image
activation, synthesis and hardware programming.

Show the two distinct Namespaces vertically, not as side-by-side tabs.

**Why:** The user explicitly requested above/below presentation because the
Namespaces are different, not interchangeable views of the same table.

**How to apply:** Keep each Namespace's named section and membership visible
independently in the next-build planning workspace.

The Glass must size each item proportionally to its actual memory allocation.

**Why:** The user explicitly required each item to be right-sized relative to
memory, not enlarged for visual prominence.

**How to apply:** Use one common word scale for allocations and unallocated
space; keep unknown sizes explicit rather than assigning decorative sizes.

Use the agreed target-build preview as the next-build default; keep saved-layout
inspection separate.

**Why:** The user explicitly approved replacing the misleading older-snapshot
preview, including its legacy Mint/MMIO inventory and required-span scaling.

**How to apply:** Use the 128 KiB planning scale, not a claim of hardware
capacity. Target requirements govern membership; verified saved artifacts may
supply size evidence only. Do not silently adopt the saved application table
size or turn unresolved storage into claimed free memory.

MMIO contributes zero RAM words in the target memory plan.

**Why:** The user explicitly corrected the hardware group's “size unresolved”
display: “MMIO have zero size.”

**How to apply:** Show zero RAM cost, not an unknown allocation. This does not
zero device register ranges or capability bounds. Library size discovery must
not require prior Namespace assignment: saved LUMPs can exist independently
of bindings; their verified size does not establish a resolved binding.

For this candidate, Genesis alone issues M authority, exclusively to
SecurityRegulator. Use that mediated path; Namespace ownership and direct
Amoeba M-control are not alternatives.

Genesis is the human configurator using the IDE, not another executable LUMP
or a runtime service to implement. The configurator determines authority
assignments; M-to-SecurityRegulator is the current explicit choice.

**Why:** The user explicitly corrected both the ownership choice and the
mistaken treatment of Genesis as missing software.

**How to apply:** Follow the authoritative issuance rule in
[M-bit I/O object](m-bit-io-object.md). The approved initial executable baseline
is now Amoeba plus SecurityRegulator; do not grant raw M to Amoeba.

The user approved **Amoeba and SecurityRegulator as the two initially resident
executable LUMPs**, available throughout the run. All other executable
dependencies remain initially absent and must load lazily.

**Why:** SecurityRegulator's central role warrants availability from startup,
avoiding a dependency on loading the regulator before privileged operations.
This explicitly supersedes the only-Amoeba residency rule for this candidate,
not the historical single-loader test.

**How to apply:** Include both footprints in the 128 KiB budget, preserve
Genesis-only issuance exclusively to SecurityRegulator, and do not describe
the resulting candidate as an only-Amoeba test. Residency grants no authority.

The user approved a second Image Development view to design the next bitstream with two resident Namespaces and a common memory zone for individual LUMPs, preserving the existing view and working configuration.

The user initially approved creating the two named candidate review drafts as
independent copies of New Layout. They subsequently authorized auditing and
correcting both drafts' settings and slots, not activating them.

**Why:** The immediate request was to open and inspect each Namespace in the IDE.
Identical initial contents were intentional starting points, not evidence that
the proposed service/application separation was implemented.

**How to apply:** Correct draft membership and policies without replacing
historical LUMP bytes or inventing grants. Unresolved implementations and new
Thread continuations must remain explicit. A schema-valid layout is not a
qualified two-Namespace image; compilation, binding and activation remain
distinct from editing the drafts.

The user selected a **separate AppSystem LUMP**, not an application-entry method
in shared Amoeba. AppSystem remains Lazy and must be loaded by Boot-side Amoeba
before the first application Namespace dispatch.

The owner confirmed that ide.AppSystem is intentionally a LUMP still to
implement, not a mistaken name for an existing artifact.

**Why:** Clarifying its missing compilation must not lead to silently removing
the planned component or substituting another LUMP.

**How to apply:** Keep its Lazy design entry. Unknown Lazy/LL sizes do not block
the bitstream layout and must not create a page-level layout warning. The owner
subsequently requested that A/B information show all known slots, LUMP sizes,
and unresolved rows without requiring selection; keep detailed resolution
reasons expandable. Do not assign a guessed size or count it as resident memory. This
layout rule does not establish that the executable application is ready.

The three memory-planning zones sum established sizes from the latest verified
saved compilations, ignoring unknown or unfinished entries for placement.
Unknown entries remain inspectable; they are not assigned guessed sizes.

**Why:** The owner explicitly requested “define what is certain” rather than
block whole zones on unfinished references such as ide.AppSystem.

**How to apply:** Continue placing known entries after unknown ones. A peer
Namespace reference uses the already-counted target table, not an additional
body. Label results as known-layout totals, not full executable readiness;
failed/loading Namespace fetches must still be distinguished from empty data.

Zone selection is the memory-glass navigation model: with no selected zone,
show three proportional zones and the known total with build-order details
below. Selecting a zone shows its member allocations individually and its
details below the zone rows; deselecting restores the three-zone overview.

**Why:** The owner requested zone-level overview and LUMP-by-LUMP inspection
without losing the known-size bitstream layout.

**How to apply:** Keep the same word-address scale and ordered ranges when
expanding a zone. Retain other zones as aggregate context, and never treat
view selection as permission to change saved allocations or build an image.

The opening glass stacks A, B, then **LL LUMPs**, bottom to top. Each Namespace
zone includes its table, Threads and initially resident LUMPs. The third zone
uses known LL runtime requirements, not resident LUMP sizes.

**Why:** The owner corrected “3 is LL lumps not Resident!” and explicitly
approved counting resident LUMPs within A and B on 2026-11-19.

**How to apply:** Include LL planning reservations in the displayed span while
keeping startup-resident totals separate. Unknown LL rows remain visible with
no guessed size. This supersedes the earlier resident-only third-zone model;
it does not authorize saving allocations, activation or hardware changes.

**Why:** The user explicitly selected the separate-LUMP option in the native
services review. This preserves the two initially resident executable identities.

**How to apply:** Treat this as a software-structure decision, not evidence of
implementation, tested startup or approval of additional grants. Native service
qualification remains open.

SecurityRegulator is to be Resident and locally addressable in both Namespaces.
Slot 23 was its earlier reviewed placement, not a fixed slot requirement;
subsequent slot-order review customizes each Namespace independently.

**Why:** The user proposed adding it to both Namespaces to avoid requiring a
SWITCH before AppSystem can invoke the regulator that performs that SWITCH,
then directed the review to continue.

**How to apply:** Preserve SR-only M custody. Local presence is not an invocation
grant; exact private M-control bindings remain separate decisions. Physical
resident replication is settled below; it does not establish runnable code.

The user also confirmed two resident Namespaces for the next FPGA test
candidate, with consequential specification decisions reviewed step by step.

**Why:** Retain the two-Namespace hardware requirement even though the first
native-loading tests exercise one Namespace; avoid an unnecessarily narrow
candidate that requires another build.

**How to apply:** Namespace residency is not executable residency. Keep the
two-LUMP initial executable baseline and separate specification approval from
implementation, vendor-build and physical-operation authorization.

Amoeba keeps switching authority in its C-list. Following the decision to
replicate residents, the two-Namespace loop can use one fixed next-Namespace
row in each local Amoeba copy, bound to that copy's peer.

**Why:** The user first required all NS GTs in the C-list rather than volatile
working-register storage. After choosing replication, they simplified the
next-Namespace reference to one entry; the multiple-GT sharing workaround is
no longer required for this two-Namespace loop.

**How to apply:** Keep Namespace GTs inside Amoeba. Use the same C-list row
convention with different locally bound GTs, then invoke
SecurityRegulator for the privileged operation without receiving raw M.
Keep the authoritative GT copies in the C-list across CALLs. Do not impose
matching Namespace slot numbers as a prerequisite. Each local resident copy
has its own destination-bound C-list. Exact route selection,
bindings and native implementation remain to be verified.

Replicate resident LUMPs in each Namespace. Do not pursue physical resident
sharing or change the ISA to support it. Amoeba and SecurityRegulator remain
the two resident abstraction identities, with separate local copies/bindings.

**Why:** The user explicitly rejected the sharing detour: "This is wasting time
for small gain. The right solution is to replicate resident lumps not change
the ISA." This supersedes the earlier memory-sharing/size-reduction direction.

**How to apply:** Use ordinary CALL/RETURN and destination-local C-lists.
Count each physical resident copy in the memory budget; do not claim sharing
savings or shrink the application reservation on that basis. Keep original
artifacts immutable and qualify the actual local copies before image approval.

The next test candidate targets the second Wukong V3 used for the recent
physical demonstrations.

**Why:** The user selected that board to retain the established board/toolchain
baseline.

**How to apply:** Treat this as target selection only, not permission to alter
its installed image or proof that newer runtime changes are installed.

The user approved the first test inventory: Boot/service holds Amoeba,
CapabilityTest, SelfTest and WukongCallHome; application has a Slot 2 starter
and separate Alice/Mallory Threads. Mint/Cleaner and read-only retirement are
later software test stages, with interface/capacity checks before hardware freeze.

**Why:** Establish native loading and legitimate progress despite deliberately
rejected attacks before expanding lifecycle acceptance.

**How to apply:** Amoeba and SecurityRegulator code start resident; required structures/data
are distinct from executable residency. Inventory approval does not settle
cross-Namespace dispatch, scheduling or fault recovery.

The user approved explicit cross-Namespace Lazy servicing: USER LLR enters
its local Slot 2; that SYSTEM records origin and request, explicitly SWITCHes
to Boot/service Amoeba, then returns through application Slot 2 and CHANGE
to the ready USER.

**Why:** Preserve Namespace-local LLR and fixed Slot-2 SWITCH entry rather
than introducing an implicit global SYSTEM transfer.

**How to apply:** Retain full Namespace/Thread identity and explicit grants.
Approval is for the route, not a completed request ABI, provisioning mechanism,
startup bootstrap, scheduler, fault policy or implementation.

The user approved automatic repeated Mallory attacks in the first containment
test: record each rejection, initialize a fresh authorized Mallory attempt,
and verify Alice's retained protected state and progress between attempts.

**Why:** A single rejection does not demonstrate sustained useful service
through repeated deliberate attacks.

**How to apply:** Do not resume the faulted context or skip its failed
instruction. Bring any required fresh-Thread initialization subset into initial
test scope; general lifecycle work remains separate.

The user selected reuse of Mallory's Thread slot and allocated memory with a
new generation and freshly initialized context for each subsequent attempt.

**Why:** Keep a bounded Thread allocation while making each attempt a distinct
authorized context, rather than resuming the faulted one.

**How to apply:** Retain fault evidence outside the replaced context, advance
the authoritative Thread generation through authorized software/SecurityRegulator
(never automatically in hardware), initialize an approved template, and issue
the scheduler a newly authorized GT. Old GTs stay stale; generation exhaustion
stops rather than wraps. Preserve Alice's Thread and protected state and verify
her progress before the next dispatch. Exact initialization ABI, grants and
pending-request invalidation still require implementation and evidence.

The user approved a provisional aggregate memory target of 128 KiB for
resident allocations plus 16 KiB isolated incoming-LUMP staging, at the
retained 25 MHz functional-test target.

**Why:** Accommodate both resident Namespaces and the agreed test workloads
without treating the earlier 64 KiB demonstration as a capacity requirement.

**How to apply:** This is not a fixed 64 KiB partition per Namespace, measured
resource fit, or approval to implement SD/Ethernet. Verify exact allocation,
overhead, staging limits and new timing/resource results before freezing.

The user approved the candidate's acceptance gates, including 100 rejected
Mallory attempts and a read-back-verified Alice update after every rejection.

**Why:** Define measurable bounded containment rather than infer success from
one fault, a console PASS or successful byte transfer alone.

**How to apply:** Keep generation/counter headroom without wrap, never
reinitialize Alice, and distinguish local, vendor and physical evidence.
The count is a functional target, not MTBF or full W7 closure.

The user selected maintained RTL as the next candidate's source base, with
explicit reconciliation against the retained successful Amoeba snapshot.

**Why:** Preserve newer maintained fixes rather than treating an older passing
snapshot as the complete future platform.

**How to apply:** Keep historical evidence immutable and freeze a new manifest
after reconciliation. Source selection does not authorize implementation,
vendor builds, saved-image replacement or physical operations.

The user confirmed that this candidate preserves Boot.Thread's saved
continuation on fault entry, not a fresh offset-zero handler.

**Why:** Maintained RTL and the later recovery direction preserve Boot's
service continuation; older fresh-handler wording must not reintroduce a
separate handler selector.

**How to apply:** Distinguish Boot's valid continuation from Mallory's faulted
context, which remains non-resumable evidence. Verify fault processing with
outstanding service work and retain catastrophic Boot-entry failure behavior.

The user approved combined stopped installation: replace both Namespaces with
one complete 128 KiB allocation-area image, initialize the separate staging
area, verify received RAM and require a separate authorized START.

**Why:** Keep the first test platform's installation mechanism bounded;
independent Namespace replacement introduces additional state/reference rules.

**How to apply:** Installation starts a new test run and replaces volatile
state, including Alice's value. Never use it as ordinary attack recovery.
Partial/invalid installs remain stopped; no rollback promise or new sender-
authentication claim. Physical installation still requires separate approval.

The user authorized the first isolated memory/admission code and local-test
stage, with a stop for review before later integration.

**Why:** Begin bounded engineering after the candidate decisions rather than
treat every internal implementation detail as a separate approval question.

**How to apply:** Preserve historical profiles and evidence. Do not extend
this approval to vendor builds, board operations, saved-artifact changes,
Namespace-aware scheduling or fresh-Mallory integration. Report core-facing
foundation evidence separately from a runnable core/top demonstration.

The user subsequently authorized isolated maintained-core/trusted-Boot
integration, including BOUNDS for otherwise-admitted misaligned/out-of-range
ordinary RAM accesses, truthful acceptance, and retained Boot continuation.

The user selected **one LUMP transfer at a time** for this first bitstream.
This serializes delivery, not Namespace residency or runnable Thread execution.

**Why:** The user chose the simpler first-bitstream path after clarification
that both Namespaces remain resident and runnable Threads can still take turns.

**How to apply:** Do not implement concurrent staging transfers for this
candidate. Retain each request's originating identity across Namespace switches;
a slot number alone is not a globally unique destination.

Qualified candidate delivery uses a separately identified wire profile rather
than redefining legacy slot-addressed messages. Its record table must be frozen
with the host delivery inputs and installation epoch.

**Why:** Two resident Namespaces may use identical target slots; interpreting
legacy slot messages as global record identifiers could silently misroute bytes.

**How to apply:** Keep old receiver profiles unchanged. Require a fresh,
non-reused epoch when replacing the provisioned table; cancellation must not
reuse transaction identifiers within an epoch.

Entering maintenance cancels runtime delivery before an installation BEGIN;
it does not independently reset the executing CPU or the UART transmitter.

**Why:** Installer and runtime traffic must not compete for staging or serial
ownership. A packet arbiter that retains a cancelled producer can otherwise
block every later installer reply.

**How to apply:** Release abandoned packet ownership while allowing an already
transmitting byte to finish. Host delivery must resynchronize truncated
requests; leaving maintenance alone must not reset the transaction counter.

Device rejection that depends on write data must inspect the original issuing
engine payload, not the data bus after the fault-stash mux.

**Why:** Native MMIO integration exposed a real combinational cycle from
device rejection through fault-code selection and stash data back to rejection.
RTLIL conversion catches this even when simulation guards appear mutually
exclusive. Capturing fault identity must likewise avoid using post-SWITCH Boot
identity or creating a same-cycle cancellation/admission feedback loop.

**How to apply:** Keep the recovery and original device operands distinct and
sample terminating Namespace/Thread at the original fault edge. Recheck
elaboration whenever MMIO validation or fault routing changes.

A larger RAM fabric does not establish that every capability restoration path
accepts high-bank objects. Test saved home capabilities and Namespace switching
as well as direct program reads/writes.

**Why:** Native cross-root integration found private SWITCH and startup
activation resolvers still using the smaller profile after basic high-bank
execution already passed.

**How to apply:** Exercise high-bank capabilities in initial homes and incoming
Namespaces using exact compiled instructions; preserve the historical profile
defaults rather than globally changing the meaning of old descriptors.

Keep the next work focused on the shortest path to this candidate bitstream:
candidate-specific checks and exact build preparation, not unrelated legacy
test cleanup or additional side projects. Stop before synthesis for approval.

**Why:** The user explicitly questioned distractions and agreed to prioritize
the bitstream. Unrelated failures reproduced on the baseline are not new
release blockers for this work.

**How to apply:** Fix actual candidate defects; report unrelated baseline
failures without expanding the scope. Distinguish a diagnostic installation
image from the approved two-LUMP resident candidate before freezing build inputs.

**Why:** Fabric error outputs alone do not prevent instruction engines from
reporting success; the real core must consume the checked access outcome.

**How to apply:** Preserve existing authority fault reasons and prior accepted
effects; no false read results, dropped writes, retries or faulted-context
resumption. Keep vendor/physical operations and later scheduler/Mallory
integration outside this authorization, and stop at unresolved interface rules.

**Why:** The next platform layout needs a separate design workspace, not modification of the demonstrated image.

**How to apply:** Use the Switch loop Namespace Designer → Image Development → Next Bitstream Design → Namespace Designer. Sizes and slot counts remain undecided. This approval covers the design workspace, not synthesis, flashing, board changes or automatic cross-Namespace access.

Unsaved planning state must survive replacement of the embedded frame during
Switch navigation, not only React visibility changes.

**Why:** A full browser selection test showed that returning through the IDE can
reload the frame and discard component-local drafts despite keeping both React
views mounted.

**How to apply:** Retain the draft in the owning IDE tab's memory without making it
a saved Namespace or hardware input. A full IDE page reload still clears it.

Dropdown acceptance must include choosing an item and checking the resulting
label, not merely observing that options exist or a popup opens.

**Why:** Repeated user reports contradicted popup-only audits. Automated desktop
success alone does not establish success in the user's nested preview or touch
environment; distinguish tested behavior from an inferred root cause.

**How to apply:** Check both A/B independently, focus-loss ordering, and the
user's viewport. Do not describe an untested browser-specific cause as proven.

Prefer in-page Namespace choice menus over native select popups in the embedded
IDE, including Namespace Designer, not just the A/B planner.

**Why:** The user repeatedly reported that the menu itself would not open even
after option-refresh and missing-catalog fixes. Passing DOM tests do not establish
native popup behavior in their embedded browser.

**How to apply:** Preserve draft guards, show rejected transitions inline, and
keep open menus and focused choices stable across background renders. Do not
claim the underlying browser cause is established.

The user wants A/B alternatives as left-side tabs with individual LUMPs in one
Memory Glass and bidirectional selection between membership rows and glass.

**Why:** The design workspace must make Namespace-to-LUMP relationships visible.

**How to apply:** The user explicitly rejected both equal-height schematic bands
and overlapping A/B comparison lanes. Both Namespaces must coexist in one
physical memory map with strictly disjoint allocations and proportional sizes.
They run concurrently, executing sequentially on one FPGA without replacing
memory when switching. Propose relocated ranges without modifying saved inputs;
unknown sizes block placement, and proposed addresses are not a generated or
rebound executable image. Matching artifact references do not grant cross-root
authority or imply permission to share mutable copies.

Boot.Services now targets 16 slots: 64 words / 256 bytes for its table,
including metadata and self-entry. This supersedes the earlier 64-slot choice.

**Why:** The user said “We can use a NS of just 16 slots” and requested an
audit against the original Boot.Services requirements.

**How to apply:** Audit backing-object dependencies as well as executable
membership before claiming a complete fit. Do not infer permission to activate
or rebind from this sizing review, or equate table size with Namespace RAM.

Retain Boot.Services Slot 2 Boot.Thread at 256 words / 1 KiB for planning.

**Why:** The user explicitly approved this allocation in the item-by-item
memory review; this was not acceptance of final stack-depth qualification.

**How to apply:** Count it separately from the Namespace table and
executable LUMPs. Verify final service call paths fit before claiming readiness.

Retain LED_DEV in Boot.Services Slot 3 as external MMIO in the proposed design.

**Why:** The user explicitly approved retaining it during the item-by-item
memory review, not provisioning new grants or certifying the hardware mapping.

**How to apply:** Display its device extent separately from application RAM;
its Namespace entry is already included in the table allocation.

Both co-resident Namespace tables must contain an entry for the other Namespace,
as well as their own self-entry.

**Why:** The user required that the second Namespace exist in the first and
vice versa while reviewing the consolidated slot list.

**How to apply:** Include reciprocal Namespace references in both design
inventories; point to the existing peer table rather than allocate another copy.
Do not infer identical peer-slot numbers or unrestricted cross-Namespace
permissions. This is a design requirement, not evidence of live binding.

For the proposed Boot.Services slot layout, order categories as: fixed slots 1–2;
Hardware MMIO and Mint hand-crafted GTs; Amoeba and other Resident abstractions;
Lazy abstractions; then free slots through the first supported size boundary.

**Why:** The user explicitly defined this ordering while reviewing Boot.Services,
replacing piecemeal slot approvals with a whole-list design review.

**How to apply:** Distinguish Mint-created GT entries from the ide.Mint executable.
Do not invent undefined GTs or treat the ordering proposal as permission to
renumber live bindings. Account for added entries before finalizing slot numbers.

Every Namespace table is different and customized case by case; only slots
1–2 are fixed. Slot 1 is the Namespace self-entry and Slot 2 its starter Thread.

**Why:** The user explicitly corrected the proposed universal fixed-Boot
grouping: “only slots 1-2 are fixed”.

**How to apply:** Do not copy Boot.Services membership, hardware entries,
resident/lazy slot numbers, or capacity into other Namespaces by default.
Describe Slot 0 metadata as a current format detail, not a third fixed object
under this design rule. This decision alone does not authorize a format change.

Namespace table capacity must be editable rather than fixed at 64 slots.

**Why:** The user rejected the fixed editor limit after reviewing a Boot.Services
inventory that fits 16 slots.

**How to apply:** Permit explicit resizing with occupied-slot and format checks.
Removing the restriction is not permission to resize a saved design automatically
or to activate an image with stale bindings.

The missing hand-crafted GT must match the Namespace self-entry with RW DATA
permissions.

**Why:** The user explicitly specified this capability during the slot-order
review.

**How to apply:** The user selected a GT referencing existing Slot 1, not a
separate alias slot. Preserve its identity, version and extent; add RW DATA
permissions to the GT, not the descriptor. It consumes no additional Namespace
slot or backing RAM. The user approved Mint and SecurityRegulator as holders,
each through its own C-list binding. This grants neither raw M to Mint nor
authority to provision live bindings during the design review.

Use the measured offline SecurityRegulator candidate size provisionally in the
memory review, while leaving final fit unresolved.

**Why:** The user approved using the measured 512-word / 2 KiB candidate rather
than leaving its planning footprint entirely unspecified.

**How to apply:** Label it provisional and incomplete, not a saved or installed
artifact. Account for private scratch/configuration separately, and remeasure
when the implementation changes; this is not a fixed final-size guarantee.

For Mint consolidation, prefer the existing CR5 Thread heap for per-Thread
working data instead of separate private-storage LUMPs.

When showing the current Boot.Services design, show one Artix7 hardware entry
and one consolidated Mint executable, not the obsolete separately saved device,
PkVerify and MintCleaner rows.

**Why:** The user corrected a slot-list response that substituted the old saved
layout for the agreed design: “the Artix7 is missing and the mint is consolidated.”

**How to apply:** Present the agreed design first; label persistence and binding
status separately. Do not treat unfinished implementation as grounds to undo
the agreed interface consolidation.

**Why:** The user proposed avoiding private storage objects by using
“CR5 the Thread.Heap” after discussing one consolidated Mint abstraction.

**How to apply:** Separate per-call scratch from persistent allocator records
and protected approval authority. CALL uses the current Thread, not an implicit
Mint-owned Thread. Define explicit heap reservations and nested-call ownership;
do not assume zero words are free or caller-writable data is trusted evidence.
This is a design direction, not evidence that the saved Mint has been refactored.

The common LUMP memory pool must have shared memory management across both
Namespaces, not independent local allocator state. First-come, first-served
request handling is the user's proposed direction, not a settled queue ABI.

**Why:** The user said “using first come first served could work but the memory
manager must be shared to avoid missmanagement.”

**How to apply:** Keep one authoritative allocation record set and coordinate
mutations across requests; scope ownership by Namespace and object, not bare
local slot. Separate resident Amoeba/SR copies do not imply separate pool
ownership. Do not claim an implemented cross-Namespace allocator from this
design decision.

For the demonstration, use one shared PhysicalMemoryManager LUMP, first in
the common memory zone. Either Namespace may call it, exclusively, and each
normal call runs to completion before the other enters.

**Why:** The user explicitly selected PhysicalMemoryManager and this simple
execution model. This supersedes the agent's proposal to make Mint itself
the physical allocator; it does not undo consolidated Mint lifecycle code.

**How to apply:** Keep one physical allocation state; do not invent concurrent
queues or independent per-Namespace cursors for the demonstration. Bind both
Namespaces to the shared service without inferring identical slot numbers
or already-working cross-root CALL semantics. This specific shared-manager
decision does not undo separate local Amoeba/SR copies. Placement means first
LUMP in the common zone, not slot 1. No live installation is authorized.

PhysicalMemoryManager excludes all allocated LUMPs, including itself as the
first LUMP, from subsequent allocations.

**Why:** The user explicitly corrected the narrower wording about excluding
only the manager, bookkeeping and reserved regions.

**How to apply:** Protect the entire extent, not only occupied code words; an
absent lazy body does not release a reserved range. Keep other reserved regions
excluded too. Initial free-space authority comes from the build as below.

The bitstream/image build resolves all Namespace sizes and initial allocations
before providing the common free-space address range to PhysicalMemoryManager.

**Why:** The user explicitly assigned Namespace sizing and initial free-range
calculation to the build, rather than runtime discovery.

**How to apply:** Include all initial allocations, metadata, reservations and
alignment when deriving the range. Block unresolved or overlapping layouts;
do not infer availability from zero memory or empty Namespace slots. Runtime
management begins with the exact build-provided range. This defines the build
contract, not permission to run synthesis, provision or flash hardware.

Mint's persistent bookkeeping belongs in a reserved region of its managed
memory pool, not separate MintState/CleanerState storage LUMPs.

**Why:** The user explicitly approved reserving pool metadata while consolidating
Mint and moving temporary working data to the Thread heap.

**How to apply:** Exclude metadata from issued allocation capabilities and
allocatable capacity. Preserve allocation ownership and retained generation
history across callers; size records for the supported workload. Approval of
placement is not approval of an exact record layout, live provisioning, or
putting trusted references in caller-writable heap.

Mint's temporary Thread-heap workspace uses explicitly reserved per-call frames,
with nested-call separation and normal-return heap-pointer restoration.

**Why:** The user approved this workspace convention rather than a separate
scratch LUMP or treating zero-filled heap words as available storage.

**How to apply:** Check space before allocator mutation; measure the actual
frame requirement from native code. Keep protected credentials and persistent
bookkeeping outside caller-accessible frames. Normal-return restoration is
not a HardFault cleanup or rollback guarantee.

The Boot Namespace must hold MMIO and NS-GTs and run the abstractions as FPGA
services. Other Namespaces provide their starter Thread at Slot 2. Amoeba is
shared by all Threads and organizes round-robin execution; Threads use CR5 for
private data. The user explicitly confirmed that other Namespaces may contain
additional Threads beyond their Slot 2 starter.

**Why:** The user specified the Boot/service and application-Namespace roles;
duplicating complete standalone boot environments for A and B is not that model.

**How to apply:** Treat these as next-bitstream architecture requirements, not
evidence of an implemented scheduler, authorized hardware change, or permission
to overwrite historical saved Namespace layouts.

The user recalls the reviewed Namespace as having 32 slots with 17 populated.

**Why:** The user explicitly restated those counts when returning to the design
after environment recovery; older saved designs must not substitute for that
reviewed layout.

**How to apply:** Reconcile the exact Namespace identity and reviewed inventory
before making changes. These counts are user-supplied intent, not proof that a
matching saved draft has been located.

The next-build Boot.Services order after Artix7 is Amoeba at Slot 4,
CapabilityTest at Slot 5, SelfTest at Slot 6, and WukongCallHome at Slot 7,
followed by SecurityRegulator at Slot 8, consolidated Mint at Slot 9, and
PhysicalMemoryManager at Slot 10 and Tunnel at Slot 11, both with Lazy policy.
Slot 12 references the existing AliceMallory.Application Namespace table.

**Why:** The owner explicitly requested Amoeba followed by the first test's
three-abstraction loop in that order, using the latest compiled LUMP in each case.
The owner confirmed that “SecurityMonitor” meant SecurityRegulator for this
placement, and requested removal of PkVerify and MintCleaner from this design.
The owner agreed to one PMM service in Boot.Services for the shared physical
pool, rather than independent allocator states in both Namespaces.
The owner approved Tunnel's placement as a compiled design selection, not as
certification of its incomplete transport or remote-call behavior.
The owner approved explicit design-only peer-reference support for Slot 12:
no duplicate table, inferred physical address, runtime grant or activation.

**How to apply:** Select exact latest compiled artifacts when preparing these
entries, preserving unrelated rows. This design selection does not certify the
loop against relocated bindings or authorize execution or hardware programming.
Review application-to-PMM service access separately; copying a GT across
Namespaces does not establish a valid call path or allocator coordination.

Namespace independence is a security principle: do not add direct
cross-Namespace Thread references or local read-only aliases of another
Namespace's Threads.

**Why:** The owner explicitly rejected the proposed peer Boot.Thread view
after initially approving its slot. This correction supersedes the earlier
explicit peer-Thread R-view proposal and its three-entry planning allowance.
The historical 17-entry lower bound is therefore not the current slot target.

**How to apply:** Keep Thread inspection within its owning Namespace and do
not manufacture foreign Thread access for SR. Do not restore the withdrawn
foreign Thread reference at Slot 13. The separately approved, unbound Slot 12
Namespace reference does not authorize peer-table or peer-Thread inspection;
review its permitted role separately before any runtime binding.

The SYSTEM/service Namespace needs a background Thread of its own. The owner
approved local SYSTEM.Thread at Slot 13, resident, initially 256 words / 1 KiB.

**Why:** The owner explicitly stated this requirement immediately after
rejecting cross-Namespace Thread references.

**How to apply:** Keep the background Thread local to the service Namespace.
Review its entry program and Amoeba connection before making
it runnable; do not repurpose Boot.Thread's boot/fault continuation implicitly.

The owner approved ide.MControl at Slot 14 as a separate hardware entry,
address 0xFFFFFF1C and limit 0, outside the Artix7 device window.

**Why:** M-control is separately controlled through SR's intended W capability;
placement approval does not grant access or authorize hardware activation.

**How to apply:** Preserve this separation. Review and authorize actual
capability binding separately; the saved MMIO descriptor is not an access grant.

Namespace slots are the permanent authoritative records of used physical
memory. PMM must scan the relevant Namespace slots to determine used extents
and the free gaps within its managed physical-memory range, rather than
maintaining a second per-object allocation ledger.

**Why:** The owner explicitly rejected the proposed PMM state records as
duplicating Namespace tables, then confirmed that scanning each Namespace's
slots is a PMM method. The proposed Slot 15 state object was withdrawn.

**How to apply:** Treat the existing record-based allocator as an implementation
to reconsider, not the approved design. Empty slots represent table capacity,
not free physical extents. Account for all relevant Namespaces without
inferring cross-Namespace application authority. This agreement establishes
the design principle, not authorization to bind, activate or program hardware.

PMM's proposed Compact(min, max) method runs as background runtime work
coordinated with garbage collection.

**Why:** The owner explicitly specified background execution and GC coordination
when discussing moving objects to compact memory.

**How to apply:** Design reclamation and relocation as coordinated operations
using authoritative Namespace slots, not independent allocation ledgers.
Background execution does not itself make concurrent relocation safe.
Scheduling, safe relocation boundaries and exact min/max semantics still
require review. This is a runtime requirement, not a request for an agent task
or authorization to implement or activate compaction.

Maintain convenient queues of free blocks in commonly requested sizes,
organized in the background to speed allocation.

**Why:** The owner explicitly proposed popular-sized free-object queues after
establishing Namespace-authoritative scanning and GC-coordinated compaction.

**How to apply:** Treat queues as derived availability indexes, not a second
authoritative per-object ledger. Keep them consistent with allocation,
reclamation and relocation; stale or overlapping entries must not allow double
allocation. Size classes, queue representation and synchronization remain
design decisions, not approved implementation details.

Namespace slots may be preset to match queued free objects, so a queue can
offer a prepared slot-and-memory-block pair.

**Why:** The owner explicitly extended the background free-object queue design
to include preset slots.

**How to apply:** Preserve Namespace-local identity and slot authority. If a
preset slot reserves an extent, scanning must not offer that same extent as
an unassigned gap: available for handoff is distinct from physically
unreserved. Do not expose usable authority before authorized allocation.
Representation, initialization and handoff synchronization remain unresolved;
this does not approve new ISA fields or cross-Namespace slot reuse.

The agreed allocation model distinguishes three categories: used, queued,
and free.

**Why:** The owner explicitly consolidated the PMM discussion into these
three kinds after approving preset slots for queued objects.

**How to apply:** Used memory backs objects in use; queued memory is reserved
by prepared slots and available for authorized handoff; free memory is
unreserved within the managed range. Keep these categories disjoint. They
are allocation categories, not authorization to add an ISA type or slot bit.

The background Thread participates in the round-robin cycle shared by all
Threads and each Namespace.

**Why:** The owner explicitly specified the background Thread's scheduling
relationship to the rest of the machine.

**How to apply:** Do not invent a separate background scheduler or assume
idle-only execution or lower scheduling priority. GC, compaction and queue
preparation must fit that shared scheduling model while preserving Namespace
isolation. Exact scheduling granularity and safe relocation handoff still
require design review.

PMM work items go on a Dijkstra queue used by and dedicated to PMM.

**Why:** The owner explicitly specified this queue when requesting the PMM
method design.

**How to apply:** Distinguish the PMM work-request queue from the size-class
queues containing prepared objects. Service PMM work through the shared
round-robin background Thread; do not infer a new dedicated Thread. Queue
representation, synchronization, completion delivery and the proposed method
signatures remain to be agreed.

Use a simple general-purpose GT queue abstraction across PMM and other
abstractions, supporting GTs of any kind, type or condition.

**Why:** The owner requested a reusable queue rather than queue mechanisms
specialized to each PMM use.

**How to apply:** Keep queue transport separate from object interpretation
and consumer policy. Use independent queue instances for distinct purposes,
including PMM's dedicated work queue. Preserve GT authority and representation
through normal machine rules; do not resolve, mint or upgrade GTs in the queue.
Empty/full status must be distinguishable from payload values. Method
signatures, storage permissions and synchronization remain design proposals.

Each Queue instance holds a private, standard-sized C-list and requires its
own LUMP instance.

**Why:** The owner explicitly established per-instance C-list custody while
asking for organization alternatives with and without ISA changes.

**How to apply:** Preserve independent instance storage and ownership even
if method code is shared. Do not replace private instance C-lists with one
unpartitioned global payload array. Code sharing, instance access, capacity,
GT transport and synchronization are separate decisions; no ISA change was
approved by the request to compare alternatives.

For this phase, Queue synchronization relies on methods running atomically
to completion under the scheduling rules.

**Why:** The owner explicitly chose run-to-completion methods to keep the
current phase simple.

**How to apply:** Keep queue methods bounded and non-yielding; do not add
locks, semaphores or ISA atomic-queue operations merely for this phase's
synchronization. The execution path must actually enforce non-interleaving;
do not claim a source-level no-yield convention alone proves it. Ordinary
full/empty returns remain explicit. Faults do not imply transactional rollback.
This resolves synchronization policy, not unrestricted GT transport semantics.

The owner proposed Amoeba's `Thread.Self.List(name, GT)` as a per-Thread
instance list, passing the selected instance as a variable to the function
abstraction.

**Why:** Separate reusable function code from private instance state rather
than requiring a copy of executable Queue code for every instance.

**How to apply:** Treat the name as a local lookup and the selected GT as
explicit instance authority. Retain each instance's private C-list and
run-to-completion method policy. This is a design direction, not an existing
Thread API, approved storage layout, or resolution of GT transport semantics.

The owner subsequently corrected the public application interface: pass only
the instance name (alongside operation arguments); the function abstraction
retrieves the instance and saves state changes directly through Amoeba.
This supersedes exposing the instance GT as the public function argument.

**Why:** The owner requires Amoeba to save state changes for safety, rather
than leaving publication to the caller or allowing uncontrolled instance writes.

**How to apply:** Keep instance lookup scoped to the calling Thread and preserve
that identity through the function-to-Amoeba call. Names alone confer no
authority. Define a controlled working-state and save boundary before claiming
fault safety: changing live memory and then saving its GT is not a protected
commit. Exact retrieval/save ABI and failure guarantees remain to be specified.

The execution model uses local run-to-completion on each FPGA and explicit
single-thread locking for a networked abstraction's shared state.
The same instance name may identify independent state in different Threads.

**Why:** The owner distinguished local RTC serialization from networked access;
local serialization does not serialize requests arriving from other FPGAs.

**How to apply:** Scope local instance lookup by originating Thread identity.
For shared networked state, require exclusive ownership across retrieve,
modify and save at the authoritative service, not merely a client-local lock.
Lock granularity and failure/disconnection handling remain unspecified;
do not infer lock expiry or safe automatic takeover.

Express networked exclusive ownership as the software abstraction
`Room.door.enter` and `Room.door.exit`; no ISA changes.

**Why:** The owner explicitly named the software entry/exit model for
single-Thread access to networked shared state.

**How to apply:** Treat successful enter as acquiring exclusive Thread
ownership and exit as releasing it after the Amoeba save. Keep admission
serialized at the authoritative Room; naming methods alone is not a locking
implementation. Failure handling remains separate from normal enter/exit.

HardFault overrides all software rules, including RTC and Room ownership.

**Why:** The owner explicitly clarified that software conventions cannot defer
or prevent HardFault.

**How to apply:** Describe RTC and enter/save/exit as normal-execution rules,
not fault atomicity. A HardFault may interrupt before save or exit; do not
promise rollback, automatic unlock, or completion of faulted software.

The named-instance application design and its review constraints were approved
on 2026-11-18 for all future releases, not only this bitstream candidate.

**Why:** The owner explicitly approved the reviewed document for all future
releases after incorporating the authority, RTC, fencing and retry findings.

**How to apply:** Follow
`docs/amoeba-named-instance-application-review.md` as the governing design:
name-based application, Amoeba-controlled saves, scoped authority distinct
from origin identity, local RTC, software Room exclusion, and overriding
HardFault. Earlier proposals in this topic are historical where superseded.
Explicitly undecided mechanisms remain open; design approval is neither
implementation certification nor hardware-operation authorization.

The ISA already defines originating Thread identity across nested calls and
checks function authority for the requested instance. Do not present these
as missing architectural mechanisms requiring a new origin-token subsystem.

**Why:** The owner explicitly corrected that interpretation after approval:
other Threads are individuals, each with its own name and private instance
variable managed by Amoeba.

**How to apply:** Implement Amoeba's per-Thread named instance management on
the existing ISA foundation and verify that mapping. Preserve the distinction
between a Thread's name and its instance-variable names; identical instance
names in different Threads do not share state. This clarification supersedes
earlier origin-ABI speculation, not the need for controlled state publication.

Use the owner's Taxi model: Amoeba is the driver owning the computation as
an execution context; passengers choose the route and functions. Amoeba sets
the rules and sustains each Thread's individuality through two tuple heaps:
data on CR5 and a second heap for function abstractions, both resolved at
compile time for now.

**Why:** The owner returned to this model to clarify the organization after
the discussion of per-Thread flags.

**How to apply:** Do not infer runtime string lookup from named-instance
notation, assign a register to the second heap without evidence, or treat
compile-time resolution as freezing mutable state. Preserve machine authority
and HardFault precedence. This clarification does not approve the assistant's
Dijkstra flag/turn proposal.

Flag's named instance accepts and returns variables in arrival order (FIFO),
not as a single-message flag that rejects every second pending arrival.
The public interface has no Thread argument; the ISA supplies that context.

**Why:** The owner agreed to removing the invented Thread parameter, then
specified ordered arrival and return for flagName.

**How to apply:** Preserve queued variable tuples in accepted arrival order
and distinguish consuming the oldest tuple from peeking. Capacity/full status
must be explicit; no silent overwrite. Do not treat the earlier proposed
single-message mailbox or Raise/Lower behavior as the settled FIFO contract.

The requested application model gives participating Threads Amoeba as their
execution root and at least one Flag FIFO for communication.

**Why:** The owner consolidated the individual Thread model into a concurrent,
distributed application and requested the Amoeba/Flag design for native CLOOMC.

**How to apply:** Preserve private per-Thread state with explicit authorized
communication bindings. Method names, endpoint implementation, GT transport,
and save mechanism in the release design remain proposals until settled;
do not confuse a local native demonstration with working network transport.

For the native Amoeba/Flag build, the owner selected existing ISA GT storage
behavior rather than unrestricted exact preservation.

**Why:** The owner explicitly chose “Use existing ISA behavior” after the
SAVE B-clearing and LOAD resolution/validation consequences were explained.

**How to apply:** Preserve native machine semantics and document the result;
do not add M grants, raw DATA-to-GT conversion, or ISA changes to make Flag
appear bit-preserving. Ordinary LOAD may carry a stale Inform unchanged until
consumer use faults; do not impose M-assisted read rules on ordinary LOAD.
