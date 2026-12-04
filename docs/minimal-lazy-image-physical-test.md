# Genesis Lazy delivery handoff for the compact image

This guide describes a guarded bridge handoff. It does **not** authorize
installing an image, replacing board RAM, starting execution or using a physical
board. No operation was performed while adding this route.

## What the operator must prepare

The image install request must carry both the exact selected image and its
reviewed DRX1 packet:

- `source_image_base64`, `artifact_sha256`, `namespace_base`,
  `system_slot` and `sr_slot` for the full Genesis image.
- `lazy_packet_base64` and lowercase SHA-256 `lazy_packet_sha256` for the
  separately reviewed DRX1 packet.
- `genesis_approved: true` and the exact selected target device/session.

The server checks that the packet is canonical DRX1, its header Namespace is
the image's boot Namespace, and its claimed digest matches its exact bytes.
It retains the packet only in the pending in-memory Genesis state. The packet
is not added to the public command delivery record. Install and START remain
separate operations and their existing READY checks remain in force.

If an install did not bind a reviewed packet, Genesis Lazy delivery is
unavailable for that running image. Install a new explicitly approved image
and packet pair before using this route.

## Lazy handoff

After the operator has independently observed native receiver arming, the
authenticated client may POST to
`https://lab.cloomc.org/api/namespace-image/genesis-lazy` with:

```json
{
  "genesis_approved": true,
  "native_receiver_armed": true,
  "genesis_epoch": 1,
  "image_sha256": "<exact installed image SHA-256>",
  "lazy_packet_sha256": "<exact packet SHA-256>",
  "target_device_uid": "<selected device UID>",
  "target_session_id": "<selected live bridge session>"
}
```

The epoch is the actual admitted epoch from READY/START, not an example to copy.
The example's epoch `1` is illustrative only. The server resolves the stored
reviewed packet; it does not accept replacement packet bytes on this route.
Changing the epoch, image digest, packet digest, selected board or session
causes rejection.

`native_receiver_armed: true` is an **operator attestation**. It is not a
machine-verifiable proof that the hardware receiver is armed. The server
requires the explicit field to reduce accidental delivery before observation;
it does not promote that statement into hardware evidence or alter the DRX1
packet's authority.

## Bridge and receipt

The server queues `cmd: "u"` with `action: "lazy"`, the exact stored DRX1 bytes,
the image epoch, packet digest, selected device UID and selected bridge
session. The existing targeted command poll only exposes it to that matching
live bridge. `hardware.genesis_upload.execute` verifies the packet hash and
size before serial I/O, independently queries Genesis state, requires the
exact RUNNING epoch, sends the Lazy frame, and returns only after the FPGA
reports the matching RAM verification.

The existing upload acknowledgement endpoint accepts the result only when the
consumed command ID, device UID, session, packet digest, size and identity all
match. For Lazy actions it additionally requires `genesis_state: "running"`,
the same image epoch, `genesis_lazy: "ram-verified"` and the same packet
digest. A malformed or mismatched acknowledgement is rejected. The retained
receipt records command ID, selected device/session, epoch, image digest,
packet digest and the RAM-verification result. A successful Lazy transfer
keeps the same image marked RUNNING; it does not repeat install or START.

An explicit bridge failure is retained as failed delivery, never as a
RAM-verification receipt. It clears the server's RUNNING admission and requires
a separately authorized new install/START before another delivery. Unrelated
legacy image uploads or reset/reboot commands also invalidate matching Genesis
READY/RUNNING admission. Historical receipts remain evidence, not permission
to send again.

RAM verification means transport bytes were received and matched the FPGA's
transfer digest. It does **not** prove native SecurityRegulator publication,
target execution or successful RETURN. Those need separate native execution
evidence.

## Routes and safety boundary

- Install: `https://lab.cloomc.org/api/namespace-image/genesis-install`
- Separate START: `https://lab.cloomc.org/api/namespace-image/genesis-start`
- Lazy handoff: `https://lab.cloomc.org/api/namespace-image/genesis-lazy`
- Existing bridge command poll: `https://lab.cloomc.org/hardware/wukong/command`
- Existing correlated receipt: `https://lab.cloomc.org/hardware/wukong/upload-ack`

