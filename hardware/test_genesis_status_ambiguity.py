"""Characterize the current host ambiguity, not a UART safety acceptance test.

No serial device, server, or RTL simulator is used. The synthetic peer is
already RUNNING and never accepts START. After a status query begins, it can
emit application bytes before its genuine query reply, as a full-duplex UART
can while the host is still transmitting the command header.
"""
import base64
import json
import struct

import pytest

from hardware.genesis_upload import execute
from hardware.test_genesis_runtime_image import image
from shared.genesis_image import PROTOCOL, frame, image_metadata


class RunningSerial:
    def __init__(self, *, application_status_bytes):
        self.application_status_bytes = application_status_bytes
        self.rx = bytearray()
        self.writes = []
        self.epoch = 7
        self.accepted_starts = 0
        self.start_confirmations = 0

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
        self.writes.append(bytes(payload))
        if payload == frame(0, 0):
            if self.application_status_bytes:
                # Application output, not an installer-generated READY reply.
                self.rx.extend(b"CS" + struct.pack(">BBI", 3, 0, self.epoch))
            # The only genuine board reply: already RUNNING at query time.
            self.rx.extend(b"CS" + struct.pack(">BBI", 4, 0, self.epoch))
        elif payload == frame(3, self.epoch):
            # This synthetic peer does not accept START while already running,
            # and generates no fresh confirmation. No RTL claim is made here.
            pass
        else:
            raise AssertionError(f"Unexpected synthetic serial command: {payload.hex()}")
        return len(payload)


def test_diagnose_application_bytes_misclassified_as_lifecycle_status():
    raw = image()
    metadata = image_metadata(raw)
    command = dict(
        protocol=PROTOCOL, action="start", genesis_epoch=7,
        data=base64.b64encode(raw).decode("ascii"),
        **{key: metadata[key] for key in (
            "artifact_sha256", "artifact_size", "artifact_identity")})
    plain = RunningSerial(application_status_bytes=False)
    with pytest.raises(ValueError, match="no longer READY"):
        execute(command, plain, timeout=0.25)
    assert plain.writes == [frame(0, 0)]

    ambiguous = RunningSerial(application_status_bytes=True)
    result = execute(command, ambiguous, timeout=0.25)
    # These assertions deliberately characterize the bug. Passing reproduces
    # misclassification; it does NOT mean the helper safely rejected the data.
    assert ambiguous.writes == [frame(0, 0), frame(3, 7)]
    assert ambiguous.accepted_starts == ambiguous.start_confirmations == 0
    assert result == dict(genesis_state="running", genesis_epoch=7)
    print("HOST_STATUS_AMBIGUITY_REPRODUCED " + json.dumps({
        "baseline": "genuine RUNNING query reply correctly blocked START",
        "application_bytes": (b"CS" + struct.pack(">BBI", 3, 0, 7)).hex(),
        "genuine_query_reply": (b"CS" + struct.pack(">BBI", 4, 0, 7)).hex(),
        "sent_operations": [payload[4] for payload in ambiguous.writes],
        "synthetic_peer_accepted_starts": ambiguous.accepted_starts,
        "fresh_start_confirmations": ambiguous.start_confirmations,
        "helper_result": result,
        "scope": "synthetic host-parser characterization, not physical exploitation",
    }, sort_keys=True), flush=True)
