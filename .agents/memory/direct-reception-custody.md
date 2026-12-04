---
name: Direct reception custody
description: CPU read exclusion, synchronous response draining and publication versus receiver release.
---
Treat private receiver custody as exclusion of CPU reads, capability reads,
instruction fetches and writes over the entire reservation, not just payload
write exclusion. Actual-RAM hashing uses a separate trusted inspection channel.

**Why:** Write-only exclusion allowed a native installation probe to call the
published target while receiver custody was still active. Closing the read
boundary exposed that sequencing error rather than just a receiver failure.

**How to apply:** Test setup-edge access, payload and unused allocation tail,
reception, hashing and verified-but-owned states. Reject setup if a previously
accepted overlapping synchronous read still has a live response; compare its
recorded address, not the current address or unrelated reads.

Publication and custody release are separate transitions. Native SYSTEM must
release custody before the first target call, preserving the target capability
across any release self-call under the normal return-mask ABI.

**Why:** Successful SR publication alone does not grant instruction-fetch
access while the reservation remains private. A release helper can also clear
the caller's target capability if its result mask does not return it.

**How to apply:** Observe native target retirement only after SR publication
and explicit release. Do not bypass the read exclusion or grant a general CPU
inspection exception to make a fixture pass. These checks still do not prove
stale-reference safety after release or a production runtime allocator.

Runtime role records must be provisioned by trusted admitted-image control,
never by the packet decoder, caller-selected CR6 tokens or MMIO arguments.
Qualify each operation against the core-protected Namespace, executable and
Thread views; keeping a previously latched ownership record does not qualify
the current requester.

**Why:** Constructor-time SYSTEM/SR tables prevent software-only changes, but
moving those values into input signals alone does not establish their admission
provenance. A local native fixture can demonstrate runtime receiver/M-control
matching while its Boot configuration still contains image-specific constants.

**How to apply:** Exercise both Namespace records on the same matcher,
epoch/image invalidation, ambiguous origins and attempted live/custody-held
reconfiguration. Treat the production controller connection and fixed Boot
fixture configuration as separate dependencies until actually replaced.

The configured M-control recipient lookup authorizes M-object **reads**.
Writes retain their existing exact-capability authorization; do not add a
SYSTEM/SR role restriction to writes as part of replacing the read lookup.

**Why:** Native installation can succeed using only M-object writes, so an
installation success alone does not prove that a replacement read gate works.

**How to apply:** Execute real M-object DREADs under both qualified roles and
deny a same-slot, wrong-executable-view request before receiver setup. Keep the
read decision latched at instruction acceptance: neither losing authorization
nor acquiring it later may change an already accepted decision.

Framed reception must withhold RAM verification until the exact outer frame
closes, even when all inner DRX payload bytes have already arrived.

**Why:** A concurrent native poller could otherwise publish correctly hashed
bytes before an overlong or truncated container is rejected.

**How to apply:** Test a complete inner payload with its outer closing delimiter
withheld: hashing, verification and publication must not begin. Preserve this
boundary when changing framing or adding ingress routes.

Accepted setup commands must freeze their authorization/context and dispatch
from registered state, not combinationally from the core's routed acceptance.

**Why:** Setup-edge exclusion affects memory rejection; fault routing affects
the core's accepted-write signal. Connecting those directly makes a
combinational feedback loop even when cycle-level simulations settle.

**How to apply:** Preserve setup-edge exclusion and snapshot the native command
instead of weakening custody or relying only on simulator passes. Check an
actual RTL export as well as behavioral execution.

Publication observations must distinguish real descriptor changes from
post-publication same-value authority rewrites and non-authoritative cache
updates made by capability loading.

**Why:** An Inform load after returning from SR can produce those writes under
SYSTEM, so treating every descriptor-area write as a fresh SR publication
causes false failures.

**How to apply:** Require the actual seal-last publication under SR inspection,
allow only demonstrated unchanged/cache effects afterward, and assert that the
target cannot execute before publication and custody release.

Independent LUMP pools may lie outside either Namespace's resident extent.
The owner approved reception into these allocator-owned ranges on 2026-11-23.

**Why:** Namespace-only receiver bounds prevented composing an already-tested
shared-gap allocator reuse path with production direct reception.

**How to apply:** Namespace identity qualifies the admitted SYSTEM/SR origin;
it does not contain or grant the allocator's pool. Keep physical RAM bounds,
transfer matching, custody and drain checks. Trusted native software must prove
ownership and safe reuse before setup; a ticket or sender-selected address is
not authority. This approval does not authorize saved-design changes or board work.

Exercise role-authorized operations after a real nested CALL/RETURN, not just
immediately after entering a service.

**Why:** Fresh-reception tests passed while composed reuse lost its receiver
role after returning from retirement. The machine's legal code view changed
from X to RX, although executable identity and bounds were unchanged.

**How to apply:** Test the exact legal execution views and deny unrelated rights,
identity and extent changes. Do not treat role flags as optional observation
when the next hardware operation depends on them.

Host confirmation that the native receiver was observed armed is an operator
attestation, not an independent hardware measurement. A correlated
RAM-verification receipt is still not proof of native publication, execution
or RETURN.

**Why:** The compact-image test deliberately uses an operator-observed,
fixed-target handoff without adding FPGA telemetry or changing receiver
authority. Treating a host checkbox or transfer ACK as native proof would
silently broaden that approved evidence scope.

**How to apply:** Keep attestation, transport receipt and native execution
evidence separately labelled when adding host controls or physical reports.