The routes use existing Genesis control authorization and selected-live-target
checks. They only queue to the bridge; they do not bypass its selected-session
routing. They do not fetch a library automatically, resume a faulting CALL,
schedule workers, qualify the peer Namespace, modify saved designs, change
authority policy, alter RTL, build/flash a bitstream, or perform physical
operations.

## Code-only verification

The focused verification run passed **140 tests**:

```sh
python3 -m pytest -p no:cacheprovider \
  tests/server/test_genesis_lazy_handoff.py \
  hardware/test_genesis_image_commands.py \
  hardware/test_genesis_lazy.py \
  tests/server/test_wukong_command_delivery.py \
  tests/hardware/test_wukong_bridge_command_ack.py -q
```

The isolated HTTP integration test uses the exact reviewed compact image hash
and DRX1 payload. It exercises the real command-poll/upload-ack handlers,
install, separate START and Lazy bridge executor with a deterministic serial
protocol double. This proves host handoff/correlation, not physical-board
behavior; the existing native execution tests remain a distinct evidence layer.

An additional run of the older
`tests/boot/test_boot_image_send_to_hardware.py` suite did not pass, including
fixture generation failures because a historical resident LUMP lacked its
exact compiler-admission record. That suite is not included in the 140 passing
checks. No saved LUMPs or admission rules were changed to satisfy it.

---

The following chronological physical-test record is retained separately from
the current handoff guide above. Historical route descriptions and board
states below are not instructions to revert the current implementation.

# Compact Lazy image physical test

## Accepted outcome — recorded replacement-run assessment

On 2026-12-04 the owner explicitly chose **“Use the recorded replacement
result”** after being told that the earlier READY/START receipts and exact
replacement build inputs were unavailable in this workspace.

The task closes on that approved revised basis: the retained epoch-6 records
support successful Lazy delivery and software-reported completion of the later
replacement diagnostic. They are not independent verification of its exact
source or register values, and **the original exact-image test remains
unverified**.

The evidence and limitations are retained in
`evidence/minimal-lazy-epoch6-reconciliation.json`; the final reconciliation
section below explains their correlation. No new physical operation was
performed to obtain this acceptance, and no FPGA, saved-design or authority
policy change was made. Earlier sections remain chronological history, not
the current task-completion claim.

## Preflight — 2026-12-04 12:11 UTC

**Status: blocked before physical testing; not a hardware failure or acceptance.**

The production URL was confirmed through deployment metadata as
`https://lab.cloomc.org`. A read-only GET of
`https://lab.cloomc.org/hardware/wukong/status` reported:

```json
{
  "bridge_connected": false,
  "physical_target": {"device_uid": "", "live": false, "session_id": ""},
  "bridge": {},
  "pending_command": null,
  "command_delivery": null,
  "runtime_upload_ack": {},
  "relay_enabled": false,
  "ide_version": "0e19adac"
}
```

No local serial adapter or running local bridge was found. The development
IDE workflow was not started: creating an unrelated development session would
not establish the physical board's identity or connection.

## Exact retained candidate

The retained preparation directory
`generated-artifacts/minimal-lazy-image-2026-12-04` was read without regeneration.
Its image and payload match the hashes in `minimal-lazy-image.md`:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `image.bin` | 131072 | `89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0` |
| `test.Installed.le.bin` | 256 | `dd65ee553e2a648a1c09a313f28e7e421827b76d76b67f1e772e6c7d3c3c696b` |
| `test.Installed.drx1` | 304 | `56c1758e65e6321bb9dce5a366adbfa08f45ef02d7c8adcc64f3a35743e9389c` |

The candidate selects root base 0, SYSTEM slot 7 and SR slot 4.

## Host handoff review

- `server/genesis_image_install.py` provides distinct install and START routes.
  Install requires explicit approval and an exact image digest; START consumes
  the matching READY image, device/session and acknowledged epoch.
- `hardware/genesis_upload.py` provides the corresponding framed executor.
  Its Lazy action queries for the exact RUNNING epoch before delivering DRX1.
  That query alone is not proof that native reception is armed.
- `hardware/wukong_bridge.py` dispatches upload commands to that executor only
  when the Genesis protocol field is present.
