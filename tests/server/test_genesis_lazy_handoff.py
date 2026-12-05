"""Real HTTP handlers and bridge executor, isolated from the live server.

The serial endpoint is a deterministic protocol double, not a physical board
or evidence of target execution. Native RAM/execution has separate tests.
"""
import ast
import base64
import hashlib
from pathlib import Path
import sys
from threading import Lock
import time
from types import ModuleType
from types import SimpleNamespace

from flask import Flask, jsonify, request
import hmac
import pytest

from hardware.direct_receive_protocol import frame
from hardware.genesis_upload import execute
from hardware.test_genesis_image_commands import Serial
from scripts.prepare_minimal_lazy_image import build
from server.genesis_image_install import register


def _admit_restart_image(client, backend, selected, compact_bundle):
    from server.genesis_image_install import acknowledge
    raw, packet = compact_bundle
    body = dict(genesis_approved=True, source_image_base64=base64.b64encode(raw).decode(),
                system_slot=7, sr_slot=4,
                lazy_packet_base64=base64.b64encode(packet).decode(),
                lazy_packet_sha256=hashlib.sha256(packet).hexdigest(),
                target_device_uid=selected["device_uid"],
                target_session_id=selected["bridge_session"])
    response = client.post("/api/namespace-image/genesis-install", json=body)
    assert response.status_code == 200, response.json
    delivery = backend._wukong_cmd_delivery
    ack = dict(id=delivery["id"], ok=True,
               target_device_uid=selected["device_uid"], session_id=selected["bridge_session"],
               **{key: delivery[key] for key in ("artifact_sha256", "artifact_size", "artifact_identity")},
               genesis_state="ready", genesis_epoch=1)
    acknowledge(backend, ack, delivery)
    backend._wukong_pending_cmd = None
    backend._upload_in_flight = False
    return dict(genesis_approved=True, artifact_sha256=hashlib.sha256(raw).hexdigest(),
                target_device_uid=selected["device_uid"],
                target_session_id=selected["bridge_session"])


def test_restart_retains_exact_bytes_roles_and_lazy_packet(isolated_api, compact_bundle):
    from server.genesis_image_install import control_status, invalidate_for_reset
    client, backend, selected = isolated_api
    body = _admit_restart_image(client, backend, selected, compact_bundle)
    raw, packet = compact_bundle
    invalidate_for_reset(backend, selected)
    controls = control_status(backend, selected)
    assert controls["mode"] == "genesis" and controls["restart_available"]
    assert "raw" not in controls and "lazy_packet" not in controls
    response = client.post("/api/namespace-image/genesis-restart", json=body)
    assert response.status_code == 200, response.json
    command = backend._wukong_pending_cmd
    assert command["action"] == "install"  # START remains a separate operation.
    assert base64.b64decode(command["data"]) == raw
    assert command["system_slot"] == 7 and command["sr_slot"] == 4
    assert backend._wukong_genesis_pending["lazy_packet"] == packet
    assert backend._wukong_genesis_running is None
    assert client.post("/api/namespace-image/genesis-restart", json=body).status_code == 409


@pytest.mark.parametrize("change", [
    {"genesis_approved": False}, {"artifact_sha256": "0" * 64},
    {"target_session_id": "stale"}, {"source_image_base64": "AAAA"},
    {"sr_slot": 5}, {"lazy_packet_sha256": "0" * 64},
])
def test_restart_rejects_changed_selection_without_queueing(
        isolated_api, compact_bundle, change):
    client, backend, selected = isolated_api
    body = _admit_restart_image(client, backend, selected, compact_bundle)
    response = client.post("/api/namespace-image/genesis-restart", json=dict(body, **change))
    assert response.status_code in (400, 409)
    assert backend._wukong_pending_cmd is None
    assert not backend._upload_in_flight


def test_restart_requires_retained_image_and_does_not_infer_it_from_status(isolated_api):
    client, backend, selected = isolated_api
    response = client.post("/api/namespace-image/genesis-restart", json=dict(
        genesis_approved=True, target_device_uid=selected["device_uid"],
        target_session_id=selected["bridge_session"]))
    assert response.status_code == 400
    assert backend._wukong_pending_cmd is None


