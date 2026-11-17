# Receiver registers — ownership and SR access review

## Approval and scope

The user approved the explained division of responsibility: **SYSTEM supplies
the expectation, hardware produces the observation, and SR checks the result
before installation/publication.** This document records those details for review.

This is an isolated target-build design, not permission for live provisioning,
saved-binding changes, synthesis or flashing. The physical register addresses,
final capability/Namespace binding and native InstallLumpM connection remain
unfinished. Approval of the responsibilities below does not silently choose
between a common Artix7 capability and a separately bounded evidence view.

**Subsequent approval:** the user directed us to follow the recommendations
and document them. The selected direction is the bounded read-only evidence
view and explicit SR inspection custody described below. The overall
fabric/reset/reuse review is deferred, not waived. These are approved design
directions. The inspection hold now has an isolated signal-level implementation;
the native register adapter now also has an isolated, tested candidate. The
production address/binding assignments and installer are still unfinished.
See the [native register interface](receiver-native-register-interface.md).
The subsequently approved [fixed-profile proof](fixed-profile-installation-proof.md)
now executes native setup, linking, publication, conversion, CALL and release.
That restricted proof is not a general or production InstallLumpM implementation.

## 1. What this register group is

It is **not one register** and is not another SR scratch-storage object.
There are two interfaces:

1. **Protected setup/control inputs:** SYSTEM supplies the transfer assignment
   and requests lifecycle actions.
2. **Read-only evidence outputs:** SYSTEM and SR inspect the receiver's frozen
   assignment, progress and hardware-generated result.

The evidence window exposes 34 words of 32 bits each: **136 bytes of MMIO
address space**, not 136 bytes allocated in application RAM. Hardware registers,
hash state and small ingress buffers still consume FPGA resources.
The payload occupies its separately reserved RAM allocation.

No second installation record or private SRWork RAM object is introduced.

## 2. Who writes what?

| Writer | Writes or supplies | Cannot do through this interface |
|---|---|---|
| SYSTEM | Namespace identity, target slot, owner Thread view, session, request, ticket, destination byte address, allocation length, payload length and expected SHA-256 | Directly set the verification result or measured digest |
| SYSTEM | Setup, cancel and release requests | Override receiver bounds, drain or hash-state rejection |
| UART sender | Matching transfer header and payload bytes | Choose a RAM address, expected digest, owner grant or publication command |
| Receiver hardware | Frozen setup snapshot, completed-write count, state, measured digest and verification result | Publish a Namespace binding merely because reception succeeded |
| SR | No evidence-register writes | Rewrite the observation it is supposed to check |

SR now has separately authorized Begin/End inspection control requests in the
isolated candidate. Those are not evidence-register writes and do not give SR
SYSTEM's setup/cancel/release authority.

SYSTEM writes **setup inputs**, not the read-only evidence window. On an accepted
setup, the hardware latches those inputs. Changing the input wires afterward
does not change the active transfer.

An authorized setup request is not automatically successful: the receiver
also checks its state, range, length, identity and ticket conditions.
The future bus adapter must report actual acceptance or rejection, not merely
the access gate's authorization.

## 3. Who may read?

The configured SYSTEM and SR services may read while the transfer is owned,
and only in the owning Namespace and **complete 96-bit Thread view**.
Ownership is not established by equal Thread GT bits alone.

Execution identity comes from protected core views matched against the exact
admitted image, including Namespace/code base, bounds and generation. An
arbitrary CR6 token is not proof of which service is executing.

The particular request must originate from the CPU port. DMA/debug traffic
cannot borrow the CPU's service identity merely because privileged code is
running at the same time.

The access gate rejects writes to evidence, out-of-range reads, conflicting
operations and unauthorized requests. M does not turn these read-only
hardware outputs into writable success flags.

## 4. Exact read-only evidence layout

Indices are **word offsets**, not physical addresses.

| Words | Meaning | Origin |
|---|---|---|
| 0 | Status bitfield, described below | Hardware |
| 1–4 | Full 128-bit Namespace identity, low word first | Frozen SYSTEM setup |
| 5 | Target Namespace slot | Frozen SYSTEM setup |
| 6 | Owner Thread GT, the low word of its complete view | Frozen SYSTEM setup |
| 7 | Destination byte address | Frozen SYSTEM setup |
| 8 | Allocated size, in words | Frozen SYSTEM setup |
| 9 | Expected payload length, in words | Frozen SYSTEM setup |
| 10 | Completed payload-write count, in words | Hardware |
| 11–12 | Session identifier, low/high words | Frozen SYSTEM setup |
| 13 | Request identifier | Frozen SYSTEM setup |
| 14–15 | Ticket, low/high words | Frozen SYSTEM setup |
| 16–23 | Expected SHA-256, most-significant word first | Frozen SYSTEM setup |
| 24–31 | Measured SHA-256, most-significant word first | Hardware hashing actual RAM |
| 32 | Owner Thread cached byte base | Frozen SYSTEM setup |
| 33 | Owner Thread cached authority word | Frozen SYSTEM setup |