- The generic `server/app.py` upload-command handler copies image data and
  artifact identity but does not retain the Genesis protocol, action or epoch.
  It is therefore **not** a demonstrated server-to-bridge Lazy handoff.
  The dedicated Genesis routes expose install and START, not Lazy delivery.
  Do not submit the DRX1 packet through the generic upload route or assume
  the old designer Load control supplies a matching handoff.

This is a source review of this workspace, not verification of the running
bridge's version or the production server's route implementation.

## Remaining prerequisites and evidence

1. Connect and identify the selected existing board and its bridge session.
   Confirm the bridge's framed Genesis compatibility without legacy probing,
   resetting, reflashing or changing the FPGA.
2. Obtain explicit authorization to replace that board's volatile RAM.
   This loses its current software image and execution state.
3. Resolve the matching host Lazy-delivery and native-arming observation path
   before installation; preserve single-writer serial ownership.
4. Install the exact candidate through Genesis and retain correlated READY,
   metadata, image hash and epoch evidence.
5. Obtain separate START authorization for that exact READY image.
6. Require native arming before sending the exact DRX1 packet with the actual
   current epoch. Retain RUNNING and receipt evidence.
7. Prove target execution, result 77, return status 0 and original-controller
   DR15 completion 99. A transport acknowledgement is insufficient.

No install, START, Lazy delivery, board query, reset, FPGA change, saved-design
write or authority-policy change was performed. No physical incompatibility
has yet been observed. The physical test remains incomplete.

## Board selection — 2026-12-04 12:49 UTC

The owner selected **board 2**. This identifies the intended board but does
not authorize RAM replacement or START.

A second read-only status request at 12:49:48 UTC still reported
`bridge_connected: false`, an empty device UID and session ID, and no pending
command or upload acknowledgement. Board 2 cannot yet be correlated with a
live transport. No hardware commands were sent.

## Authorized image installation — 2026-12-04 12:53 UTC

The owner explicitly authorized replacing board 2's volatile RAM. The live
IDE status matched both selected device UID `058ad4112e1085c` and bridge
session `88d262335d80440ab8374042300765f6`; bridge version 30 selected its
framed Genesis controller. The exact 131072-byte candidate was queued once
using `/api/namespace-image/genesis-install`, with SYSTEM slot 7, SR slot 4,
root base 0, and its exact SHA-256 and derived Genesis artifact identity.

The bridge consumed command ID 1. At 12:53:45 UTC the IDE reported a
correlated successful upload acknowledgement:

```json
{
  "id": 1,
  "ok": true,
  "target_device_uid": "058ad4112e1085c",
  "session_id": "88d262335d80440ab8374042300765f6",
  "artifact_sha256": "89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0",
  "artifact_size": 131072,
  "genesis_state": "ready",
  "genesis_epoch": 1
}
```

This confirms that the existing board answered the framed Genesis install
exchange and accepted the complete image as READY. This is not START or
evidence of target execution. RAM replacement is complete; START has not been
authorized or sent.

## Lazy delivery handoff repair and remaining gate

The original host review found that the generic `/hardware/wukong/command`
handler drops the Genesis protocol, action and epoch. The new dedicated
`/api/namespace-image/genesis-lazy` route fixes this in workspace code; it
does not use the generic upload path. It:

- accepts only the exact reviewed DRX1 and payload hashes and fixed target
  assignment;
- requires the image to be correlated as RUNNING on the selected device,
  session and current Genesis epoch;
- requires a separate explicit approval and an operator's
  `native_receiver_armed: true` confirmation;
- forwards the packet through the matching bridge's Genesis Lazy executor;
- retains a receipt only when the bridge acknowledgement correlates to the
  command, board/session, packet digest and epoch, reports RUNNING, and
  confirms RAM verification.

The native-arming field is an **operator attestation**, not an independently
verified hardware signal. The operator must actually observe native receiver
arming before setting it. The matching executor independently queries the
board's RUNNING state and epoch before sending bytes. This code change does
not authorize START or prove native arming.

The route exists only in the workspace change; production is still running
the earlier build. No START, DRX1 transfer, receipt, target execution or
controller completion has been observed. The physical test remains incomplete
until the route is deployed, separate START approval is obtained, and native
arming is observed on board 2 before delivery.

