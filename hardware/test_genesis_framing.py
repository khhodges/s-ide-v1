"""Codec-only tests: no bridge integration, RTL, live server, or serial device."""
import struct

import pytest

from shared.genesis_framing import (
    BOUNDARY, ESCAPE, REPLY_HARD_FAULT_BIT, VERSION, CommandRejected, Decoder,
    Frame, FrameError, Kind, PendingReply, Result, decode_reply_state, encode,
    iter_encode,
)
from shared.genesis_image import IMAGE_BYTES, METADATA_BYTES, frame as legacy_command


def raw_wire(content):
    """Encode deliberately malformed content without using validated Frame."""
    wire = bytearray([BOUNDARY])
    for byte in content:
        wire.extend((ESCAPE, byte ^ 0x20) if byte in (BOUNDARY, ESCAPE) else (byte,))
    wire.append(BOUNDARY)
    return bytes(wire)


def decode(wire):
    decoder = Decoder()
    frames = decoder.feed(wire)
    decoder.finish()
    return frames


def test_every_application_byte_roundtrips_with_reserved_bytes_escaped():
    for value in range(256):
        item = Frame.application(value)
        wire = encode(item)
        assert wire[0] == wire[-1] == BOUNDARY
        assert decode(wire) == [item]
        if value in (BOUNDARY, ESCAPE):
            assert bytes((ESCAPE, value ^ 0x20)) in wire


def test_arbitrary_chunk_boundaries_and_consecutive_frames():
    items = [
        Frame.application(BOUNDARY), Frame.application(ESCAPE),
        Frame.command(1, legacy_command(0, 0)),
        Frame.reply(0x7e7d0102, 3, Result.OK, 4, 0x7d7e0007),
        Frame.event(4, 7),
    ]
    wire = b"".join(encode(item) for item in items)
    for split in range(len(wire) + 1):
        decoder = Decoder()
        assert decoder.feed(wire[:split]) + decoder.feed(wire[split:]) == items
        decoder.finish()
    decoder, received = Decoder(), []
    for byte in wire:
        received.extend(decoder.feed(bytes([byte])))
    decoder.finish()
    assert received == items


def test_application_status_lookalikes_and_query_cannot_confirm_start():
    data = b"CS\x03\x00\x00\x00\x00\x07" + bytes((BOUNDARY, ESCAPE))
    items = [Frame.application(byte) for byte in data] + [
        Frame.reply(100, 0, Result.OK, 4, 7),  # Genuine QUERY, not START.
        Frame.event(4, 7),
        Frame.reply(99, 3, Result.OK, 4, 7),   # Earlier START.
        Frame.reply(101, 0, Result.OK, 4, 7),  # Same ID, wrong command.
        Frame.reply(101, 3, Result.OK, 4, 8),  # Same ID/op, wrong epoch.
    ]
    received = decode(b"".join(encode(item) for item in items))
    pending = PendingReply(101, 3, 7)
    assert not any(pending.accept(item) for item in received)
    # Filtering replies must not consume or discard application output.
    assert b"".join(item.body for item in received if item.kind == Kind.APPLICATION) == data
    fresh = decode(encode(Frame.reply(101, 3, Result.OK, 4, 7)))[0]
    assert pending.accept(fresh)


def test_matching_rejection_is_explicit_and_wrong_state_is_not_success():
    pending = PendingReply(9, 3, 7)
    assert not pending.accept(Frame.reply(8, 3, Result.REJECTED, 5, 7))
    with pytest.raises(CommandRejected, match="rejected; state=5, epoch=8"):
        pending.accept(Frame.reply(9, 3, Result.REJECTED, 5, 8))
    with pytest.raises(FrameError, match="wrong lifecycle state"):
        pending.accept(Frame.reply(9, 3, Result.OK, 3, 7))
    assert PendingReply(10, 0, None).accept(Frame.reply(10, 0, Result.OK, 4, 22))


