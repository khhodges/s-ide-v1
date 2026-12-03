"""Real compiler-admitted pair fixture; all designs and artifacts are disposable."""
import copy
import hashlib
import json
import struct

import pytest
from test_design_simulation import setup_design, isolated_lumps
from server.namespace_design_v1 import DesignStore, digest
from server.peer_namespace_composition import composition, validate_composition
from server.development_image_prepare import build_saved_design

A, B = "a" * 32, "b" * 32


@pytest.fixture
def pair(setup_design):
    root, client, doc, _, save = setup_design
    folder = root / "design-drafts" / "copies"
    docs = [copy.deepcopy(doc), copy.deepcopy(doc)]
    docs[1]["rows"][0]["sequence"] = 7
    docs[1]["rows"][-1]["sequence"] = 9
    for i, ident in enumerate((A, B)):
        path = folder / ident
        path.mkdir(parents=True)
        (path / "metadata.json").write_text(json.dumps(dict(id=ident, name=f"Pair {i}", profile="ascending")))
        docs[i]["rows"].append(dict(slot=12, name=f"ide.Peer{i}", kind="namespace-reference",
            policy="Resident", sequence=11 + i, peer=dict(profile="ascending", designId=(B, A)[i])))
        (path / "design.json").write_text(json.dumps(docs[i]))
    store = DesignStore(folder / A / "design.json", root, root / "ns-state.json")
    return store, folder / B / "design.json", client


def bind(store):
    doc = store.read_document()
    return store.save(dict(document=doc, fingerprint=digest(doc), bind=True))


def test_dormant_system_thread_does_not_block_pair_or_start_program(pair):
    store, peer, _client = pair
    document = json.loads(peer.read_text())
    document["rows"].append(dict(
        slot=13, name="SYSTEM.Thread", kind="thread", policy="Resident",
        sequence=5, words=256))
    peer.write_text(json.dumps(document))
    before_peer = peer.read_bytes()
    before_primary = store.path.read_bytes()
    result = bind(store)
    assert result["bindingRequested"]
    raw, record, _report = composition(store, store.read_document())
    words = struct.unpack(f"<{len(raw)//4}I", raw)
    namespace_base = record["context"]["namespaces"][1]["baseWord"]
    thread_base = words[namespace_base + 13 * 4]
    assert thread_base >= namespace_base
    from server.namespace_ascending_image import build_dormant_thread_lump
    assert words[thread_base:thread_base + 256] == struct.unpack(
        ">256I", build_dormant_thread_lump(allocation_words=256, stack_words=32))
    validate_composition(raw, record["context"])
    assert peer.read_bytes() == before_peer
    assert store.read_document() == json.loads(before_primary)
    assert json.loads(peer.read_text())["rows"][-1]["name"] == "SYSTEM.Thread"


def test_lazy_driver_and_actor_prepare_without_becoming_resident(pair, setup_design):
    """Saved Thread continuations may reference exact, still-unloaded Lazy LUMPs."""
    store, peer, _client = pair
    root, _, _, _, save = setup_design
    document = store.read_document()
    targets = []
    for slot, name in ((7, "ide.LazyDriver"), (8, "ide.LazyActor")):
        saved = save(
            f"abstraction {name} {{\ncapabilities {{ SELF E }}\n"
            "method Run {\nRETURN\n}\n}", name=name, language="english")
        target = dict(slot=slot, name=name, kind="lump", policy="Lazy",
                      sequence=slot + 1, selection=dict(
                          filename=saved["filename"], binaryHash=saved["binary_hash"],
                          token=saved["token"], revision=saved["lump_version"]))
        document["rows"].append(target)
        targets.append(target)
    for slot, name in ((3, "Thread.2"), (4, "Thread.3")):
        document["rows"].append(dict(
            slot=slot, name=name, kind="thread", policy="Resident",
            sequence=0, words=256,
            preparedThread=dict(entrySlot=7, actorSlot=8, entryNia=0)))
    store.path.write_text(json.dumps(document))
    before_peer = peer.read_bytes()
    binaries = {r["selection"]["filename"]:
                (root / r["selection"]["filename"]).read_bytes() for r in targets}

    result = bind(store)
    assert result["bindingRequested"]
    raw, record, _report = composition(store, store.read_document())
    words = struct.unpack(f"<{len(raw)//4}I", raw)
    from server.boot_image import thread_layout, THREAD_STO_OFFSET
    layout = thread_layout(256, 32)
    for slot in (3, 4):
        base = words[slot * 4]
        assert base, "The Thread itself must have a prepared body"
        sto = words[base + THREAD_STO_OFFSET] & 0xfff
        entry_gt = words[base + sto + 1]
        actor_gt = words[base + layout["caps_start"] + 1]
        assert entry_gt & 0xffff == 7
        assert (entry_gt >> 16) & 0x1ff == 8
        assert actor_gt & 0xffff == 8
        assert (actor_gt >> 16) & 0x1ff == 9
        assert (words[base + sto + 2] >> 13) & 0x7fff == 0
    for row in targets:
        assert words[row["slot"] * 4] == 0, "Lazy bodies must not be eagerly installed"
        binding = next(item for item in record["context"]["namespaces"][0]["artifactBindings"]
                       if item["slot"] == row["slot"])
        assert binding["binaryHash"] == row["selection"]["binaryHash"]
        assert binding["filename"] == row["selection"]["filename"]
    assert store.read_document() == document
    assert peer.read_bytes() == before_peer
    assert all((root / name).read_bytes() == raw for name, raw in binaries.items())


