import base64
from contextlib import nullcontext
import copy
import json
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, request
import pytest

from server.library_promotion import (
    FORMAT, apply, canonical, export_package, preview, sha, unpack,
)
from server.namespace_design_v1 import FORMAT as NS_FORMAT
from server.official_library_storage import (
    DurableLibrary, PREFIX, capture, write_files,
)
from server.library_promotion_routes import install
from server.change_confirmation import protected_request

A, B = "a" * 32, "b" * 32
RAW = b"exact saved canonical binary"
NAME = "ide.Example.1.12345678.lump"


def test_only_read_only_promotion_preview_is_exempt():
    assert not protected_request("/api/namespace/promotion/preview", "POST")
    assert protected_request("/api/namespace/promotion/import", "POST")
    assert not protected_request("/api/namespace/promotion/export", "GET")


def fixture(root, peers=False):
    root.mkdir(parents=True, exist_ok=True)
    catalog = [{"filename": NAME, "token": "12345678", "abstraction": "ide.Example"}]
    (root / "manifest.json").write_bytes(canonical(catalog))
    (root / NAME).write_bytes(RAW)
    for identifier, name in ((A, "Boot.Services"), (B, "Application")):
        doc = dict(format=NS_FORMAT, capacityWords=16384, slotCount=64,
                   outputProfile="api", rows=[
                       dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0, boot=False),
                       dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0, boot=False, words=256),
                       dict(slot=4, name="ide.Example", kind="lump", policy="Lazy", sequence=0, boot=False,
                            selection=dict(filename=NAME, binaryHash=sha(RAW), token="12345678", revision=1)),
                       dict(slot=11, name="ide.Amoeba", kind="lump", policy="Resident", sequence=0, boot=True),
                   ])
        if peers:
            doc["rows"].append(dict(slot=12, name="peer", kind="namespace-reference",
                policy="Resident", sequence=0, boot=False,
                peer=dict(profile="ascending", designId=B if identifier == A else A)))
        folder = root / "design-drafts" / "copies" / identifier
        folder.mkdir(parents=True)
        (folder / "metadata.json").write_bytes(canonical(dict(id=identifier, name=name, profile="ascending")))
        (folder / "design.json").write_bytes(canonical(doc))
    return root


class MemoryStorage:
    def __init__(self):
        self.objects = {}
        self.fail = False

    def exists(self, name):
        return name in self.objects

    def download_as_bytes(self, name):
        return self.objects[name]

    def upload_from_bytes(self, name, data):
        if self.fail:
            raise OSError("storage offline")
        self.objects[name] = data

    def load_head(self):
        raw = self.objects.get(PREFIX + "head.json")
        return raw, sha(raw) if raw is not None else 0

    def compare_head(self, generation, raw):
        if self.load_head()[1] != generation:
            raise ValueError("Storage generation changed")
        self.upload_from_bytes(PREFIX + "head.json", raw)


def test_exact_peer_closure_and_unfinished_entries(tmp_path):
    root = fixture(tmp_path / "source", peers=True)
    before = capture(root)
    package = export_package(root, A)
    _, designs = unpack(package)
    assert set(designs) == {A, B}
    assert len(package["catalog"]) == 1
    assert base64.b64decode(package["files"][NAME]["base64"]) == RAW
    assert len(preview(root, package)["unfinished"]) == 2
    assert capture(root) == before


def test_review_cas_and_explicit_replacement(tmp_path):
    source = fixture(tmp_path / "source")
    destination = tmp_path / "destination"
    destination.mkdir()
    (destination / "manifest.json").write_text("[]")
    package = export_package(source, A)
    review = preview(destination, package)
    writes, _ = apply(destination, package, review["review"])
    write_files(destination, writes)
    assert (destination / NAME).read_bytes() == RAW
    assert export_package(destination, A) == package
    changed = copy.deepcopy(package)
    path = f"design-drafts/copies/{A}/metadata.json"
    raw = canonical(dict(id=A, name="New name", profile="ascending"))
    changed["files"][path] = dict(base64=base64.b64encode(raw).decode(), sha256=sha(raw))
    review = preview(destination, changed)
    assert review["replacements"]
    with pytest.raises(ValueError, match="explicit confirmation"):
        apply(destination, changed, review["review"])
    writes, _ = apply(destination, changed, review["review"], True)
    (destination / "manifest.json").write_text("[ ]")
    with pytest.raises(ValueError, match="changed"):
        apply(destination, changed, review["review"], True)


