"""Private receipt retention only; never exercise live history deletion."""
import concurrent.futures
import copy
import json
import os
import threading

import pytest
from test_peer_namespace_composition import pair, bind
from test_design_simulation import setup_design, isolated_lumps
from server.binding_cleanup import binding_lock, cleanup_bindings
from server.peer_namespace_composition import composition


def receipt(store):
    return composition(store, store.read_document())[1]


def stale_pair(pair):
    store, peer, _ = pair
    bind(store)
    old = receipt(store)
    document = json.loads(peer.read_text())
    document["rows"][0]["sequence"] += 1
    peer.write_text(json.dumps(document))
    bind(store)
    return store, peer, old, receipt(store)


def path(store, record):
    return store.lumps / ".peer-bindings" / (record["key"] + ".json")


def local_keys(record):
    return {item["snapshotKey"] for report in record["reports"]
            for item in report["lists"] if item.get("snapshotKey")}


def test_stale_receipt_and_only_unreachable_snapshots_retire(pair):
    store, peer, old, current = stale_pair(pair)
    originals = store.path.read_bytes(), peer.read_bytes()
    history = store.lumps / "untouched-history.lump"
    history.write_bytes(b"history must not change")
    preview = cleanup_bindings(store.lumps, dry_run=True)
    assert str(path(store, old).relative_to(store.lumps)) in preview["deleted"]
    assert path(store, old).exists()
    result = cleanup_bindings(store.lumps)
    assert result["deleted"] == preview["deleted"]
    assert not path(store, old).exists()
    assert path(store, current).exists()
    for key in local_keys(current):
        assert (store.lumps / ".binding-previews" / (key + ".json")).exists()
    for key in local_keys(old) - local_keys(current):
        assert not (store.lumps / ".binding-previews" / (key + ".json")).exists()
    assert (store.path.read_bytes(), peer.read_bytes()) == originals
    assert history.read_bytes() == b"history must not change"
    assert cleanup_bindings(store.lumps)["deleted"] == []


@pytest.mark.parametrize("reference", ["key", "imageHash"])
@pytest.mark.parametrize("external", [False, True])
def test_retained_evidence_protects_old_receipt_and_dependencies(pair, tmp_path, reference, external):
    store, _, old, _ = stale_pair(pair)
    evidence = (tmp_path / "frozen" if external else store.lumps / "prepared")
    evidence.mkdir()
    (evidence / "image.json").write_text(json.dumps({"composition": old[reference]}))
    cleanup_bindings(store.lumps, frozen_root=evidence if external else None)
    assert path(store, old).exists()
    for key in local_keys(old):
        assert (store.lumps / ".binding-previews" / (key + ".json")).exists()


@pytest.mark.parametrize("defect", ["json", "schema", "hash", "symlink", "hardlink", "directory"])
def test_invalid_or_linked_receipts_abort_before_any_deletion(pair, tmp_path, defect):
    store, _, old, _ = stale_pair(pair)
    target = path(store, old)
    if defect == "json":
        target.write_text("{")
    elif defect == "schema":
        target.write_text("{}")
    elif defect == "hash":
        changed = copy.deepcopy(old)
        changed["imageHash"] = "0" * 64
        target.write_text(json.dumps(changed))
    elif defect in ("symlink", "hardlink"):
        outside = tmp_path / "linked.json"
        target.rename(outside)
        if defect == "symlink":
            target.symlink_to(outside)
        else:
            os.link(outside, target)
    else:
        folder = target.parent
        outside = tmp_path / "linked-folder"
        folder.rename(outside)
        folder.symlink_to(outside, target_is_directory=True)
    before = {str(p): p.read_bytes() for p in store.lumps.rglob("*.json")}
    with pytest.raises((ValueError, OSError)):
        cleanup_bindings(store.lumps)
    assert all(os.path.exists(p) and open(p, "rb").read() == data for p, data in before.items())


def test_deleted_saved_peer_does_not_pin_receipt(pair):
    store, peer, _ = pair
    bind(store)
    old = receipt(store)
    peer.unlink()
    cleanup_bindings(store.lumps)
    assert not path(store, old).exists()


@pytest.mark.parametrize("transitive", [False, True])
def test_current_explicit_reference_expands_all_dependencies(pair, transitive):
    if transitive:
        store, _, old, current = stale_pair(pair)
        current["reports"][0]["retainedComposition"] = old["key"]
        path(store, current).write_text(json.dumps(current))
        protected = [old, current]
    else:
        store, _, _ = pair
        bind(store)
        current = receipt(store)
        protected = [current]
    (store.lumps / "prepared.json").write_text(json.dumps({"key": current["key"]}))
    for dry_run in (True, False):
        result = cleanup_bindings(store.lumps, dry_run=dry_run)
        assert result["ok"]
        for record in protected:
            assert path(store, record).exists()
            assert str(path(store, record).relative_to(store.lumps)) not in result["deleted"]
            for key in local_keys(record):
                snapshot = store.lumps / ".binding-previews" / (key + ".json")
                assert snapshot.exists()
                assert str(snapshot.relative_to(store.lumps)) not in result["deleted"]


def test_evidence_publication_and_cleanup_share_lock(pair):
    store, _, old, _ = stale_pair(pair)
    started = threading.Event()
    def clean():
        started.set()
        return cleanup_bindings(store.lumps)
    with concurrent.futures.ThreadPoolExecutor() as executor:
        with binding_lock(store.lumps):
            future = executor.submit(clean)
            assert started.wait(5)
            assert not future.done()
            (store.lumps / "prepared.json").write_text(json.dumps({"key": old["key"]}))
        assert future.result(timeout=20)["ok"]
    assert path(store, old).exists()


@pytest.mark.parametrize("rooted", [False, True])
def test_receipt_graph_follows_rooted_links_not_unrooted_cycles(pair, rooted):
    store, peer, first, second = stale_pair(pair)
    document = json.loads(peer.read_text())
    document["rows"][0]["sequence"] += 1
    peer.write_text(json.dumps(document))
    bind(store)
    for record, other in ((first, second), (second, first)):
        record["reports"][0]["retainedComposition"] = other["key"]
        path(store, record).write_text(json.dumps(record))
    evidence = store.lumps.parent / "explicit-reference.json"
    if rooted:
        evidence.write_text(json.dumps({"composition": first["key"]}))
    cleanup_bindings(store.lumps, reference_paths=[evidence])
    assert path(store, first).exists() == rooted
    assert path(store, second).exists() == rooted


def test_concurrent_bind_commits_before_cleanup_marks(pair, monkeypatch):
    import server.peer_namespace_composition as module
    store, peer, old, _ = stale_pair(pair)
    document = json.loads(peer.read_text())
    document["rows"][0]["sequence"] += 1
    peer.write_text(json.dumps(document))
    assembling, release, cleaning = threading.Event(), threading.Event(), threading.Event()
    original = module._assemble
    def paused(*args):
        result = original(*args)
        assembling.set()
        assert release.wait(20)
        return result
    def clean():
        cleaning.set()
        return cleanup_bindings(store.lumps)
    monkeypatch.setattr(module, "_assemble", paused)
    with concurrent.futures.ThreadPoolExecutor() as executor:
        binding = executor.submit(bind, store)
        assert assembling.wait(20)
        cleanup = executor.submit(clean)
        assert cleaning.wait(5)
        try:
            assert not cleanup.done()
        finally:
            release.set()
        assert binding.result(timeout=20)["persisted"]
        assert cleanup.result(timeout=20)["ok"]
    current = receipt(store)
    assert path(store, current).exists()
    assert not path(store, old).exists()
