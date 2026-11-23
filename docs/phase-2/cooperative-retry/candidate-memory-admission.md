# Candidate stage 1: checked RAM and stopped image admission

Local implementation only. No synthesis, board operation, saved LUMP change,
live Namespace change or installed-image replacement.

**Historical stage document:** the integration descriptions below describe the
original local admission stage. For the current framed Genesis role payload,
runtime provisioning and remaining IDE integration boundary, see
[Genesis runtime role metadata](genesis-role-metadata.md).

## Integration boundary

`CandidateAdmission` composes real banked RAM, `StarterTransport`,
`StarterLifecycle` and `ReceivedImageSHA256`. It accepts decoded UART bytes.
It deliberately does **not** instantiate ChurchCore, physical UART pins,
Namespace-aware Amoeba delivery, Boot fault bindings or a software scheduler.
The checked core-facing ports are explicit integration seams, not substitutes
for executing native programs. This is not a runnable FPGA top.

The existing `StarterTop` still implements the historical 64 KiB profile.
Connecting these new ports and mapping errors into the real core belongs to
the next reviewed integration stage. Unconnected new behavior is not claimed
as active in existing hardware.

## Memory contract

| Physical byte range | Contents | Access |
| --- | --- | --- |
| `[0x00000, 0x10000)` | Allocation bank 0 | Checked core ports or stopped image writer |
| `[0x10000, 0x20000)` | Allocation bank 1 | Same; not automatically a separate Namespace |
| `[0x20000, 0x24000)` | Isolated staging | Maintenance scrub / explicitly enabled receiver; read-only internal inspection |

The 64/64/16 KiB banks each have three synchronous read channels and a shared
broadcast-write arrangement. This describes RTL geometry, not measured BRAM
mapping or new timing evidence.

Namespace, C-list and data requests share one channel, with that priority.
Fetch and internal inspection have separate channels. One physical write is
accepted at a time: stopped image, staging scrub, CPU, then receiver.
Maintenance excludes CPU/receiver access. A CPU read does not block a staging
write. Fetch is allocation-only; inspection is read-only and can see staging.

Addresses are full 32-bit byte addresses. Check range/alignment and operation
before bank selection is enabled. Rejected accesses return explicit errors
without a write commit. Read responses arrive one cycle after acceptance,
with bank selection and request ownership latched. High-address and MMIO
values are rejected, not reduced modulo RAM size. Future MMIO routing must
remain separate; this foundation implements no peripheral register device.

These controls enforce the physical bus aperture, not GT permissions or
Namespace authority. The core remains responsible for its normal checks.

## CSI3 profile

The new mode requires `general_image=True, combined_image=True`.
CSI1 and CSI2 retain their original 65,536-byte profiles. Each mode rejects
other profile magics rather than interpreting them with a different size.

CSI3 uses a 16-byte header:

| Bytes | Meaning |
| --- | --- |
| 0–3 | ASCII `CSI3` |
| 4 | BEGIN=1, FINISH=2, START=3, ABORT=4 |
| 5–7 | Zero |
| 8–11 | Big-endian u32 epoch |
| 12–15 | Big-endian length: 131,072 for BEGIN, zero for other operations |

BEGIN names the current epoch and advances it without wrapping. It is followed
by 32 SHA-256 digest bytes, then exactly 131,072 image bytes. Image RAM words
are little endian. FINISH and START name the new epoch. FINISH starts hashing
actual received allocation RAM, not received-stream assertions. SHA includes
both banks and the last word; staging is excluded.

BEGIN invalidates previous admission and execution, restarts staging scrubbing,
and resets transfer state. The single writer gives image words precedence over
scrub words; scrub uses other available stopped cycles. START is gated on
successful validation and complete staging initialization. The runtime receiver
is disabled in this stage, so there are no fabricated pending LUMP requests.

This local candidate currently requires a board-wrapper maintenance input; that
is not the final-form authorization rule. The owner has directed that explicit
IDE approval under Genesis is the sole authorization, without a separate
physical-button approval. The local CSI3 path has not yet been wired to that IDE
decision. Incomplete, malformed, wrong-digest or interrupted installation
cannot release execution. No sender authentication or code provenance is claimed.

