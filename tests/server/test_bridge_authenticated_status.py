"""End-to-end verification that restored bridge security authenticates wukong_bridge.py v34+
and reports a verified board UID in /hardware/wukong/status."""

import os
import sys
from types import SimpleNamespace

import pytest

ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import hardware.wukong_bridge as bridge
import server.app as app_module
from shared import bridge_connection_policy as policy


@pytest.fixture()
def live_auth_client(monkeypatch, tmp_path):
    """Exercise real _wukong_control_auth (TESTING=False) with an isolated pairing store."""
    assert policy.BRIDGE_SECURITY_DISABLED is False
    monkeypatch.setenv("REPORT_TOKEN", "owner-test-token-4170")
    monkeypatch.setitem(app_module.app.config, "TESTING", False)
    monkeypatch.setitem(
        app_module.app.config,
        "BRIDGE_PAIRING_STORE",
        str(tmp_path / "pairing" / "grants.sqlite"),
    )
    with app_module._wukong_bridge_lock:
        saved_bridge_info = dict(app_module._wukong_bridge_info)
        app_module._wukong_bridge_info.clear()
    with app_module._wukong_command_lock:
        saved_pending = app_module._wukong_pending_cmd
        saved_delivery = app_module._wukong_cmd_delivery
        app_module._wukong_pending_cmd = None
        app_module._wukong_cmd_delivery = None
    saved_last_poll = app_module._wukong_last_bridge_poll
    app_module._wukong_last_bridge_poll = 0.0
    try:
        with app_module.app.test_client() as client:
            yield client
    finally:
        with app_module._wukong_bridge_lock:
            app_module._wukong_bridge_info.clear()
            app_module._wukong_bridge_info.update(saved_bridge_info)
        with app_module._wukong_command_lock:
            app_module._wukong_pending_cmd = saved_pending
            app_module._wukong_cmd_delivery = saved_delivery
        app_module._wukong_last_bridge_poll = saved_last_poll


def test_wukong_bridge_v34_authenticates_and_reports_verified_uid(live_auth_client, monkeypatch):
    assert bridge.BRIDGE_VERSION >= 34
    verified_uid = "wukong-v3-verified-01"
    session_id = "bridge-session-id-4170"

    # 1. Policy endpoint advertises restored security and required known UID.
    conn_policy = live_auth_client.get("/api/bridge-connection")
    assert conn_policy.status_code == 200
    assert conn_policy.get_json() == {
        "security_disabled": False,
        "known_uid_required": True,
    }

    # 2. Unauthenticated bridge status and command polling are rejected.
    unauth_status = live_auth_client.post(
        "/hardware/wukong/bridge-status",
        json={
            "device_uid": verified_uid,
            "session_id": session_id,
            "bridge_version": bridge.BRIDGE_VERSION,
            "state": "connected",
            "event": "session_started",
        },
    )
    assert unauth_status.status_code == 401
    assert live_auth_client.get("/hardware/wukong/command").status_code == 401

    # 3. Owner creates a single-use pairing code bound to the verified board UID.
    pair_res = live_auth_client.post(
        "/api/bridge-pairing",
        json={"device_uid": verified_uid},
        headers={"Authorization": "Bearer owner-test-token-4170"},
    )
    assert pair_res.status_code == 200
    pair_code = pair_res.get_json()["code"]

    # 4. wukong_bridge._connect_pairing redeems the code against the server.
    monkeypatch.setattr(bridge.sys, "platform", "linux")

    def fake_requests_post(url, headers=None, json=None, timeout=None, allow_redirects=False):
        path = url.replace("https://ide.test", "")
        resp = live_auth_client.post(path, headers=headers or {}, json=json)
        return SimpleNamespace(status_code=resp.status_code, json=resp.get_json)

    monkeypatch.setattr(bridge.requests, "post", fake_requests_post)
    monkeypatch.delenv("REPORT_TOKEN", raising=False)
    # Re-set server authority after clearing bridge env? Both share os.environ in-process,
    # so restore server authority via a dedicated check: _connect_pairing overwrites REPORT_TOKEN
    # with the redeemed bridge-session-* token, while the server verifies against the authority
    # that signed the grant. Because server and bridge run in separate processes in production,
    # we keep the server's REPORT_TOKEN intact while capturing the bridge's redeemed token.
    monkeypatch.setenv("REPORT_TOKEN", "owner-test-token-4170")
    assert bridge._connect_pairing("https://ide.test", verified_uid, pair_code) is True
    redeemed_token = os.environ["REPORT_TOKEN"]
    assert redeemed_token.startswith("bridge-session-")
    assert bridge._bridge_auth_headers() == {"Authorization": f"Bearer {redeemed_token}"}

    # Restore server REPORT_TOKEN (in production server and bridge are separate processes).
    monkeypatch.setenv("REPORT_TOKEN", "owner-test-token-4170")
    bridge_headers = {"Authorization": f"Bearer {redeemed_token}"}

    # 5. Mismatched or unidentified UID is rejected even with a valid paired token.
    wrong_uid_res = live_auth_client.post(
        "/hardware/wukong/bridge-status",
        headers=bridge_headers,
        json={
            "device_uid": "unidentified-spoofed",
            "session_id": session_id,
            "bridge_version": bridge.BRIDGE_VERSION,
            "state": "connected",
            "event": "session_started",
        },
    )
    assert wrong_uid_res.status_code == 401

    # 6. Authenticated bridge-status and command poll with the verified UID succeed.
    ok_status = live_auth_client.post(
        "/hardware/wukong/bridge-status",
        headers=bridge_headers,
        json={
            "device_uid": verified_uid,
            "session_id": session_id,
            "bridge_version": bridge.BRIDGE_VERSION,
            "state": "connected",
            "event": "session_started",
            "protocol": "genesis-framed-v1",
        },
    )
    assert ok_status.status_code == 200

    ok_poll = live_auth_client.get(
        "/hardware/wukong/command",
        headers={
            **bridge_headers,
            "X-Wukong-Session": session_id,
            "X-Wukong-Device-UID": verified_uid,
        },
    )
    assert ok_poll.status_code == 200

    # 7. /hardware/wukong/status reports the verified board UID and bridge v34+.
    status_res = live_auth_client.get("/hardware/wukong/status")
    assert status_res.status_code == 200
    body = status_res.get_json()
    assert body["bridge_connected"] is True
    assert body["physical_target"] == {
        "device_uid": verified_uid,
        "session_id": session_id,
        "live": True,
    }
    assert not body["physical_target"]["device_uid"].startswith("unidentified-")
    assert body["bridge"]["bridge_version"] == bridge.BRIDGE_VERSION
    assert body["bridge"]["device_uid"] == verified_uid
