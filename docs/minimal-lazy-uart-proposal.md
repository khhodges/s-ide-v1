# Replacement UART diagnostic scope

The owner explicitly authorized a **locally built replacement diagnostic** after
the previously prepared source could not be recovered. This supersedes the
exact-source and exact revised-image checksum requirements of the earlier plan.
It does not change the default compact image, target bytes, authority policy,
or FPGA.

This replacement is not a recovered copy of the unavailable implementation.
Its format is `church.minimal-lazy-uart-replacement/v2`; its records use `MLU2`.
For run tag `04119a7b2c3d4e5f`, its image SHA-256 is
`4ffdd2cf3c111ae3ae99e77c35342cf7ae1f0532d1f3a8bd5a54728805a9266e`.
The earlier revised-image checksum
`ceab5a9028c05498bf2cd2ec350ae26f282a1617ebfa3a137c8e413400f5c3a6`
does **not** identify this replacement.

## Software-only boundary

- Build and test offline. Do not import the live server, contact a bridge,
  send synthetic events to a live host, or send board commands.
- Leave RTL, bitstreams, ISA, compiler, saved LUMPs, and saved application
  designs unchanged.
- Preserve the original image builder's default bytes and the exact fixed
  target payload and DRX1 packet.
- Add logging using the controller's existing RW MMIO C-list row. No new
  capability, M-control grant, descriptor, or authorization policy is added.
- Use only DR13/DR14 for logging scratch, reloading CR10 from the existing
  capability for each milestone. Do not use DR15 or the target's DR1/DR2 result
  registers for logging.
- Require complete, ordered native output, not a transport acknowledgement
  or a transient completion-register observation.

## Evidence boundary

The offline native checks exercise the existing runtime with newly compiled
software. They are not a physical result and do not authorize deployment,
RAM replacement, START, or Lazy delivery on a real board.

The earlier physical-test evidence remains unchanged. Before any later physical
trial, verify that the console whitespace repair is present on the selected
host, generate and review a new run-tagged candidate, then obtain fresh
RAM-replacement approval and separate START approval. The physical trial remains
open until independently observed native execution and return succeed.

See [the diagnostic guide](minimal-lazy-uart-image.md) for format, build,
verification, and handoff details.

---

The proposal below is retained as historical MLU1 design context. The MLU2
replacement scope above supersedes its exact-source recovery requirement;
neither section grants new physical-operation authority.

# Proposed UART evidence for the minimal Lazy trial

**Approved for software preparation and local testing on 2026-12-04.**
The prepared revision is documented in `minimal-lazy-uart-image.md`.
This proposal grants no physical RAM replacement or START authorization.

The original exact candidate reached a correlated RUNNING acknowledgement on
board 2 at epoch 2. Its receiver arming and completion remain unobserved. The
Genesis profile has framed application UART output but no legacy debugger;
therefore software must report its native milestones for this observation
method. A lifecycle RUNNING reply is not an arming report.

## Proposed scope

Create a new, separately named disposable image candidate by adapting the
diagnostic controller source and recompiling it. Preserve the old candidate
and its evidence. Do not edit saved application designs, SR protection policy,
RTL or the FPGA bitstream.

Keep the target payload and DRX1 packet byte-for-byte unchanged if the native
binding and layout checks permit it. Do not silently regenerate either.
Recompute and review the new full-image hash and metadata before any reload.
If keeping the fixed packet is incompatible, stop and request review instead
of substituting a target.

Use application UART through the existing diagnostic's device-memory access,
after verifying the current TX/status register semantics. Do not add M-control,
Namespace-wide authority, debugger access, new service roles or host-originated
receiver setup. Avoid granting UART authority to the lazy target: controller
output after the target returns is sufficient for this bounded trial.

## Proposed native markers

Every complete newline-terminated record includes a fixed diagnostic build
identifier and a per-run tag selected explicitly in the new disposable image.
Host logs additionally bind these to image SHA-256, device UID, bridge session
and the acknowledged Genesis epoch. Do not infer the epoch from application
text or reuse a previous run's markers.

| Marker | Required native condition before transmission |
| --- | --- |
| `ARMED` | Successful native setup acknowledgement and observed active receiver reservation; verify the available assignment evidence matches this target. |
| `RECEIPT` | Native receipt state indicates verified payload, with no receiver error. The host also retains the independent correlated RAM-verification reply. |
| `RELEASED` | Native SR publication succeeded and the controller's custody-release call returned success. This is a software progress report, not an independent RAM-descriptor measurement. |
| `DONE result=77 status=0 completion=99` | Ordinary target CALL returned, the controller checked DR1=0 and DR2=77, and recorded DR15=99. Emit before entering the terminal loop and ensure logging preserves the completion register. |

The host sends the exact DRX1 only after it has received and retained the
complete matching ARMED record for this START. Time elapsed, a partial record,
an old run's record or RUNNING alone never permits delivery.

Markers are functional evidence emitted by trusted diagnostic software, not
authenticated hardware telemetry or a general admission mechanism. Native
capability checks, publication and custody exclusion remain authoritative.
Unexpected output, a failed native check or a missing milestone stops the
trial; do not add retries or recovery that conceal a first fault.

## Verification before requesting a physical reload

- Recheck layout, allocation bounds, roles, C-list bindings and exact artifacts.
- Replay the full framed install, READY, separate START and native Lazy flow
  against the unchanged production-top model.
- Require complete ARMED output before allowing host delivery and require
  no target execution/publication while the outer delivery frame is incomplete.
- Require native publication, custody release, target retirement/return and
  controller completion in simulation; compare the UART record order.
- Exercise actual framed application UART decoding and chunked marker parsing.
  Preserve split records and reject wrong run tags, stale sessions, incomplete
  lines and oversized records rather than accepting substring matches.
- Verify controller logging does not overwrite the target result, return
  status, completion value or live capabilities.

## Separate decisions

Approval of this proposal authorizes only preparing and testing the revised
disposable software image and reporting its exact artifacts. It does not
authorize changing the currently running board, stopping it, replacing RAM,
START, publishing software, saved-design writes or FPGA work.

Physical use subsequently requires explicit RAM-replacement authorization for
the reviewed revised image, correlated READY, and separate START approval.
The original exact-image task cannot be reported as fully passed; the revised
trial must be identified as a scope change.
