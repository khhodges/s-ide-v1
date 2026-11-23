"""Pure codec, bridge lifecycle and isolated server route tests."""
import base64
from threading import Lock
from types import SimpleNamespace
import pytest
from flask import Flask

from hardware.genesis_upload import execute
from hardware.test_genesis_runtime_image import image
from server.genesis_image_install import acknowledge, register
from shared.genesis_image import PROTOCOL, frame, image_metadata
from shared.genesis_framing import Decoder, Frame, Kind, encode


def command(action="install", raw=None, **extra):
    raw = image() if raw is None else raw
    meta = image_metadata(raw, namespace_base=extra.pop("namespace_base", 0),
                          system_slot=extra.pop("system_slot", 6),
                          sr_slot=extra.pop("sr_slot", 9))
    meta.pop("metadata_bytes")
    return dict(protocol=PROTOCOL, action=action,
                data=base64.b64encode(raw).decode("ascii"), **meta, **extra)


class Serial:
    def __init__(self, state=0, epoch=0, partial=False):
        self.state, self.epoch = state, epoch
        self.rx = bytearray()
        self.writes = []
        self.partial = partial
        self.decoder = Decoder()
        self.wire_writes = []

    @property
    def in_waiting(self):
        return len(self.rx)

    def read(self, size):
        data = bytes(self.rx[:size])
        del self.rx[:size]
        return data

    def flush(self):
        pass

    def write(self, raw):
        import struct
        self.wire_writes.append(raw)
        if self.partial:
            return len(raw) - 1
        for item in self.decoder.feed(raw):
            assert item.kind == Kind.COMMAND
            request_id = struct.unpack(">I", item.body[:4])[0]
            command = item.body[4:]
            self.writes.append(command)
            op = command[4]
            if op == 1:
                self.epoch += 1
                self.state = 1
            elif op == 2:
                self.state = 3
            elif op == 3:
                self.state = 4
            elif op == 4:
                self.state = 5
            self.rx.extend(encode(Frame.reply(
                request_id, op, 0, self.state, self.epoch)))
        return len(raw)


@pytest.mark.parametrize("namespace_base", [0, 65536])
def test_bridge_install_never_starts_and_uses_exact_little_endian_bytes(namespace_base):
    raw = image(namespace_base=namespace_base,
                namespace_words=8192 if namespace_base else 32768)
    data = command(raw=raw, namespace_base=namespace_base)
    ser = Serial()
    assert execute(data, ser) == dict(genesis_state="ready", genesis_epoch=1)
    assert [x[4] for x in ser.writes] == [0, 1, 2]
    raw = base64.b64decode(data["data"])
    assert ser.writes[1] == (
        frame(1, 0, len(raw)) + image_metadata(
            raw, namespace_base=namespace_base, system_slot=6, sr_slot=9)["metadata_bytes"] +
        bytes.fromhex(data["artifact_sha256"]) + raw)
    started = execute(command("start", raw=raw, namespace_base=namespace_base,
                              genesis_epoch=1), ser)
    assert started == dict(genesis_state="running", genesis_epoch=1)
    assert [x[4] for x in ser.writes[-2:]] == [0, 3]


def test_bridge_can_replace_a_failed_image_but_never_retries_short_writes():
    ser = Serial(state=5, epoch=8)
    assert execute(command(), ser)["genesis_epoch"] == 9
    with pytest.raises(OSError, match="Short"):
        execute(command(), Serial(partial=True))
    with pytest.raises(ValueError, match="READY"):
        execute(command("start", genesis_epoch=1), Serial(state=3, epoch=2))
    bad = command()
    bad["artifact_sha256"] = "0" * 64
    ser = Serial()
    with pytest.raises(ValueError, match="exact image"):
        execute(bad, ser)
    assert not ser.writes
    ser = Serial(state=3, epoch=5)
    assert execute(command(), ser)["genesis_epoch"] == 6
    assert [x[4] for x in ser.writes] == [0, 4, 1, 2]


@pytest.mark.parametrize("missing", ["system_slot", "sr_slot"])
def test_bridge_missing_role_selection_fails_before_serial_io(missing):
    data, ser = command(), Serial()
    del data[missing]
    with pytest.raises(ValueError, match="role slots"):
        execute(data, ser)
    assert not ser.writes


@pytest.mark.parametrize("namespace_base", [0, 65536])
def test_server_install_and_start_need_separate_approval_and_correlated_result(namespace_base):
    backend = SimpleNamespace(
        _wukong_control_auth=lambda: (True, None),
        _wukong_target_error=lambda data: (
            dict(device_uid="test-board", bridge_session="test-session"), None),
        _wukong_target_rejection=lambda error: (dict(error=error), 409),
        _wukong_command_lock=Lock(), _upload_in_flight_lock=Lock(),
        _wukong_upload_ack_lock=Lock(), _wukong_hw_entry_lock=Lock(),
        _wukong_pending_cmd=None, _wukong_cmd_id=0, _upload_in_flight=False)
    app = Flask(__name__)
    register(app, backend)
    client = app.test_client()
    data = command(raw=image(namespace_base=namespace_base,
                             namespace_words=8192 if namespace_base else 32768),
                   namespace_base=namespace_base)
    payload = dict(
        genesis_approved=True, source_image_base64=data["data"],
        artifact_sha256=data["artifact_sha256"], namespace_base=namespace_base,
        system_slot=6, sr_slot=9)
    assert client.post("/api/namespace-image/genesis-install", json={}).status_code == 400
    assert client.post("/api/namespace-image/genesis-start", json=payload).status_code == 400
    assert client.post("/api/namespace-image/genesis-install", json=payload).status_code == 200
    assert backend._wukong_pending_cmd["action"] == "install"
    assert backend._wukong_pending_cmd["namespace_base"] == namespace_base
    assert backend._wukong_pending_cmd["system_slot"] == 6
    assert backend._wukong_pending_cmd["sr_slot"] == 9
    # JSON command evidence must never contain retained raw bytes.
    import json
    json.dumps(backend._wukong_cmd_delivery)
    delivery = backend._wukong_cmd_delivery
    with pytest.raises(ValueError, match="lifecycle"):
        acknowledge(backend, dict(ok=True), delivery)
    acknowledge(backend, dict(ok=True, genesis_state="ready", genesis_epoch=1), delivery)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    changed_root = dict(payload, namespace_base=namespace_base ^ 65536)
    assert client.post("/api/namespace-image/genesis-start",
                       json=changed_root).status_code == 400
    assert backend._wukong_genesis_ready is not None
    assert backend._wukong_pending_cmd is None
    changed_roles = dict(payload, system_slot=9, sr_slot=6)
    assert client.post("/api/namespace-image/genesis-start",
                       json=changed_roles).status_code == 400
    assert client.post("/api/namespace-image/genesis-start", json=payload).status_code == 200
    assert backend._wukong_pending_cmd["action"] == "start"
    assert backend._wukong_pending_cmd["genesis_epoch"] == 1
    assert backend._wukong_pending_cmd["namespace_base"] == namespace_base
    assert backend._wukong_genesis_ready is None
    backend._wukong_control_auth = lambda: (False, (dict(error="forbidden"), 403))
    assert client.post("/api/namespace-image/genesis-install", json=payload).status_code == 403