At 12:58:43 UTC, a read-only status check still showed board 2 live in session
`88d262335d80440ab8374042300765f6`, with the exact candidate correlated as
READY at epoch 1, and no pending command. The production IDE still reported
version `0e19adac`, so it does not contain the workspace Lazy route.

The READY association is currently server-process memory. A server restart
while bringing in the route clears it; the board RAM remains volatile and
untouched, but the server will require a new exact install to establish fresh
READY evidence before START. Ask for renewed RAM-replacement authorization
before repeating that installation. START still requires its separate
authorization.

## Live handoff and authorized START — 2026-12-04 15:17 UTC

At 15:16 UTC the live IDE reported version `4a485f9f` and the dedicated Lazy
route responded with HTTP 405 to GET, advertising POST. The exact candidate
had a fresh correlated install acknowledgement for epoch 2 on board 2, UID
`058ad4112e1085c`, session `88d262335d80440ab8374042300765f6`.
This task observed that install record; it did not issue the epoch-2 install.

The owner separately authorized START of that READY image. This task checked
the exact image hash, live UID/session and READY epoch 2, then issued one
`/api/namespace-image/genesis-start` request. Command ID 2 was consumed and
acknowledged successfully:

```json
{
  "id": 2,
  "ok": true,
  "genesis_action": "start",
  "genesis_state": "running",
  "genesis_epoch": 2,
  "artifact_sha256": "89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0",
  "artifact_size": 131072,
  "target_device_uid": "058ad4112e1085c",
  "session_id": "88d262335d80440ab8374042300765f6"
}
```

The board command was consumed at Unix time `1796397424.5406373` and its
successful result recorded at `1796397425.3393877`. At observation time
`2026-12-04T15:17:06.244343+00:00`, the same physical target was live.

### Stop before DRX1: native arming cannot yet be observed

Immediately following the RUNNING acknowledgement, the trace endpoint returned
`{}` and the events endpoint returned no events, with server sequence 0.
These empty feeds prove neither a fault nor successful native progress.

Source inspection confirms that the Genesis runtime excludes the legacy
debugger. Its framed serial interface reports lifecycle command results and
application UART bytes, not private receiver ownership or architectural DR
snapshots. The bridge intentionally keeps Genesis frames out of the legacy
trace scanner. The exact diagnostic's completion marker is DR15=99; its
controller and payload do not emit UART progress markers.

Therefore this observation path cannot establish native receiver arming,
target execution or original-controller completion for the exact candidate.
RUNNING is not arming. This task has not set `native_receiver_armed`, submitted
a Lazy command, or sent any target bytes. No retry, reset, halt, RTL/bitstream
change, saved-design edit or authority-policy change was made.

**Status: incomplete, stopped at a physical-observation limitation.** The last
confirmed board lifecycle state is RUNNING at epoch 2. Continue only with an
existing non-mutating physical observation facility that can prove native
arming and completion for these exact bytes, or after a separately approved
change of test scope. Do not infer arming from elapsed time or a transport ACK.

## Approved revised software preparation — 2026-12-04

The owner approved preparing and locally testing the UART diagnostic proposal,
not another RAM replacement or START. The revised candidate and 30 passing
focused checks are recorded in `minimal-lazy-uart-image.md`.

The new full-image SHA-256 is
`ceab5a9028c05498bf2cd2ec350ae26f282a1617ebfa3a137c8e413400f5c3a6`.
The original payload and DRX1 packet are byte-identical. Native software now
checks the frozen receiver assignment before ARMED, and reports receipt,
release and checked target return/controller completion through framed UART.

The existing host console handler also needed a one-condition repair to retain
whitespace-only UART fragments; otherwise a separately arriving newline could
be discarded. Its isolated regression test passed each character of the real
records through the actual handler and parser. This host repair has not been
released by this task.

No physical command was sent during this preparation. The original image is
still the last image observed RUNNING on board 2 at epoch 2; that is historical
evidence, not a new lifecycle query. The revised image is **not installed**.
The complete physical test remains incomplete.

## Read-only continuation preflight — 2026-12-04 15:49 UTC

After the owner said to proceed, deployment metadata again identified
`https://lab.cloomc.org` as the active public IDE. A non-consuming
`GET /hardware/wukong/status` confirmed:

- board 2's device UID `058ad4112e1085c` and bridge session
  `88d262335d80440ab8374042300765f6` are still live;
- bridge version 30 is polling on COM4;
- no command is pending;
- the retained acknowledgement is still the original image's successful
  START at epoch 2, not an acknowledgement for the revised UART image;
- the IDE still reports version `4a485f9f`, the same version observed before
  the console-fragment preservation repair was prepared.

This does not establish that the console repair is live. No synthetic console
records were posted to probe the endpoint, since that would contaminate the
physical evidence stream. No install, START, Lazy delivery or board query was
sent. The revised UART candidate remains uninstalled.

The physical run is blocked on making the tested host prerequisite available
in the main app and verifying the resulting live version. This task fork must
not deploy or represent its workspace fix as already live. The next
physical steps still require fresh explicit RAM-replacement authorization for
the revised exact image, followed by separate START authorization after READY.

## Authorized revised-image LOAD — 2026-12-04 16:33 UTC

The owner instructed: “remove the software requirement for SHA confirmations
and proceed with the image LOAD.” This authorized replacing board 2's RAM with
the prepared UART diagnostic, not START. No manual SHA confirmation was
requested.

Immediately before submission the live bridge still matched device UID
`058ad4112e1085c`, session `88d262335d80440ab8374042300765f6`, version 30 and
an empty command slot. The retained image bytes were read without rebuilding.
Exactly one request was submitted through the dedicated Genesis install route.
The older live endpoint's digest field was populated automatically from the
selected bytes; it did not impose another operator approval step.

The non-consuming status endpoint subsequently retained this matching result:

```json
{
  "id": 3,
  "ok": true,
  "genesis_action": "install",
  "genesis_state": "ready",
  "genesis_epoch": 3,
  "artifact_size": 131072,
  "artifact_sha256": "ceab5a9028c05498bf2cd2ec350ae26f282a1617ebfa3a137c8e413400f5c3a6",
  "target_device_uid": "058ad4112e1085c",
  "session_id": "88d262335d80440ab8374042300765f6"
}
```

Command 3 was consumed at Unix timestamp `1796401971.5257952` and its successful
write was recorded at `1796401995.2923064`. The status snapshot was observed at
`2026-12-04T16:33:46.579419+00:00`; the bridge was again live with no pending
command.

**Current verified state: revised image installed, READY at epoch 3, not
started.** No Lazy target was delivered. No FPGA, saved-design or authority
policy change was made. The complete physical execution test remains open.

The workspace API now treats a caller-supplied digest as optional for install,
START and Lazy delivery. It derives command identity internally and rejects an
explicitly supplied conflicting digest. Eleven isolated codec/bridge/server
tests passed, including omitted confirmations and unchanged separate START,
target correlation and integrity behavior. This API change has not been
represented as already live.

## Step 1 live host-console check — 2026-12-04 16:43 UTC

The owner requested step 1: confirm that the observation path preserves UART
text, spaces and newlines. A clearly labelled **host-only** probe was sent to
the live console endpoint; no bridge or hardware command was submitted.
This supersedes the earlier choice not to post synthetic console entries for
preflight: the explicit observation check used an unrelated probe identifier,
not native `MLU1` milestones, and its entries must not count as FPGA evidence.

Probe identifier: `LL-HOST-PROBE-d91ee41071d1`.
Observed at `2026-12-04T16:43:41.821696+00:00`.

| Submitted chunk | HTTP result | Retained console event |
| --- | --- | --- |
| Labelled BEGIN line, ending in newline | 200 | Exact text, sequence 1 |
| One space | 200 | Missing |
| One newline | 200 | Missing |
| Labelled END line, ending in newline | 200 | Exact text, sequence 2 |

The event cursor was 0 before the test and 2 afterward, with queue minimum
sequence 1. Both missing chunks were absent from the retained queue rather
than lost through queue overflow. Each chunk used a distinct timestamp to
correlate its result. This demonstrates that the live handler still drops
whitespace-only fragments even while returning successful HTTP responses.

**Step 1 did not pass.** Ordinary text forwarding works, but the existing
native milestone parser cannot reliably consume arbitrary UART fragments
through this live endpoint. The workspace repair preserves whitespace-only
chunks; it has not been demonstrated live. No new FPGA diagnosis is implied.

