"""Offline comparisons and immutable receipts; never load the live application."""
import hashlib
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from flask import Flask, request
import pytest

from server import named_diagnostic_namespaces as diagnostic
from server import portability_evidence as evidence
from server.lump_file import unpack_lump


@pytest.fixture
def library(tmp_path):
    name = "test.Requester.1.6c0c2562.lump"
    (tmp_path / name).write_bytes((Path("server/lumps") / name).read_bytes())
    (tmp_path / "manifest.json").write_text(json.dumps([
        dict(abstraction="test.Requester", filename=name, lump_version=1, token="8f04941f")]))
    (tmp_path / "ns-state.json").write_text('{"abstractions":[]}')
    return tmp_path, name


def compare(library):
    directory, name = library
    return evidence.compare(directory, diagnostic.identifier(0), 10, name)


def test_known_discrepancy_derived_from_bytes(library):
    report = compare(library)
    rows = {row["name"]: row for row in report["comparisons"]}
    assert report["assignment"] == "test.Requester"
    assert rows["instructions"] == dict(name="instructions", state="match",
        referenceWords=193, candidateWords=193, matchingWords=193, differences=[])
    assert rows["embeddedAPI"]["referenceWords"] == 0
    assert rows["embeddedAPI"]["candidateWords"] == 178
    assert rows["embeddedAPI"]["state"] == "differ"
    assert rows["embeddedSource"]["referenceWords"] == rows["embeddedSource"]["candidateWords"] == 0
    assert rows["allocation"]["referenceWords"] == 256
    assert rows["allocation"]["candidateWords"] == 512
    assert rows["clist"]["referenceWords"] == rows["clist"]["candidateWords"] == 5
    assert rows["padding"]["referenceWords"] == 57
    assert rows["padding"]["candidateWords"] == 135
    assert report["candidate"]["layout"]["embeddedAPI"]
    assert "not a live RAM readback" in report["reference"]["provenance"]
    assert report["reference"]["imageSha256"] == diagnostic.IMAGE_HASH
    assert {r["state"] for r in report["representations"]} == {"match", "unavailable", "not tested"}
    for side in ("reference", "candidate"):
        sections = report[side]["layout"]["sections"]
        assert sum(len(s["words"]) for s in sections.values()) == len(report[side]["words"])


def test_instruction_differences_are_measured_not_expected_text(library):
    folder, filename = library
    path = folder / filename
    raw = bytearray(unpack_lump(path.read_bytes()))
    before = int.from_bytes(raw[8:12], "big")
    raw[8:12] = (before ^ 1).to_bytes(4, "big")
    path.write_bytes(raw)
    row = next(r for r in compare(library)["comparisons"] if r["name"] == "instructions")
    assert row["state"] == "differ" and row["matchingWords"] == 192
    assert row["differences"] == [dict(index=1, referenceWord=2, candidateWord=2,
                                     reference=before, candidate=before ^ 1)]


def test_missing_candidate_and_malformed_metadata_do_not_fabricate_evidence(library):
    folder, filename = library
    report = evidence.compare(folder, diagnostic.identifier(0), 10)
    assert report["candidate"] is None and report["comparisons"] == []
    assert not evidence.candidates(folder, "unknown.Name")
    path = folder / filename
    raw = bytearray(unpack_lump(path.read_bytes()))
    raw[194*4:195*4] = struct.pack(">I", 0xAB00FFFF)
    path.write_bytes(raw)
    report = compare(library)
    assert report["candidate"]["layoutError"] == "Embedded API frame exceeds allocation"
    assert len(report["candidate"]["words"]) == 512
    assert all(row["state"] == "unavailable" for row in report["comparisons"][1:])
    with pytest.raises(ValueError):
        evidence.compare(folder, diagnostic.identifier(0), 10, "../escape.lump")


def test_retained_reviews_preserve_exact_baselines_and_never_mutate_inputs(library):
    folder, filename = library
    paths = list(folder.iterdir())
    before = {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    baseline = compare(library)
    payload = dict(filename=filename, sha256=baseline["candidate"]["sha256"],
                   allowedChanges=["API frame only"], results=["Byte review, no trial"],
                   untestedClaims=["Relocation"])
    first = evidence.retain(folder, folder / "ns-state.json", diagnostic.identifier(0), 10, payload)
    second = evidence.retain(folder, folder / "ns-state.json", diagnostic.identifier(0), 10, payload)
    assert first["id"] != second["id"]
    records = evidence.reviews(folder / "ns-state.json", diagnostic.identifier(0), 10)
    assert len(records) == 2 and records[-1] == first
    assert "Board execution" in first["untestedClaims"] and "Relocation" in first["untestedClaims"]
    assert first["allowedChanges"] == ["API frame only"]
    assert first["candidate"]["words"] == baseline["candidate"]["words"]
    assert evidence.reviews(folder / "ns-state.json", diagnostic.identifier(0), 11) == []
    assert {p: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths} == before
    # Library deletion cannot rewrite or make the receipt dependent on a newer lookup.
    (folder / filename).unlink()
    assert evidence.reviews(folder / "ns-state.json", diagnostic.identifier(0), 10)[-1] == first


def test_stale_retention_rejected_and_routes_are_scoped(library):
    folder, filename = library
    app = Flask(__name__)
    evidence.register(app, SimpleNamespace(LUMPS_DIR=str(folder), NS_STATE_PATH=folder / "ns-state.json",
        _is_ide_design_request=lambda: request.is_json and
        request.headers.get("X-Requested-With") == "NamespaceDesign"))
    client = app.test_client()
    url = f"/api/namespace/diagnostic/{diagnostic.identifier(0)}/slot/10/portability"
    response = client.get(url+"?filename="+filename)
    assert response.status_code == 200 and response.headers["Cache-Control"] == "no-store"
    payload = dict(filename=filename, sha256="0"*64)
    assert client.post(url, json=payload).status_code == 403
    assert client.post(url, json=payload, headers={"X-Requested-With":"NamespaceDesign"}).status_code == 409
    assert not evidence.review_root(folder / "ns-state.json").exists()
    payload["sha256"] = response.get_json()["evidence"]["candidate"]["sha256"]
    assert client.post(url, json=payload, headers={"X-Requested-With":"NamespaceDesign"}).status_code == 200
    assert len(client.get(url+"?reviews=1").get_json()["evidence"]) == 1
    assert client.get(url.replace("/slot/10/", "/slot/11/")+"?reviews=1").get_json()["evidence"] == []
    assert client.get(url.replace(diagnostic.identifier(0), "0"*32)).status_code == 409
    assert client.put(url, json=payload).status_code == 405
