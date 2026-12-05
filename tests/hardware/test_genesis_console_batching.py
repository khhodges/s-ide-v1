"""Offline UART -> delivery worker -> real console handler -> trial observer.

Serial, network and live server imports are deliberately absent. Native records
here are synthetic; passing these tests does not qualify physical execution.
"""
import ast
from pathlib import Path
import queue
import threading
from types import SimpleNamespace

from flask import Flask, jsonify, request
import pytest

from hardware import wukong_bridge as bridge
from scripts.watch_free_running_lazy import Trial

ROOT = Path(__file__).resolve().parents[2]
TAG = "0102030405060708"


def native(stage):
    return f"FR1|{TAG}|{stage}\n"


@pytest.fixture
def route():
    app = Flask(__name__)
    tree = ast.parse((ROOT / "server/app.py").read_text())
    node = next(n for n in tree.body
                if isinstance(n, ast.FunctionDef) and n.name == "wukong_console_post")
    scope = dict(app=app, request=request, jsonify=jsonify,
                 _wukong_control_auth=lambda: (True, None),
                 _wukong_trace_lock=threading.Lock(), _wukong_event_seq=0,
                 _wukong_event_queue=[], _WUKONG_EVENT_QUEUE_MAXLEN=2048)
    exec(compile(ast.Module(body=[node], type_ignores=[]), "isolated-console-route", "exec"), scope)
    return app, scope


def idle(worker):
    """A bounded test wait also detects incorrect merged-job accounting."""
    finished = threading.Event()
    threading.Thread(target=lambda: (worker.wait_for_idle(), finished.set()),
                     daemon=True).start()
    assert finished.wait(3), "Delivery worker left unfinished merged jobs"


def test_delayed_http_batches_preserve_request_worker_release_and_calls(monkeypatch, route):
    app, scope = route
    started, release = threading.Event(), threading.Event()
    trial = Trial(TAG)
    calls, offset = [], 0

    def post(url, **kwargs):
        nonlocal offset
        payload = kwargs["json"]
        calls.append((url, dict(payload)))
        if url.endswith("/bridge-status"):
            if payload["event"] == "gate":
                started.set()
                assert release.wait(3)
            else:
                assert trial.ready
                trial.mark_attempt()
            return SimpleNamespace(status_code=200)
        assert url == "https://offline.invalid/hardware/wukong/console"
        with app.test_client() as client:
            response = client.post("/hardware/wukong/console", json=payload)
        events = scope["_wukong_event_queue"]
        for event in events[offset:]:
            assert event["session_id"] == "session-a" and event["device_uid"] == "board-a"
            trial.feed(event["console"])
        offset = len(events)
        return SimpleNamespace(status_code=response.status_code, json=response.get_json)

    monkeypatch.setattr(bridge, "_bridge_auth_headers", lambda: {})
    monkeypatch.setattr(bridge.requests, "post", post)
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True,
                                       session_id="session-a", device_uid="board-a")
    before = native("REQUEST|slot=5") + native("ARMED") + native("WORKER") * 500
    after = native("RELEASED") + (native("CALL_RETURNED") + native("WORKER")) * 3
    try:
        worker.submit("status", {"event": "gate"})
        assert started.wait(1)
        fragments = 0
        for text in (before, after):
            for index in range(0, len(text), 7):
                assert worker.submit("console", {"text": text[index:index + 7], "ts": fragments})
                fragments += 1
            if text is before:
                worker.submit("status", {"event": "delivery-phase"})
        release.set()
        idle(worker)
        console = [payload for url, payload in calls if url.endswith("/console")]
        assert fragments > 2000 and len(console) == 2
        assert "".join(p["text"] for p in console) == before + after
        assert all(len(p["text"]) <= bridge.CONSOLE_BATCH_CHARS for p in console)
        assert console[0]["ts"] == 0
        assert console[0]["source_end_ts"] > console[0]["ts"]
        assert trial.wait_workers == 500 and trial.after_workers == trial.returns == 3
        assert trial.complete and worker.console_delivery_failures == 0
    finally:
        release.set()
        worker.close()

