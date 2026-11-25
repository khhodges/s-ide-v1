"""Exercise diagnostics and the actual production entry point, without hardware."""
import hashlib
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import tomllib
import urllib.request
from types import SimpleNamespace

import pytest

from server import gunicorn_startup_diagnostics as diagnostics


ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def events(monkeypatch):
    seen = []
    monkeypatch.setattr(diagnostics, "_stage", lambda value: seen.append(value))
    monkeypatch.setattr(diagnostics, "_arm", lambda: seen.append("armed"))
    monkeypatch.setattr(diagnostics.faulthandler, "cancel_dump_traceback_later",
                        lambda: seen.append("cancelled"))
    monkeypatch.setattr(diagnostics.faulthandler, "dump_traceback",
                        lambda **kw: seen.append("stack"))
    return seen


def test_logs_import_stages_without_changing_serving_settings(events):
    # A faulthandler watchdog must only start after fork: otherwise the child's
    # attempt to cancel an inherited watchdog can wait on a nonexistent thread.
    diagnostics.on_starting(None)
    diagnostics.when_ready(None)
    diagnostics.pre_fork(None, None)
    diagnostics.post_fork(None, None)
    worker = SimpleNamespace(wsgi=lambda *_: None)
    diagnostics.post_worker_init(worker)
    assert events.count("armed") == 1
    assert "worker-forked; application-import-starting" in events
    assert events[-2:] == ["cancelled", "application-loaded; waiting for first root response"]
    assert isinstance(worker.wsgi, diagnostics._ReadinessLogging)
    for setting in ("preload_app", "workers", "threads", "bind", "worker_class"):
        assert not hasattr(diagnostics, setting)


def test_only_first_root_request_is_observed_and_preserves_response(events):
    def application(environ, response):
        response("200 OK", [("Content-Type", "text/plain")])
        return [b"unchanged"]
    wrapped = diagnostics._ReadinessLogging(application)
    responses = []
    def response(*args):
        responses.append(args)
    assert wrapped({"PATH_INFO": "/health", "REQUEST_METHOD": "GET"}, response) == [b"unchanged"]
    assert not events
    for _ in range(2):
        assert wrapped({"PATH_INFO": "/", "REQUEST_METHOD": "GET",
                        "HTTP_AUTHORIZATION": "must-not-be-logged"}, response) == [b"unchanged"]
    assert events == ["first-root-request-starting", "armed",
                      "first-root-response-headers status=200", "cancelled"]
    assert len(responses) == 3
    assert "must-not-be-logged" not in str(events)


def test_exception_keeps_failure_and_records_stack(events):
    def broken(*args):
        raise RuntimeError("original failure")
    with pytest.raises(RuntimeError, match="original failure"):
        diagnostics._ReadinessLogging(broken)(
            {"PATH_INFO": "/", "REQUEST_METHOD": "GET"}, lambda *_: None)
    assert events[-2:] == ["stack", "cancelled"]


def test_watchdog_is_bounded_and_does_not_kill_process(monkeypatch):
    seen = []
    monkeypatch.setattr(diagnostics.faulthandler, "enable",
                        lambda **kwargs: seen.append(("enable", kwargs)))
    monkeypatch.setattr(diagnostics.faulthandler, "dump_traceback_later",
                        lambda *args, **kwargs: seen.append((args, kwargs)))
    diagnostics._arm()
    assert seen[-1][0] == (30,)
    assert seen[-1][1]["repeat"] is False
    assert seen[-1][1]["exit"] is False


def test_real_stack_dump_reports_blocked_request_without_local_values():
    code = """
import time
from server import gunicorn_startup_diagnostics as diagnostics
diagnostics._DELAY_SECONDS = 0.05
def slow_application(environ, response):
    private_value = "must-never-appear-in-stack"
    time.sleep(0.2)
    response("200 OK", [])
    return [b"ok"]
result = diagnostics._ReadinessLogging(slow_application)(
    {"PATH_INFO": "/", "REQUEST_METHOD": "GET"}, lambda *args: None)
assert result == [b"ok"]
"""
    result = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert "slow_application" in result.stderr
    assert "Timeout" in result.stderr
    assert "first-root-response-headers status=200" in result.stderr
    assert "must-never-appear-in-stack" not in result.stderr


def test_production_command_starts_and_answers_in_disposable_state(tmp_path):
    config = tomllib.loads((ROOT / ".replit").read_text())
    command = list(config["deployment"]["run"])
    assert command[command.index("--config") + 1] == "server/gunicorn_startup_diagnostics.py"
    # Retain production workers, threads, timeout, app and diagnostic settings.
    # Port zero avoids stealing or racing an existing preview's listening port.
    command[command.index("--bind") + 1] = "127.0.0.1:0"
    lumps = tmp_path / "lumps"
    lumps.mkdir()
    (lumps / "manifest.json").write_text("[]")
    boot = tmp_path / "boot-config.json"
    boot.write_text("{}")
    snapshots = tmp_path / "snapshots"
    snapshots.mkdir()
    env = os.environ.copy()
    env.pop("GUNICORN_CMD_ARGS", None)
    env.update(
        CHURCH_TEST_ISOLATED_MODE="1",
        CHURCH_TEST_LUMPS_DIR=str(lumps),
        CHURCH_TEST_BOOT_CONFIG_PATH=str(boot),
        CHURCH_TEST_BUILD_SNAPSHOTS_DIR=str(snapshots),
        CHURCH_TEST_DB_PATH=str(tmp_path / "test.sqlite"),
        REPLIT_DEPLOYMENT="1",
    )
    log = tmp_path / "startup.log"
    process = None
    try:
        with log.open("w") as output:
            process = subprocess.Popen(command, cwd=ROOT, env=env,
                                       stdout=output, stderr=subprocess.STDOUT,
                                       start_new_session=True)
            deadline = time.monotonic() + 60
            ready = False
            while time.monotonic() < deadline:
                text = log.read_text()
                assert process.poll() is None, text[-6000:]
                match = re.search(r"Listening at: http://127\.0\.0\.1:(\d+)", text)
                if match:
                    try:
                        base = "http://127.0.0.1:" + match[1]
                        with urllib.request.urlopen(base + "/", timeout=1) as response:
                            assert response.status == 200
                            assert response.read(), "Root readiness must return a real page"
                        with urllib.request.urlopen(base + "/health", timeout=1) as response:
                            assert b'"ok"' in response.read()
                        ready = True
                        break
                    except (OSError, TimeoutError):
                        pass
                time.sleep(0.1)
            assert ready, log.read_text()[-6000:]
    finally:
        if process is not None:
            os.killpg(process.pid, signal.SIGTERM)
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        # Existing audit isolation is keyed by the disposable library path.
        # Remove only this test's review DB, never any ordinary library's DB.
        digest = hashlib.sha256(str(lumps.resolve()).encode()).hexdigest()
        for suffix in ("", "-wal", "-shm"):
            (ROOT / "server" / ".change-reviews" / (digest + ".sqlite" + suffix)).unlink(missing_ok=True)
    text = log.read_text()
    for stage in ("master-starting", "master-listening", "worker-fork-starting",
                  "worker-forked; application-import-starting", "application-loaded",
                  "first-root-request-starting", "first-root-response-headers status=200"):
        assert stage in text, text[-6000:]
    assert "isolated-services-disabled" in text
    assert "isolated-services-unexpectedly-active" not in text
