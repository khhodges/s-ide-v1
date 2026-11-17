"""Variable table capacity: isolated saved designs, no executable publication."""
import copy
import json

import pytest

from server.namespace_design_v1 import DesignStore, FORMAT, PHASE1_FORMAT, validate


def document(format=FORMAT):
    return dict(format=format, slotCount=64, capacityWords=16384, outputProfile="api",
                rows=[
                    dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
                    dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident",
                         sequence=0, words=256),
                    dict(slot=15, name="test.Entry", kind="lump", policy="Lazy",
                         sequence=0, boot=True),
                ])


@pytest.mark.parametrize("format", [FORMAT, PHASE1_FORMAT])
@pytest.mark.parametrize("count", [16, 32, 64, 80, 4096])
def test_resize_save_reload_geometry(tmp_path, format, count):
    lumps = tmp_path / "lumps"
    lumps.mkdir()
    legacy = tmp_path / "ns-state.json"
    legacy.write_text('{"abstractions":[]}')
    path = tmp_path / "design.json"
    original = document(format)
    path.write_text(json.dumps(original))
    store = DesignStore(path, lumps, legacy, phase1=format == PHASE1_FORMAT)
    before = store.read()
    changed = copy.deepcopy(original)
    changed["slotCount"] = count
    result = store.save(dict(fingerprint=before["fingerprint"], document=changed, bind=False))
    assert result["bindingRequested"] is False
    reloaded = store.read()
    assert reloaded["document"] == changed
    assert reloaded["document"]["rows"] == original["rows"]
    projection = reloaded["projection"]
    assert projection["tableWords"] == count * 4
    assert (projection["metadataWords"][0] >> 10) & 0x1fff == count
    rows = {r["slot"]: r for r in projection["rows"]}
    assert rows[1]["limit"] == count * 4 - 1
    assert rows[2]["location"] == count * 4
    assert projection["activationAllowed"] is False
    assert legacy.read_text() == '{"abstractions":[]}'
    assert list(lumps.iterdir()) == []


@pytest.mark.parametrize("count", [True, 0, 15, 16.5, 4097])
def test_reject_invalid_capacity(count):
    d = document()
    d["slotCount"] = count
    with pytest.raises(ValueError):
        validate(d)


def test_shrink_cannot_remove_occupied_rows(tmp_path):
    path = tmp_path / "design.json"
    d = document()
    d["rows"][-1]["slot"] = 31
    path.write_text(json.dumps(d))
    original = path.read_bytes()
    store = DesignStore(path, tmp_path, tmp_path / "unused-legacy.json")
    before = store.read()
    changed = copy.deepcopy(d)
    changed["slotCount"] = 16
    with pytest.raises(ValueError, match="unique slot"):
        store.save(dict(fingerprint=before["fingerprint"], document=changed))
    assert path.read_bytes() == original
