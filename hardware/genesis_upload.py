"""CSI3 bridge operation; install and START are separate IDE commands."""
import base64
import struct
import time

from shared.genesis_image import PROTOCOL, frame, image_metadata


def execute(data, ser, *, timeout=15.0):
    """Return only board-observed lifecycle evidence, never a sent-bytes PASS."""
    if data.get("protocol") != PROTOCOL:
        raise ValueError("Unsupported Genesis protocol")
    action = data.get("action")
    if action not in ("install", "start"):
        raise ValueError("Unsupported Genesis action")
    raw = base64.b64decode(data.get("data", ""), validate=True)
    metadata = image_metadata(raw)
    for key in ("artifact_sha256", "artifact_size", "artifact_identity"):
        if data.get(key) != metadata[key]:
            raise ValueError("Genesis command does not match its exact image")
    # A partial command after any uncertain UART write is never retried here.
    # A later explicit operation discovers the board's current epoch first.
    pending = bytearray()
    latest = None

    def write(payload):
        written = ser.write(payload)
        if written != len(payload):
            raise OSError("Short Genesis UART write; image may be partially replaced")
        ser.flush()

    def status(allowed, epoch=None):
        nonlocal latest
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            chunk = ser.read(max(1, min(4096, ser.in_waiting)))
            pending.extend(chunk)
            while len(pending) >= 8:
                at = pending.find(b"CS")
                if at < 0:
                    del pending[:-1]
                    break
                if at:
                    del pending[:at]
                if len(pending) < 8:
                    break
                packet = bytes(pending[:8])
                del pending[:8]
                state, image, observed_epoch = struct.unpack(">BBI", packet[2:])
                if state > 5 or image != 0:
                    continue
                latest = (state, observed_epoch)
                if epoch is not None and observed_epoch != epoch:
                    continue
                if state == 5 and 5 not in allowed:
                    raise RuntimeError("FPGA rejected the image operation; execution remains stopped")
                if state in allowed:
                    return state, observed_epoch
        raise TimeoutError(
            f"Genesis status timeout; board state is unconfirmed (last status {latest})")

    # Discard only pre-command status, not bytes after a command response.
    if ser.in_waiting:
        ser.read(ser.in_waiting)
    write(frame(0, 0))
    state, current = status({0, 1, 2, 3, 4, 5})
    if action == "install":
        if current == 0xffffffff:
            raise ValueError("Genesis image epoch exhausted; board reset is required")
        if state in (1, 2, 3):
            # A new explicit replacement may discard a stopped transaction.
            write(frame(4, current))
            status({5}, current)
        epoch = current + 1
        payload = (frame(1, current, len(raw)) + metadata["metadata_bytes"] +
                   bytes.fromhex(metadata["artifact_sha256"]) + raw)
        write(payload)
        write(frame(2, epoch))
        status({3}, epoch)
        return dict(genesis_state="ready", genesis_epoch=epoch)
    epoch = data.get("genesis_epoch")
    if type(epoch) is not int or current != epoch or latest[0] != 3:
        raise ValueError("The prepared Genesis image is no longer READY; install it again")
    write(frame(3, epoch))
    status({4}, epoch)
    return dict(genesis_state="running", genesis_epoch=epoch)
