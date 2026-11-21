# Taxi model: acceptance status

## Status

The native taxi-model demonstration is **complete for its isolated simulator scope** and verified
by the evidence below (checked 2026-11-20). It is **not** physically qualified and **not** adopted
into the live system.

- Nothing is installed in the live Namespace, saved as a LUMP in the IDE, written to a boot image,
  built into a bitstream or run on hardware. The packager and its verifier hash
  `server/lumps/manifest.json`, `server/lumps/boot-image.bin`, `server/lumps/ns-state.json`,
  `server/boot-config.json` and the whole `hardware/` tree before and after, and fail if any changed.
- The ISA and the Golden Token format are unchanged.
- The one change to shared code is the approved CR5 data-access correction described next. Everything
  else is new, taxi-specific code, plus the script-only suite `taxi-model-tests`, registered in
  `scripts/run-all-tests.sh` and `scripts/test-workflow-config.json`.
- Every queue, scheduler, task and cleanup decision is compiled native code. The host side delivers
  device events and reads memory.

`taxi-model-guide.md` describes the model, the programs, the browser laboratory and the next steps.
This document records what was accepted, on what evidence, and what is not claimed.

## The CR5 data-access correction

**What the fixture found.** DREAD and DWRITE through CR5 computed their address from CR5's heap base
but validated it against the whole Namespace Thread object. A passenger could therefore read the saved
caller frame (`DREAD DR2, CR5, #478`) and overwrite it (`DWRITE DR2, CR5, #478`) without a fault, so
stack and saved-frame words were not private to the next passenger.

**What was changed (owner-approved, simulator only).** `simulator/simulator.js` now validates DREAD and
DWRITE against the base and limit cached in the source capability register as well as against the
Namespace object, and DWRITE does so before any device side effect. No ISA or capability format
changed.

**Verification.**

- `node simulator/test_taxi_heap_boundary_evidence.js` allows offsets 0 and 353 and denies both reads
  and writes at offsets 354 and 478 with `RANGE`, leaving the saved caller identity intact. The state
  audit adds offsets 482 and 493, indexed forms, a negative index and index-plus-offset overflow.
- The other simulator tests were compared before and after the correction: 151 existing test scripts that run the
  simulator were run against the previous simulator and the corrected one. Every script gave the same pass/fail
  result on both. Of the first 131, 70 pass and 61 fail on both sides; those failures are pre-existing (live-lump
  guard blocks, stale fixtures). One of them, `tests/simulator/sim_dr0_invariant.js`, fails before the
  correction (one of its cases stops on a null CR12) and still fails afterwards. Three logs differ in text only: a
  file name in a stack trace, run times, and the wording of that script's failure messages.
- RTL source check: `hardware/dread.py` and `hardware/dwrite.py` already contain the cached-limit check
  before the memory access, and `hardware/test_phase1_rtl_operands.py` passed all 39 of its tests. This
  is RTL source and test evidence. No bitstream was built and no board was run, so it is not physical
  qualification.

## Evidence

Run from the repository root; each exits 0 and prints the result line shown.

| Command | Result line | Time |
|---|---|---|
| `node simulator/test_taxi_instance_foundation.js` | `PASS native task A -> task B -> task A, private SELF bindings` | 1 s |
| `node simulator/test_taxi_heap_boundary_evidence.js` | `PASS: heap endpoints allowed; stack and saved-frame reads/writes denied` | 2 s |
| `node simulator/test_taxi_model.js` | `PASS native priority/FIFO, two taxis, RX/LED/ACK, TX backpressure, TOD and MMI` | 87 s |
| | `PASS all transient DRs/CR descriptors/heap reset despite keep-all RETURN` | |
| | `PASS native denial of protected memory and read-only observer writes` | |
| | `PASS device arrival before/during registration and return/cleanup` | |
| | `PASS cleanup fault cuts never release or redispatch the taxi` | |
| | `PASS empty, duplicate, invalid identity and full queue outcomes` | |
| `node simulator/test_taxi_state_audit.js` | `PASS exhaustive restricted-profile state audit` | 27 s |
| `node simulator/test_taxi_demo_ui.js` | `PASS taxi laboratory browser journey` | 48 s |
| `node scripts/taxi_scenario_trace.js --out trace.md` | 11 sections, `Violations: 0` | 57 s |
| `node scripts/taxi_package_smoke.js generated-artifacts/taxi-demo/programs.json` | `PASS packaged programs: power-on order, LED command, transmit backpressure and release` | 15 s |

