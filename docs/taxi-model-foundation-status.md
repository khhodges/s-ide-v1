# Taxi model: isolation correction and remaining qualification

## Status

The demonstration is **not complete and not yet fully qualified**. The approved
simulator correction now checks cached descriptor bounds for DREAD/DWRITE.
No saved LUMP, live Namespace, boot image, or hardware changes were made.
The browser entry remains disabled pending the final exhaustive state audit,
browser verification and portable package.

## Correction verification

The native heap regression now permits offsets 0 and 353 and rejects both reads
and writes at offsets 354 and 478, preserving the saved caller identity.
The complete `test_taxi_model.js` suite now passes, including denial, wakeup
boundary tests, cleanup fault cuts and empty/full/duplicate queue outcomes.
The independent A/B/A instance foundation also passes.

RTL inspection found existing cached-limit checks in `hardware/dread.py` and
`hardware/dwrite.py`, before memory access. The existing
`hardware/test_phase1_rtl_operands.py` suite passed all 39 tests. This is RTL
source/test evidence, not physical-board qualification.

The sections below preserve the original failure evidence and provisional
inventory. Their failed/blocked labels describe the pre-correction state;
the exhaustive inventory still needs final reconciliation before acceptance.

## What passed

The native instance proof executes A, B, A through ordinary CALL/RETURN.
Each resident instance contains the same task instruction bytes and a private
C-list binding to its own state. Counts finish at A=2, B=1. This uses separate
resident copies of identical code, not a shared physical code body or a new
instance instruction. The active E GT selects CR6 and its SELF row.

Draft native queue/event code also exercised two taxis, priority/FIFO,
UART-like command -> LED -> acknowledgement, transmit backpressure, TOD,
MMI event handling, and entry cleanup despite a keep-all RETURN mask.
These are partial functional results, not acceptance of isolation.

## Blocking evidence

Run:

```
node simulator/test_taxi_heap_boundary_evidence.js
```

Originally this asserted the observed failure. It is now a passing protection
regression: success means legal heap accesses succeed and frame escapes fault.

In the disposable fixture:

| Item | Word address/value |
|---|---|
| Thread base | 8192 |
| CR5 heap base | 8210 |
| CR5 declared limit | 353 |
| Last heap word | 8563 |
| Stack begins | 8564 |
| Saved caller Enter GT address | 8688 |
| Saved root E GT | 0x4A000029 |

A task executing `DREAD DR2, CR5, #478` reads the saved root Enter GT
at address 8688 without a fault. A separate native run executes
`DWRITE DR2, CR5, #478` and replaces that frame word with 731, also
without a fault. Global M elevation is false. There are no host queue,
task-dispatch or access-check replacements.

The ordinary acceptance suite correctly fails earlier on an out-of-heap read:

```
node simulator/test_taxi_model.js
```

The simulator data instructions calculate the address from CR5's heap base,
but their `mLoad` range validation defaults to the complete Namespace Thread
object range rather than the narrower heap view. Therefore the fixture cannot
classify private stack words as inaccessible to the next passenger.

This does not establish an ISA impossibility or a physical FPGA defect.
Hardware LOAD bounds and historical architecture text are not sufficient
evidence for the current DREAD/DWRITE contract. The exact intended CR5 data
access boundary must be checked before correcting shared runtime code.

## Cleanup inventory and acceptance status

| State | Intended disposition | Current evidence |
|---|---|---|
| DR0 | Fixed zero | Native entry assertions |
| DR1–DR15 and their homes | Reset to zero before task entry | Dirty native passenger and entry assertions; homes need full final audit |
| CR0–4, CR7–11, descriptor words and M | Clear | Dirty keep-all RETURN and entry assertions |
| CR5 | Retain machine-installed Thread heap view, M=0; clear its scratch words | Scratch clearing passes; enforcement of its upper bound **fails** |
| CR6 | Reconstructed active E identity/C-list, M=1 | Native CALL and SELF checks |
| CR12 | Retain current Thread identity, no application data permissions | Hostile encoded DREAD is denied |
| CR13, CR15 | Null in this restricted fixture, M=0 | Entry assertions; remaining hostile probes not reached in aggregate run |
| CR14 | Reconstructed task code view, M=1 | Entry assertions; not arbitrary retained passenger state |
| Arithmetic flags | Deterministic result of final comparison | Entry assertions |
| PC, STO, active/suspended frames | Retain only machine-owned execution context | **Blocked:** saved caller frame is task-readable/writable through CR5 |
| Unused stack and saved capability homes | Inaccessible to passenger | Cannot claim this while the heap escape exists |
| Root private C-list and root data | Retain root-owned state; clear active-task row before release | Implemented in draft; full publication-cut qualification pending |
| Task state behind its SELF environment | Retain | Independent A/B/A state proof |
| IRQ, lazy resolution, Lambda, pending host handlers | Excluded from resident cooperative profile | Initial profile checks; full frozen-profile certificate pending |
| Device input/output | Deliberately shared, explicitly scoped interaction | Simulated mailbox only; not physical transport qualification |
| Debug/trace/history | Observer-only, not task authority | No writable simulator handle exposed by planned UI controller |

The inventory is provisional and must be completed against all state writers
before acceptance. Inaccessibility is not erasure; later regrant needs safe
initialization. A successful return cannot publish an available taxi before
cleanup completes. A cleanup HardFault must not silently retry or publish.

## Existing wait discipline

The existing native memory-queue implementation publishes lifecycle state and
wakes its Cleaner; its tests assert that published work cannot lose that
wakeup. It is useful related evidence, but it is not an implementation of this
new task-event protocol. Ownership generations discussed in the named-instance
review concern a different lifetime and must not be conflated with device
event generations.

The draft uses bounded, nonwrapping event generations and latest-state
coalescing. It is not a packet FIFO or a claim to preserve every button edge.
Wait registration remains assigned until root cleanup and Finish; Poll alone
makes waiting tasks ready. Remaining race/fault tests are not declared passed:
the aggregate suite stops at the isolation failure.

## Approved decision and remaining work

The owner approved a focused investigation/correction of the existing CR5 data-access
boundary, preserving ISA/GT format and validating both legal heap accesses and
forbidden stack/frame accesses. Inspect the corresponding RTL data path to
determine whether this is simulator-only, without modifying/programming
hardware. If the intended semantics are unclear or require an ISA change,
return with that specific decision rather than inventing a new rule.

The boundary correction and native suite now pass. Reconcile the complete cleanup inventory and
only then finish event-ordering tests, the read-only observation checks,
browser demonstration and portable package. Later IDE command routing,
Lazy Load, Lazy Resolve and physical qualification remain separate stages.
