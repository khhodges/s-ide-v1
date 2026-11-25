"""Explicit export/review/import UI API plus official-only durable request boundary."""
import base64
import json
from pathlib import Path
import threading

from flask import g, jsonify, request
from itsdangerous import URLSafeSerializer, BadSignature

from server import library_promotion as promotion
from server.official_library_storage import (
    AppStorageClient, DurableLibrary, capture, local_coordinator, write_files,
)
from server.storage_diagnostics import storage_failure


def install(app, backend):
    storage_lock = threading.Lock()
    def official():
        return not backend._is_development_mode()

    def library_request():
        # Lease/diagnostic requests must be able to run while an ordinary save
        # holds its library transaction; they never publish canonical files.
        if request.path.startswith(("/api/lumps/lease", "/api/lumps/save-diagnostics")):
            return False
        return request.path.startswith((
            "/api/namespace/", "/api/lump", "/api/development-image/",
            "/api/simulation/design", "/api/boot-config", "/api/boot-image/",
        ))

    def storage():
        with storage_lock:
            if "official_library" not in app.extensions:
                app.extensions["official_library"] = DurableLibrary(
                    backend.LUMPS_DIR, AppStorageClient, local_coordinator())
        return app.extensions["official_library"]

    def signer():
        if not app.secret_key or app.secret_key == "dev-secret-key":
            raise ValueError("A configured IDE session signing key is required for promotion")
        return URLSafeSerializer(app.secret_key, salt="church-library-promotion-v1")

    def verified(envelope):
        if not isinstance(envelope, dict) or set(envelope) != {"package", "attestation"}:
            raise ValueError("Select an authenticated export from this project's IDE")
        try:
            expected = signer().loads(envelope["attestation"])
        except BadSignature as exc:
            raise ValueError("Promotion signature is invalid or belongs to another project. Nothing was imported.") from exc
        if expected != promotion.sha(promotion.canonical(envelope["package"])):
            raise ValueError("Promotion bytes changed after export. Nothing was imported.")
        return envelope["package"]

    def begin():
        if not official() or not library_request():
            return None
        try:
            library = storage()
            context = library.transaction()
            client = context.__enter__()
            g.official_library_context = context
            g.official_library = library
            g.official_library_client = client
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                g.official_library_before = capture(library.root)
        except Exception as exc:
            storage_failure("admission", exc)
            return jsonify(ok=False, error=(
                "Official saved-library storage is unavailable or busy. No request was applied. "
                "Retry shortly; if this persists, check App Storage access and server logs."),
                dataChanged=False), 503

    # Restore before existing LUMP readers/recovery inspect the filesystem.
    app.before_request(begin)
    app.before_request_funcs[None].remove(begin)
    app.before_request_funcs[None].insert(0, begin)

    @app.after_request
    def persist(response):
        library = getattr(g, "official_library", None)
        before = getattr(g, "official_library_before", None)
        if library is None or before is None:
            return response
        try:
            # Binding saves can stream their mutation after returning the
            # response. Complete them before confirming durable success.
            if response.is_streamed:
                response.get_data()
            records = capture(library.root)
            if records != before or (
                    request.path == "/api/namespace/promotion/import"
                    and response.status_code < 300 and not library.revision):
                library.pending = True
                library.flush(g.official_library_client, records)
            response.headers["X-Official-Library-Durability"] = "confirmed"
            return response
        except Exception as exc:
            library.pending = True
            storage_failure("durable-save", exc)
            failure = jsonify(ok=False, error=(
                "The official library changed locally, but durable saving could not be confirmed. "
                "Do not repeat the edit or publish. Retry a library read to finish saving, "
                "or ask the operator to restore App Storage access."),
                dataChanged=True, durable=False)
            failure.status_code = 503
            return failure

    @app.teardown_request
    def release(_error):
        context = g.pop("official_library_context", None)
        if context:
            context.__exit__(None, None, None)

    def allowed():
        return backend._is_ide_design_request()

    @app.get("/api/namespace/promotion/status")
    def status():
        return jsonify(ok=True, environment="official" if official() else "development",
                       durability="App Storage" if official() else "workspace",
                       policy="explicit-promotion")

    @app.get("/api/namespace/promotion/export")
    def export():
        try:
            package = promotion.export_package(backend.LUMPS_DIR, request.args.get("design", ""))
            response = jsonify(package=package, attestation=signer().dumps(
                promotion.sha(promotion.canonical(package))))
            response.headers["Content-Disposition"] = 'attachment; filename="saved-namespace-promotion.json"'
            response.headers["Cache-Control"] = "no-store"
            return response
        except (ValueError, OSError, TypeError, KeyError) as exc:
            return jsonify(ok=False, error=str(exc), dataChanged=False), 409

    @app.post("/api/namespace/promotion/preview")
    def preview():
        if not allowed():
            return jsonify(ok=False, error="Expected a same-origin Namespace design request"), 403
        try:
            if request.content_length and request.content_length > promotion.MAX_BYTES * 2:
                raise ValueError("Promotion package is too large")
            return jsonify(ok=True, **promotion.preview(backend.LUMPS_DIR, verified(request.get_json())))
        except (ValueError, OSError, TypeError, KeyError) as exc:
            return jsonify(ok=False, error=str(exc), dataChanged=False), 409

    @app.post("/api/namespace/promotion/import")
    def adopt():
        if not official():
            return jsonify(ok=False, error="Import promoted designs on the official IDE, not development",
                           dataChanged=False), 409
        if not allowed():
            return jsonify(ok=False, error="Expected a same-origin Namespace design request"), 403
        try:
            if request.content_length and request.content_length > promotion.MAX_BYTES * 2:
                raise ValueError("Promotion package is too large")
            payload = request.get_json()
            if not isinstance(payload, dict) or payload.get("confirm") is not True:
                raise ValueError("Review and explicitly confirm the promotion first")
            files, result = promotion.apply(
                backend.LUMPS_DIR, verified(payload["package"]), payload["review"],
                payload.get("replaceDesigns", False))
            before = capture(backend.LUMPS_DIR)
            try:
                write_files(backend.LUMPS_DIR, files)
            except Exception:
                write_files(backend.LUMPS_DIR, {
                    name: base64.b64decode(raw) for name, raw in before.items()})
                for name in files.keys() - before.keys():
                    (Path(backend.LUMPS_DIR) / name).unlink(missing_ok=True)
                raise
            return jsonify(ok=True, **result, imported=True, hardwareChanged=False)
        except (ValueError, OSError, TypeError, KeyError) as exc:
            return jsonify(ok=False, error=str(exc), dataChanged=False), 409
