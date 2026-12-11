"""Read-only IDE inspection checks for the Genesis HDMI monitor diagnostic Namespace."""
import hashlib

from flask import Flask
import pytest

from server import hdmi_diagnostic_namespace as hdmi_diag
from server.artifact_revisions import RevisionStore
from server.testing_build_dna import install


def test_hdmi_diagnostic_capsule_and_slots():
    raw, capsule = hdmi_diag.read_capsule()
    assert len(raw) == 131072
    assert hashlib.sha256(raw).hexdigest() == hdmi_diag.IMAGE_HASH
    assert capsule["name"] == "HDMIMonitorDiagnostic"
    assert [item["name"] for item in hdmi_diag.catalog()] == ["HDMIMonitorDiagnostic"]

    ns_id = hdmi_diag.identifier()
    view = hdmi_diag.inspect(ns_id)
    assert view["ok"] and view["readOnly"] and view["inspectionOnly"]
    slots = {row["slot"]: row for row in view["rows"]}
    assert set(slots) == {0, 1, 3, 4, 6, 9}
    assert slots[3]["kind"] == "mmio" and slots[3]["byteAddress"] == 0x40000500
    assert slots[4]["kind"] == "mmio" and slots[4]["byteAddress"] == 0x40000040
    assert slots[6]["boot"] is True

    art = hdmi_diag.slot_artifact(ns_id, 6)
    assert art["ok"] and art["capability_names"] == ["self", "GenesisHDMI", "GenesisUART"]
    assert len(art["diagnostic_edges"]) == 3


def test_hdmi_diagnostic_appears_in_testing_build_dna(tmp_path):
    store = RevisionStore(str(tmp_path / "revisions"))
    app = Flask("hdmi-dna-test")
    install(app, lambda: store)
    client = app.test_client()

    cat = client.get("/api/testing/build-dna").get_json()
    ns_id = hdmi_diag.identifier()
    hdmi_entry = next((n for n in cat["namespaces"] if n["id"] == ns_id), None)
    assert hdmi_entry is not None
    assert hdmi_entry["label"] == "HDMIMonitorDiagnostic"
    assert hdmi_entry["featured"] is True
    assert isinstance(hdmi_entry.get("createdAt"), str) and hdmi_entry["createdAt"].endswith("Z")
    # Key named frozen images must come before non-featured historical snapshots.
    featured_flags = [bool(n.get("featured")) for n in cat["namespaces"]]
    if False in featured_flags:
        assert all(featured_flags[:featured_flags.index(False)])

    graph = client.get(f"/api/testing/build-dna?namespace={ns_id}").get_json()
    assert graph["ok"] and graph["status"] == "available"
    assert {n["slot"] for n in graph["nodes"]} == {0, 1, 3, 4, 6, 9}
    assert any(e["targetSlot"] == 3 for e in graph["edges"])
    assert any(e["targetSlot"] == 4 for e in graph["edges"])
