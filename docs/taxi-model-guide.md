# Taxi model: guide to the native demonstration

This guide covers the isolated taxi-model demonstration: what it is, how its native programs
work, how to run the evidence and the browser laboratory, which rules are implementation
choices, and what is not claimed. Acceptance details and the cleanup inventory are in
`taxi-model-foundation-status.md`.

**Status.** Disposable simulator only. Nothing here is installed in the live Namespace, saved as
a LUMP in the IDE, written to a boot image, built into a bitstream, or run on hardware. The
ISA and the Golden Token format are unchanged. The UART/Ethernet, TOD, button and LED inputs
are simulated and labeled as such; this is not physical transport qualification.

## 1. The model

- A **taxi** is a Thread. There are two. Each runs its own root Amoeba (`ide.TaxiAmoeba`) with
  private root state and a private C-list.
- A **passenger** is a task instance. There are six, all running the same task logic
  (`ide.EventPassenger`), each with its own SELF identity and its own private state block.
- One native **ready queue** (`ide.TaxiQueue`) holds the six task records. Taxis take work from
  it by priority, then by publication order.
- A **trip** is one claim, one task run and one cleanup. A taxi that finds nothing ready hands the
  processor to the other taxi and looks again; there is no interrupt, timer or preemption.
- A task never blocks. When it has nothing to do it **registers the event it waits for and
  returns**, which releases the taxi. A later change in that event makes the task ready again, and
  whichever taxi is free carries it. No stack or instruction pointer moves between Threads; a
  task resumes from the state it saved through SELF.

Every queue, task and cleanup decision is compiled native code running in the simulator. The
host side only delivers device events and reads memory; it contains no queue, scheduler, cleaner
or task-state logic.

```
 simulated devices ─ write ─► DeviceEvents ◄─ read-only ─ task i ─ read/write ─► output block
                              (6 generation         ▲         │
                               counters, 2          │         │ Wait, Signal (its own gate only)
                               mailbox words)       │         ▼
                                     Signal (events 4 and 6) ─ ide.TaxiQueue ─ 6 task records
                                                               ▲
                              root (taxi 0 or 1): Poll, Claim, Finish ┘   root ─ CALL ─► task i
```

## 2. Programs, objects and authority

`bindings.json` in the package lists every Namespace slot, every C-list row with its declared
name, rights, and bound target, both Thread objects and the initial scheduler state. It is read
back from a freshly provisioned simulator, not written by hand.

| Program | Copies | Code words | C-list rows | Purpose |
|---|---|---|---|---|
| `ide.TaxiQueue` | 1 | 181 | 9 | Claim, Wait, Finish, Poll, Signal, Submit |
| `ide.TaxiAmoeba` | 2 (one per taxi) | 93 | 6 | Root loop: Poll, Claim, clean, run, clean, Finish, CHANGE |
| `ide.EventPassenger` | 6 (one per task) | 81 | 6 | Task logic: observe event, act, register wait |
| `ide.TaxiPassengerGate0..5` | 6 | 23-24 | 3 | Per-task gate to the queue: only Wait and Signal |

| Holder | Rows (rights) |
|---|---|
| Queue | SELF E; QueueState RW; DeviceEvents RW; Passenger0..5 E |
| Root (per taxi) | SELF E; ActiveTask (empty between trips); ReadyQueue E; PrivateList LS on its own slot; RootState RW; OtherTaxi (the other Thread, no rights, used only by CHANGE) |
| Gate *i* | SELF E; Queue E; Passenger E (task *i* only) |
| Task *i* | SELF E; OwnState RW; ReadyQueue = gate *i* E; DeviceEvents R; DeviceOutput RW; SchedulerView R (MMI task only) |

What this enforces, each case exercised by a native test:

- A passenger holds only its own gate. Claim, Finish and Poll fault inside the gate, Submit is not
  exposed, a task cannot register another task's wait, and it can signal only the one internal
  event its gate allows (Button and receive signal event 4, LED signals event 6; TOD, MMI and
  Transmit signal nothing).
- Tasks read device events with R only. They write one shared output block, except the MMI task,
  which has a separate display buffer and a read-only view of the scheduler records.
- The root alone holds Claim, Poll and Finish. A task cannot reach another task's private state.
- Passenger code cannot use CR12 (Thread identity), CR13 (Namespace context) or CR15 (reserved):
  DREAD, DWRITE and LOAD that name them raise PRIV_REG, and SAVE through or of them is refused for lack
  of permission or a null capability. It cannot read the C-list as data, and cannot read or write outside the
  354-word heap view in CR5 (see the status document).
