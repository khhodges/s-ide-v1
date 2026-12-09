"""Owner-approved open connection mode. No real UART, IDE or credentials."""
import ast
import subprocess
import sys
from pathlib import Path

import pytest
from flask import Flask, jsonify, request

from hardware import wukong_bridge as bridge
from server.bridge_download import bridge_download
from shared import bridge_connection_policy as policy


def test_only_bridge_routes_are_open(monkeypatch):
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", True)
    for path in policy._OPEN_POST_PATHS:
        assert policy.open_bridge_request(path, "POST")
        assert not policy.open_bridge_request(path, "DELETE")
    assert policy.open_bridge_request("/hardware/wukong/command", "GET")
    for path in ("/api/lumps/save", "/api/bridge-pairing",
                 "/api/build-approvals", "/hardware/wukong/build"):
        assert not policy.open_bridge_request(path, "POST")
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", False)
    assert not policy.open_bridge_request("/hardware/wukong/command", "GET")


def test_server_auth_bypass_is_not_testing_or_token_dependent(monkeypatch):
    # Extract the actual server helpers without initializing live server state.
    import os
    tree = ast.parse(Path("server/app.py").read_text())
    helpers = [n for n in tree.body if isinstance(n, ast.FunctionDef) and
               n.name in {"_wukong_control_auth", "_optional_report_token_check"}]
    app = Flask(__name__)
    namespace = dict(app=app, os=os, request=request, jsonify=jsonify)
    exec(compile(ast.Module(body=helpers, type_ignores=[]), "<server auth>", "exec"), namespace)
    monkeypatch.setenv("REPORT_TOKEN", "test-only-not-a-real-credential")
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", True)
    with app.test_request_context("/hardware/wukong/bridge-status", method="POST"):
        assert namespace["_wukong_control_auth"]() == (True, None)
        # The unrelated IDE token gate has NOT been turned off.
        assert namespace["_optional_report_token_check"]()[0] is False
    with app.test_request_context("/api/lumps/save", method="POST"):
        assert namespace["_wukong_control_auth"]()[0] is False
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", False)
    with app.test_request_context("/hardware/wukong/bridge-status", method="POST"):
        assert namespace["_wukong_control_auth"]()[0] is False


def test_connection_ui_can_read_policy_without_authorization(monkeypatch):
    from server.bridge_pairing import register
    app = Flask(__name__)
    register(app, lambda: (False, ({"error": "Unauthorized"}, 401)))
    # Default policy has bridge security restored.
    result = app.test_client().get("/api/bridge-connection")
    assert result.status_code == 200
    assert result.json == {"security_disabled": False, "known_uid_required": True}
    assert result.headers["Cache-Control"] == "no-store"
    # Temporary open-bridge override still surfaces through the same endpoint.
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", True)
    open_result = app.test_client().get("/api/bridge-connection")
    assert open_result.status_code == 200
    assert open_result.json == {"security_disabled": True, "known_uid_required": False}
    assert open_result.headers["Cache-Control"] == "no-store"


def test_skip_completion_is_sent_without_a_token_in_open_mode(monkeypatch):
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", True)
    monkeypatch.delenv("REPORT_TOKEN", raising=False)
    calls = []

    class Response:
        status_code = 200

        def json(self):
            return {"accepted": True, "decision": "skip_completed"}

    def post(url, **kwargs):
        calls.append((url, kwargs))
        return Response()

    monkeypatch.setattr(bridge.requests, "post", post)
    assert bridge._post_skip_fault_completion(
        "http://test.invalid", {"seq": 1}, True, max_attempts=1)["accepted"]
    assert calls[0][1]["headers"] == {}


@pytest.mark.parametrize("ide", ["http://test.invalid", "https://test.invalid"])
def test_windows_no_pairing_no_known_uid(monkeypatch, capsys, ide):
    monkeypatch.setattr(policy, "BRIDGE_SECURITY_DISABLED", True)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.delenv("WUKONG_DEVICE_UID", raising=False)
    monkeypatch.setattr(sys, "argv", [
        "wukong_bridge.py", "--port", "COM4", "--protocol", "ucv4", "--ide", ide])

    def forbidden(*args, **kwargs):
        pytest.fail("Open bridge startup must not request pairing or credentials")

    monkeypatch.setattr(bridge, "_connect_pairing", forbidden)
    monkeypatch.setattr(bridge, "_windows_protect", forbidden)
    monkeypatch.setattr(bridge, "_available_serial_ports", lambda: ["COM4"])
    labels = []
    original_notice = bridge.device_identity_notice
    monkeypatch.setattr(bridge, "device_identity_notice",
                        lambda uid: labels.append(uid) or original_notice(uid))

    class BeforeSerial(Exception):
        pass

    def stop_before_hardware(*args):
        assert args == ("COM4", 57600, "ucv4")
        raise BeforeSerial()

    monkeypatch.setattr(bridge, "open_bridge_serial", stop_before_hardware)
    for _ in range(2):
        with pytest.raises(BeforeSerial):
            bridge.main()
    assert labels[0] != labels[1]
    assert all(label.startswith("unidentified-") for label in labels)
    output = capsys.readouterr().out
    assert "TEMPORARY OPEN BRIDGE TEST" in output
    assert "not a verified board identity" in output
    assert bridge._bridge_auth_headers() == {}


def test_wrong_bridge_cannot_consume_another_bridges_command():
    command = dict(target_device_uid="unidentified-one", target_session_id="session-one")
    assert bridge._command_target_matches(command, "unidentified-one", "session-one")
    assert not bridge._command_target_matches(command, "unidentified-two", "session-two")
    assert not bridge._command_target_matches(command, "unidentified-one", "session-two")


def test_standalone_download_has_restored_security_policy_without_repo(tmp_path):
    root = Path(__file__).resolve().parents[2]
    script = tmp_path / "wukong_bridge.py"
    script.write_bytes(bridge_download(root))
    program = (
        "import os, runpy, sys; "
        "os.environ['REPORT_TOKEN'] = 'bridge-session-standalone-test'; "
        "bridge = runpy.run_path(sys.argv[1]); "
        "assert bridge['bridge_connection_policy'].BRIDGE_SECURITY_DISABLED is False; "
        "assert bridge['BRIDGE_VERSION'] >= 34; "
        "assert bridge['_bridge_auth_headers']() == {'Authorization': 'Bearer bridge-session-standalone-test'}"
    )
    result = subprocess.run([sys.executable, "-I", "-c", program, str(script)],
                            cwd=tmp_path, text=True, capture_output=True, timeout=20)
    assert result.returncode == 0, result.stderr
    assert b"BRIDGE_SECURITY_DISABLED = False" in script.read_bytes()
