"""Pure codec, bridge lifecycle and isolated server route tests."""
import base64
import hashlib
from threading import Lock
from types import SimpleNamespace
import pytest
from flask import Flask

from hardware.genesis_upload import execute
from hardware.test_genesis_runtime_image import image
from server.genesis_image_install import acknowledge, invalidate_for_reset, register
from shared.genesis_image import PROTOCOL, frame, image_metadata
from shared.genesis_framing import Decoder, Frame, Kind, encode
from hardware.direct_receive_protocol import frame as drx_frame


def command(action="install", raw=None, **extra):
    raw = image() if raw is None else raw
    meta = image_metadata(raw, namespace_base=extra.pop("namespace_base", 0),
                          system_slot=extra.pop("system_slot", 6),
                          sr_slot=extra.pop("sr_slot", 9))
    meta.pop("metadata_bytes")
    return dict(protocol=PROTOCOL, action=action,
                data=base64.b64encode(raw).decode("ascii"), **meta, **extra)


def reviewed_packet(meta):
    packet = drx_frame(
        namespace=int(meta["boot_namespace"], 16), slot=5, session=9,
        request=4, ticket=1, payload=bytes(range(256)))
    return packet, hashlib.sha256(packet).hexdigest()


def correlated_receipt(delivery, *, ok=True, state="running", epoch=1,
                       lazy="ram-verified", packet_sha256=None, **overrides):
    receipt = dict(
        id=delivery["id"], ok=ok,
        target_device_uid=delivery["target_device_uid"],
        session_id=delivery["target_session_id"],
        artifact_sha256=delivery["artifact_sha256"],
        artifact_size=delivery["artifact_size"],
        artifact_identity=delivery["artifact_identity"],
        genesis_state=state, genesis_epoch=epoch,
        genesis_lazy=lazy,
        genesis_packet_sha256=packet_sha256 or delivery.get("lazy_packet_sha256"))
    receipt.update(overrides)
    return receipt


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
@pytest.mark.parametrize("confirm_sha", [True, False])
def test_server_install_and_start_need_separate_approval_and_correlated_result(
        namespace_base, confirm_sha):
    selected = dict(device_uid="test-board", bridge_session="test-session")

    def target(data):
        if (data.get("target_device_uid") != selected["device_uid"] or
                data.get("target_session_id") != selected["bridge_session"]):
            return None, ("session_mismatch", "wrong selected board session")
        return selected, None

    backend = SimpleNamespace(
        _wukong_control_auth=lambda: (True, None),
        _wukong_target_error=target,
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
    packet, packet_digest = reviewed_packet(data)
    payload = dict(
        genesis_approved=True, source_image_base64=data["data"],
        artifact_sha256=data["artifact_sha256"], namespace_base=namespace_base,
        system_slot=6, sr_slot=9, lazy_packet_base64=base64.b64encode(packet).decode(),
        lazy_packet_sha256=packet_digest, **selected,
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"])
    if not confirm_sha:
        del payload["artifact_sha256"]
    assert client.post("/api/namespace-image/genesis-install", json={}).status_code == 400
    assert client.post("/api/namespace-image/genesis-start", json=payload).status_code == 400
    assert client.post("/api/namespace-image/genesis-install", json=dict(
        payload, artifact_sha256="0" * 64)).status_code == 400
    assert backend._wukong_pending_cmd is None
    assert client.post("/api/namespace-image/genesis-install", json=payload).status_code == 200
    assert backend._wukong_pending_cmd["artifact_sha256"] == data["artifact_sha256"]
    assert backend._wukong_pending_cmd["action"] == "install"
    assert backend._wukong_pending_cmd["namespace_base"] == namespace_base
    assert backend._wukong_pending_cmd["system_slot"] == 6
    assert backend._wukong_pending_cmd["sr_slot"] == 9
    # JSON command evidence must never contain retained raw bytes.
    import json
    json.dumps(backend._wukong_cmd_delivery)
    delivery = backend._wukong_cmd_delivery
    with pytest.raises(ValueError, match="lifecycle"):
        acknowledge(backend, correlated_receipt(delivery), delivery)
    install_ack = correlated_receipt(
        delivery, state="ready", lazy=None, packet_sha256=None)
    acknowledge(backend, install_ack, delivery)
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
    assert client.post("/api/namespace-image/genesis-start", json=dict(
        payload, artifact_sha256="0" * 64)).status_code == 400
    assert client.post("/api/namespace-image/genesis-start", json=payload).status_code == 200
    assert backend._wukong_pending_cmd["artifact_sha256"] == data["artifact_sha256"]
    assert backend._wukong_pending_cmd["action"] == "start"
    assert backend._wukong_pending_cmd["genesis_epoch"] == 1
    assert backend._wukong_pending_cmd["namespace_base"] == namespace_base
    assert backend._wukong_genesis_ready is None
    start_delivery = backend._wukong_cmd_delivery
    start_ack = correlated_receipt(
        start_delivery, state="running", lazy=None, packet_sha256=None)
    with pytest.raises(ValueError, match="READY image epoch"):
        acknowledge(backend, dict(start_ack, genesis_epoch=2), start_delivery)
    acknowledge(backend, start_ack, start_delivery)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    running = backend._wukong_genesis_running
    assert running["epoch"] == 1
    assert running["target"] == selected

    lazy_payload = dict(
        genesis_approved=True, native_receiver_armed=True,
        genesis_epoch=1, image_sha256=data["artifact_sha256"],
        lazy_packet_sha256=packet_digest, **selected,
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"])
    # These fail before the command becomes visible to the bridge.
    for changes, status in (
            ({"native_receiver_armed": False}, 400),
            ({"lazy_packet_base64": "replacement"}, 400),
            ({"genesis_epoch": 2}, 409),
            ({"image_sha256": "f" * 64}, 409),
            ({"target_session_id": "old-session"}, 409),
            ({"target_device_uid": "other-board"}, 409),
            ({"lazy_packet_sha256": "0" * 64}, 409)):
        response = client.post("/api/namespace-image/genesis-lazy",
                               json=dict(lazy_payload, **changes))
        assert response.status_code == status
        assert backend._wukong_pending_cmd is None
    assert client.post("/api/namespace-image/genesis-lazy",
                       json=dict(lazy_payload, genesis_approved=False)).status_code == 400
    response = client.post("/api/namespace-image/genesis-lazy", json=lazy_payload)
    assert response.status_code == 200
    queued = backend._wukong_pending_cmd
    assert queued["action"] == "lazy"
    assert queued["genesis_epoch"] == 1
    assert queued["target_device_uid"] == selected["device_uid"]
    assert queued["target_session_id"] == selected["bridge_session"]
    assert base64.b64decode(queued["data"]) == packet
    lazy_delivery = backend._wukong_cmd_delivery
    assert lazy_delivery["lazy_packet_sha256"] == packet_digest
    assert lazy_delivery["target_device_uid"] == selected["device_uid"]
    assert lazy_delivery["target_session_id"] == selected["bridge_session"]
    with pytest.raises(ValueError, match="RUNNING epoch"):
        acknowledge(backend, correlated_receipt(
            lazy_delivery, epoch=2), lazy_delivery)
    with pytest.raises(ValueError, match="RAM verification"):
        acknowledge(backend, correlated_receipt(
            lazy_delivery, lazy="transport-accepted"), lazy_delivery)
    with pytest.raises(ValueError, match="RAM verification"):
        acknowledge(backend, correlated_receipt(
            lazy_delivery, packet_sha256="f" * 64), lazy_delivery)
    serial = Serial(state=4, epoch=1)
    bridge_evidence = execute(queued, serial)
    assert bridge_evidence == dict(
        genesis_state="running", genesis_epoch=1, genesis_lazy="ram-verified",
        genesis_packet_sha256=packet_digest,
        genesis_image_sha256=data["artifact_sha256"])
    assert [item[4] for item in serial.writes] == [0, 5]
    valid_receipt = correlated_receipt(lazy_delivery)
    valid_receipt.update(bridge_evidence)
    for changes in (
            {"id": lazy_delivery["id"] + 1},
            {"target_device_uid": "other-board"},
            {"session_id": "old-session"},
            {"artifact_sha256": "0" * 64},
            {"artifact_size": lazy_delivery["artifact_size"] + 1},
            {"artifact_identity": "wrong identity"},
            {"genesis_image_sha256": "0" * 64},
            {"ok": "true"}):
        with pytest.raises(ValueError):
            acknowledge(backend, dict(valid_receipt, **changes), lazy_delivery)
    result = acknowledge(backend, valid_receipt, lazy_delivery)
    assert result["genesis_state"] == "running"
    assert result["genesis_lazy"] == "ram-verified"
    assert backend._wukong_genesis_running is not None
    assert backend._wukong_genesis_running["epoch"] == 1
    assert backend._wukong_genesis_last_lazy_receipt["command_id"] == lazy_delivery["id"]
    assert backend._wukong_genesis_last_lazy_receipt["device_uid"] == selected["device_uid"]
    assert backend._wukong_genesis_last_lazy_receipt["bridge_session"] == selected["bridge_session"]
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    invalidate_for_reset(backend, selected)
    response = client.post("/api/namespace-image/genesis-lazy", json=lazy_payload)
    assert response.status_code == 409
    assert backend._wukong_pending_cmd is None
    backend._wukong_control_auth = lambda: (False, (dict(error="forbidden"), 403))
    assert client.post("/api/namespace-image/genesis-install", json=payload).status_code == 403


def test_install_rejects_malformed_or_wrong_namespace_reviewed_lazy_packet():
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
    data = command()
    packet, digest = reviewed_packet(data)
    wrong_namespace = drx_frame(
        namespace=int(data["boot_namespace"], 16) + 1, slot=5, session=9,
        request=4, ticket=1, payload=bytes(range(256)))
    base = dict(
        genesis_approved=True, source_image_base64=data["data"],
        artifact_sha256=data["artifact_sha256"], system_slot=data["system_slot"],
        sr_slot=data["sr_slot"], namespace_base=0)
    for encoded, claimed in (
            (base64.b64encode(packet).decode(), "0" * 64),
            ("not base64!", digest),
            (base64.b64encode(wrong_namespace).decode(),
             hashlib.sha256(wrong_namespace).hexdigest())):
        response = client.post("/api/namespace-image/genesis-install", json=dict(
            base, lazy_packet_base64=encoded, lazy_packet_sha256=claimed))
        assert response.status_code == 400
        assert backend._wukong_pending_cmd is None


def test_unrelated_reset_only_invalidates_matching_genesis_lifecycle():
    selected = dict(device_uid="board-a", bridge_session="session-a")
    other = dict(device_uid="board-b", bridge_session="session-b")
    backend = SimpleNamespace(
        _wukong_genesis_ready=dict(target=selected),
        _wukong_genesis_running=dict(target=selected, epoch=7),
        _wukong_genesis_last_lazy_receipt={"command_id": 12})
    invalidate_for_reset(backend, other)
    assert backend._wukong_genesis_ready is not None
    assert backend._wukong_genesis_running is not None
    invalidate_for_reset(backend, selected)
    assert backend._wukong_genesis_ready is None
    assert backend._wukong_genesis_running is None
    # Historical receipt remains available as evidence.
    assert backend._wukong_genesis_last_lazy_receipt == {"command_id": 12}


def test_hard_fault_reply_bit_propagates_to_upload_and_control_status():
    from server.genesis_image_install import control_status

    class FaultingSerial(Serial):
        def __init__(self, state=3, epoch=1, fault_on_start=False, fault_on_query=False):
            super().__init__(state=state, epoch=epoch)
            self.fault_on_start = fault_on_start
            self.fault_on_query = fault_on_query

        def write(self, raw):
            import struct
            self.wire_writes.append(raw)
            for item in self.decoder.feed(raw):
                request_id = struct.unpack(">I", item.body[:4])[0]
                cmd = item.body[4:]
                self.writes.append(cmd)
                op = cmd[4]
                if op == 1:
                    self.epoch += 1
                    self.state = 1
                elif op == 2:
                    self.state = 3
                elif op == 3:
                    self.state = 0x84 if self.fault_on_start else 4
                elif op == 4:
                    self.state = 5
                reply_state = 0x84 if (op == 0 and self.fault_on_query) else self.state
                self.rx.extend(encode(Frame.reply(
                    request_id, op, 0, reply_state, self.epoch)))
            return len(raw)

    raw = image()
    # START reply with bit 7 set reports genesis_hard_fault=True.
    ser_start = FaultingSerial(state=3, epoch=1, fault_on_start=True)
    started = execute(command("start", raw=raw, genesis_epoch=1), ser_start)
    assert started == dict(genesis_state="running", genesis_epoch=1, genesis_hard_fault=True)

    # Re-install from a faulted RUNNING board (0x84) succeeds cleanly and clears fault.
    ser_reinstall = FaultingSerial(state=0x84, epoch=1)
    reinstalled = execute(command("install", raw=raw), ser_reinstall)
    assert reinstalled == dict(genesis_state="ready", genesis_epoch=2)

    # Lazy delivery refuses when QUERY reports latched Hard Fault (0x84).
    data = command(raw=raw)
    packet, packet_digest = reviewed_packet(data)
    lazy_cmd = dict(
        protocol=PROTOCOL, action="lazy", genesis_epoch=1,
        genesis_image_sha256=data["artifact_sha256"],
        lazy_packet_sha256=packet_digest,
        artifact_sha256=packet_digest, artifact_size=len(packet),
        artifact_identity=f"{PROTOCOL}:lazy:{packet_digest}",
        data=base64.b64encode(packet).decode("ascii"))
    ser_lazy = FaultingSerial(state=4, epoch=1, fault_on_query=True)
    with pytest.raises(ValueError, match="latched Hard Fault"):
        execute(lazy_cmd, ser_lazy)
    assert [w[4] for w in ser_lazy.writes] == [0]

    # Server acknowledge + control_status surface hard_fault without enabling legacy controls.
    selected = dict(device_uid="board-hf", bridge_session="session-hf")
    backend = SimpleNamespace(
        _wukong_control_auth=lambda: (True, None),
        _wukong_target_error=lambda d: (selected, None),
        _wukong_target_rejection=lambda err: (dict(error=err), 409),
        _wukong_command_lock=Lock(), _upload_in_flight_lock=Lock(),
        _wukong_upload_ack_lock=Lock(), _wukong_hw_entry_lock=Lock(),
        _wukong_pending_cmd=None, _wukong_cmd_id=0, _upload_in_flight=False)
    app = Flask(__name__)
    register(app, backend)
    client = app.test_client()
    payload = dict(
        genesis_approved=True, source_image_base64=data["data"],
        artifact_sha256=data["artifact_sha256"], namespace_base=0,
        system_slot=6, sr_slot=9, target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"])
    assert client.post("/api/namespace-image/genesis-install", json=payload).status_code == 200
    d1 = backend._wukong_cmd_delivery
    acknowledge(backend, correlated_receipt(d1, state="ready", lazy=None, packet_sha256=None), d1)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    assert control_status(backend, selected)["hard_fault"] is False

    assert client.post("/api/namespace-image/genesis-start", json=payload).status_code == 200
    d2 = backend._wukong_cmd_delivery
    ev = acknowledge(backend, correlated_receipt(
        d2, state="running", lazy=None, packet_sha256=None, genesis_hard_fault=True), d2)
    assert ev["genesis_hard_fault"] is True
    controls = control_status(backend, selected)
    assert controls["mode"] == "genesis"
    assert controls["state"] == "running"
    assert controls["hard_fault"] is True


def test_bridge_query_reads_all_lifecycle_states_and_hard_fault_without_mutation():
    for wire_state, expected_state, epoch, expected_hf in (
        (0, "idle", 0, False),
        (1, "loading", 2, False),
        (2, "verifying", 3, False),
        (3, "ready", 4, False),
        (4, "running", 5, False),
        (0x84, "running", 5, True),
        (5, "failed", 6, False),
    ):
        ser = Serial(state=wire_state, epoch=epoch)
        result = execute(dict(
            protocol=PROTOCOL, action="query",
            artifact_sha256="", artifact_size=0,
            artifact_identity=f"{PROTOCOL}:query"), ser)
        assert result == dict(
            genesis_state=expected_state,
            genesis_epoch=epoch,
            genesis_hard_fault=expected_hf)
        assert [w[4] for w in ser.writes] == [0]

    for bad in (
        dict(protocol=PROTOCOL, action="query", data="AAAA"),
        dict(protocol=PROTOCOL, action="query", artifact_identity=f"{PROTOCOL}:other"),
        dict(protocol=PROTOCOL, action="query", artifact_size=4),
        dict(protocol=PROTOCOL, action="query", artifact_sha256="a" * 64),
    ):
        ser = Serial(state=4, epoch=2)
        with pytest.raises(ValueError):
            execute(bad, ser)
        assert not ser.writes


def test_server_genesis_query_endpoint_and_exact_board_session_correlation():
    from server.genesis_image_install import control_status

    selected = dict(device_uid="board-q", bridge_session="session-q")
    other = dict(device_uid="board-q", bridge_session="session-other")
    auth_ok = [True]

    def target_check(data):
        if (data.get("target_device_uid") != selected["device_uid"] or
                data.get("target_session_id") != selected["bridge_session"]):
            return None, ("session_mismatch", "wrong selected board session")
        return selected, None

    backend = SimpleNamespace(
        _wukong_control_auth=lambda: (
            (True, None) if auth_ok[0] else (False, ({"ok": False, "error": "unauthorized"}, 403))),
        _wukong_target_error=target_check,
        _wukong_target_rejection=lambda err: (dict(ok=False, queued=False, error=err), 409),
        _wukong_command_lock=Lock(), _upload_in_flight_lock=Lock(),
        _wukong_upload_ack_lock=Lock(), _wukong_hw_entry_lock=Lock(),
        _wukong_pending_cmd=None, _wukong_cmd_id=0, _upload_in_flight=False,
        _wukong_upload_ack={})
    app = Flask(__name__)
    register(app, backend)
    client = app.test_client()

    target_body = dict(
        target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"])

    # Auth rejection and invalid/mutating bodies fail before queueing.
    auth_ok[0] = False
    assert client.post("/api/namespace-image/genesis-query", json=target_body).status_code == 403
    auth_ok[0] = True
    assert client.post("/api/namespace-image/genesis-query", data="not-json").status_code == 400
    assert client.post("/api/namespace-image/genesis-query", json=dict(
        target_body, source_image_base64="AAAA")).status_code == 400
    assert client.post("/api/namespace-image/genesis-query", json=dict(
        target_device_uid="board-q", target_session_id="session-other")).status_code == 409
    assert backend._wukong_pending_cmd is None

    # Install + START an image first so we can verify QUERY is read-only and
    # updates Hard Fault status when a fault latches after START.
    raw = image()
    data = command(raw=raw)
    install_body = dict(
        genesis_approved=True, source_image_base64=data["data"],
        artifact_sha256=data["artifact_sha256"], namespace_base=0,
        system_slot=6, sr_slot=9, **target_body)
    assert client.post("/api/namespace-image/genesis-install", json=install_body).status_code == 200
    d1 = backend._wukong_cmd_delivery
    acknowledge(backend, correlated_receipt(d1, state="ready", lazy=None, packet_sha256=None), d1)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    assert client.post("/api/namespace-image/genesis-start", json=install_body).status_code == 200
    d2 = backend._wukong_cmd_delivery
    acknowledge(backend, correlated_receipt(d2, state="running", lazy=None, packet_sha256=None), d2)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    assert control_status(backend, selected)["hard_fault"] is False

    # Queue explicit read-only QUERY; existing running/selected state is preserved.
    resp = client.post("/api/namespace-image/genesis-query", json=target_body)
    assert resp.status_code == 200
    body = resp.get_json()
    assert body["ok"] is True and body["queued"] is True and body["action"] == "query"
    assert body["artifact_identity"] == f"{PROTOCOL}:query"
    assert body["artifact_size"] == 0 and body["artifact_sha256"] == ""
    assert backend._wukong_genesis_running is not None
    assert backend._wukong_genesis_selected is not None
    # Concurrent query while one is in flight is rejected with 409.
    assert client.post("/api/namespace-image/genesis-query", json=target_body).status_code == 409

    dq = backend._wukong_cmd_delivery
    # Wrong board/session/id/hard-fault-in-idle receipts are rejected.
    for bad_receipt in (
        dict(id=dq["id"], ok=True, target_device_uid="wrong-board",
             session_id=dq["target_session_id"], artifact_sha256="",
             artifact_size=0, artifact_identity=f"{PROTOCOL}:query",
             genesis_state="running", genesis_epoch=1, genesis_hard_fault=False),
        dict(id=dq["id"], ok=True, target_device_uid=dq["target_device_uid"],
             session_id="wrong-session", artifact_sha256="",
             artifact_size=0, artifact_identity=f"{PROTOCOL}:query",
             genesis_state="running", genesis_epoch=1, genesis_hard_fault=False),
        dict(id=dq["id"], ok=True, target_device_uid=dq["target_device_uid"],
             session_id=dq["target_session_id"], artifact_sha256="",
             artifact_size=0, artifact_identity=f"{PROTOCOL}:query",
             genesis_state="idle", genesis_epoch=0, genesis_hard_fault=True),
    ):
        with pytest.raises(ValueError):
            acknowledge(backend, bad_receipt, dq)

    # Correlated QUERY receipt with latched Hard Fault updates control_status
    # for this exact board/session only.
    ev = acknowledge(backend, dict(
        id=dq["id"], ok=True, target_device_uid=dq["target_device_uid"],
        session_id=dq["target_session_id"], artifact_sha256="",
        artifact_size=0, artifact_identity=f"{PROTOCOL}:query",
        genesis_state="running", genesis_epoch=1, genesis_hard_fault=True), dq)
    assert ev == dict(
        genesis_action="query", genesis_state="running",
        genesis_epoch=1, genesis_hard_fault=True)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False

    controls = control_status(backend, selected)
    assert controls["mode"] == "genesis"
    assert controls["state"] == "running"
    assert controls["hard_fault"] is True
    assert controls["last_query"]["state"] == "running"
    assert controls["last_query"]["epoch"] == 1
    assert controls["last_query"]["hard_fault"] is True
    # Another session does not inherit this session's query evidence.
    other_controls = control_status(backend, other)
    assert other_controls["last_query"] is None
    assert other_controls["hard_fault"] is False

    # If the board later reports IDLE epoch 0 (e.g., power-cycled), QUERY
    # invalidates stale RUNNING admission and never fabricates READY/RUNNING.
    assert client.post("/api/namespace-image/genesis-query", json=target_body).status_code == 200
    dq2 = backend._wukong_cmd_delivery
    acknowledge(backend, dict(
        id=dq2["id"], ok=True, target_device_uid=dq2["target_device_uid"],
        session_id=dq2["target_session_id"], artifact_sha256="",
        artifact_size=0, artifact_identity=f"{PROTOCOL}:query",
        genesis_state="idle", genesis_epoch=0, genesis_hard_fault=False), dq2)
    controls2 = control_status(backend, selected)
    assert controls2["state"] == "unconfirmed"
    assert controls2["hard_fault"] is False
    assert controls2["last_query"]["state"] == "idle"
    assert controls2["last_query"]["epoch"] == 0
    assert controls2["last_query"]["hard_fault"] is False
