# Receiver inspection hold — isolated implementation

## Scope

The approved inspection-hold direction now has a tested signal-level RTL
implementation. It does not enable live reception or install new Namespace
bindings. Whole-fabric/reset/reuse qualification remains deferred to the
overall review, not passed or waived.

The existing **34-word evidence layout is unchanged**. No scratch RAM object
or second evidence record was added.

## Control contract

These are receiver control operations, not new ISA instructions or finalized
native API ordinals. A [native register adapter candidate](receiver-native-register-interface.md)
now maps them to DREAD/DWRITE. Production physical addresses remain unassigned.

| Input | Purpose |
|---|---|
| `begin_inspection` | One-cycle request to acquire inspection custody |
| `end_inspection` | One-cycle request to end inspection custody |
| `inspection_session` | Expected 64-bit transfer session |
| `inspection_request` | Expected 32-bit request identifier |
| `inspection_ticket` | Expected 64-bit transfer ticket |

The access gate permits either operation only for the configured **SR service**
in the owning Namespace/full 96-bit Thread view, on a qualified CPU request.
SYSTEM cannot acquire or end the inspection hold on SR's behalf.
Conflicting operations are rejected before authorization.

The receiver separately checks the expected session/request/ticket against its
frozen assignment. Access authorization alone is not operation success.

### Begin inspection

Accept only when:

- The expected transfer identity matches.
- The reservation is owned, receipt is complete and verification succeeded.
- The memory window is drained and hashing is finished.
- No inspection is already held.
- No setup, cancel, release or End request conflicts with Begin.

Acceptance sets the inspection-held state. A repeat Begin is rejected, not
treated as an implicit acknowledgment for a possibly different operation.
Before verification, after digest failure, or during hashing, Begin fails.

### While held

- Release and cancellation requests are rejected; they do not clear verification.
- Setup/re-arm cannot replace the owned transfer.
- Incoming payload cannot reopen the completed receiver.
- UART noise after receipt is rejected rather than treated as a new transfer
  or a reason to cancel the inspected receipt. Errors during active ingress
  still abort reception.
- Competing writes overlapping the reservation remain rejected.
- Frozen transfer identity, expected/measured digest and completed payload
  count remain associated with the same transfer.

Live bus status need not be constant: for example, an allowed outside-range
write can temporarily clear Drained. This does not replace the frozen evidence.
The hold does not prevent unrelated memory activity.

There is no timeout that silently drops the hold. No generic hardware-fault
recovery mechanism is claimed; faults must not trigger automatic memory reuse.
Global reset behavior still needs the deferred qualification.

### End inspection

Accept only when the hold exists, the expected transfer identity still matches,
the reservation is owned, hashing is inactive and the memory window is drained.
Reject a concurrent Begin/setup/cancel/release.

Acceptance clears **only the inspection hold**. It does not release receiver
custody, free the allocation, or publish a Namespace entry.

The trusted SR implementation must request End only after successful
publication or deliberate safe abort. The receiver cannot infer successful
publication merely from receipt of End.

## Outputs and return-code convention

- `inspection_held`: Boolean state; 1 means held.
- `inspection_accepted`: registered one-cycle pulse after a successful
  request edge.
- `inspection_rejected`: combinational rejection of the current request.
- `control_rejected`: also includes inspection rejection and prohibited release.

Requests are one-cycle strobes. The future native adapter must sample rejection
with the request and observe committed acceptance; it must not hold the
request high indefinitely or mistake a repeated request for the original one.
Its queued request context/provenance must be latched at acceptance.

The eventual API retains **DR1=0 for operation success, nonzero for failure**.
No numeric error-code assignments are introduced here.
`Verified` remains a separate Boolean: 1 means valid receipt verification;
0 means no valid verification result.

## Remaining integration

1. Map native control requests, responses and the bounded evidence capability.
2. Connect the real CPU-port decoder and UART FIFO.
3. Implement SR inspection/localization/publication using the held transfer.
4. Provide the authorized SR localization-write path without an unprotected
   release/reacquire gap. It is **not implemented** by this hold.
5. Complete the deferred overall writer/exclusion/reset/reuse review before
   live activation. The hold does not discharge the old-reference proof.

After authorized localization, the receipt digest remains evidence of the
original received bytes, not a claim that transformed bytes are identical.
Native installation must account for the permitted transformations.

## Verification

82 receiver/component and native SR regression cases passed in the coherent
verification run. New coverage includes a real byte-stream receive and RAM
hash followed by inspection, stale session/request/ticket rejection, duplicate
Begin, early/failed/hash-busy rejection, cancel/release/re-arm attempts,
late UART errors, competing writes, End before drain, owner/service/CPU-origin
restrictions and custody retained after End.

These tests do not claim a completed native installer or full-system proof.

See [register review](receiver-registers-review.md) and
[isolated RTL scope](direct-reception-isolated-rtl.md).
