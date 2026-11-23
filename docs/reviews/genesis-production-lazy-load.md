# Genesis production direct Lazy Load

## Scope

Local implementation of the owner's request to connect production Lazy Load,
using the existing admitted SYSTEM/SR roles. No ISA change, saved application
update, synthesized bitstream, physical operation or live allocator adoption.

The Genesis production top now composes its native core with the existing
direct receiver and shared banked RAM. Length, expected digest, destination,
slot, session, request and ticket are staged by native SYSTEM software at run
time. They are not RTL parameters or a constructor-time artifact table.
The wire carries identity and opaque bytes, not a destination or an authority
grant. Native SR remains responsible for checking/localizing/publishing.

This supplies the mechanism for a **fresh private allocation**. It does not
establish safe reclamation, clearing, stale-reference invalidation, reuse,
allocator policy or suspended-CALL resumption in a live pool.

## Four-register receiver window

Use the existing Artix7 capability; no new Namespace device entry or external
receiver aperture. Word offsets below are relative to Artix7's byte base
`0x40000000`.

| Address | Word offset | Register | Direction | Behavior |
|---|---:|---|---|---|
| `0x4000001C` | 7 | DATA | R/W | Access the selected bank/index. Command-word writes through DATA reject. |
| `0x40000020` | 8 | STATE | R | Read the selected bank's word-zero status/result. |
| `0x40000024` | 9 | SELECTOR | R/W | Bits 9:8 select bank; bits 7:0 select word index; other bits must be zero. |
| `0x40000028` | 10 | TRANSACTION | W | Write the selected bank's word-zero command; reads reject. |

Selector writes require an actual admitted SYSTEM/SR origin. The selector is
bound to the exact Namespace identity, protected Thread view and executable
role, not just a slot or caller-supplied CR token. Each context must select
before accessing DATA/STATE/TRANSACTION. A capability used to write SELECTOR
needs W; a separate R view may then read the same context's DATA/STATE.
Holding the Artix7 GT alone does not provision a receiver role.

Setup/release dispatch occurs one cycle after actual native command acceptance.
The adapter freezes the accepted authority, Namespace and Thread; it does not
reauthorize from a later live context. This breaks acceptance/reservation/fault
feedback while retaining exclusion on the actual reservation-start edge.

Banks retain the existing protected receiver register semantics:

- **0 — evidence:** indexes 0–33, read-only. Word 0 reports owned, drained,
  ready-for-verification, verified, error and hashing flags in bits 0–5.
  Genesis bit 4 includes a failed/cancelled transport as well as a digest
  mismatch. Other words report the frozen transfer identity, geometry,
  expected/measured digest and owner. Reads require the current transfer owner
  and SYSTEM or SR. No packet or selector can write evidence.
- **1 — SR inspection/localization:** indexes 0–15 are selectable, but only the
  existing adapter's defined operations succeed. Words 1–5 stage the session,
  request and ticket; words 7–8 stage localization offset/data. Commands 1/2/3
  begin inspection, end inspection and localize one word. R0 reports
  success/rejected/pending/no-result as 0/1/2/3; R6 reports inspection held.
  Exact transfer matching and the protected current SR origin remain required.
- **2 — SYSTEM setup/release:** selectable indexes 0–31; defined staging
  words are 1–17: slot, session low/high, request, ticket low/high, byte base,
  allocation words, payload words and eight SHA-256 words in digest order.
  Commands 1/2 arm and release. R0 is 0/1/2/3 as above. Other reads/writes
  reject. All fields must be staged by the same qualified context.

The internal 256/64/128-byte decoder coordinates used to reuse the existing
adapters are **not physical MMIO mappings**. The old isolated trial addresses
are not installed as production aliases.

The admitted Namespace identifies the authorized SYSTEM/SR origin; it does not
contain the allocator's physical pool. Following the owner's independent-pool
approval, setup accepts allocations anywhere within the physical RAM aperture.
The direct window retains alignment, count, whole-RAM, ticket-progression, drain
and exclusive-custody checks. Setup is not an allocation grant: trusted native
software must already have established ownership and safe invalidation before
allocator clearing and reception. A sender cannot select the destination or
make a range free merely by supplying a ticket.

Image replacement resets the receiver and staged controls as volatile
image-owned state. It is not a rollback promise or evidence for Thread-local
reset/reuse safety.

## Framed transport

