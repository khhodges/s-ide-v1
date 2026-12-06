"""Counter packaging is real compiler/save evidence, not simulated execution."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace

from flask import Flask
import pytest

from server import heap_counter_review as review
from server.portability_evidence import register


def test_current_counter_has_no_helper_or_unreviewed_examples():
    """Current saved and editable Counter agree; historical evidence stays intact."""
    import struct
    from server.lump_file import unpack_lump
    from server.portability_evidence import sections
    root = Path(__file__).resolve().parents[2]
    source = (root / "simulator/cloomc/heap.counter.cloomc").read_text()
    assert all(text not in source for text in
               ("diagnostic.Helper", "CALL ", "Left", "Right"))
    assert "IADD DR1, DR0, #0" in source
    manifest = json.loads((root / "server/lumps/manifest.json").read_text())
    current = [r for r in manifest if r.get("abstraction") == "heap.counter"
               and not r.get("archived") and r.get("current") is not False]
    assert len(current) == 1
    row = current[0]
    raw = unpack_lump((root / "server/lumps" / row["filename"]).read_bytes())
    layout = sections(list(struct.unpack(f">{len(raw)//4}I", raw)))
    frame = layout["sections"]["embeddedSource"]["words"]
    encoded = struct.pack(f">{len(frame)-1}I", *frame[1:])[:frame[0]]
    if layout["embeddedSource"]["encoding"] == "raw-deflate":
        import zlib
        encoded = zlib.decompress(encoded, -15)
    assert encoded.decode() == source
    api = json.loads(layout["embeddedAPI"])
    assert [d["name"] for d in api["symbolic_binding"]["dependencies"]] == ["SELF"]
    assert api["symbolic_binding"].get("calls", []) == []
    assert "diagnostic.Helper" not in json.dumps(api)
    assert row.get("ns_slot") is None


def assert_packaged(report):
    assert report["state"] == "packaged" and report["firstBlocker"] is None
    assert report["compileSave"]["state"] == "passed"
    a = report["artifact"]
    review.validate_artifact(report)
    assert a["totalWords"] == 512 and a["totalBytes"] == 2048
    assert a["costs"] == {
        "header": {"words": 1, "bytes": 4},
        "instructions": {"words": 6, "bytes": 24},
        "embeddedAPI": {"words": 206, "bytes": 824},
        "embeddedSource": {"words": 272, "bytes": 1088},
        "clist": {"words": 2, "bytes": 8},
        "padding": {"words": 25, "bytes": 100},
    }
    api = a["api"]
    assert api["name"] == "heap.counter"
    assert api["methods"] == {"Advance": [0, [], 1]}  # native typed U32 result
    contract = api["symbolic_binding"]
    assert contract["owner"] == "heap.counter"
    assert contract["tuples"]["requirements"] == [{
        "name": "Count", "scalar": True,
        "fields": [{"name": "value", "type": "uint32", "size": 1, "initial": 0}],
    }]
    accesses = contract["tuples"]["accesses"]
    assert [(a["operation"], a["register"]) for a in accesses] == [("DREAD", 2), ("DWRITE", 2)]
    assert contract["calls"] == [{
        "word_offset": 5, "full_name": "diagnostic.Helper.Check",
        "row": 1, "source_line": 17, "condition": 14,
    }]
    assert all(a["words"][s["word_offset"]] == 0xF7000000
               for s in accesses + contract["calls"])
    assert a["words"][-2:] == [0, 0]
    assert [(d["name"], d["rights"]) for d in contract["dependencies"]] == [
        ("SELF", ["E"]), ("diagnostic.Helper", ["E"])]
    # No status overwrite: body is heap read/increment/write, helper, RETURN.
    code = a["layout"]["sections"]["instructions"]["words"]
    assert code[2] == 0xAF114001  # IADD DR2, DR2, #1 (native immediate flag)
    assert code[-1] == 0x1F000000  # RETURNAL #0: no capability exports, DRs unchanged
    assert report["destination"] == {"state": "unbound", "localGTsInserted": 0, "addressesInserted": 0}
    assert report["execution"]["state"] == "not tested"
    assert report["hardware"]["commandsSent"] == 0
    assert report["ramInitialized"] is False
    assert report["unchanged"]["measurement"]["before"] == report["unchanged"]["measurement"]["after"]
    assert report["compileSave"]["attestationVerifiedBeforeDisposal"]


def test_real_packaging_has_no_live_writes_or_service_startup():
    # Fresh-process audit catches attempted writes, even create/delete pairs.
    # Compiler child processes use the same ordinary pipeline; live net digests
    # independently cover their potential writes.
    probe = r'''
import os, socket, sqlite3, sys, threading
from pathlib import Path
from unittest.mock import patch
from flask_sqlalchemy import SQLAlchemy
from apscheduler.schedulers.base import BaseScheduler
repo = Path.cwd().resolve()
sys.dont_write_bytecode = True
def forbidden(*a, **k):
    raise AssertionError("Packaging attempted live service startup")
def audit(event, args):
    if event == "open":
        path, mode, flags = args
        if isinstance(path, (str, bytes)):
            path = Path(os.fsdecode(path)).resolve()
            if flags & (os.O_WRONLY|os.O_RDWR|os.O_CREAT|os.O_TRUNC|os.O_APPEND) and path.is_relative_to(repo):
                raise AssertionError("Packaging attempted repository write: " + str(path))
sys.addaudithook(audit)
with patch.object(socket.socket, "bind", forbidden), \
     patch.object(socket.socket, "connect", forbidden), \
     patch.object(threading.Thread, "start", forbidden), \
     patch.object(SQLAlchemy, "init_app", forbidden), \
     patch.object(SQLAlchemy, "create_all", forbidden), \
     patch.object(BaseScheduler, "start", forbidden), \
     patch.object(BaseScheduler, "add_job", forbidden), \
     patch.object(sqlite3, "connect", forbidden):
    from server.heap_counter_review import run
    result = run()
    assert result["state"] == "packaged", result["firstBlocker"]
    assert result["compileSave"]["attestationVerifiedBeforeDisposal"]
    import json
    print("COUNTER_REPORT=" + json.dumps(result))
'''
    before = review.protected_snapshot()
    env = {k: v for k, v in os.environ.items() if not k.startswith("CHURCH_TEST_")}
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run([sys.executable, "-c", probe], env=env, text=True,
                               capture_output=True, timeout=120, check=True)
    report = json.loads(completed.stdout.split("COUNTER_REPORT=", 1)[1])
    assert_packaged(report)
    assert report["artifact"] == review.retained()["artifact"]
    assert review.protected_snapshot() == before


def test_retained_get_is_read_only_and_does_not_package(tmp_path, monkeypatch):
    monkeypatch.setattr(review, "run", lambda: pytest.fail("GET attempted packaging"))
    app = Flask(__name__)
    register(app, SimpleNamespace(LUMPS_DIR=tmp_path, NS_STATE_PATH=tmp_path / "ns-state.json"))
    with app.test_client() as client:
        for _ in range(2):
            response = client.get("/api/portability/heap-counter")
            assert response.status_code == 200
            assert response.headers["Cache-Control"] == "no-store"
            assert_packaged(response.json["evidence"])
        assert client.post("/api/portability/heap-counter").status_code == 405
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("field", ["words", "api", "costs", "source", "compiler"])
def test_corrupt_retained_evidence_fails_closed(tmp_path, monkeypatch, field):
    report = copy.deepcopy(review.retained())
    if field == "words":
        report["artifact"]["words"][2] ^= 1
    elif field == "api":
        report["artifact"]["api"]["name"] = "global.Counter"
    elif field == "costs":
        report["artifact"]["costs"]["padding"]["bytes"] += 4
    elif field == "source":
        report["source"] += "\n// substituted"
    else:
        report["compileSave"]["compilerRecord"]["binary_hash"] = "0"*64
    (tmp_path / "evidence.json").write_text(json.dumps(report))
    (tmp_path / "counter.cloomc").write_text(report["source"])
    monkeypatch.setattr(review, "ROOT", tmp_path)
    with pytest.raises(ValueError):
        review.retained()