- Passenger code cannot load into CR6 or CR14 (PRIV_REG). It can load one of its own capabilities into
  CR5 and return keeping every register, but the root's cleanup then writes through that capability, so
  the machine stops on its rights or bounds with the taxi still busy and the task still assigned.

## 3. One trip, instruction by instruction

The root loop (`Start`) does the following. Every step is native code.

1. **Poll** (queue method 3): for each waiting task, compare the live generation of its event with
   the generation it recorded. If it changed, assign the next publication number and mark the task
   ready.
2. **Claim** (method 0): choose the ready task with the highest priority; among equals, the lowest
   publication number. Mark it assigned and busy and return its task E GT in CR1. With nothing
   ready, return DR1 = 1 (empty) and skip to step 8.
3. **Save** the task E GT into the root's own C-list row 1 (`ActiveTask`) and record the active task
   and busy flag in the root's state block.
4. **Clean** (before): zero the whole 354-word heap, set CR0-CR4 and CR7-CR11 to NULL, zero DR1-DR15,
   and finish with `MCMP DR0, #0` so the flags are deterministic.
5. **CALL** the task through `ActiveTask`. The task runs on a clean Thread. CR6 is the task instance's
   own E identity, so the C-list it reads, including its private state, is that instance's.
6. **Clean** (after) with the same sequence, so nothing the task left in registers or scratch
   memory survives the return, whatever the RETURN mask kept.
7. **Release**: clear the `ActiveTask` row, **Finish** (method 2) the task (counts the trip, clears
   busy, marks it waiting if it registered a wait, otherwise complete), then clear the root's busy flag.
8. **CHANGE** to the other taxi and start again at step 1.

A trip costs about 3,100 native instructions; roughly 2,800 of them are the two heap-clearing loops
(four instructions per word, 354 words, twice).

## 4. Events and the six tasks

Events are generation counters. A device event adds one to a counter and writes its latest
value into a mailbox word where it carries one. Counters never wrap: the queue HardFaults rather
than wrap the counter of an internal event, and the simulated device source refuses a delivery that
would wrap one of its own. Several events before a task runs are seen as one change with the newest
value; this is not a packet FIFO and does not preserve every button edge.

| Event | Source | Meaning |
|---|---|---|
| 1 | Device | TOD tick |
| 2 | Device | Button click |
| 3 | Device | UART/Ethernet receive; value 0 or 1 is the LED command (mailbox word 8) |
| 4 | Task | LED command ready (internal) |
| 5 | Device | Transmit ready; value 0 or 1 is the ready flag (mailbox word 9) |
| 6 | Task | LED updated (internal) |

| Task | Priority | Waits for | What it does when the event changes |
|---|---|---|---|
| 0 TOD | 3 | event 1 | Counts the tick in its own state |
| 1 Button | 3 | event 2 | Writes the opposite of the current LED state into the LED command word and signals event 4 |
| 2 LED | 2 | event 4 | Copies the LED command word to the LED output and signals event 6 |
| 3 UART/Ethernet receive | 2 | event 3 | Copies the received LED command into the LED command word and signals event 4 |
| 4 MMI | 1 | event 2 | Copies the scheduler statuses to its display buffer and counts a response |
| 5 Transmit | 1 | event 6, or 5 when blocked | Sends one acknowledgement carrying the LED state, or waits for transmit readiness |

Every task takes one trip at power-on, finds nothing to do, registers its wait and releases its
taxi. The three scenarios the laboratory exercises:

- **Serial command:** event 3 wakes the receive task, which signals the LED task, which signals the Transmit
  task. If transmit is ready, one acknowledgement carrying the new LED state is sent. If it is not,
  Transmit registers a wait on event 5, both taxis go idle, and no acknowledgement is sent until the
  transport reports ready (backpressure).
- **Button:** event 2 wakes the Button task (toggles the LED through the same LED and Transmit chain) and
  the MMI task, which only reads scheduler state and writes its own display buffer.
- **TOD:** event 1 advances only the TOD task's private count.

## 5. Why a wakeup cannot be lost

Each task's private state holds the event it waits for and the generation of that event it last
observed. At the start of a trip the task reads the live generation. If it equals the recorded
one there is nothing to do; otherwise the task records the new generation and acts. When it has
finished it calls `Wait` with its own identity, the event number and the generation it observed.
`Wait` succeeds only for a record that is `assigned` and only for the caller's exact SELF identity,
and it stores the event and the observed generation as one uninterrupted native operation. It
leaves the record `assigned`. Only the root's `Finish`, after cleanup, changes the record to
`waiting`, and `Poll` looks only at `waiting` records, comparing each live generation with the
recorded one. Three rules follow:

- An event that arrives before the task's generation read is seen by the task in that same trip and
  processed there.
- An event that arrives after that read leaves the live generation different from the recorded one.
  Poll then makes the task ready once, at the first Poll after `Finish`, wherever in the trip the
  event arrived.
- A task can never be made ready while it is still running, because only `Finish` publishes
  `waiting`.

`test_taxi_model.js` delivers a TOD event at four exact points of the TOD task's first trip:

1. immediately before the task's CALL to `Wait`;
2. at the first instruction of the queue's `Wait`;
3. at the first root instruction after the task returns;
4. at the first instruction of the root's after-trip cleanup loop.

At each point it requires exactly one extra TOD trip, beyond the power-on trip, and exactly one
processed change in the task's private count. Section 9 of the scenario trace shows the same cases.
Transmit reads the generation of event 5 before it looks at the transmit-ready flag so that a change
after the read is not lost.

The existing native memory queue handles wakeups differently. It runs under a Busy guard with no
CHANGE while Busy is held, keeps a ready count, and its test checks at every stable boundary that
published work implies the Cleaner's wake flag is set. Its generations are memory-block versions,
not wait or event generations. That is related evidence for cooperative discipline, not a proof
for this protocol; the comparison is in the status document.

## 6. Implementation choices

These are provisional choices made for this demonstration, not owner decisions or ISA rules.

| Choice | Detail |
|---|---|
| Ordering | Highest priority first (3 outranks 1); equal priorities by publication number, which is assigned when a task becomes ready, not by task index |
| Capacity | Six task records and two taxis, fixed; no dynamic allocation |
| Event generations | 32-bit, never wrap, exhaustion HardFaults; coalescing, not a queue of events |
| Queue status | `DR1 = 0` success, `1` empty, `2` full, `3` duplicate. Unregistered identities, invalid events and invalid state are HardFaults, not status codes |
| Waiting | A wait is a successful registration followed by RETURN; it is not an error code |
| Faults | The machine stops at the first fault. A faulting taxi stays busy and its task stays assigned. Nothing retries, restarts or republishes a taxi automatically |
| Publication counter | 32-bit, never wraps; exhaustion HardFaults |
| Dead stack | Dead stack and frame words are retained privately and are unreachable through CR5; they are not erased |
| Cooperation | Taxis alternate with CHANGE; the resident profile excludes interrupts, lazy loading, Lambda and host handlers, and the harness asserts that on every step |

## 7. The browser laboratory

In the package, open `demo/index.html` directly in a browser. In the repository, run
`node scripts/build_taxi_demo.js` once (it writes the gitignored `simulator/taxi-demo/runtime.generated.js`)
and open `simulator/taxi-demo/index.html`. The page needs no server and loads nothing from the
network (it makes no external requests, including fonts). It runs the same compiled programs in the
same simulator, inside the page, and receives only detached snapshots plus two actions: deliver a
device event and advance the CPU.

Controls:

| Control | Effect |
|---|---|
| Run / Pause | Start or stop the CPU. The page starts running on load |
| Step 2500 | Advance exactly 2,500 native instructions |
| Reset simulation | Discard the whole simulated machine and start a new one |
| Auto TOD 1/s | One TOD event per second while running; the box starts unticked |
| TOD tick, Button click | One device event each |
| Serial: LED ON / OFF | UART/Ethernet receive with command 1 or 0 |
| Transmit ready | Toggle transmit readiness; each toggle, on or off, delivers event 5 with the new value |

Panels: **Taxis** (idle at the queue, or carrying a task), **Native outputs** (the LED, the MMI
responses counter, acknowledgements, the LED value carried by the latest acknowledgement, the
transmit-ready flag, and the first six output words: per-task change counts, except word 2, which is
the LED state), **Ready queue** (by priority), **Event waiters** (task and event) beside the current
generation of each event, **Tasks** (status, priority, event, trips, busy, and the task's private
change count), and the **Trip log** (the last 30 trips, newest first).

The native MMI task copies the scheduler statuses into its own display buffer. The page does not
show that buffer; it shows only the MMI responses counter. Tests read the statuses through the
snapshot's `observation` field.

Walk-through (the delays below are native instructions counted in the same simulator, converted at the
page speed given below):

1. The phase label reads **Initializing** until each of the six tasks has taken its first trip, about
   18,700 native instructions (about six seconds), then **Running** with six waiters and two idle taxis.