@pytest.mark.parametrize("cmd", ["s", "r", "h", "q", "b", "f", "k"])
def test_legacy_debugger_rejection_preserves_genesis_admission(
        isolated_api, compact_bundle, cmd):
    client, backend, selected = isolated_api
    body = _admit_restart_image(client, backend, selected, compact_bundle)
    saved = backend._wukong_genesis_ready
    response = client.post("/hardware/wukong/command", json=dict(body, cmd=cmd))
    assert response.status_code == 409
    assert response.json["decision"] == "genesis_control_required"
    assert backend._wukong_genesis_ready is saved
    assert backend._wukong_pending_cmd is None


def test_protocol_capabilities_are_target_scoped_and_unknown_is_not_legacy():
    from server.genesis_image_install import control_status
    target = dict(device_uid="board", bridge_session="session")
    backend = SimpleNamespace()
    bridge = dict(device_uid="board", session_id="session", bridge_version=31)
    assert control_status(backend, target, bridge)["mode"] == "unknown"
    assert control_status(backend, target, dict(bridge, protocol="genesis-framed-v1"))["mode"] == "genesis"
    assert control_status(backend, target, dict(bridge, protocol="legacy"))["mode"] == "legacy"
    assert control_status(backend, target, {}, dict(
        target_device_uid="another-board", session_id="session",
        artifact_identity="genesis-framed-v1:example"))["mode"] == "legacy"


def test_restart_full_http_bridge_flow_keeps_start_separate(isolated_api, compact_bundle):
    client, backend, selected = isolated_api
    raw, packet = compact_bundle
    body = dict(genesis_approved=True, target_device_uid=selected["device_uid"],
                target_session_id=selected["bridge_session"],
                artifact_sha256=hashlib.sha256(raw).hexdigest())
    headers = {"X-Wukong-Device-UID": selected["device_uid"],
               "X-Wukong-Session": selected["bridge_session"]}
    serial = Serial()

    def complete():
        response = client.get("/hardware/wukong/command", headers=headers)
        assert response.status_code == 200
        command = response.json
        evidence = execute(command, serial)
        ack = dict(id=command["id"], ok=True,
                   target_device_uid=selected["device_uid"],
                   session_id=selected["bridge_session"],
                   **{key: command[key] for key in (
                       "artifact_sha256", "artifact_size", "artifact_identity")},
                   **evidence)
        response = client.post("/hardware/wukong/upload-ack", json=ack)
        assert response.status_code == 200, response.json
        return command

    install = dict(body, source_image_base64=base64.b64encode(raw).decode(),
                   system_slot=7, sr_slot=4,
                   lazy_packet_base64=base64.b64encode(packet).decode(),
                   lazy_packet_sha256=hashlib.sha256(packet).hexdigest())
    assert client.post("/api/namespace-image/genesis-install", json=install).status_code == 200
    complete()
    assert client.post("/api/namespace-image/genesis-start", json=body).status_code == 200
    complete()
    assert backend._wukong_genesis_running["epoch"] == 1
    assert client.post("/api/namespace-image/genesis-restart", json=body).status_code == 200
    restarted = complete()
    assert restarted["action"] == "install"
    assert backend._wukong_genesis_ready["epoch"] == 2
    assert backend._wukong_genesis_running is None
    assert backend._wukong_genesis_ready["lazy_packet"] == packet
    assert client.post("/api/namespace-image/genesis-start", json=body).status_code == 200
    complete()
    assert backend._wukong_genesis_running["epoch"] == 2
    assert [data[4] for data in serial.writes] == [0, 1, 2, 0, 3, 0, 1, 2, 0, 3]

@pytest.fixture(scope="module")
def compact_bundle():
    raw, payload, report = build()
    assert hashlib.sha256(raw).hexdigest() == (
        "89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0")
    packet = frame(namespace=int(report["namespaceIdentity"], 16), slot=5,
                   session=9, request=4, ticket=1, payload=payload)
    return raw, packet


