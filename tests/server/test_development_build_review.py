"""Read-only private review contracts; no live server, compiler, or hardware."""
import copy
import hashlib
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from flask import Flask
import pytest

from server.development_build_review import (
    SCHEMA, catalog, create_pair_review, publish_review, read_review, register)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


@pytest.fixture
def evidence(tmp_path):
    from hardware.integrity32 import integrity32
    from server.namespace_ascending_image import build_fresh_thread_lump

    folder = tmp_path / "retained"
    folder.mkdir()
    raw_thread = build_fresh_thread_lump(
        allocation_words=256, stack_words=32, entry_slot=4, entry_sequence=0)
    thread = list(struct.unpack(">256I", raw_thread))
    canonical = [0] * 64
    canonical[0] = 31 << 27 | 1 << 10 | 2
    canonical[1] = 0x12345678
    canonical_raw = struct.pack(">64I", *canonical)
    bound = list(canonical)
    bound[-2] = 0x4a000004
    filename = "ide.Example.1.12345678.lump"
    (folder / filename).write_bytes(canonical_raw)
    image = [0] * 16384
    members, reports, sources, compilations = [], [], [], []
    for index, name in enumerate(("Root", "Peer")):
        base = index * 8192
        identity = dict(profile="ascending", designId=name.lower())
        rows = [
            dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
            dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0),
            dict(slot=4, name="ide.Example", kind="lump", policy="Resident", sequence=0,
                 selection=dict(filename=filename, binaryHash=sha(canonical_raw))),
            dict(slot=5, name="ide.Artix7.UART", kind="mmio", policy="Hardware", sequence=0),
        ]
        for slot, location, limit in ((1, base, 255), (2, base + 256, 255),
                                      (4, base + 512, 63), (5, 0x40000040, 1)):
            at = base + slot * 4
            image[at:at + 4] = [location, limit, integrity32(location, limit), 0]
        image[base + 256:base + 512] = thread
        image[base + 512:base + 576] = bound
        members.append(dict(identity=identity, baseWord=base, fingerprint="f" * 64,
                            document=dict(capacityWords=8192, slotCount=64, rows=rows)))
        reports.append(dict(lists=[dict(
            slot=4, status="unresolved", sourceWords=canonical, boundWords=bound,
            derivativeHash=sha(struct.pack(">64I", *bound)), reason="Missing dependency",
            rows=[
                dict(index=0, name="SELF", permissions="E", previousGT=0,
                     newGT=0x4a000004, targetSlot=4, status="bound"),
                dict(index=1, name="ide.Missing", permissions="RW", previousGT=0,
                     newGT=None, targetSlot=None, status="unresolved")],
            calls=[dict(full_name="ide.Missing.Run", status="unresolved")])]))
        sources.append(dict(designId=name.lower(), name=name, sha256="e" * 64))
        compilations.append(dict(namespace=name, slot=4, kind="lump", filename=filename))
    raw = struct.pack("<16384I", *image)
    result = dict(
        sha256=sha(raw), size=len(raw), source_designs=sources, compilations=compilations,
        thread_template=dict(slot=2, sha256=sha(raw_thread)),
        application_thread_templates=[], phase="validate-genesis-format",
        image_format="church.peer-namespace-composition/v1",
        error="Invalid Genesis Namespace V2 header", lump_inputs_unchanged=True,
        live_hierarchy_unchanged=True, uart_correction=dict(base=0x40000040),
        pair_prepared=True, prepared=False)
    receipt = dict(imageHash=sha(raw), image=raw.hex(),
                   context=dict(format="church.peer-namespace-composition/v1", namespaces=members),
                   reports=reports)
    for filename_, value in (("result.json", result), ("private-pair-receipt.json", receipt),
                             ("current-review.json", dict(regression_tests=dict(
                                 passed=59, failed=1, existing_failure="Reproduced on baseline")))):
        (folder / filename_).write_text(json.dumps(value))
    (folder / "peer-composition.NOT-GENESIS.bin").write_bytes(raw)
    return folder


@pytest.fixture
def review(evidence):
    return create_pair_review(evidence, lambda raw: dict(
        api_definition=dict(name="ide.Example", methods=[dict(name="Run", index=0)]),
        source="Exact frozen source"))


