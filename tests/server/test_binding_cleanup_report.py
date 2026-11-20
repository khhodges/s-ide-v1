"""Read-only diagnostics for private bindings, using disposable stores only."""
import json

import pytest

from test_peer_namespace_composition import pair
from test_design_simulation import setup_design, isolated_lumps
from test_peer_binding_cleanup import stale_pair, path, local_keys
from server.binding_cleanup import cleanup_bindings


def contents(root):
    return {str(p.relative_to(root)): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


def reasons(report, relative):
    return next(item["reasons"] for item in report["retained"]
                if item["path"] == relative)


@pytest.mark.parametrize("reference", ["key", "imageHash"])
def test_report_explains_pair_evidence_and_dependencies_without_writes(pair, reference):
    store, _, old, current = stale_pair(pair)
    evidence = store.lumps / "prepared.json"
    evidence.write_text(json.dumps({"composition": old[reference]}))
    before = contents(store.lumps)
    result = cleanup_bindings(store.lumps, dry_run=True)
    assert result["ok"] and result["complete"]
    assert not result["blockers"]
    assert contents(store.lumps) == before
    old_reasons = reasons(result, str(path(store, old).relative_to(store.lumps)))
    assert any(r["reason"] == "prepared_image_evidence"
               and r["source"] == str(evidence)
               and r["matchedBy"] == ("receiptKey" if reference == "key" else "imageHash")
               for r in old_reasons)
    current_reasons = reasons(result, str(path(store, current).relative_to(store.lumps)))
    assert any(r["reason"] == "exact_saved_pair" and len(r["members"]) == 2
               for r in current_reasons)
    for key in local_keys(old):
        assert any(r["reason"] == "transitive_receipt_reference"
                   and r["source"] == str(path(store, old))
                   for r in reasons(result, f".binding-previews/{key}.json"))
    counts = result["counts"]
    assert counts["receiptsInspected"] == 2
    assert counts["retained"] == len(result["retained"])
    assert counts["candidates"] == len(result["deleted"])
    assert counts["retainedByReason"]["exact_saved_pair"] == 1
    assert counts["retainedByReason"]["prepared_image_evidence"] == 1
    assert counts["retainedByKind"]["receipt"] == 2
    assert cleanup_bindings(store.lumps, dry_run=True) == result


def test_transitive_receipt_reason_names_parent(pair):
    store, _, old, current = stale_pair(pair)
    current["reports"][0]["retainedComposition"] = old["key"]
    path(store, current).write_text(json.dumps(current))
    result = cleanup_bindings(store.lumps, dry_run=True)
    entries = reasons(result, str(path(store, old).relative_to(store.lumps)))
    assert any(r["reason"] == "transitive_receipt_reference"
               and r["source"] == str(path(store, current)) for r in entries)
    assert not any(r["reason"] == "exact_saved_pair" for r in entries)


@pytest.mark.parametrize("defect", ["json", "receipt", "saved_design", "linked_directory"])
def test_blocked_dry_run_is_incomplete_and_never_proposes_deletion(pair, defect, tmp_path):
    store, peer, old, _ = stale_pair(pair)
    if defect == "json":
        (store.lumps / "prepared.json").write_text("{")
    elif defect == "receipt":
        path(store, old).write_text("{}")
    elif defect == "saved_design":
        peer.write_text("{")
    else:
        outside = tmp_path / "outside"
        outside.mkdir()
        (store.lumps / ".symbolic-bindings").symlink_to(outside, target_is_directory=True)
    before = contents(store.lumps)
    result = cleanup_bindings(store.lumps, dry_run=True)
    assert not result["ok"] and not result["complete"]
    assert result["deleted"] == []
    assert result["counts"]["candidates"] == 0
    assert result["counts"]["blockers"] == 1
    assert result["blockers"][0]["reason"] == "invalid_input"
    assert result["blockers"][0]["source"]
    assert result["blockers"][0]["message"]
    assert contents(store.lumps) == before
    with pytest.raises((ValueError, OSError)):
        cleanup_bindings(store.lumps)