def test_exact_pair_bind_prepare_and_independent_words(pair):
    store, peer, client = pair
    originals = (store.path.read_bytes(), peer.read_bytes())
    result = bind(store)
    assert result["bindingReport"]["composition"]["capacityWords"] == 32768
    raw, record, report = composition(store, store.read_document())
    assert len(raw) == 128 * 1024
    words = struct.unpack("<32768I", raw)
    # Actual mLoad stored-word -> cached-byte conversion, then SWITCH metadata:
    target_word = words[12 * 4]
    assert target_word == 16384
    assert words[target_word + 1] == target_word * 4
    assert words[12 * 4 + 1] & 0x1fffff == 255
    assert words[12 * 4 + 1] >> 21 & 511 == 11
    assert words[target_word + 12 * 4] == 0  # reciprocal, not a duplicate table
    assert words[target_word + 5] >> 21 & 511 == 7
    # Same local slot 6, different locations and generations; no host slot map.
    assert words[24] < 16384 <= words[target_word + 24]
    assert words[25] >> 21 & 511 == 4
    assert words[target_word + 25] >> 21 & 511 == 9
    from server.boot_image import thread_layout
    homes = thread_layout(256, 32)["caps_start"]
    for base, generation in ((0, 4), (16384, 9)):
        assert words[words[base + 8] + homes] == 0x4a000006 | generation << 16
    identifier = "design:" + hashlib.sha256(store.path.read_bytes()).hexdigest()
    prepared = client.post("/api/development-image/prepare", json={"id": identifier})
    assert prepared.status_code == 200, prepared.json
    assert prepared.json["artifact_sha256"] == record["imageHash"]
    assert prepared.json["preparation_only"] and prepared.json["queued"] is False
    assert prepared.json["bindings_changed"] is False
    assert peer.read_bytes() == originals[1]
    assert store.read_document() == json.loads(originals[0])
    assert store.read(binding_preview=True)["bindingReport"]["composition"] == report["composition"]


def test_one_way_pair(pair):
    store, peer, _ = pair
    doc = json.loads(peer.read_text())
    doc["rows"] = [r for r in doc["rows"] if r["kind"] != "namespace-reference"]
    peer.write_text(json.dumps(doc))
    bind(store)
    raw, record, _ = composition(store, store.read_document())
    assert len(record["context"]["namespaces"]) == 2
    validate_composition(raw, record["context"])


def test_named_root_prepares_after_identical_duplicate(pair):
    from server.namespace_design_copies import duplicate
    store, _, client = pair
    bind(store)
    doc = store.read_document()
    duplicate(dict(profile="ascending", sourceId=A, fingerprint=digest(doc),
                   name="Identical copy"), store.lumps, store.legacy_path)
    identifier = "design:" + hashlib.sha256(store.path.read_bytes()).hexdigest()
    response = client.post("/api/development-image/prepare",
                           json=dict(id=identifier, selection="namespace:copy:" + A))
    assert response.status_code == 200, response.json
    assert response.json["composition"]["namespaces"][0]["identity"]["designId"] == A
    changed = copy.deepcopy(doc)
    changed["rows"][0]["sequence"] += 1
    store.path.write_text(json.dumps(changed))
    stale = client.post("/api/development-image/prepare",
                       json=dict(id=identifier, selection="namespace:copy:" + A))
    assert stale.status_code == 409 and "changed" in stale.json["error"]


def test_peer_leaf_mints_only_authored_zero_permission_gt(pair, setup_design):
    store, _, _ = pair
    save = setup_design[-1]
    saved = save("""abstraction ide.PeerCaller {
capabilities { SELF E, ide.Peer0 }
method Run() { HALT }
}""", name="ide.PeerCaller", language="javascript")
    doc = store.read_document()
    doc["rows"].append(dict(slot=13, name="ide.PeerCaller", kind="lump",
        policy="Resident", sequence=3, selection=dict(filename=saved["filename"],
            binaryHash=saved["binary_hash"], token=saved["token"], revision=saved["lump_version"])))
    store.path.write_text(json.dumps(doc))
    result = bind(store)
    item = next(r for r in result["bindingReport"]["lists"] if r["slot"] == 13)
    peer_row = next(r for r in item["rows"] if r["name"] == "ide.Peer0")
    assert peer_row["newGT"] == 0x02000000 | (11 << 16) | 12
    assert peer_row["permissions"] == ""


