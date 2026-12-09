"""Validate one host acknowledgement response without retrying physical work.

Diagnostics deliberately exclude raw responses, credentials, URLs and binary
payloads. A rejected or indeterminate HTTP receipt is not a failed board write.
"""
import json
import re


class UploadAcknowledgementError(RuntimeError):
    def __init__(self, diagnostic):
        self.diagnostic = diagnostic
        super().__init__(json.dumps(diagnostic, sort_keys=True))


def _digest(value):
    return value if isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) else None


def _diagnostic(command, payload):
    action = command.get("action")
    epoch = command.get("genesis_epoch")
    checks = {}
    if payload.get("ok") is True:
        if action in ("query", "inspect"):
            expected = {}
            actual_state = payload.get("genesis_state")
            checks["genesis_state"] = {
                "present": "genesis_state" in payload,
                "matches": actual_state in (
                    "idle", "loading", "verifying", "ready", "running", "failed"),
            }
            if action == "inspect":
                checks["genesis_live_header"] = {
                    "present": "genesis_live_header" in payload,
                    "matches": isinstance(payload.get("genesis_live_header"), dict),
                }
        else:
            expected = {"genesis_state": "ready" if action == "install" else "running"}
            if action == "lazy":
                expected.update(
                    genesis_lazy="ram-verified",
                    genesis_packet_sha256=command.get("lazy_packet_sha256"),
                    genesis_image_sha256=command.get("genesis_image_sha256"))
            checks = {
                key: {"present": key in payload, "matches": payload.get(key) == value}
                for key, value in expected.items()
            }
        actual_epoch = payload.get("genesis_epoch")
        checks["genesis_epoch"] = {
            "present": "genesis_epoch" in payload,
            "matches": (type(actual_epoch) is int and 0 <= actual_epoch < 2**32
                        if action in ("query", "inspect") else
                        type(actual_epoch) is int and 0 < actual_epoch < 2**32
                        and (action == "install" or actual_epoch == epoch)),
        }
    return {
        "event": "genesis_host_ack_unconfirmed",
        "commandId": command.get("id") if type(command.get("id")) is int else None,
        "action": action if action in ("install", "start", "lazy", "query", "inspect") else "unknown",
        "epoch": epoch if type(epoch) is int else None,
        "artifactSha256": _digest(command.get("artifact_sha256")),
        "imageSha256": _digest(command.get("genesis_image_sha256")),
        "submittedProofChecks": checks,
    }


def post_once(command, payload, url, *, post, headers, verify):
    """Require an exact accepted host response; never retry or replace evidence."""
    diagnostic = _diagnostic(command, payload)
    try:
        response = post(url, json=payload, headers=headers, timeout=2, verify=verify)
    except Exception as exc:
        diagnostic.update(reason="request_failed", exceptionType=type(exc).__name__)
        # Do not serialize exception messages: they can contain URLs or headers.
        raise UploadAcknowledgementError(diagnostic) from None
    status = response.status_code
    diagnostic["httpStatus"] = status if type(status) is int else None
    try:
        body = response.json()
    except (ValueError, TypeError):
        body = None
    if not isinstance(body, dict):
        body = {}
    # Only named, fixed server reasons are safe to expose. Never echo an
    # arbitrary response body or server-supplied text into bridge logs.
    reasons = {
        "Lazy receipt does not confirm matching RUNNING epoch and packet RAM verification":
            "lazy_verification_mismatch",
        "Genesis acknowledgement lacks matching FPGA lifecycle evidence":
            "lifecycle_evidence_mismatch",
        "Genesis inspect acknowledgement lacks matching FPGA header evidence":
            "inspect_header_evidence_mismatch",
        "Genesis acknowledgement command, board, session, or packet identity mismatch":
            "genesis_identity_mismatch",
        "Genesis acknowledgement does not match the pending operation":
            "pending_operation_mismatch",
        "START acknowledgement does not match the READY image epoch":
            "ready_epoch_mismatch",
    }
    if isinstance(body.get("error"), str) and body["error"] in reasons:
        diagnostic["serverReason"] = reasons[body["error"]]
    if isinstance(body.get("decision"), str) and body["decision"] in (
            "upload_correlation_missing", "upload_correlation_mismatch"):
        diagnostic["serverDecision"] = body["decision"]
    if type(status) is not int or not 200 <= status < 300:
        diagnostic["reason"] = "http_rejected"
    elif body.get("ok") is not True or body.get("accepted") is not True:
        diagnostic["reason"] = "receipt_not_accepted"
    elif type(body.get("id")) is not int or body["id"] != command.get("id"):
        diagnostic["reason"] = "receipt_command_mismatch"
    else:
        return body
    raise UploadAcknowledgementError(diagnostic)
