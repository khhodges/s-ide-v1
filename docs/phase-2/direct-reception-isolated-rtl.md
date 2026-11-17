# Isolated direct-reception RTL

The user authorized isolated receiver RTL/interface work. This candidate is
connected to native core and byte-stream UART models in isolated tests,
including the [fixed-profile installer](fixed-profile-installation-proof.md).
It is not connected to live RAM, physical UART pins, Ethernet or a live installer.

## Implemented boundary

- `hardware/direct_receive_window.py`: one-word elastic buffer, one outstanding
  write, protected setup, frozen allocation and transfer identity, 128-bit
  Namespace identity and target slot, full 96-bit owner Thread view, session/request/ticket
  matching. Metadata/self/boot slots 0–2 cannot be receive targets. The protected
  setup must additionally enforce the actual Namespace span and assignment.
- No packet can select an address. Words go sequentially into the frozen
  range; duplicate/out-of-order/partial words are rejected.
- Monotonically increasing tickets prevent reuse of earlier transfer tickets
  during one uninterrupted controller lifetime. This is not cross-reset proof.
- The competing-writer port rejects writes overlapping the entire reservation,
  including its unused tail, while custody is held. Outside writes may proceed.
- Cancellation discards unaccepted receiver requests but drains accepted ones.
  Release is rejected until drain completes. Truncated finish fails closed.
- `hardware/direct_receive_sha256.py`: hashes actual RAM with backpressured,
  single-outstanding reads; runtime length up to 32,768 words (128 KiB).
  Lengths must be positive multiples of 16 words. Reads receive responses at
  least one cycle after acceptance, exactly one response per accepted read.
- `hardware/direct_lump_receiver.py`: hashes only after surrender/drain,
  compares against the expected digest latched from protected setup, retains
  custody during hashing, rejects early release, and suppresses verification
  after cancellation. Bad digest is explicit, not a publication result.

There is deliberately **no installed or published output**. `verified` means
only that received RAM matched the frozen expected digest. SR must independently
match SYSTEM pending state, validate/localize the artifact, complete ownership
bookkeeping and publish last.

## Trust and integration obligations

The candidate's read-only evidence ABI exposes 34 words, without assigning
physical MMIO addresses or creating a live grant:

| Words | Contents |
|---|---|
| 0 | Status bits: owned, drained, ready-for-verification, verified, digest-error, hash-busy |
| 1–4 | Full Namespace identity, low word first |
| 5–10 | Target slot, owner Thread GT, byte base, allocation words, payload words, completed words |
| 11–15 | Session low/high, request, ticket low/high |
| 16–23 | Frozen expected SHA-256, most-significant word first |
| 24–31 | Measured SHA-256, most-significant word first |
| 32–33 | Owner Thread cached byte base and authority word |

Word 6 carries the owner's GT, not the entire owner identity. Authorization
compares the complete 96-bit Thread view plus Namespace identity, so matching
GT bits cannot substitute for a matching physical Thread view.

SR must use `verified`, not merely `ready-for-verification`, and independently
match the pending context. This ABI must be integrated under an owner-qualified
control gate and stable custody through SR's final publication. A future bus
adapter must reject writes to the evidence aperture; it must not silently
acknowledge them, including writes attempted using M. No such core/MMIO adapter
is claimed here.

The setup authorization and fabric-quiescent inputs are internal trusted
control/fabric signals, not caller-written evidence flags. Their concrete
native access gate and global memory-fabric proof are not implemented here.
The pool must already exclude all allocated/reserved objects.

ALL competing writers must traverse the exclusion boundary for the guarantee
to apply. This module cannot prevent writes through an unconnected debug,
DMA or CPU port. After reset, start must remain blocked until the real fabric
has drained; fresh sessions/tickets and retained allocation custody also need
cross-reset qualification. Never infer these from a reset counter or idle bit.

This is a new full-128-bit identity interface, not an implicit conversion of
the older Namespace96 receiver contract. The DRX1 codec and access-gate candidate
below are isolated; no physical MMIO addresses or live protocol have been
frozen. Core-context wiring, the actual UART FIFO adapter, and native
InstallLumpM integration remain open. The reference-retention/private-custody gate remains
open, including allocator clearing before the first receive write.

## Tests

The window tests exercise setup bounds/overflow, unauthorized setup, maximum
payload, upper Namespace bits, changed inputs after acceptance, wrong identity,
duplicate/stale replies, partial words, memory backpressure, cancel/drain,
reentrant setup and competing writes. SHA tests compare actual RAM readback
against Python hashlib at 16, 64, 128 and 32,768 words. Composition tests cover
matching/bad expected digests, changed expected digest after acceptance,
competing writes during hashing, cancellation and premature release.

