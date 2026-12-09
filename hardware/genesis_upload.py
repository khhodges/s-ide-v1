"""Framed Genesis bridge operation; install and START remain separate commands."""
import base64
import hashlib

from hardware.genesis_link import get_link
from shared.genesis_image import PROTOCOL, frame, image_metadata
from shared.genesis_framing import Frame, decode_reply_state

_LIFECYCLE_STATES = {
    0: "idle",
    1: "loading",
    2: "verifying",
    3: "ready",
    4: "running",
    5: "failed",
}


def execute(data, ser, *, timeout=15.0):
    """Return only request-correlated FPGA evidence; never infer success."""
    if data.get("protocol") != PROTOCOL:
        raise ValueError("Unsupported Genesis protocol; matching framed FPGA required")
    action = data.get("action")
    if action not in ("install", "start", "lazy", "query", "inspect"):
        raise ValueError("Unsupported Genesis action")
    if action == "query":
        if data.get("data"):
            raise ValueError("Genesis QUERY must not carry an image or packet payload")
        if ("artifact_identity" in data and
                data["artifact_identity"] != f"{PROTOCOL}:query"):
            raise ValueError("Genesis QUERY identity does not match its command")
        if "artifact_size" in data and data["artifact_size"] != 0:
            raise ValueError("Genesis QUERY must have zero artifact size")
        if "artifact_sha256" in data and data["artifact_sha256"] != "":
            raise ValueError("Genesis QUERY must not carry an artifact digest")
        link = get_link(ser)
        raw_state, current = link.exchange(frame(0, 0), epoch=None, timeout=timeout)
        state, hard_fault = decode_reply_state(raw_state)
        return dict(
            genesis_state=_LIFECYCLE_STATES[state],
            genesis_epoch=current,
            genesis_hard_fault=hard_fault,
        )
    if action == "inspect":
        if data.get("data"):
            raise ValueError("Genesis INSPECT must not carry an image or packet payload")
        if ("artifact_identity" in data and
                data["artifact_identity"] != f"{PROTOCOL}:inspect"):
            raise ValueError("Genesis INSPECT identity does not match its command")
        if "artifact_size" in data and data["artifact_size"] != 0:
            raise ValueError("Genesis INSPECT must have zero artifact size")
        if "artifact_sha256" in data and data["artifact_sha256"] != "":
            raise ValueError("Genesis INSPECT must not carry an artifact digest")
        link = get_link(ser)
        detail = link.inspect(timeout=timeout)
        state, hard_fault = decode_reply_state(detail["state"])
        return dict(
            genesis_state=_LIFECYCLE_STATES[state],
            genesis_epoch=detail["epoch"],
            genesis_hard_fault=hard_fault,
            genesis_live_header=detail["live_header"],
        )
    raw = base64.b64decode(data.get("data", ""), validate=True)
    if action == "lazy":
        epoch = data.get("genesis_epoch")
        if type(epoch) is not int or not 1 <= epoch <= 0xffffffff:
            raise ValueError("Direct delivery requires the current admitted image epoch")
        digest = hashlib.sha256(raw).hexdigest()
        if (data.get("lazy_packet_sha256") != digest or
                data.get("artifact_sha256") != digest or
                type(data.get("artifact_size")) is not int or
                data["artifact_size"] != len(raw) or
                data.get("artifact_identity") != f"{PROTOCOL}:lazy:{digest}" or
                not isinstance(data.get("genesis_image_sha256"), str) or
                len(data["genesis_image_sha256"]) != 64 or
                any(c not in "0123456789abcdef"
                    for c in data["genesis_image_sha256"])):
            raise ValueError("Direct delivery packet identity does not match its approved command")
        command = Frame.lazy(1, epoch, raw).body[4:]
        link = get_link(ser)
        raw_state, current = link.exchange(frame(0, 0), epoch=None, timeout=timeout)
        state, hard_fault = decode_reply_state(raw_state)
        if state != 4 or current != epoch:
            raise ValueError("Direct delivery requires that exact RUNNING Genesis image")
        if hard_fault:
            raise ValueError("Genesis board reported a latched Hard Fault; reinstall or restart the image")
        final_raw_state, final_epoch = link.exchange(command, epoch=epoch, timeout=timeout)
        final_state, final_hard_fault = decode_reply_state(final_raw_state)
        if final_state != 4 or final_epoch != epoch:
            raise ValueError("Lazy receipt requires RAM verification in the matching RUNNING epoch")
        result = dict(genesis_state="running", genesis_epoch=epoch,
                      genesis_lazy="ram-verified",
                      genesis_packet_sha256=digest,
                      genesis_image_sha256=data["genesis_image_sha256"])
        detail = getattr(link, "last_reply_detail", None)
        if isinstance(detail, dict) and detail.get("kind") == "lazy_receipt":
            result["genesis_destination_byte"] = detail["destination_byte"]
            result["genesis_destination_words"] = detail["destination_words"]
        if final_hard_fault:
            result["genesis_hard_fault"] = True
        return result
    if data.get("system_slot") is None or data.get("sr_slot") is None:
        raise ValueError("Genesis requires selected SYSTEM and SR role slots")
    metadata = image_metadata(
        raw, namespace_base=data.get("namespace_base", 0),
        system_slot=data["system_slot"], sr_slot=data["sr_slot"])
    for key in ("artifact_sha256", "artifact_size", "artifact_identity"):
        if data.get(key) != metadata[key]:
            raise ValueError("Genesis command does not match its exact image")
    link = get_link(ser)
    raw_state, current = link.exchange(frame(0, 0), epoch=None, timeout=timeout)
    state, _ = decode_reply_state(raw_state)
    if action == "install":
        if current == 0xffffffff:
            raise ValueError("Genesis image epoch exhausted; board reset is required")
        if state in (1, 2, 3):
            link.exchange(frame(4, current), epoch=current, timeout=timeout)
        epoch = current + 1
        payload = (frame(1, current, len(raw)) + metadata["metadata_bytes"] +
                   bytes.fromhex(metadata["artifact_sha256"]) + raw)
        link.exchange(payload, epoch=epoch, timeout=timeout)
        link.exchange(frame(2, epoch), epoch=epoch, timeout=timeout)
        return dict(genesis_state="ready", genesis_epoch=epoch)
    epoch = data.get("genesis_epoch")
    if type(epoch) is not int or current != epoch or state != 3:
        raise ValueError("The prepared Genesis image is no longer READY; install it again")
    final_raw_state, _ = link.exchange(frame(3, epoch), epoch=epoch, timeout=timeout)
    _, hard_fault = decode_reply_state(final_raw_state)
    result = dict(genesis_state="running", genesis_epoch=epoch)
    if hard_fault:
        result["genesis_hard_fault"] = True
    return result