@pytest.fixture
def isolated_api(monkeypatch):
    backend = ModuleType("_isolated_genesis_handoff")
    monkeypatch.setitem(sys.modules, backend.__name__, backend)
    app = Flask(__name__)
    selected = dict(device_uid="fixture-board", bridge_session="fixture-session")

    def target(data):
        if (data.get("target_device_uid") != selected["device_uid"] or
                data.get("target_session_id") != selected["bridge_session"]):
            return None, "wrong selected board/session"
        return selected, None

    backend.__dict__.update(
        app=app, sys=sys, request=request, jsonify=jsonify, hmac=hmac,
        _wk_time=time, _wukong_control_auth=lambda: (True, None),
        _wukong_target_error=target,
        _wukong_target_rejection=lambda error: (jsonify(error=error), 409),
        _wukong_command_lock=Lock(), _upload_in_flight_lock=Lock(),
        _wukong_upload_ack_lock=Lock(), _wukong_hw_entry_lock=Lock(),
        _wukong_bridge_lock=Lock(), _wukong_bridge_info={},
        _wukong_pending_cmd=None, _wukong_cmd_id=0,
        _wukong_cmd_delivery=None, _upload_in_flight=False,
        _wukong_total_bridge_polls=0, _wukong_uploaded_trace_map={})
    # Execute only these actual route functions, not app initialization,
    # database services, background jobs or hardware connections.
    tree = ast.parse(Path("server/app.py").read_text())
    names = {"wukong_command_get", "wukong_upload_ack_post", "wukong_command_post"}
    functions = [node for node in tree.body
                 if isinstance(node, ast.FunctionDef) and node.name in names]
    assert len(functions) == len(names)
    exec(compile(ast.Module(body=functions, type_ignores=[]),
                 "server/app.py", "exec"), backend.__dict__)
    register(app, backend)
    return app.test_client(), backend, selected


def _interrupted_install(isolated_api, compact_bundle):
    client, backend, selected = isolated_api
    raw, _ = compact_bundle
    body = dict(genesis_approved=True, system_slot=7, sr_slot=4,
                source_image_base64=base64.b64encode(raw).decode(),
                target_device_uid=selected["device_uid"],
                target_session_id=selected["bridge_session"])
    assert client.post("/api/namespace-image/genesis-install", json=body).status_code == 200
    delivery = backend._wukong_cmd_delivery
    delivery["consumed_ts"] = time.time()
    backend._wukong_pending_cmd = None
    old_session = selected["bridge_session"]
    selected["bridge_session"] = "replacement-session"
    recovery = dict(target_device_uid=selected["device_uid"],
                    target_session_id=selected["bridge_session"],
                    previous_bridge_stopped=True,
                    interrupted_command_id=delivery["id"],
                    interrupted_session_id=old_session)
    return client, backend, selected, body, recovery


def test_clear_interrupted_tracking_is_not_a_board_command(isolated_api, compact_bundle):
    from server.genesis_image_install import control_status
    client, backend, selected, body, recovery = _interrupted_install(
        isolated_api, compact_bundle)
    assert control_status(backend, selected)["interrupted_upload"]["id"] == recovery["interrupted_command_id"]
    delivery = dict(backend._wukong_cmd_delivery)
    result = client.post("/api/namespace-image/genesis-clear-interrupted", json=recovery)
    assert result.status_code == 200, result.json
    assert result.json == dict(ok=True, cleared=True, queued=False,
                               board_outcome="unconfirmed", id=delivery["id"])
    assert backend._wukong_pending_cmd is None
    assert not backend._upload_in_flight
    assert backend._wukong_genesis_pending is None
    assert backend._wukong_genesis_ready is None
    assert backend._wukong_genesis_running is None
    assert backend._wukong_cmd_delivery["write_ok"] is None
    assert backend._wukong_cmd_delivery["tracking_abandoned"]
    assert control_status(backend, selected)["interrupted_upload"] is None
    # A late receipt from the old session must not restore READY.
    old_ack = dict(id=delivery["id"], ok=True, genesis_state="ready",
                   genesis_epoch=1, session_id=recovery["interrupted_session_id"],
                   **{k: delivery[k] for k in (
                       "target_device_uid", "artifact_sha256", "artifact_size", "artifact_identity")})
    assert client.post("/hardware/wukong/upload-ack", json=old_ack).status_code == 409
    assert backend._wukong_genesis_ready is None
    assert client.post("/api/namespace-image/genesis-start", json=recovery).status_code == 400
    assert client.post("/api/namespace-image/genesis-clear-interrupted", json=recovery).status_code == 409
    body["target_session_id"] = selected["bridge_session"]
    assert client.post("/api/namespace-image/genesis-install", json=body).status_code == 200
    assert backend._wukong_pending_cmd["action"] == "install"


