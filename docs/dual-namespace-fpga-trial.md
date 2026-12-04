# Dual-Namespace trial on the existing FPGA

The owner selected the physical FPGA test after the bounded offline handoff
passed. Use the installed Genesis image-reload bitstream unchanged. Do not
rebuild or flash FPGA logic.

## Observable software candidate

The handoff sources accept an optional fresh `run_tag`. This adds UART output
only to primary SYSTEM, through its existing UART capability:

1. `DN1|<run>|ARMED` after the receiver owns its reservation, before delivery.
2. `DN1|<run>|RELEASED` after verification, inspection end and custody release.
3. `DN1|<run>|PEER78_RETURNED` after peer-local validation/publication, successful
   target return with result 78/status 0, and SWITCHM back to primary.

The peer has no new UART or receiver permission. Payload bytes, restricted
mailbox grants, peer read-only payload alias, and private SR M-control are
unchanged. The test remains a dedicated, fixed-target, one-shot diagnostic,
not the saved Alice/Mallory application or general Lazy library fetching.

## Verification and evidence

The UART qualification test uploads the complete candidate through the
production-top framed image interface, reaches READY, issues START in the
model, waits for the entire native ARMED record, and only then supplies the
Lazy packet. It checks native RAM publication, peer instruction retirement,
result/status, reciprocal return, and exact UART text.

For an immutable retained candidate, run once with a new output directory:

```sh
DUAL_NAMESPACE_TRIAL_EVIDENCE=generated-artifacts/dual-namespace-physical-trial-candidate \
python3 -m pytest -p no:cacheprovider \
  tests/hardware/test_dual_namespace_handoff_uart.py -q
```

This byte-level simulation accelerates serial timing. It is a candidate check,
not physical evidence.

## Physical sequence

Use the targeted Genesis routes on the existing IDE:

- Read-only status: `https://lab.cloomc.org/hardware/wukong/status`
- Replace volatile RAM: `https://lab.cloomc.org/api/namespace-image/genesis-install`
- Separate START: `https://lab.cloomc.org/api/namespace-image/genesis-start`
- One Lazy delivery: `https://lab.cloomc.org/api/namespace-image/genesis-lazy`
- Observe console events: `https://lab.cloomc.org/hardware/wukong/events`

Retain exact candidate bytes and image/packet identity automatically; never
ask the operator to copy digest strings. Bind every command to the observed
live board UID/session. Require matching READY before separate START approval,
and complete fresh ARMED before Lazy delivery. Send each command once and
retain its acknowledgement. Do not substitute repeated delivery or resets
for missing evidence.

Physical completion requires the complete fresh `PEER78_RETURNED` line from
the selected bridge session, correlated with this installed image/epoch.
Transport verification alone does not prove peer execution. If execution
does not reach a checkpoint, report the last observation and preserve the
FPGA unchanged.

## Physical result — 2026-12-04

The observable candidate passed both focused checks, including full framed
image admission and native UART-observed peer execution. The exact retained
bundle is `generated-artifacts/dual-namespace-physical-trial-checked/`.

One physical RAM-install command was submitted to the selected live bridge.
Its correlated acknowledgement confirmed the complete 131072-byte image
**READY at epoch 7**. The acknowledgement matched the selected image,
device/session and install command. The earlier volatile image was replaced.
After separate owner approval, one START command was sent. Its matching
acknowledgement confirmed RUNNING at epoch 7. A fresh console event after
START contained the complete native `DN1|a41204d00a000001|ARMED` line.
After separate owner approval, one reviewed Lazy packet was delivered.
The matching acknowledgement reported RAM verification for the same image,
packet, selected device/session and epoch. The subsequent native console
reported, in exact order:

```text
DN1|a41204d00a000001|ARMED
DN1|a41204d00a000001|RELEASED
DN1|a41204d00a000001|PEER78_RETURNED
```

The physical one-shot diagnostic passed: primary reception and custody release,
peer-local validation/publication, received target execution checking result
78/status 0, then return to primary. The final message is emitted only after
the peer completes these checks and switches back. This is correlated
software-reported physical completion, not an independent hardware instruction
trace or register dump.

No retry, reset, FPGA rebuild/flash, saved-design change or bridge software
change was performed. The installed bitstream remained unchanged. This does
not qualify independent peer receiver admission, repeated allocation, general
automatic library loading or the full saved Alice/Mallory application.

The physical evidence is in the bundle's `physical/` subdirectory, including
the install/START/delivery requests and acknowledgements, console events and
`physical-result.json`. The nine original native regression checks and two
observable-candidate checks passed separately; they remain model evidence.

## Restart of the configured boot path

The owner subsequently requested reboot and free-running execution under IDE
control, using the image's existing post-boot behavior. The exact pristine
software image was reloaded once through the IDE, acknowledged READY at epoch
8, and separately STARTed once. A matching RUNNING acknowledgement and fresh
native ARMED message were observed. No second Lazy delivery was sent.

The image is running its authored receive-wait loop, not repeating the completed
test or running the full saved application. Normal legacy debugger Reboot,
Run and Halt commands remain unsupported in this Genesis bridge mode; no such
command was sent. The restart used RAM reload and START without changing the
FPGA bitstream or saved designs.

During the upload, the status liveness flag briefly became false while the
same device/session remained recorded and the upload was in flight. Observation
continued without resubmitting it. START waited for both matching READY evidence
and a fresh live bridge. Restart evidence is retained beside the original
trial under `restart-20261204T223712Z/`; the successful epoch-7 evidence was
not overwritten.