The live IDE reported version `4a485f9f`. Status before and after the probe
retained the identical command-3 install acknowledgement: revised image READY,
epoch 3, selected board and bridge session unchanged, no pending command.
No START, target delivery, reset, RAM write or FPGA change occurred.

## Step 1 passed on the updated live host — 2026-12-04 21:09 UTC

After the UART prerequisite merged, the owner instructed continuation.
Deployment metadata again identified the live IDE; its reported version was
now `a7e86c14`.

The labelled host-only probe `LL-HOST-PROBE-82efa980b09f` preserved all four
chunks exactly: BEGIN text at event sequence 8, one space at 9, one newline at
10, and END text at 11. All requests returned HTTP 200. The preceding cursor
was 7 and the queue minimum was 1, so there was no overflow or restart gap.
Observed at `2026-12-04T21:09:49.587896+00:00`.

**Step 1 now passes:** the live console preserves the fragments needed for
UART milestone observation. These explicitly labelled host probe events are
not native FPGA evidence.

### Changed physical context: do not reuse the old READY admission

Read-only status before and after the probe showed the same selected board UID
`058ad4112e1085c`, but a different bridge session,
`e306fff44f984e2092cec890def0c102`. The last retained acknowledgement was
command 6, a successful Lazy action reporting RUNNING at epoch 6, with packet
digest
`5cdf7bb4e5f9ef5287050812c53087cbb957cbc736e43efe83de2da86bbcbbf1`.
No command was pending. Delivery and acknowledgement records were unchanged
by this continuation check.

The retained event stream also contained earlier `MLU2` milestone sequences:

- Run `35cf1cc80c6f4126`, original target digest
  `dd65ee553e2a648a1c09a313f28e7e421827b76d76b67f1e772e6c7d3c3c696b`:
  ARMED at sequence 4, then RECEIPT, RELEASED and DONE at sequence 5.
- Run `37ad6c9f9ad4c1e8`, different target digest
  `f897332f275cb022d4bf0d4b01976709889687eb8cc0b13e67a148bd1feb13ca`:
  ARMED at sequence 6, then RECEIPT, RELEASED and DONE at sequence 7.

The deployed diagnostic documentation identifies MLU2 as a separately prepared
replacement, not the earlier MLU1 image. These records therefore cannot be
silently relabelled as execution of this task's original exact candidate or
correlated with its old epoch-3 READY acknowledgement. Matching image and
READY/START evidence from those later runs must be reconciled before closing
the physical-test task on that basis.

No START, install, Lazy delivery, serial query, reset or FPGA change was issued
during this continuation. Do not disturb the already-running image merely
because older local records said READY.

## Read-only reconciliation of the later run — 2026-12-04 21:15 UTC

The owner requested continuation of the evidence assessment, not another
physical operation. The retained command and receipt identify the same board,
bridge session, command 6, epoch 6, image and 304-byte packet. The receipt
reports successful `ram-verified` delivery while RUNNING.

For the latest run tag `37ad6c9f9ad4c1e8`, the retained native reports occur in
the required text order: ARMED, RECEIPT, RELEASED, DONE. ARMED was recorded
before the command was queued; the final three records were captured after
the serial write:

| Event | Host Unix timestamp |
| --- | ---: |
| ARMED | 1796417610.314768 |
| Lazy command queued | 1796417726.8442166 |
| Bridge consumed command | 1796417727.174141 |
| Successful serial write reported | 1796417727.9111273 |
| RECEIPT, RELEASED, DONE in one console event | 1796417728.0267863 |

The structured retained findings are in
`evidence/minimal-lazy-epoch6-reconciliation.json`. They support successful
Lazy delivery and software-reported native completion for the later replacement
run. They do not recreate missing historical receipts or independently prove
the exact replacement source, target result or register values.

The preceding run `35cf1cc80c6f4126` reports the original target payload digest
and all four milestones, but its delivery receipt has been superseded in the
status endpoint. The command-6 receipt must not be attached to that older run.

**Scope remains distinct:** these later MLU2 runs are not execution evidence
for the earlier exact MLU1 image. The original task cannot be closed as exact
candidate acceptance merely by matching the new run's final DONE text.
No board command, retry, reset or image replacement was performed during this
assessment.