def test_startup_aligned_native_records_reach_observer_without_serial_writes(monkeypatch, route):
    """Synthetic full receive/reporting path, not physical trial evidence."""
    from unittest.mock import Mock
    from hardware.genesis_link import GenesisLink
    from shared.genesis_framing import Frame, encode

    app, scope = route
    trial = Trial(TAG)
    offset = 0

    def post(url, **kwargs):
        nonlocal offset
        assert url == "https://offline.invalid/hardware/wukong/console"
        with app.test_client() as client:
            response = client.post("/hardware/wukong/console", json=kwargs["json"])
        for event in scope["_wukong_event_queue"][offset:]:
            trial.feed(event["console"])
        offset = len(scope["_wukong_event_queue"])
        return SimpleNamespace(status_code=response.status_code, json=response.get_json)

    monkeypatch.setattr(bridge, "_bridge_auth_headers", lambda: {})
    monkeypatch.setattr(bridge.requests, "post", post)
    port = Mock()
    receiver = GenesisLink(port, startup_alignment=True)
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True,
                                       session_id="session-a", device_uid="board-a")
    before = native("REQUEST|slot=5") + native("ARMED") + native("WORKER") * 3
    after = native("RELEASED") + (native("CALL_RETURNED") + native("WORKER")) * 3
    try:
        for phase, text in enumerate((before, after)):
            wire = b"".join(encode(Frame.application(b)) for b in text.encode())
            if phase == 0:
                wire = bytes.fromhex("01 01 31 7e") + wire
            for start in range(0, len(wire), 19):
                receiver.feed(wire[start:start + 19])
                data = receiver.drain_application()
                if data:
                    assert worker.submit("console", {"text": data.decode(), "ts": start})
            idle(worker)
            if phase == 0:
                assert trial.ready
                trial.mark_attempt()  # Synthetic observer phase, no delivery.
        assert receiver.startup_discarded == 4
        assert receiver.startup_aligned and not receiver.decoder.failed
        assert trial.complete and trial.returns == trial.after_workers == 3
        assert worker.console_delivery_failures == 0
        for name in ("write", "flush", "send_break", "reset_input_buffer"):
            getattr(port, name).assert_not_called()
    finally:
        worker.close()


@pytest.mark.parametrize("middle", [
    ("status", {"event": "barrier"}),
    ("console", {"text": "B", "session_id": "other"}),
    ("console", {"text": "B", "device_uid": "other"}),
    ("console", {"text": "B", "extra_context": "other"}),
])
def test_batch_stops_at_fifo_or_context_barrier(monkeypatch, middle):
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_run", lambda _: None)
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_deliver_traces", lambda _: None)
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True)
    try:
        worker.submit("console", {"text": "A"})
        worker.submit(*middle)
        worker.submit("console", {"text": "C"})
        q = worker._telemetry_jobs
        _, first, _ = q.get_nowait()
        payload, extra = worker._console_batch(first)
        assert payload["text"] == "A" and extra == 0
        assert q.get_nowait()[:2] == middle
        assert q.get_nowait()[1]["text"] == "C"
        for _ in range(3):
            q.task_done()
    finally:
        worker.close()


def test_large_drains_split_and_batch_memory_remains_bounded(monkeypatch, route):
    app, scope = route
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_run", lambda _: None)
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_deliver_traces", lambda _: None)
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True)
    text = "λ" * (bridge.CONSOLE_BATCH_CHARS * 2) + " END\r\n"
    try:
        assert worker.submit("console", {"text": text})
        q, parts = worker._telemetry_jobs, []
        while not q.empty():
            _, payload, _ = q.get_nowait()
            payload, extra = worker._console_batch(payload)
            assert len(payload["text"]) <= bridge.CONSOLE_BATCH_CHARS
            with app.test_client() as client:
                response = client.post("/hardware/wukong/console", json=payload)
            assert response.get_json()["accepted_chars"] == len(payload["text"])
            parts.append(payload["text"])
            for _ in range(1 + extra):
                q.task_done()
        assert len(parts) == 3 and "".join(parts) == text
        assert "".join(e["console"] for e in scope["_wukong_event_queue"]) == text
    finally:
        worker.close()