def test_command_headers_and_bounded_bulk_encoding_preserve_opaque_image():
    for operation in (0, 2, 3, 4):
        item = Frame.command(1 + operation, legacy_command(operation, 7))
        assert decode(encode(item)) == [item]
    metadata, digest = bytes([BOUNDARY]) * METADATA_BYTES, bytes([ESCAPE]) * 32
    image = bytes(range(256)) * (IMAGE_BYTES // 256)
    payload = legacy_command(1, 7, IMAGE_BYTES) + metadata + digest + image
    item = Frame.command(6, payload)
    decoder, received = Decoder(), []
    for chunk in iter_encode(item):
        assert 0 < len(chunk) <= 4097
        received.extend(decoder.feed(chunk))
    decoder.finish()
    assert received == [item]
    assert received[0].body[20:] == metadata + digest + image


@pytest.mark.parametrize("kind,body", [
    (Kind.APPLICATION, b""), (Kind.APPLICATION, b"CS"),
    (Kind.REPLY, bytes(10)), (Kind.REPLY, bytes(12)),
    (Kind.EVENT, bytes(4)), (Kind.EVENT, bytes(6)),
    (Kind.COMMAND, b""), (Kind.COMMAND, struct.pack(">I", 1) + b"CSI3"),
    (Kind.COMMAND, struct.pack(">I", 1) + legacy_command(0, 0) + b"x"),
    (Kind.COMMAND, struct.pack(">I", 1) + legacy_command(1, 0, IMAGE_BYTES)),
])
def test_malformed_type_lengths_reject_on_both_encode_and_decode(kind, body):
    with pytest.raises(FrameError):
        Frame(kind, body)
    with pytest.raises(FrameError):
        decode(raw_wire(bytes((VERSION, kind)) + body))


@pytest.mark.parametrize("body", [
    struct.pack(">IBBBI", 0, 3, 0, 4, 7),
    struct.pack(">IBBBI", 1, 9, 0, 4, 7),
    struct.pack(">IBBBI", 1, 3, 2, 4, 7),
    struct.pack(">IBBBI", 1, 3, 0, 6, 7),
])
def test_invalid_reply_fields_reject(body):
    with pytest.raises(FrameError):
        decode(raw_wire(bytes((VERSION, Kind.REPLY)) + body))


@pytest.mark.parametrize("wire", [
    b"CS\x03\x00\x00\x00\x00\x07",
    legacy_command(0, 0),
    raw_wire(bytes((2, Kind.APPLICATION, 65))),
    raw_wire(bytes((VERSION, 255, 65))),
    b"\x7e\x7e",
    b"\x7e\x01\x01\x7d\x00\x7e",
    b"\x7e\x01\x01\x7d\x7e",
])
def test_invalid_framing_latches_error_without_legacy_fallback(wire):
    decoder = Decoder()
    with pytest.raises(FrameError):
        decoder.feed(wire)
    assert decoder.failed
    with pytest.raises(FrameError, match="new stream decoder"):
        decoder.feed(encode(Frame.application(65)))
    with pytest.raises(FrameError):
        decoder.finish()


@pytest.mark.parametrize("wire", [b"\x7e", b"\x7e\x01\x01", b"\x7e\x01\x01\x7d"])
def test_end_of_stream_detects_truncated_frames(wire):
    decoder = Decoder()
    assert decoder.feed(wire) == []
    with pytest.raises(FrameError, match="Truncated frame"):
        decoder.finish()


def test_oversized_payload_and_declared_image_length_reject_before_frame_end():
    decoder = Decoder()
    with pytest.raises(FrameError, match="permitted length"):
        decoder.feed(b"\x7e\x01\x01AB")
    header = struct.pack(">I", 1) + legacy_command(1, 7, 0xffffffff)
    decoder = Decoder()
    # The invalid length is rejected at the complete header, before buffering
    # its purported payload or waiting for a closing delimiter.
    wire_without_end = raw_wire(bytes((VERSION, Kind.COMMAND)) + header)[:-1]
    with pytest.raises(FrameError, match="Invalid command header"):
        decoder.feed(wire_without_end)


@pytest.mark.parametrize("request_id", [0, -1, 1 << 32, True])
def test_invalid_request_ids_reject(request_id):
    with pytest.raises(FrameError):
        Frame.command(request_id, legacy_command(0, 0))
    with pytest.raises(FrameError):
        Frame.reply(request_id, 0, Result.OK, 0, 0)
    with pytest.raises(FrameError):
        PendingReply(request_id, 0, None)


def test_invalid_factory_inputs_and_nonquery_epoch_omission_reject():
    with pytest.raises(FrameError):
        Frame.application(256)
    with pytest.raises(FrameError):
        Frame.application(True)
    with pytest.raises(FrameError):
        Frame.event(6, 0)
    with pytest.raises(FrameError):
        Frame.event(4, -1)
    with pytest.raises(FrameError):
        PendingReply(1, 3, None)
    with pytest.raises(FrameError):
        PendingReply(1, 9, 0)
    with pytest.raises(FrameError):
        Frame(Kind.APPLICATION, bytearray(b"A"))


def test_reply_hard_fault_bit_is_valid_only_while_running_and_preserves_v1():
    for state in range(6):
        assert decode_reply_state(state) == (state, False)
    running_fault = 4 | REPLY_HARD_FAULT_BIT
    assert decode_reply_state(running_fault) == (4, True)
    reply = Frame.reply(42, 0, Result.OK, running_fault, 7)
    wire = encode(reply)
    assert wire[1] == VERSION == 1
    assert decode(wire) == [reply]
    assert PendingReply(42, 0, None).accept(reply)
    assert PendingReply(43, 3, 7).accept(Frame.reply(43, 3, Result.OK, running_fault, 7))
    assert PendingReply(44, 5, 7).accept(Frame.reply(44, 5, Result.OK, running_fault, 7))
    with pytest.raises(FrameError, match="wrong lifecycle state"):
        PendingReply(45, 2, 7).accept(Frame.reply(45, 2, Result.OK, running_fault, 7))
    for bad_state in (6, 0x80, 0x81, 0x82, 0x83, 0x85, 0x86, 0xff):
        with pytest.raises(FrameError):
            decode_reply_state(bad_state)
        with pytest.raises(FrameError):
            Frame.reply(46, 0, Result.OK, bad_state, 7)
        with pytest.raises(FrameError):
            decode(raw_wire(bytes((VERSION, Kind.REPLY)) +
                            struct.pack(">IBBBI", 46, 0, 0, bad_state, 7)))
    with pytest.raises(FrameError):
        Frame.event(running_fault, 7)