The matching Genesis framed implementation adds command **5**, with the
existing CSI3 command header's epoch and length fields. Its body is one DRX1
packet: 48-byte little-endian identity/count header, followed by an exact
power-of-two payload of 64–32768 words.

The receiver accepts this only for the current RUNNING image epoch and an
already armed native SYSTEM assignment. DRX1 must match the frozen Namespace,
slot, session, request, ticket and word count. It cannot arm an allocation or
change its digest/destination. Unsupported pipelining, malformed framing,
timeout, mismatched packets and corruption fail explicitly.

Receipt goes directly to the final reservation. RAM hashing does not start
until the exact outer frame closes. Without that condition, a native poller
could publish a payload before a truncated or overlong container is rejected.
No partial/extra frame can become verification evidence.

Command-5 replies use the existing request-correlated typed reply:

- **OK:** the complete frame was accepted and hashing of actual reserved RAM
  matched the native assignment.
- **Rejected:** no successful verification; custody is not released by a reply.
- Broken framing may instead latch the stream failure and require the
  existing explicit recovery operation; no implicit retry/resynchronization.

**OK does not mean published or executed.** Native SR must perform inspection,
localization and publication; SYSTEM must explicitly release custody before
calling the target. Application output cannot fabricate a typed reply.

`Frame.lazy` provides the matching host encoding. The bridge's Genesis
`action="lazy"` accepts an immutable base64 DRX1 packet and exact
`genesis_epoch`, requires a correlated RUNNING query, sends command 5 through
the existing single-writer link and returns `genesis_lazy="ram-verified"`.
It does not synthesize native assignments, infer software identities, choose
slots, retry, publish, execute or release custody. A matching Genesis FPGA
implementation is required; there is no legacy fallback.

## Verification boundaries

The focused tests include:

- Context-bound selectors, unqualified/wrong-Thread accesses, unsupported
  selectors, write-to-evidence, command-through-DATA rejection, incomplete
  staging and out-of-Namespace setup.
- Actual banked-RAM writes/hash and correlated command-5 replies; wrong ticket,
  stale epoch, corruption, truncation and extra-frame content.
- An explicit proof that hashing/verification cannot precede outer closure.
- Host refusal of malformed packets and incorrect image state/epoch.
- A fast preloaded native diagnostic fixture that validates SYSTEM/SR
  descriptors from RAM, not host-supplied executable views.
- A full production-top fixture that first streams, hashes and admits its
  disposable V2 image, provisions roles, then executes native SYSTEM setup,
  framed DRX reception, SR localization/seal-last publication, SYSTEM custody
  release, target CALL and Boot completion.

The disposable software uses the shared compiler unchanged. It adapts its own
source-level register accesses to this window and its own SR publication
offsets to the V2 tail table. Its target Inform is materialized using the
ordinary authorized M/scratch path; this is not qualification of all historical
V1 SR conversion methods. The harness supplies transport bytes and observes
RAM commits/retirement; it never supplies core read data, publishes a descriptor,
changes core registers or grants success.

The full fixture models decoded UART bytes, not physical UART timing. Its
fresh test allocation is not a general allocator or reclamation proof.
Watchdog, remaining devices, IDE role sourcing, complete source-freshness
coverage, vendor fit/timing and physical acceptance remain separate work.

## Disposable live-alias counterexample

`hardware/test_genesis_reuse_boundary.py` uses the preloaded-RAM production
bridge, real core, admitted SYSTEM/SR bindings and native SYSTEM setup. Before
execution it adds a valid, different-slot R descriptor overlapping the proposed
destination and a saved Thread-home GT to that descriptor. Native setup still
arms the receiver. The test confirms those exact root words initialized RAM
and no writes replaced them before setup; it stops **before** delivering bytes.

This is a passing *gap characterization*, not a reuse-safety PASS or a known
exploit against a saved image. It does not assume an arbitrary ROOT list is
complete. The separate native JS lifecycle audit likewise intentionally reports
`BLOCKED_ALIAS_COVERAGE` with exit 2 when its slot-only collector misses a
different-slot overlap and the allocator subsequently reuses the range.

The disposable Genesis image presently supplies no native proof that a released
allocation is unreferenced across both Namespaces, saved homes, protected
continuations and capability-bearing storage. Nor does admission provision
object-bounded peer inspection views or a complete exact-image root inventory.
The receiver's physical exclusion starts at setup; reuse safety must hold
**before allocator clearing**, earlier than setup. Keep recycled ranges
unqualified until an exact-image native range-retention implementation covers
those roots in an exclusive retirement window. A digest, zeroed range, allocator
ticket, or host-supplied `safe` bit cannot close this gate.

