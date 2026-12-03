import json
import threading
from contextlib import contextmanager
from multiprocessing import get_context
from types import SimpleNamespace

from flask import Flask
from server.binding_progress_stream import stream_binding_save


def test_entry_arrives_before_save_finishes():
    release = threading.Event()
    app = Flask(__name__)

    def operation(emit):
        item = dict(slot=21, status="binding")
        emit(dict(type="binding", item=item))
        item["status"] = "bound"
        emit(dict(type="entry", item=item))
        assert release.wait(5)
        return dict(ok=True, persisted=True)

    with app.test_request_context():
        response = stream_binding_save(operation)
        chunks = iter(response.response)
        assert json.loads(next(chunks))["type"] == "started"
        assert json.loads(next(chunks))["item"]["status"] == "binding"
        assert json.loads(next(chunks))["item"]["status"] == "bound"
        release.set()
        assert json.loads(next(chunks))["result"]["persisted"]
        assert list(chunks) == []
        assert response.headers["X-Accel-Buffering"] == "no"


def test_conflict_streams_error_not_success():
    app = Flask(__name__)

    def operation(emit):
        raise ValueError("Namespace design changed in another tab")

    with app.test_request_context():
        events = [json.loads(chunk) for chunk in stream_binding_save(operation).response]
    assert [event["type"] for event in events] == ["started", "error"]
    assert "another tab" in events[-1]["error"]


def _official_bind_probe(root, connection, fail_flush=False):
    """Disposable process: a regression must time out, not hang the test suite."""
    from pathlib import Path
    import traceback
    from server.change_confirmation import install as install_review
    from server.library_promotion_routes import install as install_library
    from server.namespace_allocation import namespace_guard

    try:
        root = Path(root)
        state_path = root / "saved.json"
        owner = threading.get_ident()
        persisted = []
        app = Flask(__name__)
        app.secret_key = "isolated-public-test-signing-key"

        @contextmanager
        def transaction():
            yield object()

        def flush(client, records):
            assert threading.get_ident() == owner
            if fail_flush:
                raise OSError("isolated storage failure")
            persisted.append(records)

        library = SimpleNamespace(
            root=root, revision=None, pending=False,
            transaction=transaction, flush=flush)
        app.extensions["official_library"] = library
        backend = SimpleNamespace(
            LUMPS_DIR=str(root), _is_development_mode=lambda: False,
            _is_ide_design_request=lambda: True)
        install_review(
            app, lambda: [state_path], lambda: namespace_guard(state_path),
            store_path=root / "reviews.sqlite")
        install_library(app, backend)

        @app.put("/api/namespace/design-v1")
        def bind():
            def operation(emit):
                # This is the same reentrant Namespace gate acquired by the
                # route's history transition while review holds it.
                with namespace_guard(state_path):
                    assert threading.get_ident() == owner
                    emit(dict(type="binding", item=dict(slot=4, status="binding")))
                    state_path.write_text('{"saved":true}')
                    emit(dict(type="entry", item=dict(slot=4, status="bound")))
                    return dict(ok=True, persisted=True)
            return stream_binding_save(operation)

        @app.get("/api/namespace/test-read")
        def read():
            with namespace_guard(state_path):
                return dict(ok=True)

        client = app.test_client()
        options = dict(json={"bind": True}, headers={"Accept": "application/x-ndjson"})
        review = client.put("/api/namespace/design-v1", **options)
        assert review.status_code == 428
        assert not state_path.exists(), "Review must not run binding"
        options["headers"]["X-Change-Confirmation"] = review.json["change_confirmation"]["id"]
        response = client.put("/api/namespace/design-v1", **options)
        if fail_flush:
            assert response.status_code == 503
            assert response.json["durable"] is False
            assert response.json["dataChanged"] is True
            assert b'"type": "result"' not in response.data
        else:
            assert response.status_code == 200
            events = [json.loads(line) for line in response.data.splitlines()]
            assert [event["type"] for event in events] == ["started", "binding", "entry", "result"]
            assert events[-1]["result"]["persisted"]
            assert response.headers["X-Official-Library-Durability"] == "confirmed"
            assert persisted, "Durable save must finish before response delivery"
        assert client.get("/api/namespace/test-read").status_code == 200
        connection.send(None)
    except BaseException:
        connection.send(traceback.format_exc())
    finally:
        connection.close()


def _run_official_bind_probe(tmp_path, fail_flush):
    context = get_context("spawn")
    receiver, sender = context.Pipe(duplex=False)
    process = context.Process(
        target=_official_bind_probe, args=(str(tmp_path), sender, fail_flush))
    process.start()
    sender.close()
    try:
        assert receiver.poll(10), "Official binding deadlocked while request locks were held"
        error = receiver.recv()
        assert error is None, error
        process.join(5)
        assert process.exitcode == 0
    finally:
        if process.is_alive():
            process.terminate()
        process.join(5)
        receiver.close()


def test_official_reviewed_binding_finishes_under_request_locks(tmp_path):
    _run_official_bind_probe(tmp_path, False)


def test_official_binding_never_confirms_failed_durable_save(tmp_path):
    _run_official_bind_probe(tmp_path, True)