@pytest.mark.parametrize("change", [
    "same-session", "queued-command", "legacy", "not-in-flight", "completed",
    "wrong-id", "wrong-old-session", "wrong-target", "no-confirmation", "auth",
])
def test_clear_interrupted_refuses_active_or_changed_operations(
        isolated_api, compact_bundle, change):
    client, backend, selected, _, recovery = _interrupted_install(
        isolated_api, compact_bundle)
    if change == "same-session":
        backend._wukong_cmd_delivery["target_session_id"] = selected["bridge_session"]
    elif change == "queued-command":
        backend._wukong_pending_cmd = {"id": 99, "cmd": "u"}
    elif change == "legacy":
        backend._wukong_cmd_delivery["protocol"] = "legacy"
    elif change == "not-in-flight":
        backend._upload_in_flight = False
    elif change == "completed":
        backend._wukong_cmd_delivery["write_ok"] = True
    elif change == "wrong-id":
        recovery["interrupted_command_id"] += 1
    elif change == "wrong-old-session":
        recovery["interrupted_session_id"] = "not-the-old-session"
    elif change == "wrong-target":
        recovery["target_device_uid"] = "another-board"
    elif change == "no-confirmation":
        recovery["previous_bridge_stopped"] = False
    elif change == "auth":
        backend._wukong_control_auth = lambda: (False, (jsonify(ok=False), 403))
    pending = backend._wukong_pending_cmd
    busy = backend._upload_in_flight
    delivery = dict(backend._wukong_cmd_delivery)
    response = client.post("/api/namespace-image/genesis-clear-interrupted", json=recovery)
    assert response.status_code in (400, 403, 409)
    assert backend._wukong_pending_cmd == pending
    assert backend._upload_in_flight == busy
    assert backend._wukong_cmd_delivery == delivery