Words 6, 32 and 33 together carry the complete owner Thread view.
SYSTEM must obtain the expected digest from the admitted artifact assignment,
not accept a digest from the arriving packet as its own proof.

### Word 0: status bits

| Bit | Name | Meaning |
|---|---|---|
| 0 | Owned | Receiver still holds the reservation |
| 1 | Drained | The write window has no pending or outstanding write |
| 2 | Ready for verification | Receipt is complete and the write window is drained |
| 3 | Verified | The actual-RAM digest matched the frozen expectation |
| 4 | Digest error | Hash verification failed |
| 5 | Hash busy | Hashing/readback is in progress |
| 6–31 | Reserved | Zero in the current candidate |

**Ready for verification is not verified. Verified is not installed.**
Drained is also not permission to release while hashing is still active.
Evidence must not be used after ownership has been released; old field values
are not a new transfer's authority.

### Boolean flags versus API return status

`Verified` is a Boolean observation, not an API return code:

| Interface | Zero | Nonzero / one |
|---|---|---|
| API return in DR1 | Operation succeeded | Operation failed; defined error code |
| Verified bit | No valid verification result | 1: received RAM matched the expected digest |

Keep these conventions distinct; do not invert the hardware bit to mimic a
return code. A successful **status-read** API may return DR1=0 while reporting
Verified=0: the read succeeded, but the payload is not verified. An
**installation** API must not return success without its required verification
and installation checks. HardFault remains separate from ordinary API status.

Hash-busy=0, Verified=0 and Digest-error=0 means **no valid verification result**,
not success. It may indicate not started or suppressed verification after
cancellation. No additional diagnostic bit is selected by this clarification.

## 5. End-to-end sequence

1. **Reserve:** SYSTEM obtains an eligible destination allocation. All allocated
   LUMPs, manager bookkeeping and other reserved regions must be excluded.
   Private custody/reference safety must hold before clearing or receiving.
2. **Arm:** SYSTEM supplies the protected assignment and expected digest.
   The receiver validates and freezes accepted setup.
3. **Receive:** The sender supplies identity and bytes, not physical addresses.
   The receiver writes sequentially inside the reservation.
4. **Surrender and drain:** Stop receiver writes and complete accepted writes.
   Every competing writer must be excluded from the reservation.
5. **Hash:** Hardware reads actual RAM and compares its digest with the frozen
   expected digest. A packet's claim of success is not used.
6. **Inspect:** under the approved inspection hold below, SR reads the evidence
   and independently matches it to SYSTEM's
   pending operation: Namespace, slot, owner, transfer identity, allocation,
   length and expected artifact.
7. **Install and publish:** SR performs the remaining artifact validation,
   localization and ownership checks, then publishes the Namespace entry with
   its valid seal written last. The fixed-profile native integration is tested;
   the general installer remains unfinished.
8. **End receiver custody:** SYSTEM requests release after the appropriate
   successful handoff or safe failure cleanup. Ending receiver custody must
   not be confused with freeing an installed LUMP's allocation for reuse.

MakeInformM subsequently recognizes a correctly published local binding
without Lazy Load. It does not treat a receiver success flag as a substitute
for the Namespace-entry checks.

## 6. Failure behavior

- Wrong transfer identity/header: reject before payload writes for that frame.
- Corrupt payload: digest mismatch; no successful verification or publication.
- Truncated transfer: remains incomplete until explicit cancellation.
- Cancellation: discard unaccepted writes, but drain accepted writes.
- Release during hashing or before safe drain: reject; retain custody.
- Additional bytes after complete receipt: reject without reopening writes.
- Unauthorized evidence write: access fault, never a silently accepted write.

The current candidate may finish hashing after cancellation while retaining
custody; it suppresses verification and does not release memory prematurely.
Cross-reset custody, stale transactions and real fabric quiescence still need
qualification. Test success does not replace the memory-reuse safety proof.

## 7. Why SR needs an addressing capability

Ordinary CLOOMC reads need a capability identifying the intended register
range. M is not an address and does not make the existing M-control view a
reference to unrelated receiver registers.

The alternatives considered were:

- **Common Artix7 view:** named offsets within the hardware group; broader
  access, potentially avoiding a separate evidence-view binding.
- **Bounded evidence view:** proposed name `ide.Artix7.ReceiverEvidence R`;
  narrower access, but an additional private SR import and a Namespace binding,
  potentially another table entry.