### Native saved-home retention slice

The optional disposable `prepare(retention_probe=True)` image now adds a
private, object-bounded R view of its existing 1024-word entry Thread at slot
15. It does not allocate another Thread body. SR retains its existing private
Namespace view; neither view is supplied by a retirement caller. These are
disposable bindings only, not modifications to the selected saved design.

`hardware/genesis_reuse_testbench.py` compiles a test-only SR probe and inserts
its invocation at the very beginning of native SYSTEM execution, before receiver
setup. The probe checks the exact admitted Thread header, reads only its twelve
saved capability homes, interprets Inform references under the local Namespace,
and reads the corresponding V2 tail-first descriptors as data. It computes
descriptor integrity32 and checked byte-range overlap in native instructions,
including the candidate's whole capacity rather than only payload bytes.
It does not LOAD the references being inspected. Stale-generation overlaps
are conservatively retained.

This is deliberately **not a complete collector**. An overlapping reference
returns the disposable diagnostic status 1; missing coverage, unsupported
references, invalid geometry or no overlap in this partial inventory returns
status 2 (UNPROVEN). There is **no CLEAR result or continuation into setup**.
Both outcomes terminate through native HARDFAULT after clearing the temporary
inspection registers. These numbers and the disposable method ordinal are not
new production API assignments, nor a transferable release authorization.

The native test observes all SR DREAD requests at the actual memory interface
and checks their field set, separately from CALL/RETURN's architectural memory
traffic. It also observes that receiver ownership never begins and that there
are no writes to destination/slack, saved homes or the alias descriptor.
Malformed entry-Thread geometry is rejected during admission; invalid seals,
out-of-RAM extents and an unresolved saved Outform are rejected during initial
Thread restoration before SR executes. The tests assert those phases and exact
faults separately: they do **not** exercise the probe's own malformed-input
branches. Testing those branches needs a justified dormant inspection context,
not a weakening of startup checks.
The existing unguarded counterexample remains as historical gap coverage, and
the default fresh-allocation test image remains unchanged.

The entry Thread view and local descriptor interpretation are now executable
native evidence, not merely planning rows. **Gate R remains open:** peer
Namespace/Thread bindings, protected RETURN chains, active cached authority,
capability-bearing storage, maintenance-view confinement and the exclusive
allocator Release/Allocate transition are not covered by this slice. The
candidate range here is compiled into disposable native software; a production
retirement path must obtain it from protected allocator ownership state before
any clearing. No allocator or production receiver safety claim follows from
this preflight-only test.

Local verification: all **11** boundary cases passed in **77.15 seconds**,
including the original unguarded counterexample, six native SR outcomes and
four explicitly classified earlier rejections. The unchanged default preloaded
fresh-reception/publication/release/execution regression also passed in the
preceding combined run. Python compilation, shell syntax and diff checks passed.
The expanded Genesis validation and release-suite commands match and now include
these boundary tests. The global workflow-name sync check still fails for
pre-existing missing workflows; its workflow and suite name sets are unchanged
from HEAD. This local result is not a full release-suite pass.

### Follow-on: closed two-Namespace retirement and allocator handoff

The [closed-image implementation](../phase-2/native-reuse-closed-image.md) adds
three real Thread inspection views, protected frame walks, all external code
C-lists, complete declared/unknown Namespace-row checks, exact maintenance
exceptions and whole-capacity byte comparison. Its native success path owns
descriptor detachment, actual PhysicalMemoryManager Release and Allocate.
It does not return a detached CLEAR certificate.

All 19 closed-image cases passed: 18 preloaded cases and one actual framed
received-image case with RAM SHA-256 verification and role admission. These
include native inspection, retirement, allocator release/reallocation and
whole-capacity clearing. Startup, inspection,
role/snapshot conventions and test-completion boundaries must not
be conflated. In particular, the architectural CR14 snapshot contains X
authority after direct CALL and RX after RETURN's shared cLoad rebuild, at the
instruction base (header + 4); CR6 retains the canonical E token. Observe
completed return/retirement events rather than treating a fetch address as
completed descriptor restoration.

This passing closed-image result does not qualify arbitrary prior USER
histories, unclassified capability stores or the larger saved two-Namespace
service design. Those remain separate from this deliberately disposable
native implementation and the still-open final-form bitstream task.
