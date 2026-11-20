---
name: Amoeba tuple store review
description: Single-Thread Amoeba context and generic named data/GT storage before Q and Flag.
---

## First working release

## Root task-instance model clarification

On 2026-11-20 the owner clarified: Amoeba exists within one Thread as its root abstraction, pumping work into that Thread. Work is an E GT saved in Amoeba's C-list; the message is an instance of a task abstraction, whose active state is accessed via SELF, with everything else hidden.

The owner calls this the **taxi model of computation**: Threads are characterized by the task GT queued in Amoeba's private C-list. Preserve this terminology; the Thread supplies execution structure, while the queued task instance determines the work.

The root Amoeba is the **taxi driver**, not merely a dispatcher: it is responsible for keeping the Thread clean between task trips.

Within each Namespace, idle taxis request trips from one organized, prioritized queue of tasks waiting to progress. The shared waiting queue is distinct from each root Amoeba's private C-list holding its assigned task GT.

**Why:** The owner clarified that waiting work is organized Namespace-wide, rather than independently queued by fixed Thread specialization.

**How to apply:** Preserve one logical prioritized waiting queue per Namespace and idle-Thread pull semantics. Do not assume priority ordering, fairness, preemption, reassignment, or queue-claim implementation details have been approved.

The owner specifies Run-To-Completion as the rule resolving queue race hazards in the taxi model.

Task pauses are explicitly programmed events. At a pause, the task abstraction chooses either to retain its taxi while waiting, or join the event queue and release the taxi for other work.

The owner subsequently narrowed the focus to releasing the taxi: avoid the retain-taxi case unless the task manages it privately. It is not a public Amoeba pause mode to build for the initial interface.

**Why:** The owner explicitly selected case two (save instance progress, register an event wait, release the Thread) as the focus after reviewing pause/resume.

**How to apply:** Design the common pause interface around task-owned saved progress and re-entry on an available taxi. Do not require a retain-taxi demonstration or root-level retained-wait protocol; any retained waiting is private task behavior.

The human-speed taxi demonstration must include a UART/Ethernet I/O task alongside time-of-day, button, and LED interactions.

The MMI (man-machine interface) must use the same task-abstraction model: interaction state belongs to task instances, and waiting for human input uses event registration and taxi release.

**Why:** The owner explicitly extended the common model to the MMI.

**How to apply:** Model ordinary human interactions as task trips, not Thread-blocking dialogs or special Amoeba UI logic. Keep machine-level emergency/debug control boundaries distinct from normal interaction tasks.

**Why:** The owner explicitly added communications I/O to the demonstration scope.

**How to apply:** Include communications receive/transmit and programmed waiting in the proposed demonstration. Do not interpret this requirement as approval to program hardware or as proof that both physical transports are already available.

**Why:** The owner clarified that waiting need not retain a Thread, but releasing it is a task-level choice rather than automatic preemption.

**How to apply:** Preserve both options. Distinguish an event-waiting task from ready prioritized work; do not assume instruction-level continuation migration, event ordering, or wakeup mechanics without a defined contract. RTC queue operations and explicit task pause boundaries are distinct.

**Why:** The owner corrected the suggestion that exclusive queue handoff needed an additional coordination mechanism.

**How to apply:** Treat selecting, removing, and handing off a queued task as one RTC operation; do not invent locks or a separate claim protocol. Explain the guarantee within its scheduling boundary, not as proof against independent concurrent processors or external writers.

**Why:** The owner explicitly corrected the dispatcher description to include between-task cleanup responsibility.

**How to apply:** Treat execution and between-task cleanup as root Amoeba responsibilities. Do not assume an exact register-clearing, retained-state, or fault-cleanup protocol has been approved; those details remain to be specified.

Cleanup acceptance requires an exhaustive state-disposition inventory, not a best-effort clearing claim. Normal return, cleanup and readiness publication must stay within the RTC handoff; observation must have no write authority over scheduler state.

**Why:** The owner's review identified the unenumerated temporary-versus-retained boundary as the blocking acceptance gap.

**How to apply:** Classify every relevant state element and attach a test; distinguish preserved SELF and protected root state from cleared, inaccessible or faulting state. Capability-inaccessibility is not physical erasure. Verify the actual native queue and wake discipline, not host substitutes.

Do not infer Thread isolation from a narrowed CR5 descriptor or a successful scratch-clearing test. Prove forbidden accesses to private stack/frame memory with native data instructions before relying on cleanup.