def test_projection_preserves_units_nulls_templates_and_byte_forms(review):
    record, image = review
    assert record["schema"] == SCHEMA
    assert record["id"] == sha(image)
    assert record["status"]["v2BuildStatus"] == "not-built"
    assert record["bindingSummary"] == dict(
        boundReferences=2, unresolvedReferences=2, totalReferences=4,
        boundLumps=0, unresolvedLumps=2)
    first, peer = record["namespaces"]
    assert first["slots"][0]["descriptor"]["byteAddress"] == 0
    uart = first["slots"][-1]
    assert uart["descriptor"]["locationUnit"] == "byte"
    assert uart["descriptor"]["byteAddress"] == 0x40000040
    assert uart["descriptor"]["limitWords"] == 1
    lump = peer["slots"][2]
    assert lump["descriptor"]["byteAddress"] == (8192 + 512) * 4
    assert lump["binding"]["rows"][1]["newGT"] is None
    assert lump["binding"]["rows"][1]["permissions"] == "RW"
    assert lump["lump"]["canonicalWords"][-2] == 0
    assert lump["lump"]["boundWords"][-2] == 0x4a000004
    assert lump["lump"]["runtimeWords"] == lump["lump"]["boundWords"]
    assert lump["lump"]["embeddedSource"] == "Exact frozen source"
    assert record["threads"][0]["exactTemplateMatch"] is True
    assert record["threads"][1]["exactTemplateMatch"] is None
    assert all(t["poisonRootPreserved"] for t in record["threads"])
    assert next(c for c in record["checks"] if c["name"] == "Regression tests")["state"] == "baseline-failure"


def test_display_name_preserves_frozen_review_and_image(tmp_path, review):
    record, image = review
    identifier = publish_review(tmp_path, record, image)
    folder = tmp_path / identifier
    before = {name: (folder / name).read_bytes()
              for name in ("review.json", "image.bin", "manifest.json")}
    (folder / "display.json").write_text(json.dumps(dict(name="FirstDualNamespaceTG")))
    named = read_review(tmp_path, identifier)
    assert named["label"] == "FirstDualNamespaceTG"
    assert named["originalLabel"] == record["label"]
    assert catalog(tmp_path)[0]["label"] == "FirstDualNamespaceTG"
    assert named["id"] == identifier
    assert named["status"] == record["status"]
    assert all((folder / name).read_bytes() == raw for name, raw in before.items())


def test_export_rejects_mismatched_retained_image(evidence):
    path = evidence / "peer-composition.NOT-GENESIS.bin"
    path.write_bytes(b"\x01" + path.read_bytes()[1:])
    with pytest.raises(ValueError, match="inconsistent image"):
        create_pair_review(evidence, lambda _: {})


def test_export_rejects_canonical_byte_substitution(evidence):
    path = evidence / "ide.Example.1.12345678.lump"
    path.write_bytes(b"\x00" * 256)
    with pytest.raises(ValueError, match="canonical LUMP hash"):
        create_pair_review(evidence, lambda _: {})


def test_read_only_routes_and_exact_catalog_identity(tmp_path, review):
    record, image = review
    root = tmp_path / "catalog"
    identifier = publish_review(root, record, image)
    app = Flask(__name__)
    register(app, SimpleNamespace(PRIVATE_BUILD_REVIEWS_DIR=root))
    client = app.test_client()
    listing = client.get("/api/development-image/private-reviews")
    assert listing.status_code == 200
    assert listing.headers["Cache-Control"] == "no-store"
    assert listing.json["entries"][0]["id"] == identifier
    detail = client.get("/api/development-image/private-reviews/" + identifier)
    assert detail.status_code == 200
    assert detail.json["imageWords"] == record["imageWords"]
    assert detail.json["status"]["installed"] is False
    assert client.post("/api/development-image/private-reviews").status_code == 405
    assert client.post("/api/development-image/private-reviews/" + identifier).status_code == 405
    assert client.get("/api/development-image/private-reviews/not-an-id").status_code == 409
    assert catalog(tmp_path / "absent") == []


@pytest.mark.parametrize("filename", ["review.json", "image.bin", "manifest.json"])
def test_tampering_is_not_silently_accepted(tmp_path, review, filename):
    record, image = review
    identifier = publish_review(tmp_path, record, image)
    path = tmp_path / identifier / filename
    raw = bytearray(path.read_bytes())
    raw[0] ^= 1
    path.write_bytes(raw)
    with pytest.raises((ValueError, UnicodeDecodeError)):
        read_review(tmp_path, identifier)


def test_review_storage_rejects_links_and_republication_does_not_overwrite(tmp_path, review):
    record, image = review
    root = tmp_path / "catalog"
    identifier = publish_review(root, record, image)
    original = (root / identifier / "review.json").read_bytes()
    different = copy.deepcopy(record)
    different["label"] = "Do not replace the retained label"
    assert publish_review(root, different, image) == identifier
    assert (root / identifier / "review.json").read_bytes() == original
    linked = tmp_path / "linked"
    linked.symlink_to(root, target_is_directory=True)
    with pytest.raises(ValueError, match="Linked"):
        read_review(linked, identifier)
    with pytest.raises(ValueError, match="valid retained"):
        read_review(root, "../outside")


def test_file_links_are_rejected(tmp_path, review):
    record, image = review
    identifier = publish_review(tmp_path, record, image)
    folder = tmp_path / identifier
    original = folder / "review.json"
    target = folder / "other.json"
    original.rename(target)
    original.symlink_to(target)
    with pytest.raises(ValueError, match="linked review evidence"):
        read_review(tmp_path, identifier)