2. **Serial: LED ON** lights the LED after about 4,800 instructions (under two seconds). About 9,500
   (three seconds) after the click the machine is idle again with Transmit waiting on event 5 and
   acknowledgements at 0.
3. **Transmit ready: on** releases Transmit after about 1,700 instructions (about half a second);
   acknowledgements become 1, carrying LED content 1.
4. **Serial: LED OFF** repeats the chain; acknowledgement 2 arrives after about 8,000 instructions and
   carries 0.
5. **Button click** toggles the LED after about 4,800 instructions. The MMI responses counter
   reaches 1 after about 8,000, acknowledgement 3 arrives after about 11,200, and the machine is idle
   again after about 12,700 instructions (four seconds).
6. **TOD tick** increments only the TOD task's count, after about 1,650 instructions.

Timings were measured in this environment. The shared simulator executes about 5,400 native
instructions per second in Node and about 3,000 per second in the page (it captures per-step
evidence, and the page also draws), so one trip of about 3,100 instructions takes about one second.
The page runs short time-boxed slices and yields between them so the controls stay responsive; a
faster simulator would shorten these waits but change nothing about the behavior. If the runtime
cannot start, or the native machine faults, the page stops, shows the fault text and leaves only
Reset enabled.

## 8. Running the evidence

From the repository root:

```
node simulator/test_taxi_instance_foundation.js    # native A -> B -> A, SELF-private state
node simulator/test_taxi_heap_boundary_evidence.js # CR5 bounds regression
node simulator/test_taxi_model.js                  # policy, device chains, wake boundaries, faults (about 90 s)
node simulator/test_taxi_state_audit.js            # restricted-profile audit (about 30 s)
node simulator/test_taxi_demo_ui.js                # browser journey in jsdom (about 50 s)
node scripts/taxi_scenario_trace.js --out trace.md # readable trace (about 1 min)
```

The same commands are registered as the script-only suite `taxi-model-tests` in
`scripts/run-all-tests.sh`. The suite runner's pre-flight check currently stops on unrelated suites,
so run the commands above directly.

Build and package:

```
node scripts/build_taxi_demo.js                                       # exact candidate bytes + browser bundle
node scripts/package_taxi_demo.js                                     # tests, trace, bytes, bindings, demo, docs, zip, verification
node scripts/verify_taxi_demo_package.js generated-artifacts/church-machine-taxi-demo.zip
```

The verifier extracts the archive and checks that: every file matches `SHA256SUMS` with none extra or
missing; every evidence log exited 0 and printed its result lines; the trace has all eleven scenarios
with real fault types; every `.lump` is the exact recompilation of its packaged `.cloomc`, carries its
own source and API frame, and holds no bound authority; `bindings.json` equals what the packaged bytes
provision; the packaged programs run natively through power-on, a serial command and transmit
backpressure; the foundation and heap tests rerun from the packaged sources; the packaged demo
completes a journey from `file://` in Chromium with no console errors and no network requests; and
the saved images and hardware sources are unchanged. If a repository file changed after the
package was built, it fails with a request to regenerate.

## 9. Limits

- Simulator only. RTL inspection found the same cached-limit check in `hardware/dread.py` and
  `hardware/dwrite.py`, and `hardware/test_phase1_rtl_operands.py` passed (39 tests). That is RTL
  source and test evidence; no bitstream was built and no board was run.
- Simulated devices. The UART/Ethernet link, TOD, button and LED are mailboxes and counters.
- Coalescing events, six tasks, two taxis, no dynamic allocation, no multicore.
- A fault ends the demonstration. Recovery is a separate operator decision.
- Inaccessible is not erased. Dead stack words remain in the Thread; they are unreachable by the next task, and
  any later regrant needs its own initialization.
- The simulator's per-step evidence capture limits speed; that cost is outside this work.

## 10. Next release sequence (not implemented)

Nothing below is implemented, installed or activated by this work. Each stage starts only after the
previous one is accepted.

1. **IDE commands through authorized command tasks.** A command from the IDE becomes an event handled by a
   command task that alone holds write authority to the relevant mailbox. The IDE keeps read-only
   observation and gains no scheduler authority.
2. **Explicit Lazy Load.** A task's code is requested explicitly and installed only through the verified
   installation path, with its scheduler record published ready after installation succeeds.
3. **Lazy Resolve.** A late binding resolves with the task's identity and authority preserved, with a
   test that a resolve cannot change which instance, state or rights the task has.
4. **Exact-image RTL and physical qualification.** Run the same programs from an exact boot image in the
   RTL and then on the board, with the physical UART/Ethernet and device interfaces, and compare against
   this package's trace.
