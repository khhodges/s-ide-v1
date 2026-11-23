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
