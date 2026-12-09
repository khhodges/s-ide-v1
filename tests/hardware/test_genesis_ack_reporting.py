"""No-network tests of the real bridge upload and HTTP receipt boundary."""
import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from hardware import genesis_upload
from hardware import wukong_bridge as bridge
from hardware.genesis_ack import UploadAcknowledgementError


@pytest.fixture
def upload(monkeypatch):
    command = dict(protocol="genesis-framed-v1", action="lazy", id=42,
                   genesis_epoch=4, artifact_sha256="a" * 64,
                   genesis_image_sha256="b" * 64, lazy_packet_sha256="a" * 64,
                   data="PRIVATE BINARY", artifact_size=304,
                   artifact_identity="genesis-framed-v1:lazy:" + "a" * 64)
    evidence = dict(genesis_state="running", genesis_epoch=4,
                    genesis_lazy="ram-verified",
                    genesis_packet_sha256="a" * 64,
                    genesis_image_sha256="b" * 64)
    operations = []
    posts = []

    def execute(data, serial):
        operations.append(data)
        return dict(evidence)

    monkeypatch.setattr(genesis_upload, "execute", execute)
    monkeypatch.setattr(bridge, "_bridge_auth_headers",
                        lambda: {"Authorization": "Bearer PRIVATE TOKEN"})
    for key in ("_uploaded_trace_rows", "_uploaded_trace_digest"):
        monkeypatch.setattr(bridge, key, getattr(bridge, key))

    def run(status=200, body=None, *, malformed=False, error=None):
        if body is None:
            body = {"ok": True, "accepted": True, "id": 42}

        def post(url, **kwargs):
            posts.append(kwargs)
            if error:
                raise error

            def decode():
                if malformed:
                    raise ValueError("PRIVATE RESPONSE")
                return body
            return SimpleNamespace(status_code=status, json=decode)

        monkeypatch.setattr(bridge.requests, "post", post)
        return bridge._handle_upload(command, object(), "https://offline.invalid",
                                     True, "fixture-session", "fixture-board")
    return run, command, evidence, operations, posts


def test_exact_host_acceptance_is_required_and_proof_preserved(upload):
    run, command, evidence, operations, posts = upload
    assert run() == bytearray()
    assert operations == [command]
    assert len(posts) == 1
    payload = posts[0]["json"]
    assert {key: payload[key] for key in evidence} == evidence
    assert payload["id"] == 42 and payload["session_id"] == "fixture-session"
    assert posts[0]["timeout"] == 2 and posts[0]["verify"] is True


@pytest.mark.parametrize("status", [401, 409, 500, 503])
def test_rejected_http_is_reported_once_without_rewriting_evidence(upload, status):
    run, _, _, operations, posts = upload
    with pytest.raises(UploadAcknowledgementError) as caught:
        run(status, {"error": "Lazy receipt does not confirm matching RUNNING epoch and packet RAM verification"})
    diagnostic = caught.value.diagnostic
    assert diagnostic["httpStatus"] == status
    assert diagnostic["reason"] == "http_rejected"
    assert diagnostic["serverReason"] == "lazy_verification_mismatch"
    assert diagnostic["commandId"] == 42 and diagnostic["epoch"] == 4
    assert all(check["matches"] for check in diagnostic["submittedProofChecks"].values())
    assert len(operations) == len(posts) == 1
    assert posts[0]["json"]["ok"] is True


@pytest.mark.parametrize("body", [
    {}, [], "invalid", {"ok": True}, {"ok": False, "accepted": False},
    {"ok": True, "accepted": "true", "id": 42},
    {"ok": True, "accepted": True, "id": 43},
    {"ok": True, "accepted": True, "id": True},
    {"ok": True, "accepted": True, "id": "42"},
])
def test_success_status_without_matching_accepted_receipt_fails(upload, body):
    run, _, _, operations, posts = upload
    with pytest.raises(UploadAcknowledgementError):
        run(200, body)
    assert len(operations) == len(posts) == 1


def test_malformed_json_is_not_acceptance(upload):
    with pytest.raises(UploadAcknowledgementError, match="receipt_not_accepted"):
        upload[0](malformed=True)