@pytest.mark.parametrize("review_packet", [True, False])
@pytest.mark.parametrize("outcome", ["success", "bridge-failed"])
def test_exact_compact_image_install_start_lazy_receipt_http_flow(
        compact_bundle, isolated_api, review_packet, outcome):
    raw, packet = compact_bundle
    client, backend, selected = isolated_api
    image_digest = hashlib.sha256(raw).hexdigest()
    packet_digest = hashlib.sha256(packet).hexdigest()
    target = dict(target_device_uid=selected["device_uid"],
                  target_session_id=selected["bridge_session"])
    headers = {"X-Wukong-Device-UID": selected["device_uid"],
               "X-Wukong-Session": selected["bridge_session"]}
    serial = Serial()

    def consume_and_execute():
        assert client.get("/hardware/wukong/command", headers=dict(
            headers, **{"X-Wukong-Session": "wrong-session"})).status_code == 409
        response = client.get("/hardware/wukong/command", headers=headers)
        assert response.status_code == 200
        command = response.get_json()
        evidence = execute(command, serial)
        ack = dict(
            id=command["id"], ok=True,
            target_device_uid=selected["device_uid"],
            session_id=selected["bridge_session"],
            **{key: command[key] for key in (
                "artifact_sha256", "artifact_size", "artifact_identity")},
            **evidence)
        return command, ack

    install = dict(
        genesis_approved=True, source_image_base64=base64.b64encode(raw).decode(),
        artifact_sha256=image_digest, namespace_base=0,
        system_slot=7, sr_slot=4, **target)
    if review_packet:
        install.update(lazy_packet_base64=base64.b64encode(packet).decode(),
                       lazy_packet_sha256=packet_digest)
    lazy = dict(
        genesis_approved=True, native_receiver_armed=True,
        genesis_epoch=1, image_sha256=image_digest,
        lazy_packet_sha256=packet_digest, **target)
    assert client.post("/api/namespace-image/genesis-lazy", json=lazy).status_code == 409
    assert client.post("/api/namespace-image/genesis-install", json=install).status_code == 200
    _, ack = consume_and_execute()
    assert client.post("/hardware/wukong/upload-ack", json=ack).status_code == 200
    assert backend._wukong_genesis_ready["epoch"] == 1
    assert backend._wukong_genesis_running is None
    assert client.post("/api/namespace-image/genesis-lazy", json=lazy).status_code == 409
    assert client.post("/api/namespace-image/genesis-start", json=install).status_code == 200
    _, ack = consume_and_execute()
    assert client.post("/hardware/wukong/upload-ack", json=ack).status_code == 200
    assert backend._wukong_genesis_running["epoch"] == 1
    if not review_packet:
        assert client.post("/api/namespace-image/genesis-lazy", json=lazy).status_code == 409
        assert backend._wukong_pending_cmd is None
        return
    assert client.post("/api/namespace-image/genesis-lazy", json=lazy).status_code == 200
    command, ack = consume_and_execute()
    assert command["action"] == "lazy"
    assert command["genesis_image_sha256"] == image_digest
    assert base64.b64decode(command["data"]) == packet
    assert [command_bytes[4] for command_bytes in serial.writes] == [0, 1, 2, 0, 3, 0, 5]
    if outcome == "bridge-failed":
        failed = {key: value for key, value in ack.items() if not key.startswith("genesis_")}
        failed.update(ok=False, error="Direct delivery failed")
        assert client.post("/hardware/wukong/upload-ack", json=failed).status_code == 200
        assert backend._wukong_genesis_running is None
        assert backend._wukong_genesis_last_lazy_receipt["ram_verified"] is False
        assert not backend._upload_in_flight
        assert client.post("/api/namespace-image/genesis-lazy", json=lazy).status_code == 409
        return
    for malformed in ([], ["not", "an", "object"], "invalid", True, None):
        response = client.post("/hardware/wukong/upload-ack", json=malformed)
        assert response.status_code == 400
        assert backend._upload_in_flight
    for field, value in (
            ("id", ack["id"] + 1), ("session_id", "old-session"),
            ("target_device_uid", "wrong-board"), ("genesis_epoch", 2),
            ("genesis_lazy", None), ("genesis_packet_sha256", "0" * 64),
            ("genesis_image_sha256", "0" * 64), ("ok", "true")):
        response = client.post("/hardware/wukong/upload-ack", json=dict(ack, **{field: value}))
        assert response.status_code == 409
        assert backend._upload_in_flight
        assert backend._wukong_genesis_pending is not None
    assert client.post("/hardware/wukong/upload-ack", json=ack).status_code == 200
    assert backend._wukong_genesis_running["epoch"] == 1
    assert backend._wukong_genesis_pending is None
    assert not backend._upload_in_flight
    assert backend._wukong_upload_ack["genesis_image_sha256"] == image_digest
    assert backend._wukong_upload_ack["genesis_packet_sha256"] == packet_digest
    receipt = backend._wukong_genesis_last_lazy_receipt
    assert receipt["command_id"] == command["id"]
    assert receipt["bridge_session"] == selected["bridge_session"]
    assert receipt["device_uid"] == selected["device_uid"]
    assert receipt["ram_verified"] is True
    assert receipt["action"] == "lazy"
    assert receipt["arming_confirmation"] == "operator-attestation"
    assert client.post("/hardware/wukong/upload-ack", json=ack).status_code == 409
    assert backend._wukong_genesis_last_lazy_receipt == receipt