## Genesis-directed IDE controller contract (design only)

The owner selected the IDE, acting under their direction as Genesis, as the
source of whole-image Boot metadata. This is an approved control boundary, not
an implemented controller path or a claim of sender authentication.

One Genesis command in the IDE is the sole approval. The IDE automatically
obtains the Boot metadata for the selected image and binds these values together
before delivery; the operator does not enter or approve metadata separately:

- the exact 131,072-byte image and its SHA-256 digest;
- the 96-bit root Namespace GT and 32-bit Boot.Thread entry GT for that image;
- the target bridge device/session and a unique operation identity.

The server and bridge preserve the Genesis command, target identity, immutable
image, metadata and digest as one command; they must not substitute a newer
image or metadata after queuing. Do not add a second approval prompt. The digest
detects transfer/content mismatch; it is not a separate authorization check.

The receiver applies the metadata to the same installation epoch as CSI3 BEGIN.
It hashes the actual received RAM, validates the Boot metadata against that RAM,
and reports READY only after both checks succeed. START remains a separate
IDE-directed lifecycle command for that admitted epoch, under the same Genesis
approval. A new BEGIN, ABORT, transfer error or identity mismatch invalidates
the old binding and leaves execution stopped; there is no promise to restore
the previous image.

**Authorization rule:** explicit IDE approval under Genesis is the sole
authorization for this final-form operation. Do not add an FPGA-side per-board
key, authentication tag, reset-fresh challenge/counter, physical-button
approval, or duplicate approval gate. The server and bridge carry out the
approved IDE operation; this design does not claim that the FPGA independently
authenticates the UART sender.

The RAM digest and Boot-structure checks remain required correctness checks:
they prove the received bytes match the approved image and that its metadata
fits that image. They do not grant authority or re-check Genesis approval.
START remains the separate IDE-directed lifecycle operation for the validated
epoch, not a second approval source.

**Unimplemented integration boundary:** CSI3 has no Boot metadata fields, the
candidate currently takes metadata through separate controller inputs, and the
existing IDE `u` command uses a different legacy upload/reboot protocol.
`CandidateBoard` still instantiates the fixed-image top. Wiring the IDE-approved
operation remains future implementation; do not describe the local maintenance
input as IDE authorization.

## Reproduction

```
python docs/phase-2/cooperative-retry/run_candidate_memory_admission_tests.py -q --disable-warnings
```

The suite tests the real banked memory and SHA with an independent hashlib
oracle. Fabric tests drive explicit bus requests; admission tests drive decoded
bytes, not physical UART pins. Nonzero initial staging tests actual scrubbing.
The historical lifecycle and SHA tests remain part of the suite.

## Observed local result

- First-stage memory/admission plus historical lifecycle/SHA suite:
  **46 passed in 150.28 seconds**, one warning.
- Existing general-image admission regression suite:
  **24 passed, 1 skipped in 45.00 seconds**, eight warnings.
  The skip is the opt-in exact Boot2/ChurchCore replay; it was not requested
  or run in this stage.
- Total: **70 passed, 1 explicitly unrun optional replay**.
- The new runner also collected all 46 first-stage cases successfully.

The compatibility suite imported the maintained hardware package, appended
this local directory for the admission modules and used the retained
`generated-artifacts/amoeba-remap-rtl/hardware` directory only as a fallback
for missing diagnostic dependencies. This is module-level compatibility
evidence, not a composed-top or maintained-core execution claim.

Verified behaviors include two successive full images with different contents,
independent hashlib agreement, changed last/high word rejection, explicit
START and staging-readiness gating, epoch non-wrap, nonzero staging scrub,
bad lengths/magic/reserved bytes, partial digest/data, extra data, UART error,
authorization loss, no high-address/MMIO alias, and read/write arbitration.

Exact-image ChurchCore replay, Namespace-qualified delivery, trusted Boot
fault wiring, 100-attack software execution, synthesis and physical acceptance
remain separate. No success in this suite closes those gates.
