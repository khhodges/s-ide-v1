"""Side-effect-free tests: no live server import, board or network."""
import copy
import hashlib
import json
import struct
from urllib.parse import parse_qs, urlsplit

import pytest

from scripts.freeze_compact_image_inputs import (
    DESIGNS, checked_artifact, checked_document, digest, freeze, inspect_snapshot,
)


def artifact():
    api = dict(name="ide.Example", methods=[], symbolic_binding=dict(
        dependencies=[dict(name="SELF", symbolic_self=True, rights=["E"], relocation_row=0)],
        calls=[]))
    packed = json.dumps(api).encode()
    payload = packed + b"\0" * (-len(packed) % 4)
    size = 256
    words = [0] * size
    words[0] = (31 << 27) | (2 << 23) | (1 << 10) | 1
    words[1] = 0xf7000000
    words[2] = 0xab000000 | len(packed)
    words[3:3 + len(payload) // 4] = struct.unpack(f">{len(payload)//4}I", payload)
    raw = struct.pack(f">{size}I", *words)
    sha = hashlib.sha256(raw).hexdigest()
    selection = dict(filename="ide.Example.1.12345678.lump", binaryHash=sha,
                     token="12345678", revision=1)
    row = dict(slot=4, name="ide.Example", kind="lump", policy="Resident",
               sequence=0, boot=True, selection=selection)
    response = dict(words=words, binary_hash=sha, filename=selection["filename"])
    return row, response


def document(row):
    return dict(format="ascending-nst-metadata-slot0-v1", capacityWords=16384,
                slotCount=64, outputProfile="api", rows=[
                    dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
                    dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident",
                         sequence=0, words=256),
                    row,
                    dict(slot=13, name="SYSTEM.Thread", kind="thread", policy="Resident",
                         sequence=0, words=256)])


def test_saved_fingerprint_is_required():
    row, _ = artifact()
    doc = document(row)
    good = dict(ok=True, persisted=True, document=doc, fingerprint=digest(doc))
    assert checked_document(good) == doc
    for key, value in (("fingerprint", "0" * 64), ("persisted", False), ("ok", False)):
        with pytest.raises(ValueError, match="persisted fingerprint"):
            checked_document({**good, key: value})


@pytest.mark.parametrize("defect", ["hash", "filename", "boolean", "header", "name"])
def test_artifact_refuses_identity_or_geometry_drift(defect):
    row, response = artifact()
    if defect == "hash":
        row["selection"]["binaryHash"] = "0" * 64
    elif defect == "filename":
        response["filename"] = "ide.Other.1.12345678.lump"
    elif defect == "boolean":
        response["words"][1] = True
    elif defect == "header":
        response["words"][0] = 0
        row["selection"]["binaryHash"] = response["binary_hash"] = hashlib.sha256(
            struct.pack(">256I", *response["words"])).hexdigest()
    else:
        row["name"] = "ide.Other"
    with pytest.raises(ValueError):
        checked_artifact(row, response)


def test_dormant_thread_does_not_become_a_blocker():
    row, response = artifact()
    _, facts = checked_artifact(row, response)
    member = dict(name="Boot.Services", document=document(row), artifacts=[facts])
    assert inspect_snapshot([member]) == []
    assert next(t for t in member["threads"] if t["slot"] == 13)["state"] == "dormant"


def test_unassigned_start_call_is_reported_without_substitution():
    row, response = artifact()
    _, facts = checked_artifact(row, response)
    facts.update(
        methods=[dict(name="Start", index=0, branchOffset=2)],
        calls=[dict(word_offset=2, row=1, full_name="ide.threads.runNext")],
        dependencies=[dict(name="ide.threads", self=False, relocationRow=1)])
    before = copy.deepcopy(facts)
    issues = inspect_snapshot([dict(name="Application", document=document(row), artifacts=[facts])])
    assert [i["kind"] for i in issues] == ["startup-dependencies", "entry-call-unassigned"]
    assert facts["dependencies"] == before["dependencies"]


def test_freeze_gets_exact_saved_bytes_and_rechecks_before_emission(tmp_path):
    row, response = artifact()
    doc = document(row)
    calls = []

    def fetch(url):
        calls.append(url)
        if "/words?" in url:
            assert parse_qs(urlsplit(url).query)["exact_filename"] == [row["selection"]["filename"]]
            return copy.deepcopy(response)
        if "binding_preview=1" in url:
            raise ValueError("No binding for this exact Namespace pair")
        return dict(ok=True, persisted=True, document=copy.deepcopy(doc), fingerprint=digest(doc))

    output = tmp_path / "snapshot"
    report = freeze("https://example.test", output, fetch)
    assert report["imageGenerated"] is False
    assert report["installationAllowed"] is report["activationAllowed"] is False
    assert report["reloadContract"]["compatibleAsSerialized"] is False
    assert len(list(output.rglob("*.lump"))) == 2
    assert not list(output.rglob("*.bin"))
    assert (output / "review.html").is_file()
    assert len([u for u in calls if "/words?" in u]) == 2
    assert all(len([u for u in calls if ident in u and "binding_preview" not in u]) == 2
               for _, ident in DESIGNS)
    with pytest.raises(ValueError, match="already exists"):
        freeze("https://example.test", output, fetch)


def test_changed_saved_design_never_emits_partial_snapshot(tmp_path):
    row, response = artifact()
    doc = document(row)
    reads = 0

    def fetch(url):
        nonlocal reads
        if "/words?" in url:
            return copy.deepcopy(response)
        if "binding_preview=1" in url:
            raise ValueError("Missing receipt")
        reads += 1
        current = copy.deepcopy(doc)
        if reads > 2:
            current["rows"][1]["words"] = 512
        return dict(ok=True, persisted=True, document=current, fingerprint=digest(current))

    output = tmp_path / "snapshot"
    with pytest.raises(ValueError, match="changed during capture"):
        freeze("https://example.test", output, fetch)
    assert not output.exists()


@pytest.mark.parametrize("origin", [
    "http://example.test", "https://u:p@example.test", "https://example.test/path",
    "https://example.test?secret=bad",
])
def test_origin_rejects_credentials_or_ambiguous_paths(origin, tmp_path):
    with pytest.raises(ValueError):
        freeze(origin, tmp_path / "snapshot", lambda _: pytest.fail("unexpected fetch"))
