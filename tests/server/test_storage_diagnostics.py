"""Offline checks: fakes only, with no server import or App Storage requests."""
import json
from types import SimpleNamespace

import pytest
from google.api_core.exceptions import NotFound

from server.official_library_storage import AppStorageClient
from server.storage_diagnostics import storage_step


def records(caplog):
    return [json.loads(r.getMessage().split("] ", 1)[1])
            for r in caplog.records if r.getMessage().startswith("[official-storage] ")]


def adapter(blob):
    client = AppStorageClient.__new__(AppStorageClient)
    client.blob = lambda name: blob
    return client


def test_success_logs_one_line_and_preserves_result(caplog):
    with storage_step("head-read"):
        result = b"private saved content"
    events = records(caplog)
    assert result == b"private saved content"
    assert [e["outcome"] for e in events] == ["started", "completed"]
    assert events[0]["operation"] == events[1]["operation"]
    assert events[1]["elapsed_ms"] >= 0
    assert "private saved content" not in caplog.text
    assert all("\n" not in r.getMessage() for r in caplog.records)


def test_failure_preserves_exception_and_redacts_values(caplog):
    original = ConnectionError("https://private.invalid/?token=never-log-this")
    failure = RuntimeError("Authorization: Bearer never-log-this")
    with pytest.raises(RuntimeError) as caught:
        with storage_step("head-metadata"):
            try:
                raise original
            except ConnectionError:
                secret_content = b"never-log-this"
                raise failure from original
    assert caught.value is failure
    errors = records(caplog)[-1]["errors"]
    assert [e["type"] for e in errors] == ["RuntimeError", "ConnectionError"]
    assert errors[0]["frames"][-1]["function"] == "test_failure_preserves_exception_and_redacts_values"
    assert "never-log-this" not in caplog.text
    assert "private.invalid" not in caplog.text
    assert "Authorization" not in caplog.text
    assert all("line" in f for e in errors for f in e["frames"])


def test_chain_and_frames_are_bounded(caplog):
    exc = RuntimeError("private")
    for _ in range(10):
        outer = RuntimeError("private")
        outer.__cause__ = exc
        exc = outer
    with pytest.raises(RuntimeError):
        with storage_step("client-init"):
            raise exc
    errors = records(caplog)[-1]["errors"]
    assert len(errors) == 4
    assert all(len(e["frames"]) <= 6 for e in errors)
    assert len(caplog.records[-1].getMessage()) < 3000


def test_load_head_preserves_generation_and_timeouts(caplog):
    calls = []
    blob = SimpleNamespace(
        generation="42",
        reload=lambda **kw: calls.append(("reload", kw)),
        download_as_bytes=lambda **kw: calls.append(("read", kw)) or b"exact bytes",
    )
    assert adapter(blob).load_head() == (b"exact bytes", 42)
    assert calls == [
        ("reload", {"timeout": 20}),
        ("read", {"if_generation_match": 42, "timeout": 20}),
    ]
    assert [(r["stage"], r["outcome"]) for r in records(caplog)] == [
        ("bucket-resolution", "started"), ("bucket-resolution", "completed"),
        ("head-metadata", "started"), ("head-metadata", "completed"),
        ("head-read", "started"), ("head-read", "completed"),
    ]


def test_missing_head_remains_normal_without_writes(caplog):
    def missing(**kwargs):
        raise NotFound("sensitive object path")
    assert adapter(SimpleNamespace(reload=missing)).load_head() == (None, 0)
    assert records(caplog)[-1]["outcome"] == "missing"
    assert "sensitive object path" not in caplog.text


@pytest.mark.parametrize("stage", ["bucket-resolution", "head-metadata", "head-read"])
def test_head_failures_identify_stage_and_do_not_retry(caplog, stage):
    failure = ConnectionError("sensitive endpoint")
    calls = []
    def operation(name, result=None):
        def run(*args, **kwargs):
            calls.append(name)
            if name == stage:
                raise failure
            return result
        return run
    blob = SimpleNamespace(generation=7,
        reload=operation("head-metadata"),
        download_as_bytes=operation("head-read", b"head"))
    client = adapter(blob)
    client.blob = operation("bucket-resolution", blob)
    with pytest.raises(ConnectionError) as caught:
        client.load_head()
    assert caught.value is failure
    assert calls.count(stage) == 1
    assert records(caplog)[-1]["stage"] == stage
    assert records(caplog)[-1]["outcome"] == "failed"
    assert "sensitive endpoint" not in caplog.text