@pytest.mark.parametrize("response", [
    SimpleNamespace(status_code=503),
    SimpleNamespace(status_code=200, json=lambda: {"ok": True}),
    SimpleNamespace(status_code=200, json=lambda: {"ok": True, "accepted_chars": 1}),
    SimpleNamespace(status_code=200, json=lambda: {"ok": True, "accepted_chars": True}),
])
def test_failure_or_partial_receipt_is_visible_and_never_retried(monkeypatch, response, capsys):
    calls = []
    monkeypatch.setattr(bridge, "_bridge_auth_headers", lambda: {})
    monkeypatch.setattr(bridge.requests, "post", lambda *a, **k: (calls.append(k), response)[1])
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True)
    try:
        worker.submit("console", {"text": "abc"})
        idle(worker)
        assert len(calls) == 1
        assert worker.poll()[0]["reply"] is None
        assert worker.console_delivery_failures == 1
        assert "IDE history is incomplete" in capsys.readouterr().out
    finally:
        worker.close()


def test_fault_lane_keeps_priority_over_queued_console(monkeypatch):
    started, release = threading.Event(), threading.Event()
    order = []

    def post(url, **kwargs):
        if url.endswith("/bridge-status"):
            started.set()
            assert release.wait(3)
            return SimpleNamespace(status_code=200)
        order.append("console")
        return SimpleNamespace(status_code=200, json=lambda: {
            "ok": True, "accepted_chars": len(kwargs["json"]["text"])})

    monkeypatch.setattr(bridge, "_bridge_auth_headers", lambda: {})
    monkeypatch.setattr(bridge.requests, "post", post)
    monkeypatch.setattr(bridge, "_post_wukong_trace",
                        lambda *a, **k: (order.append("fault"), {"accepted": True})[1])
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True)
    try:
        worker.submit("status", {"event": "gate"})
        assert started.wait(1)
        for _ in range(20):
            worker.submit("console", {"text": "x"})
        worker.submit("trace_fault", {"fault_valid": True})
        release.set()
        idle(worker)
        assert order == ["fault", "console"]
    finally:
        release.set()
        worker.close()


def test_merged_timeout_is_reported_once_without_retry_or_unfinished_jobs(monkeypatch, capsys):
    release = threading.Event()
    run = bridge.FaultDeliveryWorker._run
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_run",
                        lambda self: (release.wait(3), run(self)))
    monkeypatch.setattr(bridge, "_bridge_auth_headers", lambda: {})
    calls = []

    def timeout(*args, **kwargs):
        calls.append(kwargs["json"])
        raise bridge.requests.exceptions.ReadTimeout("offline uncertain acknowledgement")

    monkeypatch.setattr(bridge.requests, "post", timeout)
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True)
    try:
        for _ in range(50):
            assert worker.submit("console", {"text": "fragment"})
        release.set()
        idle(worker)
        assert len(calls) == 1 and calls[0]["text"] == "fragment" * 50
        assert worker.console_delivery_failures == 1
        assert worker.poll()[0]["reply"] is None
        assert "No automatic console or board retry" in capsys.readouterr().out
    finally:
        release.set()
        worker.close()


def test_console_overflow_does_not_grow_queue_or_block_faults(monkeypatch, capsys):
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_run", lambda _: None)
    monkeypatch.setattr(bridge.FaultDeliveryWorker, "_deliver_traces", lambda _: None)
    worker = bridge.FaultDeliveryWorker("https://offline.invalid", True)
    worker._telemetry_jobs = queue.Queue(maxsize=2)
    try:
        assert worker.submit("console", {"text": "a"})
        assert worker.submit("console", {"text": "b"})
        assert not worker.submit("console", {"text": "c"})
        assert worker._telemetry_jobs.qsize() == 2 and worker.telemetry_overflows == 1
        assert worker.submit("trace_fault", {"fault_valid": True})
        assert "IDE history is incomplete" in capsys.readouterr().out
    finally:
        worker.close()
