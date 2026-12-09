"""Offline identity/selection checks; never import the live application."""
import ast
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

from flask import Flask, jsonify, request
import pytest

from server import named_diagnostic_namespaces as diagnostic
from server.namespace_design_copies import viewer_catalog, resolve_store
from server.development_image_view import register, inspect as inspect_image
from server.artifact_revisions import RevisionStore
from server.testing_build_dna import install


@pytest.fixture
def backend(tmp_path):
    state = tmp_path / "ns-state.json"
    state.write_text('{"abstractions":[]}')
    return SimpleNamespace(NS_STATE_PATH=str(state), LUMPS_DIR=str(tmp_path),
                           _BUILD_SNAPSHOTS_DIR=str(tmp_path / "builds"),
                           _artifact_revision_store=lambda: RevisionStore(str(tmp_path / "revisions")),
                           _namespace_commit_guard=nullcontext)


def test_exact_bytes_and_names_survive_without_generated_directory():
    raw, payload = diagnostic.read_capsule()
    assert len(raw) == 131072 and hashlib.sha256(raw).hexdigest() == diagnostic.IMAGE_HASH
    assert len(payload) == 256
    assert [r["name"] for r in diagnostic.catalog()] == ["NamespaceOne", "NamespaceTwo"]
    assert diagnostic.identifier(0) != diagnostic.identifier(1)


@pytest.mark.parametrize("region,slot", [(0, 3), (0, 4), (0, 5), (0, 7), (0, 10), (0, 11), (1, 7)])
def test_exact_diagnostic_slot_source_and_capabilities(region, slot, backend):
    value = diagnostic.identifier(region)
    data = diagnostic.slot_artifact(value, slot)
    assert data["source_snapshot"] and data["api_snapshot"]
    assert data["binary_hash"] == hashlib.sha256(
        __import__("struct").pack(f"<{len(data['words'])}I", *data["words"])).hexdigest()
    assert len(data["diagnostic_edges"]) == (data["words"][0] & 255)
    assert all(edge["name"] and edge["targetName"] for edge in data["diagnostic_edges"])
    app = Flask(__name__)
    register(app, backend)
    response = app.test_client().get(f"/api/namespace/diagnostic/{value}/slot/{slot}")
    assert response.status_code == 200 and response.get_json() == data
    if slot == 5:
        assert "absent from original image" in data["provenance"]
        assert "Separate" in data["provenance"]


def test_diagnostic_slot_does_not_fall_back_to_library(backend):
    with pytest.raises(ValueError):
        diagnostic.slot_artifact(diagnostic.identifier(1), 3)
    with pytest.raises(ValueError):
        diagnostic.slot_artifact(diagnostic.identifier(0), 14)
    with pytest.raises(ValueError):
        diagnostic.slot_artifact("x"*32, 3)


@pytest.mark.parametrize("index", (0, 1))
def test_selection_is_region_specific_read_only_and_does_not_relocate(index, backend):
    identifier = diagnostic.identifier(index)
    result = inspect_image(backend, identifier)
    assert result["objectEditorFingerprint"] == diagnostic.IMAGE_HASH
    assert result["name"] == diagnostic.NAMES[index]
    assert result["metadata"]["namespaceBaseByte"] == index * 65536
    assert result["imageSha256"] == diagnostic.IMAGE_HASH
    assert result["inspectionOnly"] and result["readOnly"]
    assert result["image"] is None and not result["releaseApproved"]
    assert next(r for r in result["rows"] if r["slot"] == 0)["name"] == diagnostic.NAMES[index]
    assert next(r for r in result["rows"] if r["slot"] == 1)["byteAddress"] == index * 65536 + 64
    with pytest.raises(ValueError, match="not an editable"):
        resolve_store("ascending", identifier, backend.LUMPS_DIR, backend.NS_STATE_PATH)
    assert not (Path(backend.LUMPS_DIR) / "design-drafts").exists()


def test_lazy_body_and_symbolic_reference_are_not_claimed_preloaded():
    view = diagnostic.inspect(diagnostic.identifier(0))
    target = next(r for r in view["rows"] if r["slot"] == 5)
    assert target["name"] == "test.Installed"
    assert target["byteAddress"] == 0xE000 and target["sizeBytes"] == 256
    assert target["policy"] == "Lazy" and target["residency"].startswith("Absent")
    reference = next(r for r in view["rows"] if r["slot"] == 6)
    assert reference["location"] is None and reference["sizeBytes"] is None
    receive = next(r for r in view["rows"] if r["slot"] == 12)
    assert receive["kind"] == "memory-range" and receive["sizeBytes"] == 65536
    peer = diagnostic.inspect(diagnostic.identifier(1))
    assert [r["slot"] for r in peer["rows"]] == [0, 1, 7]


def test_corrupted_capsule_is_rejected(tmp_path):
    value = json.loads(diagnostic.CAPSULE.read_text())
    value["imageSha256"] = "0" * 64
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(value))
    with pytest.raises(ValueError, match="integrity"):
        diagnostic.read_capsule(path)


def test_both_viewer_catalogs_and_graphs(backend):
    app = Flask(__name__)
    register(app, backend)
    install(app, backend._artifact_revision_store)
    client = app.test_client()
    development = client.get("/api/development-image/catalog").get_json()
    dna = client.get("/api/testing/build-dna").get_json()
    for index, name in enumerate(diagnostic.NAMES):
        identifier = diagnostic.identifier(index)
        assert next(r for r in development["entries"] if r["id"] == identifier)["name"] == name
        assert next(r for r in dna["namespaces"] if r["id"] == identifier)["label"] == name
        planned = client.get(f"/api/development-image/inspect?id={identifier}&planning=latest")
        assert planned.status_code == 200
        assert planned.get_json()["planning"] is True
        graph = client.get(f"/api/testing/build-dna?namespace={identifier}").get_json()
        assert graph["ok"] and graph["inspectionOnly"]
        assert next(n for n in graph["nodes"] if n["slot"] == 0)["name"] == name
        assert graph["installed"]["status"] == "unverified"
    target = next(n for n in diagnostic.graph(diagnostic.identifier(0))["nodes"] if n["slot"] == 5)
    assert target["availability"] != "in-image" and target["binaryHash"] is None


def test_editor_routes_allow_selection_but_reject_mutation(backend):
    """Run only these route definitions, without live-server import side effects."""
    app = Flask(__name__)
    tree = ast.parse(Path("server/app.py").read_text())
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                 and n.name in ("namespace_design_v1", "namespace_design_copies")]
    scope = dict(app=app, request=request, jsonify=jsonify,
                 LUMPS_DIR=backend.LUMPS_DIR, NS_STATE_PATH=backend.NS_STATE_PATH)
    exec(compile(ast.Module(body=functions, type_ignores=[]), "server/app.py", "exec"), scope)
    client = app.test_client()
    choices = client.get("/api/namespace/design-copies").get_json()["copies"]
    assert {"NamespaceOne", "NamespaceTwo"}.issubset({c["name"] for c in choices})
    for index in (0, 1):
        identifier = diagnostic.identifier(index)
        url = f"/api/namespace/design-v1?profile=ascending&design={identifier}"
        result = client.get(url)
        assert result.status_code == 200 and result.get_json()["inspection"]["name"] == diagnostic.NAMES[index]
        blocked = client.put(url, json={"bind": True})
        assert blocked.status_code == 409 and blocked.get_json()["dataChanged"] is False
    assert set(diagnostic.NAMES).issubset({c["name"] for c in viewer_catalog(backend.NS_STATE_PATH)})
