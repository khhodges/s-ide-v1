"""Regression for the reproduced host ambiguity; no physical UART evidence."""
import base64
import struct

import pytest

from hardware.genesis_link import get_link, preserve_link_on_reopen
from hardware.genesis_upload import execute
from hardware.test_genesis_runtime_image import image
from shared.genesis_framing import Decoder, Frame, Kind, encode
from shared.genesis_image import PROTOCOL, image_metadata


class RunningSerial:
    def __init__(self, *, state=4):
        self.rx = bytearray()
        self.writes = []
        self.state, self.epoch = state, 7
        self.decoder = Decoder()
        self.accepted_starts = self.start_confirmations = 0
        self.application = b"CS\x03\0\0\0\0\x07CS\x04\0\0\0\0\x07\x7e\x7d"

    @property
    def in_waiting(self):
        return len(self.rx)

    def read(self, size):
        result = bytes(self.rx[:size])
        del self.rx[:size]
        return result

    def flush(self):
        pass

    def write(self, payload):
        for item in self.decoder.feed(payload):
            assert item.kind == Kind.COMMAND
            request_id = struct.unpack(">I", item.body[:4])[0]
            op = item.body[8]
            self.writes.append(op)
            if op == 0:
                self.rx.extend(b"".join(encode(Frame.application(byte))
                                        for byte in self.application))
                self.rx.extend(encode(Frame.reply(
                    request_id, 0, 0, self.state, self.epoch)))
                self.rx.extend(encode(Frame.event(4, self.epoch)))
                self.rx.extend(encode(Frame.reply(
                    0xffffffff, 3, 0, 4, self.epoch)))
            elif op != 3:
                raise AssertionError(f"Unexpected operation {op}")
            # START deliberately receives no accepted outcome or fresh reply.
        return len(payload)


def start_command():
    raw = image()
    metadata = image_metadata(raw, system_slot=6, sr_slot=9)
    return dict(
        protocol=PROTOCOL, action="start", genesis_epoch=7,
        system_slot=6, sr_slot=9,
        data=base64.b64encode(raw).decode("ascii"),
        **{key: metadata[key] for key in (
            "artifact_sha256", "artifact_size", "artifact_identity")})


def test_application_ready_lookalike_cannot_cause_start_while_running():
    serial = RunningSerial()
    with pytest.raises(ValueError, match="no longer READY"):
        execute(start_command(), serial, timeout=0.05)
    assert serial.writes == [0]
    assert get_link(serial).drain_application() == serial.application
    assert serial.accepted_starts == serial.start_confirmations == 0


def test_query_event_and_old_start_reply_cannot_confirm_new_start():
    serial = RunningSerial(state=3)
    with pytest.raises(TimeoutError, match="matching FPGA command reply"):
        execute(start_command(), serial, timeout=0.05)
    assert serial.writes == [0, 3]
    assert get_link(serial).drain_application() == serial.application
    assert serial.accepted_starts == serial.start_confirmations == 0


def test_unframed_legacy_status_is_rejected_without_fallback():
    serial = RunningSerial()
    serial.rx.extend(b"CS\x03\0\0\0\0\x07")
    with pytest.raises(ValueError, match="Unframed"):
        execute(start_command(), serial, timeout=0.05)
    assert serial.writes == [0]


def test_receive_recovery_is_explicit_queries_fresh_state_and_preserves_app(monkeypatch):
    serial = RunningSerial()
    breaks = []
    serial.send_break = lambda *, duration: breaks.append(duration)
    monkeypatch.setattr("hardware.genesis_link.time.sleep", lambda delay: None)
    link = get_link(serial)
    link.application.extend(b"preserve")
    assert link.recover_receive() == (4, 7)
    assert breaks == [0.010] and serial.writes == [0]
    assert link.drain_application() == b"preserve" + serial.application
    assert serial.accepted_starts == 0


def test_receive_only_break_cannot_silently_reset_failed_host_decoder():
    serial = RunningSerial()
    link = get_link(serial)
    with pytest.raises(ValueError, match="Unframed"):
        link.feed(b"x")
    with pytest.raises(ValueError, match="cannot repair"):
        link.recover_receive()
    assert serial.writes == []


def test_serial_reopen_keeps_genesis_mode_partial_frames_and_captured_app():
    before, after = RunningSerial(), RunningSerial()
    link = get_link(before)
    link.feed(encode(Frame.application(65)))
    escaped = encode(Frame.application(0x7e))
    link.feed(escaped[:4])
    assert preserve_link_on_reopen(before, after) is link
    assert get_link(after) is link and link.serial is after
    link.feed(escaped[4:])
    assert link.drain_application() == b"A\x7e"
    assert not before.writes and not after.writes


def test_serial_reopen_never_clears_a_failed_decoder_or_sends_commands():
    before, after = RunningSerial(), RunningSerial()
    link = get_link(before)
    with pytest.raises(ValueError, match="Unframed"):
        link.feed(b"x")
    preserve_link_on_reopen(before, after)
    assert get_link(after).decoder.failed
    with pytest.raises(ValueError, match="already failed|Decoder failed"):
        get_link(after).feed(encode(Frame.application(65)))
    assert not before.writes and not after.writes


def test_wrong_direction_frame_latches_failure_and_blocks_subsequent_commands():
    from shared.genesis_image import frame
    serial = RunningSerial()
    link = get_link(serial)
    with pytest.raises(ValueError, match="host-only"):
        link.feed(encode(Frame.command(8, frame(0, 0))))
    assert link.decoder.failed
    with pytest.raises(ValueError, match="no commands were sent"):
        link.exchange(frame(0, 0), epoch=None, timeout=0.01)
    assert serial.writes == []


def test_valid_rejection_preserves_later_app_without_poisoning_receive_stream():
    from shared.genesis_framing import CommandRejected, PendingReply
    link = get_link(RunningSerial())
    link.pending = PendingReply(9, 3, 7)
    raw = (encode(Frame.application(65)) +
           encode(Frame.reply(9, 3, 1, 5, 7)) +
           encode(Frame.application(66)))
    with pytest.raises(CommandRejected, match="rejected"):
        link.feed(raw)
    assert not link.decoder.failed
    assert link.drain_application() == b"AB"