@pytest.mark.parametrize("mutation", ["peer", "root", "artifact", "deleted", "third"])
def test_changed_inputs_never_reuse_old_snapshot(pair, mutation):
    store, peer, _ = pair
    bind(store)
    if mutation == "artifact":
        path = store.lumps / store.read_document()["rows"][-2]["selection"]["filename"]
        path.write_bytes(path.read_bytes()[:-4] + b"oops")
    elif mutation == "deleted":
        peer.unlink()
    else:
        path = store.path if mutation == "root" else peer
        doc = json.loads(path.read_text())
        if mutation == "third":
            doc["rows"][-1]["peer"]["designId"] = "c" * 32
        else:
            doc["rows"][0]["sequence"] += 1
        path.write_text(json.dumps(doc))
    with pytest.raises((ValueError, OSError)):
        composition(store, store.read_document())


def test_unbound_pair_prepare_fails_without_writing(pair):
    store, _, client = pair
    identifier = "design:" + hashlib.sha256(store.path.read_bytes()).hexdigest()
    response = client.post("/api/development-image/prepare", json={"id": identifier})
    assert response.status_code == 409
    assert "Bind again" in response.json["error"]
    assert not (store.lumps / ".peer-bindings").exists()


def test_streaming_bind_endpoint_returns_pair_result(pair):
    store, _, client = pair
    client.get("/simulator/")
    doc = store.read_document()
    response = client.put("/api/namespace/design-v1?profile=ascending&design=" + A,
        json=dict(fingerprint=digest(doc), document=doc, bind=True),
        headers={"X-Requested-With": "NamespaceDesign", "Accept": "application/x-ndjson"})
    if response.status_code == 428:
        response = client.put("/api/namespace/design-v1?profile=ascending&design=" + A,
            json=dict(fingerprint=digest(doc), document=doc, bind=True),
            headers={"X-Requested-With": "NamespaceDesign", "Accept": "application/x-ndjson",
                     "X-Change-Confirmation": response.json["change_confirmation"]["id"]})
    assert response.status_code == 200, response.get_data(as_text=True)
    events = [json.loads(line) for line in response.get_data(as_text=True).splitlines()]
    assert not [e for e in events if e.get("type") == "error"], events
    assert events[-1]["result"]["bindingReport"]["composition"]["capacityWords"] == 32768
    assert events[-1]["result"]["bindingCleanup"]["ok"], events[-1]


@pytest.mark.parametrize("field", ["base", "peer", "generation", "body", "capacity"])
def test_independent_validator_rejects_corrupt_geometry(pair, field):
    store, _, _ = pair
    bind(store)
    raw, record, _ = composition(store, store.read_document())
    words = list(struct.unpack("<32768I", raw))
    index = {"base": 16385, "peer": 48, "generation": 49, "body": 24, "capacity": 16384}[field]
    words[index] ^= 4
    with pytest.raises(ValueError):
        validate_composition(struct.pack("<32768I", *words), record["context"])


def test_failed_snapshot_commit_does_not_save_design_or_peer(pair, monkeypatch):
    store, peer, _ = pair
    before = (store.path.read_bytes(), peer.read_bytes())
    import server.peer_namespace_composition as module
    original = module.os.replace
    def fail(source, destination):
        if ".peer-bindings" in str(destination):
            raise OSError("injected commit failure")
        return original(source, destination)
    monkeypatch.setattr(module.os, "replace", fail)
    with pytest.raises(OSError, match="injected"):
        bind(store)
    assert before == (store.path.read_bytes(), peer.read_bytes())
    assert not list((store.lumps / ".peer-bindings").glob("*.json"))


def test_peer_change_during_binding_cannot_commit(pair, monkeypatch):
    store, peer, _ = pair
    import server.peer_namespace_composition as module
    original = module._assemble
    def racing(*args):
        result = original(*args)
        doc = json.loads(peer.read_text())
        doc["rows"][0]["sequence"] += 1
        peer.write_text(json.dumps(doc))
        return result
    monkeypatch.setattr(module, "_assemble", racing)
    before = store.path.read_bytes()
    with pytest.raises(ValueError, match="Peer changed"):
        bind(store)
    assert store.path.read_bytes() == before
    assert not (store.lumps / ".peer-bindings").exists()


@pytest.mark.parametrize("defect", ["capacity", "missing-resident", "mmio-overlap", "linked-peer"])
def test_invalid_pair_has_no_partial_commit(pair, defect):
    store, peer, _ = pair
    doc = json.loads(peer.read_text())
    if defect == "capacity":
        doc["slotCount"] = 4096  # table fills allocation; no room for Thread/body
    elif defect == "missing-resident":
        doc["rows"][2].pop("selection")
    elif defect == "mmio-overlap":
        # Address is outside a single 64 KiB image but aliases combined RAM
        # if interpreted as a resident word location by this hardware profile.
        doc["rows"].append(dict(slot=13, name="BadDevice", kind="mmio",
            policy="Hardware", sequence=0, address=20000, limit=0))
    else:
        target = peer.with_suffix(".original")
        peer.rename(target)
        peer.symlink_to(target)
    if defect != "linked-peer":
        peer.write_text(json.dumps(doc))
    before = store.path.read_bytes()
    with pytest.raises((ValueError, OSError)):
        bind(store)
    assert store.path.read_bytes() == before
    assert not (store.lumps / ".peer-bindings").exists()