The package smoke run reads the output of `node scripts/build_taxi_demo.js`, so build first. The trace
samples three safety properties after every executed instruction of sections 1-5 (no more assigned
tasks than taxis, no task carried by both taxis, and a task marked busy only while it is assigned), and
every trip entry passes the clean-entry audit.

**Why the denial tests can be trusted.** An earlier set of probes used a `WORD` directive to stand in for
instructions that name CR12-CR15, which cannot be assembled. A `WORD` carries 27 payload bits and
faults as inline data ("cannot be executed") whatever register it appears to name, so those probes
passed for the wrong reason. They were replaced by `simulator/taxi_probe.js`, which compiles a legal
instruction and re-encodes one register field in memory. A denial now counts only when the test
asserts the exact fault type and, where it matters, the abstraction that faulted (`Probe.where`), and
a positive control shows the same instruction form succeeds when the access is legal. The field layout is
checked against the compiler's own bytes wherever the compiler can assemble the register.

## Cleanup inventory

Each row names the state a previous passenger could leave behind, who resets or controls it, what
happens to it, and the test that proves it. "Entry audit" is the check in `simulator/taxi_fixture.js`
that runs at the first instruction of every task trip in every taxi test. "Dirty passenger" is the
`test_taxi_model.js` task that fills every register and the heap, then returns with the keep-all mask
(`RETURNAL #4095`), so only the root's cleanup can remove what it left. "State audit" is
`test_taxi_state_audit.js`.

| State | Owner | Disposition | Evidence |
|---|---|---|---|
| DR0 | Machine | Always zero | Entry audit: every DR is zero |
| DR1-DR15 | Root cleanup | Zeroed before and after each trip | Entry audit; dirty passenger writes 14 DRs |
| DR home words in the Thread (words 1-16) | Root cleanup and machine | Zero at entry | Entry audit |
| CR0-CR4, CR7-CR11: descriptor words, M bit and saved capability homes | Root cleanup (loads NULL) | Zero at entry | Entry audit; dirty passenger loads all of them from its own C-list and keeps them |
| CR5 heap view and its 354 words | Machine installs the view; root cleanup zeroes the words before and after each trip | The only data window. Bounded by its cached base and limit, M=0 | Entry audit (base, limit, M=0, heap zero); heap regression (0 and 353 allowed, 354 and 478 denied); state audit: `RANGE` at 354, 478, 482 and 493 direct and indexed, `BOUNDS` for a negative index, `RANGE` for index plus offset, legal edges allowed |
| CR5 replaced by the passenger | Root cleanup writes through CR5 | The machine stops on that capability's own rights or bounds. The taxi stays busy, the task stays assigned and no further passenger starts | State audit: NULL gives `NULL_CAP`; its private state and the device output give `RANGE`; the read-only device events and the queue gate give `PERMISSION`. Each asserted to fault in the root |
| CR6 | Machine (CALL) | Task's own Enter identity, M=1 | Entry audit; state audit: LOAD into CR6 gives `PRIV_REG` |
| CR12 | Machine | Thread identity retained, no data rights | Entry audit; state audit: DREAD, DWRITE, LOAD through and LOAD into give `PRIV_REG`; SAVE of CR12 gives `PERM_L`; SAVE through it gives `PERMISSION` |
| CR13, CR15 | Machine | Null in the resident profile, M=0 | Entry audit; state audit: `PRIV_REG` for DREAD, DWRITE and LOAD; SAVE through them gives `NULL_CAP`; SAVE of them gives `PERM_L` |
| CR14 | Machine (CALL) | Task code view, M=1 | Entry audit; state audit: DWRITE gives `PERMISSION`, DREAD is allowed (the documented CR14 exception), LOAD into and through it give `PRIV_REG` |
| C-list rows | Machine and each row's rights | Cannot be read or written as data; there is no row past the last | State audit: DREAD and DWRITE through CR6 give `PERMISSION`; LOAD past the last row gives `BOUNDS` |
| Arithmetic flags | Root cleanup (final `MCMP DR0, #0`) | N=0, Z=1, C=1, V=0 | Entry audit |
| PC, STO and protected frames | Machine | STO stays in the stack zone; the saved caller identity is this taxi's own root | Entry audit; heap regression (denied writes leave it intact) |
| Dead stack and saved capability homes | Machine | Retained privately, unreachable through CR5, not erased | State audit seeds `0xabc000+i` into both Threads' stack words and finds them unchanged after six trips |
| Root code image, root private list and active-task row | Root | Code unchanged; the active-task row is cleared before Finish | State audit compares the root code words before and after, and checks the row |
| Task state behind its SELF identity | Task instance | Retained on purpose and private to the instance | Foundation test (A=2, B=1, no earlier passenger registers or scratch seen); per-task counts in `test_taxi_model.js` |
| Scheduler records and publication counter | Queue | Changed only by the queue's own methods, through the root or a per-task gate | State audit: root-only methods inside a gate give `INVALID_OP`; an unexposed method gives `BOUNDS`; another passenger's Wait and TOD signalling event 4 give `INVALID_OP`; Button signalling event 4 is allowed; `test_taxi_model.js`: empty, duplicate, invalid and full outcomes |
| Root cleanup interrupted by a fault | Root | Taxi stays busy, task stays assigned, nothing is republished or redispatched | `test_taxi_model.js`: injected faults at heap words 0, 177 and 353 of the after-trip cleanup |
| IRQ, lazy resolution, Lambda, pending host handlers, pet-name services | Excluded by the resident profile | Cannot occur | The fixture asserts their absence before every simulated instruction |
| Device input and output | Deliberately shared | Events read-only to tasks; one shared output block (RW); the MMI task has its own display buffer and a read-only scheduler view | State audit: MMI write through the scheduler view gives `PERMISSION` and the assignment is not released; the display write lands only in the display; the read-only events capability refuses a write (`PERMISSION`). Simulated devices only |
| Debug, trace and observation | Observer only | Detached read-only snapshots through a frozen controller that exposes only advance, event and snapshot | State audit: ten snapshots and a mutated snapshot leave memory unchanged; UI test: the controller is frozen with those three methods and refuses internal event ids and bad values; the page loads no external resource |