def test_head_write_keeps_conditional_commit(caplog):
    calls = []
    client = adapter(SimpleNamespace(upload_from_string=lambda *a, **kw: calls.append((a, kw))))
    client.compare_head(9, b"private index")
    assert calls == [((b"private index",), {
        "content_type": "application/json", "if_generation_match": 9, "timeout": 20})]
    assert records(caplog)[-1]["stage"] == "head-write"
    assert "private index" not in caplog.text


@pytest.mark.parametrize("method,stage,args,result", [
    ("exists", "snapshot-exists", ("private name",), True),
    ("download_as_bytes", "snapshot-read", ("private name",), b"private bytes"),
    ("upload_from_bytes", "snapshot-write", ("private name", b"private bytes"), None),
])
def test_snapshot_calls_are_unchanged(caplog, method, stage, args, result):
    calls = []
    client = adapter(None)
    client.client = SimpleNamespace(**{
        method: lambda *a: calls.append(a) or result,
    })
    assert getattr(client, method)(*args) == result
    assert calls == [args]
    assert records(caplog)[-1]["stage"] == stage
    assert "private name" not in caplog.text
    assert "private bytes" not in caplog.text


def test_client_init_failure_is_identified(monkeypatch, caplog):
    import replit.object_storage
    monkeypatch.setenv("OFFICIAL_LIBRARY_BUCKET_ID", "test-official-bucket")
    failure = RuntimeError("private configuration")
    def fail(**kwargs):
        raise failure
    monkeypatch.setattr(replit.object_storage, "Client", fail)
    with pytest.raises(RuntimeError) as caught:
        AppStorageClient()
    assert caught.value is failure
    assert records(caplog)[-1]["stage"] == "client-init"
    assert "private configuration" not in caplog.text


def test_explicit_bucket_bypasses_default_lookup(monkeypatch, caplog):
    from replit.object_storage import Client
    monkeypatch.setenv("OFFICIAL_LIBRARY_BUCKET_ID", " test-official-bucket ")
    def forbidden():
        pytest.fail("Explicit bucket must never use automatic bucket discovery")
    monkeypatch.setattr(Client, "_Client__get_default_bucket_id", staticmethod(forbidden))
    client = AppStorageClient()
    # Creating the blob handle performs no remote reads or writes.
    blob = client.blob("test-only-head.json")
    assert blob.bucket.name == "test-official-bucket"
    assert "test-official-bucket" not in caplog.text
    assert records(caplog)[-1]["outcome"] == "completed"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_bucket_fails_before_sdk_initialization(monkeypatch, caplog, value):
    import replit.object_storage
    if value is None:
        monkeypatch.delenv("OFFICIAL_LIBRARY_BUCKET_ID", raising=False)
    else:
        monkeypatch.setenv("OFFICIAL_LIBRARY_BUCKET_ID", value)
    def forbidden(**kwargs):
        pytest.fail("Unconfigured library must not construct the SDK client")
    monkeypatch.setattr(replit.object_storage, "Client", forbidden)
    with pytest.raises(RuntimeError, match="Set OFFICIAL_LIBRARY_BUCKET_ID"):
        AppStorageClient()
    assert records(caplog)[-1]["outcome"] == "failed"


def test_official_admission_failure_stays_closed_and_redacts_logs(tmp_path, caplog):
    from flask import Flask
    from server.library_promotion_routes import install
    from server.official_library_storage import DurableLibrary
    from contextlib import nullcontext
    app = Flask(__name__)
    app.secret_key = "test-only"
    calls = []
    def broken():
        raise ConnectionError("https://private.invalid/?token=never-log-this")
    app.extensions["official_library"] = DurableLibrary(
        tmp_path, broken, nullcontext)
    backend = SimpleNamespace(LUMPS_DIR=tmp_path,
        _is_development_mode=lambda: False, _is_ide_design_request=lambda: True)
    @app.get("/api/namespace/test-read")
    def read():
        calls.append("admitted")
        return {"ok": True}
    install(app, backend)
    response = app.test_client().get("/api/namespace/test-read")
    assert response.status_code == 503
    assert response.json["dataChanged"] is False
    assert not calls and not list(tmp_path.iterdir())
    assert records(caplog)[-1]["stage"] == "admission"
    assert records(caplog)[-1]["errors"][0]["type"] == "ConnectionError"
    assert "never-log-this" not in caplog.text
    assert "private.invalid" not in caplog.text
    assert all(r.exc_info is None for r in caplog.records)
