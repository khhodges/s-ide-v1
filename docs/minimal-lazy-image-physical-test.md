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
