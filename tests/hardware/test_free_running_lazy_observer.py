"""Pure observer state-machine tests; no network, serial or board operations."""
import base64
import hashlib
import json
from types import SimpleNamespace

import pytest

from scripts.watch_free_running_lazy import Trial

TAG = "0102030405060708"


def line(stage):
    return f"FR1|{TAG}|{stage}\n"


def armed_trial():
    trial = Trial(TAG)
    trial.feed(line("REQUEST|slot=5") + line("ARMED"))
    return trial


def test_delivery_waits_for_other_user_and_can_only_be_attempted_once():
    trial = armed_trial()
    for _ in range(2):
        trial.feed(line("WORKER"))
        assert not trial.ready
    trial.feed(line("WORKER"))
    assert trial.ready
    trial.mark_attempt()
    assert not trial.ready
    with pytest.raises(ValueError, match="no retries"):
        trial.mark_attempt()


def test_fragmented_records_and_repeated_post_load_progress():
    trial = Trial(TAG)
    text = line("REQUEST|slot=5") + line("ARMED") + line("WORKER") * 3
    for character in text:
        trial.feed(character)
    trial.mark_attempt()
    trial.feed(line("RELEASED"))
    for _ in range(2):
        trial.feed(line("CALL_RETURNED") + line("WORKER"))
        assert not trial.complete
    trial.feed(line("CALL_RETURNED") + line("WORKER"))
    assert trial.complete
    assert trial.wait_workers == trial.after_workers == trial.returns == 3


@pytest.mark.parametrize("stage", ["CALL_RETURNED", "RELEASED", "ARMED"])
def test_premature_native_stages_are_not_success(stage):
    with pytest.raises(ValueError):
        Trial(TAG).feed(line(stage))


def test_duplicate_request_and_wrong_run_are_not_completion():
    trial = armed_trial()
    with pytest.raises(ValueError, match="Duplicate"):
        trial.feed(line("REQUEST|slot=5"))
    trial = Trial(TAG)
    trial.feed("FR1|ffffffffffffffff|REQUEST|slot=5\n")
    trial.feed(line("WORKER") * 5)
    assert not trial.ready


def test_observer_stops_on_unbounded_partial_line():
    with pytest.raises(ValueError, match="bound"):
        Trial(TAG).feed("x" * 8193)


def test_cli_delivers_once_and_keeps_matching_receipt(tmp_path, monkeypatch):
    _run_cli(tmp_path, monkeypatch)


def test_cli_records_uncertain_delivery_without_retry(tmp_path, monkeypatch):
    _run_cli(tmp_path, monkeypatch, fail_post=True)


def _run_cli(tmp_path, monkeypatch, *, fail_post=False):
    """Mock HTTPS entirely; exercise the actual one-shot command boundary."""
    import requests
    import sys
    from scripts import watch_free_running_lazy as watcher

    image, packet = b"fixture-image", b"fixture-packet"
    image_hash, packet_hash = (hashlib.sha256(x).hexdigest() for x in (image, packet))
    candidate = dict(runTag=TAG, artifactSha256=image_hash, lazyPacketSha256=packet_hash)
    bundle = dict(
        name="test", source_image_base64=base64.b64encode(image).decode(),
        artifact_sha256=image_hash, lazy_packet_base64=base64.b64encode(packet).decode(),
        lazy_packet_sha256=packet_hash, namespace_base=0, system_slot=7, sr_slot=4)
    candidate_path, bundle_path, evidence = [tmp_path / x for x in ("candidate.json", "bundle.json", "evidence.json")]
    candidate_path.write_text(json.dumps(candidate))
    bundle_path.write_text(json.dumps(bundle))
    calls, status_reads = [], 0

    def get(url, **kwargs):
        nonlocal status_reads
        if url.endswith("/status"):
            status_reads += 1
            action = "install" if status_reads == 1 else ("lazy" if calls else "start")
            ack = dict(ok=True, genesis_action=action, session_id="session",
                       genesis_epoch=1, id=7 if calls else 6,
                       genesis_lazy="ram-verified", genesis_packet_sha256=packet_hash,
                       genesis_image_sha256=image_hash)
            value = dict(
                physical_target=dict(live=True, device_uid="board", session_id="session"),
                hardware_controls=dict(state="ready" if status_reads == 1 else "running",
                                       image_sha256=image_hash),
                runtime_upload_ack=ack, server_seq=0, pending_command=None, upload_in_flight=False)
        else:
            first = kwargs["params"]["after"] == 0
            text = (line("REQUEST|slot=5") + line("ARMED") + line("WORKER") * 3
                    if first else line("RELEASED") + (line("CALL_RETURNED") + line("WORKER")) * 3)
            value = dict(server_seq=1 if first else 2, queue_min_seq=1,
                         events=[dict(seq=1 if first else 2, console=text)])
        return SimpleNamespace(raise_for_status=lambda: None, json=lambda: value)

    def post(url, **kwargs):
        calls.append((url, kwargs))
        if fail_post:
            raise requests.exceptions.ReadTimeout("mock uncertain response")
        return SimpleNamespace(status_code=200, raise_for_status=lambda: None,
                               json=lambda: dict(ok=True, queued=True, id=7))

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(watcher.time, "sleep", lambda _: None)
    monkeypatch.setenv("REPORT_TOKEN", "fixture-not-a-real-credential")
    monkeypatch.setattr(sys, "argv", [
        "observer", "--ide", "https://example.invalid", "--device-uid", "board",
        "--candidate", str(candidate_path), "--bundle", str(bundle_path),
        "--evidence", str(evidence), "--deliver-once"])
    if fail_post:
        with pytest.raises(requests.exceptions.ReadTimeout):
            watcher.main()
    else:
        watcher.main()
    result = json.loads(evidence.read_text())
    assert len(calls) == 1 and result["deliveryAttempted"] is True
    assert result["complete"] is (not fail_post)
    assert calls[0][0].endswith("/genesis-lazy")
    assert calls[0][1]["json"]["target_session_id"] == "session"
    assert "lazy_packet_base64" not in calls[0][1]["json"]
    assert "fixture-not-a-real-credential" not in evidence.read_text()