Passing these isolated tests does not close full-image Gates R/W or qualify
the application for direct reception.

## Byte ingress and access-gate candidate

`direct_receive_protocol.py` defines **DRX1**, explicitly distinct from the
older staged protocols. Its 48-byte little-endian header is:

| Byte offset | Field |
|---|---|
| 0 | ASCII DRX1 |
| 4 | Full Namespace identity, 16 bytes |
| 20 | Slot, 4 bytes; upper 16 bits must be zero |
| 24 | Session, 8 bytes |
| 32 | Request, 4 bytes |
| 36 | Ticket, 8 bytes |
| 44 | Payload word count, 4 bytes |

Exactly the declared payload follows; its length must match protected setup
and be a power of two between 64 and 32,768 words. No wire field supplies a
destination address, expected digest, owner grant, or publication command.

`DirectReceiveUART` accepts decoded bytes through valid/ready, validates the
entire header before any payload write, assembles one word, and feeds the
existing bounded receiver. No full-LUMP staging buffer is introduced.
UART parity/framing/FIFO-overrun errors must drive `byte_error`; the upstream
adapter must hold a byte while stalled or report overflow, never silently
drop it. A truncated transfer remains incomplete until explicit cancellation.
After complete receipt, extra bytes are rejected without reopening writes.
There is no automatic resynchronization or automatic release on failure.

`ReceiverAccessGate` uses configured Namespace/SYSTEM/SR identities and
**protected execution context**:

- SYSTEM may set up only its own Namespace/Thread transfer.
- SYSTEM alone may cancel/release its owned transfer.
- SYSTEM and SR may read evidence only in the owning Namespace and full Thread view.
- All writes to evidence and out-of-range reads fault.
- SR cannot acquire SYSTEM's setup authority merely by being trusted SR code.

`GuardedDirectReceiver` structurally connects that gate to the byte receiver,
including setup, cancellation, release and evidence reads. Its context wires
are NOT bus parameters. A real core adapter must supply authenticated runtime
views and latch acceptance decisions before any deferred bus response.
Equal service slot numbers in two Namespaces do not authorize each other.

The gate also requires a CPU-port provenance signal for the particular request.
A DMA or debug request cannot borrow the CPU's current service identity merely
because privileged code is running concurrently. The signal defaults to false
and must be supplied by the actual CPU-port decoder, not an aggregate bus.

`ReceiverContextBinding` derives identities from exact admitted-image
configuration and matches the protected Namespace and CR14 execution views,
including physical base, bounds and generation. It reuses the image-bound
M-control recipient matcher. It does **not** use an arbitrary CR6 token as
proof of which code is executing. Full Namespace metadata is retained; no
truncation into the older Namespace96 wire schema is performed.

The core now exposes read-only Namespace, code and Thread views for this
adapter. `ImageBoundDirectReceiver` structurally connects those core outputs
through the image-bound matcher to the guarded receiver. CPU-port provenance
defaults to disabled until the real request decoder is implemented.
Six full-core SR CALL/RETURN cases check the real SR execution origin.
They also confirm that the boot caller's restored XR view is **not** silently
accepted as the E-only service's X view. Bootstrap privileges must be separately
specified and qualified, not added by masking permission differences.

These bindings assume the admitted Namespace metadata and executable views
remain fixed. A changed image/view requires fresh qualification/configuration,
not reuse of stale service records.

Validation: 76 receiver/component cases and six full-core SR cases passed.
The negative cases cover different physical Thread views with identical GT
bits, different Namespace/code views with identical slots, unauthorized bus
masters, modified payloads and malformed transport identities.

This is still not a deployed UART driver, hardware memory-map assignment,
whole-fabric permission proof, or general native installer. The core's
memory bus is now connected to candidate apertures in isolated native tests;
there is no live address assignment. See the
[native register interface](receiver-native-register-interface.md). The staged
path is unchanged.

The access gate rejects conflicting operation flags and provides authorization,
not a successful command acknowledgment. The candidate bus adapters also
observe controller acceptance/rejection and drain/hash state; an authorized
release while hashing is still rejected by the receiver. Do not acknowledge a
write merely because the requesting service passed the access gate.

The approved [inspection hold](receiver-inspection-hold.md) is now implemented
and tested in isolation. It adds SR-only Begin/End controls without changing
the 34-word evidence layout. The native test adapter does not activate live
MMIO. SR localization now uses a dedicated, qualified writer and waits for
physical completion; the competing-writer port remains excluded throughout.