@pytest.mark.parametrize("drop_image_proof", [False, True])
def test_real_bridge_handler_checks_host_receipt(
        compact_bundle, isolated_api, monkeypatch, drop_image_proof):
    """Actual bridge HTTP submission, not a manually constructed acknowledgement."""
    from hardware import genesis_upload, wukong_bridge as bridge
    from hardware.genesis_ack import UploadAcknowledgementError

    raw, packet = compact_bundle
    client, backend, selected = isolated_api
    image_digest = hashlib.sha256(raw).hexdigest()
    packet_digest = hashlib.sha256(packet).hexdigest()
    target = dict(target_device_uid=selected["device_uid"],
                  target_session_id=selected["bridge_session"])
    headers = {"X-Wukong-Device-UID": selected["device_uid"],
               "X-Wukong-Session": selected["bridge_session"]}
    serial, submitted = Serial(), []
    real_execute = genesis_upload.execute

    def execute_with_optional_missing_proof(command, serial):
        evidence = real_execute(command, serial)
        if drop_image_proof and command["action"] == "lazy":
            del evidence["genesis_image_sha256"]
        return evidence

    def post_to_isolated_host(url, *, json, **kwargs):
        assert url == "https://offline.invalid/hardware/wukong/upload-ack"
        submitted.append(dict(json))
        response = client.post("/hardware/wukong/upload-ack", json=json)
        return SimpleNamespace(status_code=response.status_code, json=response.get_json)

    monkeypatch.setattr(genesis_upload, "execute", execute_with_optional_missing_proof)
    monkeypatch.setattr(bridge.requests, "post", post_to_isolated_host)
    monkeypatch.setattr(bridge, "_bridge_auth_headers", lambda: {})
    for key in ("_uploaded_trace_rows", "_uploaded_trace_digest"):
        monkeypatch.setattr(bridge, key, getattr(bridge, key))

    def consume_with_real_bridge():
        response = client.get("/hardware/wukong/command", headers=headers)
        assert response.status_code == 200
        return bridge._handle_upload(
            response.get_json(), serial, "https://offline.invalid", True,
            selected["bridge_session"], selected["device_uid"])

    install = dict(
        genesis_approved=True, source_image_base64=base64.b64encode(raw).decode(),
        artifact_sha256=image_digest, namespace_base=0, system_slot=7, sr_slot=4,
        lazy_packet_base64=base64.b64encode(packet).decode(),
        lazy_packet_sha256=packet_digest, **target)
    assert client.post("/api/namespace-image/genesis-install", json=install).status_code == 200
    assert consume_with_real_bridge() == bytearray()
    assert client.post("/api/namespace-image/genesis-start", json=install).status_code == 200
    assert consume_with_real_bridge() == bytearray()
    assert client.post("/api/namespace-image/genesis-lazy", json=dict(
        genesis_approved=True, native_receiver_armed=True, genesis_epoch=1,
        image_sha256=image_digest, lazy_packet_sha256=packet_digest, **target)).status_code == 200
    if drop_image_proof:
        pending = backend._wukong_genesis_pending
        with pytest.raises(UploadAcknowledgementError) as caught:
            consume_with_real_bridge()
        assert caught.value.diagnostic["httpStatus"] == 409
        assert caught.value.diagnostic["serverReason"] == "lazy_verification_mismatch"
        assert caught.value.diagnostic["submittedProofChecks"]["genesis_image_sha256"] == {
            "present": False, "matches": False}
        assert backend._wukong_genesis_pending is pending
        assert backend._upload_in_flight
        assert backend._wukong_cmd_delivery["write_ok"] is None
    else:
        assert consume_with_real_bridge() == bytearray()
        assert not backend._upload_in_flight
        assert backend._wukong_genesis_last_lazy_receipt["ram_verified"] is True
    assert len(submitted) == 3 and all(item["ok"] is True for item in submitted)
    assert [item[4] for item in serial.writes] == [0, 1, 2, 0, 3, 0, 5]