def test_reject_tampered_missing_and_unsafe_dependencies(tmp_path):
    package = export_package(fixture(tmp_path / "source", peers=True), A)
    bad = copy.deepcopy(package)
    bad["files"][NAME]["base64"] = base64.b64encode(b"changed").decode()
    with pytest.raises(ValueError, match="hash"):
        unpack(bad)
    bad = copy.deepcopy(package)
    del bad["files"][f"design-drafts/copies/{B}/design.json"]
    with pytest.raises(ValueError, match="peer"):
        unpack(bad)
    bad = copy.deepcopy(package)
    bad["files"]["../escape.json"] = bad["files"][NAME]
    with pytest.raises(ValueError, match="Invalid promotion file"):
        unpack(bad)
    bad = copy.deepcopy(package)
    del bad["files"][NAME]
    with pytest.raises(ValueError, match="missing"):
        unpack(bad)


def test_durable_restart_and_publish_recovery(tmp_path):
    source = fixture(tmp_path / "source")
    client = MemoryStorage()
    first = DurableLibrary(source, lambda: client, nullcontext)
    with first.transaction() as store:
        first.flush(store, capture(source))
    replacement = tmp_path / "new-publish"
    replacement.mkdir()
    (replacement / "manifest.json").write_text("[]")
    second = DurableLibrary(replacement, lambda: client, nullcontext)
    with second.transaction():
        assert capture(replacement) == capture(source)
    assert export_package(replacement, A) == export_package(source, A)


def test_failed_storage_fences_then_finishes_pending_save(tmp_path):
    root = fixture(tmp_path / "source")
    client = MemoryStorage()
    library = DurableLibrary(root, lambda: client, nullcontext)
    with library.transaction() as store:
        library.flush(store, capture(root))
    (root / NAME).write_bytes(b"new saved bytes")
    library.pending = True
    client.fail = True
    with pytest.raises(OSError):
        with library.transaction():
            pytest.fail("Must not admit requests while durable writes fail")
    client.fail = False
    with library.transaction():
        assert not library.pending
    restored = tmp_path / "restored"
    restored.mkdir()
    with DurableLibrary(restored, lambda: client, nullcontext).transaction():
        assert (restored / NAME).read_bytes() == b"new saved bytes"


def test_changed_remote_head_does_not_overwrite(tmp_path):
    root = fixture(tmp_path / "source")
    client = MemoryStorage()
    library = DurableLibrary(root, lambda: client, nullcontext)
    with library.transaction() as store:
        library.flush(store, capture(root))
    client.objects[PREFIX + "head.json"] = canonical({"sha256": "f" * 64})
    with pytest.raises(ValueError, match="elsewhere"):
        library.flush(client, capture(root) | {"other.json": "e30="})
    assert json.loads(client.objects[PREFIX + "head.json"])["sha256"] == "f" * 64


