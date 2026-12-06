"""Exercise the real compiler/save/binder in disposable storage, not fixtures."""
import hashlib
import json
from pathlib import Path

from flask import Flask
from types import SimpleNamespace

from server import named_diagnostic_namespaces as diagnostic
from server import portability_evidence as evidence


def protected_files():
    root = Path(__file__).resolve().parents[2] / "server" / "lumps"
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def assert_trial(report):
    assert report["state"] == "blocked"
    assert report["compileSave"]["state"] == "passed"
    assert report["portableOriginalUnchanged"] is True
    assert len(report["candidate"]["words"]) == 512
    assert report["candidate"]["sha256"] == "3928aee926a48cb7d9b9b4b8275fe11864db9a733be960564c7b8bc9bb385095"
    assert report["binding"]["status"] == "unresolved"
    rows = report["binding"]["rows"]
    assert rows[0]["status"] == "bound" and rows[0]["targetSlot"] == 10
    assert [r["name"] for r in rows[1:]] == [
        "test.Installed", "test.SystemThread", "test.Progress", "test.Setup"]
    assert all(r["status"] == "unresolved" for r in rows[1:])
    assert report["binding"]["sourceWords"][-5:] == [0] * 5
    assert report["binding"]["boundWords"][-5] != 0
    assert report["binding"]["boundWords"][-4:] == [0] * 4
    assert report["placement"]["overlaps"] == [
        dict(slot=11, name="test.Worker", byteAddress=30016)]
    assert report["placement"]["startByte"] == 28992
    assert report["placement"]["endByte"] == 31040
    instructions = next(c for c in report["comparisons"] if c["name"] == "instructions")
    assert instructions["state"] == "match" and instructions["matchingWords"] == 193
    assert report["execution"]["state"] == "not tested"
    assert report["hardware"]["commandsSent"] == 0
    api = json.loads(report["candidate"]["layout"]["embeddedAPI"])
    assert api["symbolic_binding"]["owner"] == "test.Requester"
    assert api["symbolic_binding"]["schema"] == "church.symbolic-lump-binding/v1"


def test_normal_compile_save_and_bind_preserve_live_inputs():
    from server.requester_portable_trial import run
    before = protected_files()
    result = run()
    assert_trial(result)
    assert protected_files() == before


def test_retained_trial_reads_without_running_or_writing(tmp_path, monkeypatch):
    import server.requester_portable_trial as trial
    monkeypatch.setattr(trial, "run", lambda: (_ for _ in ()).throw(
        AssertionError("GET must not execute a trial")))
    app = Flask(__name__)
    evidence.register(app, SimpleNamespace(LUMPS_DIR=tmp_path, NS_STATE_PATH=tmp_path/"ns-state.json"))
    url = f"/api/namespace/diagnostic/{diagnostic.identifier(0)}/slot/10/portability?trial=1"
    with app.test_client() as client:
        response = client.get(url)
        assert response.status_code == 200
        assert response.headers["Cache-Control"] == "no-store"
        assert_trial(response.json["evidence"])
        assert client.get(url.replace("/slot/10/", "/slot/11/")).json["evidence"] is None
    assert not list(tmp_path.iterdir())


def test_tampered_retained_words_are_rejected(tmp_path, monkeypatch):
    trial = evidence.requester_trial(diagnostic.identifier(0), 10)
    trial["candidate"]["words"][2] ^= 1
    folder = tmp_path / "namespace-inspections"
    folder.mkdir()
    (folder / "requester-portable-trial.json").write_text(json.dumps(trial))
    monkeypatch.setattr(evidence, "__file__", str(tmp_path / "portability_evidence.py"))
    import pytest
    with pytest.raises(ValueError, match="integrity"):
        evidence.requester_trial(diagnostic.identifier(0), 10)
