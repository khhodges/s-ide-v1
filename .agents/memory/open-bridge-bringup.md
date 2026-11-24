---
name: Temporary open bridge bring-up approval
description: Owner-approved removal of bridge connection security for the two-board test, not FPGA security.
---
On 2026-11-24 the owner explicitly approved bridge-only security removal until
both boards run, including a second unknown PC and an unidentified card.
Pairing, connection authorization, HTTPS-only enforcement and pre-known board
UID requirements may be bypassed for this stage. FPGA capability and memory
protection, unrelated IDE/build security, and correct command routing remain.

**Why:** Repeated connection-security setup blocked the physical two-board
bring-up. The owner was informed that an internet-accessible IDE would accept
unauthorized bridge-control requests and approved proceeding.

**How to apply:** Do not reintroduce pairing or a token gate during this stage.
Temporary routing labels distinguish transports but are not proof of physical
identity. Restore security explicitly after the physical test; do not infer
acceptance from software tests or heartbeats. This approval does not authorize
FPGA programming or automatically publishing changes.