Both expose the same existing hardware evidence. Neither allocates another
scratch RAM object. No new binding or trusted permission definition has been
silently installed by writing this document.

**Selected direction:** the bounded `ide.Artix7.ReceiverEvidence R` view.
This is a least-authority decision, not a security-neutral layout choice.
A common Artix7 view would expose additional registers and possibly read-side
effects. The bounded view's exact Namespace slot and physical address remain
to be assigned in the target design; controls need separate authorization.

## 7A. Inspection hold — isolated RTL implemented

The approved direction below is now implemented at the signal level.
See [the control contract and tests](receiver-inspection-hold.md).
The isolated native register interface and fixed-profile installer are now
tested, including bounded SR localization writes. Production API integration
and general binding plans remain unfinished.

Use explicit receiver custody during SR inspection and publication, rather
than relying on an undocumented promise of uninterrupted software execution.

1. SR requests **Begin inspection** for the expected transfer.
2. Accept only the qualified SR service in the owning Namespace/full Thread
   view, with matching transfer identity, valid verification and completed
   hashing. Reject an ineligible or conflicting request.
3. While held, reject lifecycle operations that cancel, release or replace
   the inspected transfer. Preserve stable transfer evidence. Late transport
   activity must not reopen writes or silently replace this evidence.
4. SR checks the same session/request/ticket and pending assignment throughout
   inspection. Owned alone is insufficient: release and re-arm could otherwise
   make Owned true again for a different transfer.
5. Preserve protected custody through validation, authorized localization and
   final publication. The SR-only localization path is now exercised by the
   fixed-profile proof; general installation still needs qualification;
   releasing the reservation just to permit those writes is not acceptable.
6. SR requests **End inspection** after publication or deliberate safe abort,
   with accepted installation writes drained. Ending the hold does not itself
   free payload memory or release receiver custody.

These are receiver control operations, **not new ISA instructions**.
Signal-level acknowledgments are specified in the linked control contract;
candidate register offsets/results are specified in the native interface.
Production addresses and public SR API signatures remain unfinished.
The existing 34-word evidence layout is unchanged.
No second evidence record or scratch RAM object is required by this direction.

A fault retains custody; do not silently unlock and free the allocation.
Reset recovery must be qualified in the deferred overall review.
Legitimate fatal errors must fail closed, not be hidden by an inspection hold.

The measured digest records verification of the received bytes **before**
authorized localization. It is not a claim that post-localization bytes still
equal the incoming digest. Protected transformations and publication checks
must account for that distinction.

### CPU-origin enforcement

`ReceiverAccessGate` already checks `core_request` for every authorized
operation. The real CPU-port decoder must generate this qualification for
the particular request; that connection is unfinished. It cannot be a
caller-written flag or a reflection of whichever service happens to be running.
Queued requests must retain their accepted provenance/context.

The gate's authorization does not acknowledge controller success. Bounds,
busy state, inspection custody and actual command completion must also be
checked by the eventual bus adapter.

### Two independent reuse obligations

- **Evidence-window reuse:** prevent mixed or stale transfer evidence from
  becoming installation authority. Inspection custody and transfer identity
  are required, not merely clearing a digest or rechecking Owned.
- **Payload-memory reuse:** prevent old capabilities or outstanding writes from
  reaching a new allocation. An inspection hold does not discharge this proof.

## 8. Implemented versus still required

**Implemented and tested in isolation:** bounded write window, drain handling,
actual-RAM SHA-256, byte-stream ingress, evidence layout, access gate, and
image-bound protected-context wiring, explicit SR inspection custody and
native test-LUMP register access.
Native SR CALL/RETURN tests exercise
the execution-context binding.

**Still required before activation:** physical address/capability binding,
CPU request decoder and acknowledgments, actual UART FIFO integration,
complete memory-fabric exclusion and reset handling, native InstallLumpM,
publication-writer qualification and reference-retention/private-custody proof.

No live receiver aperture or installation path is claimed complete.

**Deferred by the user:** item 4 of the recommendations—the overall review of
all memory writers, fabric exclusion, reset handling and memory reuse.
Continue isolated development without treating this deferral as a passed
check. Before live reception/installation or unsafe memory reuse can be
enabled, those obligations must be resolved. The isolated receiver's own
stop/drain behavior is not yet a whole-fabric guarantee.

## Related specifications and implementation

- [Isolated receiver RTL and evidence](direct-reception-isolated-rtl.md)
- [Direct-reception safety contract](direct-reception-contract.md)
- [SR installer contract](../phase-1/sr-install-lump-api.md)
- Evidence layout: `hardware/direct_lump_receiver.py`
- Access policy: `hardware/receiver_access_gate.py`
- Core context binding: `hardware/receiver_context_binding.py`
- Composition: `hardware/guarded_direct_receiver.py`