**Why:** Taxi foundation testing found that declared heap bounds and actual data-access validation can disagree; normal task trips and complete heap zeroing still passed while a saved caller frame was readable and writable.

**How to apply:** Require explicit out-of-heap DREAD/DWRITE negatives alongside positive in-heap tests. Treat a discrepancy as a qualification blocker, not permission to alter ISA or claim an untested hardware defect.

**Why:** The owner rejected the complexity implied by a shared Amoeba enumerating multiple Threads and separate data/capability store views. The task instance supplies the task variables; the GT identifies and authorizes that instance, rather than carrying the variable values itself.

**How to apply:** Use this as the current conceptual direction, not the shared multi-Thread candidate as the intended architecture. Keep task state encapsulated behind SELF and distinguish root dispatch from generic tuple storage. The owner requested comments, not implementation; exact instance binding and work completion/consumption semantics still need agreement before recoding.

The owner selected local named instances plus generic Queue, with instances provisioned at build time, on 2026-11-20. Cross-Thread Xpoint and runtime lifecycle operations are outside this first release.

**Why:** The owner chose these scopes during the implementation-plan review and directed, for interrupted Save: “Let the code HardFault with error id.”

**How to apply:** Use a real working-state/Save boundary and identifiable HardFault diagnostics for invalid or incomplete publication. Never accept mixed data/GT state as valid. Do not promise rollback, automatic retry, or continued availability of the previous version. Preserve native fault causes and immediate HardFault precedence. These scope decisions do not authorize live replacement or hardware changes.

The first candidate's local RTC evidence is conditional on a resident cooperative
execution profile, not a general interrupt-exclusion mechanism. A closed native
call graph and capability provisioning are part of that evidence.

**Why:** Non-yielding service code alone cannot exclude an enabled timer,
host-dispatched lazy service, mutable executable, or differently bound function;
adding an ISA interlock or silently masking live interrupts is outside approval.

**How to apply:** Requalify the exact destination image and scheduler before
adoption. Do not promote isolated RTC evidence to physical or arbitrary-code
certification, or grant unreviewed functions Amoeba E as though it were
method/name-restricted authority.

For a bounded local transaction, Outform payload retrieval must not enter
external resolution. Validate actual valid-slot Outforms as well as missing
targets, and reject host Namespace-handler overrides in native-only evidence.

**Why:** Ordinary LOAD of a valid-slot Outform can suspend awaiting external
bytes even with no abstraction registry; checking only nonexistent slots hides
that path. Namespace handlers can also replace resident code execution.

**How to apply:** The local candidate fails with a diagnostic HardFault before
resolving Outforms, leaving the queued tuple intact. Preserve global native
LOAD behavior; resolving payloads outside RTC requires a separate design.

Each Amoeba execution context manages one Thread, not an A/B pair. Its private named tuple store is the starting point for generic Q and Dijkstra Flag abstractions.

**Why:** In the 2026-11-18 review the owner corrected the fixed two-Thread model and preferred generic abstractions for long-term value, while accepting the specialised FIFO as a tradeoff.

**How to apply:** Do not carry fixed ThreadA/ThreadB selection into the general design. Recode later: this review does not authorize implementation. For the Flag case, the agreed logical tuple is name, message, GT; names resolve at compile time. Amoeba offers Read/Write with ordinary data accessed through CR5 and GTs stored in C-list rows. Do not invent a register for that C-list or conflate its rows with ordinary data words. Resolve exact layout and ABI before implementing. Generic tuple storage must not silently add queue consumption or synchronization semantics.

One Xpoint abstraction supports many crosspoints without a Namespace slot per crosspoint. The directed (sender, receiver) pair defines the crosspoint; it is not a separate arbitrary channel ID. Receiver Read-GT and sender Write-GT authorize access; Amoeba knows the receiver tuple-store binding. Current starter scope is a single FPGA; networking is future scope.

**Why:** The owner rejected unnecessary per-crosspoint Namespace slots, specified that sender and receiver define the crosspoint, and limited today's proposal to one FPGA.

**How to apply:** Keep sender authority endpoint-specific. Do not treat logical Read/Write names as sufficient proof of DATA and capability permissions. Semaphore Wait/Signal, single-pending-message limits and consuming reads were assistant proposals, not settled owner requirements.
