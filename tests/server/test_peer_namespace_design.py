"""Peer references preserve design identity without allocating runtime authority."""
import copy
import json

import pytest

from server.namespace_design_v1 import DesignStore, project, validate


SELF = "a" * 32
PEER = "b" * 32


def document():
    return dict(format="ascending-nst-metadata-slot0-v1", capacityWords=16384,
                slotCount=32, outputProfile="api", rows=[
                    dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
                    dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0, words=256),
                    dict(slot=4, name="ide.Boot", kind="lump", policy="Lazy", sequence=0, boot=True),
                ])


def reference():
    return dict(slot=12, name="AliceMallory.Application", kind="namespace-reference",
                policy="Resident", sequence=0, boot=False, authoring={"kind": "entry"},
                peer={"profile": "ascending", "designId": PEER})


def test_peer_blocker_names_every_row_and_explains_real_limitation():
    from server.namespace_design_v1 import require_no_unbound_peers
    candidate = document()
    candidate["rows"] += [reference(), dict(reference(), slot=15, name="Other.Application")]
    with pytest.raises(ValueError) as failure:
        require_no_unbound_peers(candidate)
    message = str(failure.value)
    assert "NS[12] AliceMallory.Application" in message
    assert "NS[15] Other.Application" in message
    assert "does not implement runtime binding" in message
    assert "not an invalid row or a missing approval" in message
    assert "Save design only" in message
    assert "retrying unchanged will not resolve" in message


@pytest.fixture
def stores(tmp_path):
    copies = tmp_path / "design-drafts" / "copies"
    for identifier, name in [(SELF, "Boot.Services"), (PEER, "AliceMallory.Application")]:
        folder = copies / identifier
        folder.mkdir(parents=True)
        (folder / "metadata.json").write_text(json.dumps(dict(id=identifier, name=name, profile="ascending")))
        (folder / "design.json").write_text(json.dumps(document()))
    return (DesignStore(copies / SELF / "design.json", tmp_path, tmp_path / "ns-state.json"),
            copies / PEER / "design.json")


def test_saved_reference_preserves_target_and_does_not_allocate(stores):
    store, peer_path = stores
    peer_bytes = peer_path.read_bytes()
    before = store.read()
    candidate = copy.deepcopy(before["document"])
    candidate["rows"].append(reference())
    result = store.save(dict(document=candidate, fingerprint=before["fingerprint"], bind=False))
    assert store.read()["document"] == candidate
    row = next(r for r in result["projection"]["rows"] if r["slot"] == 12)
    assert row["allocationWords"] == 0
    assert row["location"] is None and row["limit"] is None and row["unresolved"]
    assert row["peerTarget"]["name"] == "AliceMallory.Application"
    assert row["peerTarget"]["tableWords"] == 128
    assert result["projection"]["usedWords"] == before["projection"]["usedWords"]
    assert peer_path.read_bytes() == peer_bytes
    # Removing the local reference never deletes or changes the peer.
    store.save(dict(document=before["document"], fingerprint=result["fingerprint"], bind=False))
    assert peer_path.read_bytes() == peer_bytes


def test_bind_and_prepare_reject_reference_before_artifact_processing(stores):
    from server.namespace_binding_report import binding_report
    from server.namespace_binding_targets import non_lump_rows
    from server.design_simulation import stage
    store, _ = stores
    before = store.read()
    candidate = copy.deepcopy(before["document"])
    candidate["rows"].append(reference())
    exact = store.path.read_bytes()
    with pytest.raises(ValueError, match="design-only and unbound"):
        store.save(dict(document=candidate, fingerprint=before["fingerprint"], bind=True))
    for bind_now in (True, False):
        with pytest.raises(ValueError, match="design-only and unbound"):
            binding_report(candidate, store.lumps, "unused", bind_now=bind_now)
    with pytest.raises(ValueError, match="design-only and unbound"):
        non_lump_rows(candidate)
    with pytest.raises(ValueError, match="design-only and unbound"):
        stage({}, candidate, store.lumps, 4)
    assert store.path.read_bytes() == exact


@pytest.mark.parametrize("change", [
    {"peer": {"profile": "ascending", "designId": "../escape"}},
    {"peer": {"profile": "legacy", "designId": PEER}},
    {"peer": {"profile": "ascending", "designId": PEER, "rights": "RW"}},
    {"address": 0}, {"limit": 31}, {"words": 128}, {"selection": {}},
    {"boot": True}, {"policy": "Lazy"},
])
def test_reference_rejects_fabricated_authority(change):
    candidate = document()
    row = reference()
    row.update(change)
    candidate["rows"].append(row)
    with pytest.raises(ValueError):
        validate(candidate)


def test_missing_self_and_changed_targets(stores):
    store, peer_path = stores
    before = store.read()
    for identifier in (SELF, "c" * 32):
        candidate = copy.deepcopy(before["document"])
        row = reference()
        row["peer"]["designId"] = identifier
        candidate["rows"].append(row)
        with pytest.raises((ValueError, OSError)):
            store.save(dict(document=candidate, fingerprint=before["fingerprint"], bind=False))
    candidate = copy.deepcopy(before["document"])
    candidate["rows"].append(reference())
    saved = store.save(dict(document=candidate, fingerprint=before["fingerprint"], bind=False))
    # Reciprocal design references do not cause recursive reads or allocation.
    peer_doc = document()
    reciprocal = reference()
    reciprocal.update(name="Boot.Services", peer={"profile": "ascending", "designId": SELF})
    peer_doc["rows"].append(reciprocal)
    peer_path.write_text(json.dumps(peer_doc))
    assert store.read()["document"] == candidate
    peer_path.unlink()
    read = store.read()
    row = next(r for r in read["projection"]["rows"] if r["slot"] == 12)
    assert row["peerError"] and row["unresolved"]
    assert read["fingerprint"] == saved["fingerprint"]
    # Existing unavailable targets remain inspectable; no silent retargeting.
    assert project(candidate, store.lumps)["usedWords"] == 384
