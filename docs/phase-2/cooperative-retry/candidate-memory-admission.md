# Candidate stage 1: checked RAM and stopped image admission

Local implementation only. No synthesis, board operation, saved LUMP change,
live Namespace change or installed-image replacement.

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

Physical maintenance authorization is an input from the eventual board wrapper,
not supplied by CSI3. Loss of that input during installation fails the operation;
loss during RUNNING does not reset the application. The existing partial-frame
timeout applies to image installation, not to future Lazy waits. Incomplete,
malformed, wrong-digest or interrupted installation cannot release execution.
No prior-image rollback, sender authentication or code provenance is claimed.

## Genesis-directed IDE controller contract (design only)

The owner selected the IDE, acting under their direction as Genesis, as the
source of whole-image Boot metadata. This is an approved control boundary, not
an implemented controller path or a claim of sender authentication.

One IDE-directed install operation binds these values together before delivery:

- the exact 131,072-byte image and its SHA-256 digest;
- the 96-bit root Namespace GT and 32-bit Boot.Thread entry GT for that image;
- the target bridge device/session and a unique operation identity.

The IDE must initiate the operation under Genesis's direction. The server and
bridge must preserve that authorization, target identity, immutable image,
metadata and digest as one command; they must not substitute a newer image or
metadata after queuing. The digest detects transfer/content mismatch; it is not
the authorization proof.

The receiver applies the metadata to the same installation epoch as CSI3 BEGIN.
It hashes the actual received RAM, validates the Boot metadata against that RAM,
and reports READY only after both checks succeed. START remains a separate,
authorized operation for that admitted epoch. A new BEGIN, ABORT, transfer
error or identity mismatch invalidates the old binding and leaves execution
stopped; there is no promise to restore the previous image.

**Unimplemented integration boundary:** CSI3 carries no Boot metadata. The
candidate admission currently accepts it through separate controller inputs.
The existing IDE `u` command and board bridge use a different, legacy image
upload/reboot protocol, and `CandidateBoard` still instantiates the
constructor-bound fixed-image top. Therefore the existing channel cannot be
assumed to deliver CSI3 plus trusted metadata.

**Approved trust boundary:** per-board control keys are held by the IDE server
and protected FPGA maintenance logic, not the browser or bridge. The FPGA must
verify the controller proof and freshness across reset. Server compromise is a
control-authority compromise; initial key provisioning and lost-key recovery
remain separate authorized procedures.

This is the approved button-free controller direction. The candidate's current
physical-maintenance input is not Genesis authorization or the final trust
mechanism. Server-to-bridge authentication, an image digest, CSI3 payload bytes
or the legacy upload do not by themselves prove controller authority to the
FPGA. Implement the approved key/freshness boundary without adding unapproved
authorization gates or duplicate cross-checks. Its hardware and wire framing
remain unimplemented; this contract does not specify their implementation.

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
