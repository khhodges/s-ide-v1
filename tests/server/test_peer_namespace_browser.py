"""One browser journey against disposable designs and the real Flask endpoints."""
import hashlib
import json
from pathlib import Path
import subprocess
import threading

from flask import jsonify, request
from werkzeug.serving import make_server
from test_peer_namespace_composition import pair, setup_design, isolated_lumps, A
from test_design_simulation import app_module


def test_peer_bind_prepare_browser(pair, monkeypatch):
    store, peer, _ = pair
    protected = [peer, *store.lumps.glob("*.lump"), store.lumps / "manifest.json",
                 store.lumps / "approvals.json", store.lumps / "absent-boot.bin"]
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected}
    def guard():
        if any(x in request.path.lower() for x in ("wukong", "hardware", "uart-", "flash", "activate")):
            return jsonify(ok=False, error="Physical and activation operations disabled in fixture"), 403
    monkeypatch.setitem(app_module.app.before_request_funcs, None,
                        [guard, *app_module.app.before_request_funcs.get(None, [])])
    http = make_server("127.0.0.1", 0, app_module.app, threaded=True)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    try:
        run = subprocess.run(["node", "tests/server/peer_namespace_browser.cjs"],
            input=json.dumps(dict(url=f"http://127.0.0.1:{http.server_port}", design=A)),
            text=True, capture_output=True, timeout=180,
            cwd=Path(__file__).resolve().parents[2])
        assert run.returncode == 0, run.stdout + run.stderr
        assert "PASS peer Bind and Prepare" in run.stdout
        assert {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in protected} == before
    finally:
        http.shutdown()
        http.server_close()
        thread.join(timeout=5)