def test_query_action_ack_accepts_epoch_zero_and_reports_action(monkeypatch):
    from hardware.genesis_ack import post_once

    command = dict(
        protocol="genesis-framed-v1", action="query", id=7,
        artifact_sha256="", artifact_size=0,
        artifact_identity="genesis-framed-v1:query")
    payload = dict(
        ok=True, error="", id=7, target_device_uid="board",
        session_id="sess", artifact_sha256="", artifact_size=0,
        artifact_identity="genesis-framed-v1:query",
        genesis_state="idle", genesis_epoch=0, genesis_hard_fault=False)
    posts = []

    def fake_post(url, **kwargs):
        posts.append(kwargs)
        return SimpleNamespace(
            status_code=200, json=lambda: {"ok": True, "accepted": True, "id": 7})

    res = post_once(
        command, payload, "https://offline.invalid/hardware/wukong/upload-ack",
        post=fake_post, headers={}, verify=True)
    assert res == {"ok": True, "accepted": True, "id": 7}
    assert len(posts) == 1

    with pytest.raises(UploadAcknowledgementError) as caught:
        post_once(
            command, payload, "https://offline.invalid/hardware/wukong/upload-ack",
            post=lambda url, **kw: SimpleNamespace(
                status_code=409, json=lambda: {"error": "Genesis acknowledgement command, board, session, or packet identity mismatch"}),
            headers={}, verify=True)
    assert caught.value.diagnostic["action"] == "query"
    assert caught.value.diagnostic["submittedProofChecks"]["genesis_state"]["matches"] is True
    assert caught.value.diagnostic["submittedProofChecks"]["genesis_epoch"]["matches"] is True


@pytest.mark.parametrize("field", [
    "genesis_state", "genesis_epoch", "genesis_lazy",
    "genesis_packet_sha256", "genesis_image_sha256",
])
def test_missing_proof_field_is_identified_without_dumping_payload(upload, field):
    run, _, evidence, _, posts = upload
    del evidence[field]
    with pytest.raises(UploadAcknowledgementError) as caught:
        run(409)
    assert caught.value.diagnostic["submittedProofChecks"][field] == {
        "present": False, "matches": False}
    assert posts[0]["json"]["ok"] is True


@pytest.mark.parametrize("error_body", [
    {"error": "PRIVATE RESPONSE", "decision": "PRIVATE RESPONSE"},
    {"error": ["PRIVATE RESPONSE"], "decision": {"secret": "PRIVATE RESPONSE"}},
])
def test_arbitrary_server_data_and_credentials_are_not_logged(upload, error_body):
    run, command, _, _, _ = upload
    command["genesis_image_sha256"] = "PRIVATE COMMAND"
    with pytest.raises(UploadAcknowledgementError) as caught:
        run(409, error_body)
    assert "PRIVATE" not in str(caught.value)
    assert "offline.invalid" not in str(caught.value)
    assert caught.value.diagnostic["imageSha256"] is None


def test_connection_timeout_remains_indeterminate_and_never_retries(upload):
    run, _, _, operations, posts = upload
    with pytest.raises(UploadAcknowledgementError) as caught:
        run(error=TimeoutError("PRIVATE TOKEN https://private.invalid"))
    assert caught.value.diagnostic["reason"] == "request_failed"
    assert "PRIVATE" not in str(caught.value)
    assert len(operations) == len(posts) == 1


def test_outer_upload_handler_does_not_send_a_false_failure_ack(capsys):
    """Execute the actual caller try/except, not just the HTTP helper."""
    tree = ast.parse(Path("hardware/wukong_bridge.py").read_text())
    matches = [
        node for node in ast.walk(tree) if isinstance(node, ast.Try)
        and any(isinstance(h.type, ast.Name) and h.type.id == "UploadAcknowledgementError"
                for h in node.handlers)
    ]
    assert len(matches) == 1
    attempted_posts = []

    def rejected(*args):
        raise UploadAcknowledgementError({"reason": "http_rejected", "commandId": 42})

    scope = dict(
        UploadAcknowledgementError=UploadAcknowledgementError,
        _handle_upload=rejected, data={}, ser=object(), ide_base="https://offline.invalid",
        verify_tls=True, session_id="fixture-session", device_uid="fixture-board",
        requests=SimpleNamespace(post=lambda *a, **k: attempted_posts.append(k)),
        _upload_ack_payload=lambda *a: {}, _bridge_auth_headers=lambda: {})
    exec(compile(ast.Module(body=matches, type_ignores=[]), "<real-upload-caller>", "exec"), scope)
    assert attempted_posts == []
    output = capsys.readouterr().out
    assert "HOST ACK UNCONFIRMED" in output and '"commandId": 42' in output


@pytest.mark.parametrize("status", [200, 409])
def test_failed_execution_uses_the_same_checked_response_path(upload, monkeypatch, status):
    run, _, _, _, posts = upload

    def failed(*args):
        raise ValueError("modeled operation failure")
    monkeypatch.setattr(genesis_upload, "execute", failed)
    if status == 200:
        assert run() == bytearray()
    else:
        with pytest.raises(UploadAcknowledgementError):
            run(status)
    assert len(posts) == 1 and posts[0]["json"]["ok"] is False