Inaccessible is not erased. A later regrant of a Thread needs its own initialization. A successful
return never publishes a free taxi before cleanup finishes, and a cleanup fault never retries or
publishes.

## Wait discipline compared with the native memory queue

The existing native memory queue (`simulator/native_memory_queue_fixture.js`) guards its state with a Busy
word: it does not CHANGE while Busy is held, clearing Busy is the publication boundary, and it keeps ready, reserved
and staged counts. Its test asserts at every Busy-free boundary that released work implies the Cleaner's wake
flag is set. Its "generations" are memory-block versions, not event generations.

The taxi queue is a different protocol. A task records the generation of the event it waits for; `Wait` stores
it while the record is still `assigned`; only the root's `Finish` publishes `waiting`; `Poll` examines only `waiting`
records. `test_taxi_model.js` delivers an event at four exact points of one trip (immediately before the task's
CALL to `Wait`, at the first instruction of `Wait`, at the first root instruction after the task returns, and at the
first instruction of the after-trip cleanup) and requires one extra trip and one processed change each time.

The memory queue is related evidence for cooperative discipline. Neither implementation is assumed to prove the other,
and the ownership generations in the named-instance review concern a different lifetime from device-event generations.

## What is not claimed

- **No physical qualification.** No bitstream was built and no board was run. The UART/Ethernet link, TOD,
  button and LED are simulated mailboxes and counters and are labeled that way in the page and the package.
- **No live adoption.** The programs are not in the Namespace, the IDE catalog, a boot image or a bitstream.
- **Events coalesce.** Several events before a task runs are one change with the newest value; this is not a
  packet FIFO and does not preserve every button edge.
- **A fault ends the demonstration.** Recovery is a separate decision.
- **Provisional policies.** Priority order, six tasks, two taxis, 32-bit generation counters that fault rather than
  wrap, and the queue status codes are implementation choices for this demonstration, not owner decisions or ISA rules.
- **Unrelated failures are unchanged.** The wider simulator suite has pre-existing failures (above). The suite runner's
  pre-flight synchronization check already fails on the last committed state (56 errors, none involving the taxi
  suite), so `taxi-model-tests` is registered as script-only and the guide gives direct `node` commands.
- **Simulator speed.** The shared simulator's per-step evidence capture limits the laboratory to about 3,000 native
  instructions per second; the page time-slices to stay responsive. Making the simulator faster is outside this work.

## Next stages (separate, not started)

1. IDE commands delivered as events to command tasks that alone hold write authority to the relevant mailbox.
2. Explicit Lazy Load for task code, published ready only after verified installation.
3. Lazy Resolve with the task's instance, state and rights preserved.
4. Exact-image RTL and physical qualification of the same programs against this package's trace.

## Rebuilding the package

```
node scripts/package_taxi_demo.js
node scripts/verify_taxi_demo_package.js generated-artifacts/church-machine-taxi-demo.zip
```

The packager runs every evidence job above, rebuilds the exact candidate bytes, and writes
`generated-artifacts/church-machine-taxi-demo.zip` with its `SHA256SUMS`. The verifier extracts it and judges it by
its own shipped code. See the guide, section 8, for what it checks.