def test_authenticated_routes_and_durable_import(tmp_path):
    root = fixture(tmp_path / "source", peers=True)
    app = Flask(__name__)
    app.secret_key = "public-test-fixture-signing-key"
    mode = {"development": True}
    backend = SimpleNamespace(
        LUMPS_DIR=str(root),
        _is_development_mode=lambda: mode["development"],
        _is_ide_design_request=lambda: request.is_json and request.headers.get("X-Requested-With") == "NamespaceDesign",
    )
    memory = MemoryStorage()
    library = DurableLibrary(root, lambda: memory, nullcontext)
    app.extensions["official_library"] = library
    @app.post("/api/namespace/test-save")
    def ordinary_save():
        (Path(backend.LUMPS_DIR) / "saved.json").write_bytes(canonical(request.get_json()))
        return {"ok": True}
    install(app, backend)
    client = app.test_client()
    headers = {"X-Requested-With": "NamespaceDesign"}
    exported = client.get("/api/namespace/promotion/export?design=" + A).json
    assert set(exported) == {"package", "attestation"}
    response = client.post("/api/namespace/promotion/preview", json=exported, headers=headers)
    assert response.status_code == 200
    review = response.json["review"]
    payload = dict(package=exported, review=review, confirm=True)
    assert client.post("/api/namespace/promotion/import", json=payload, headers=headers).status_code == 409
    altered = copy.deepcopy(exported)
    altered["package"]["catalog"][0]["token"] = "ffffffff"
    assert client.post("/api/namespace/promotion/preview", json=altered, headers=headers).status_code == 409
    assert client.post("/api/namespace/promotion/preview", json=exported).status_code == 403
    destination = tmp_path / "official"
    destination.mkdir()
    (destination / "manifest.json").write_text("[]")
    backend.LUMPS_DIR = str(destination)
    library.root = destination
    mode["development"] = False
    result = client.post("/api/namespace/promotion/preview", json=exported, headers=headers)
    assert not list(destination.glob("design-drafts/copies/*/metadata.json"))
    assert not memory.objects, "Preview is read-only even on the official site"
    payload["review"] = result.json["review"]
    assert client.post("/api/namespace/promotion/import", json=payload, headers=headers).status_code == 200
    assert PREFIX + "head.json" in memory.objects
    assert (destination / NAME).read_bytes() == RAW
    assert client.post("/api/namespace/test-save", json={"saved": True}).status_code == 200
    restored = tmp_path / "another-publish"
    restored.mkdir()
    with DurableLibrary(restored, lambda: memory, nullcontext).transaction():
        assert (restored / NAME).read_bytes() == RAW
        assert json.loads((restored / "saved.json").read_text()) == {"saved": True}
    memory.fail = True
    response = client.post("/api/namespace/test-save", json={"saved": "new"})
    assert response.status_code == 503 and response.json["dataChanged"] is True
    assert client.get("/api/namespace/promotion/status").status_code == 503
    memory.fail = False
    assert client.get("/api/namespace/promotion/status").status_code == 200
    with DurableLibrary(restored, lambda: memory, nullcontext).transaction():
        assert json.loads((restored / "saved.json").read_text()) == {"saved": "new"}


def test_storage_generation_race_preserves_other_head(tmp_path):
    root = fixture(tmp_path / "source")
    client = MemoryStorage()
    library = DurableLibrary(root, lambda: client, nullcontext)
    original = client.compare_head
    def raced(generation, raw):
        client.objects[PREFIX + "head.json"] = canonical({"sha256": "e" * 64})
        original(generation, raw)
    client.compare_head = raced
    with pytest.raises(ValueError, match="generation"):
        with library.transaction() as store:
            library.flush(store, capture(root))
    assert json.loads(client.objects[PREFIX + "head.json"])["sha256"] == "e" * 64


def test_source_companion_is_part_of_exact_dependency_closure(tmp_path):
    root = fixture(tmp_path / "source")
    bundle = dict(schema=3, primary_sha256=sha(RAW), profiles={"full": {"test": True}})
    bundle_id = sha(json.dumps(bundle, sort_keys=True).encode())
    bundle["bundle_id"] = bundle_id
    (root / (bundle_id + ".variants.json")).write_bytes(canonical(bundle))
    catalog = json.loads((root / "manifest.json").read_text())
    catalog[0]["variant_bundle_id"] = bundle_id
    (root / "manifest.json").write_bytes(canonical(catalog))
    package = export_package(root, A)
    assert bundle_id + ".variants.json" in package["files"]
    del package["files"][bundle_id + ".variants.json"]
    with pytest.raises(ValueError, match="source companion"):
        unpack(package)
