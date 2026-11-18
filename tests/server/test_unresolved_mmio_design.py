"""An unassigned hardware group is editable, never a fabricated MMIO grant."""
import copy
import json
from pathlib import Path

import pytest

from server.namespace_design_v1 import DesignStore, validate


def test_hardware_group_saves_without_binding(tmp_path):
    root = Path(__file__).resolve().parents[2]
    original = dict(capacityWords=16384, slotCount=64, outputProfile="api",
        format="ascending-nst-metadata-slot0-v1", rows=[
            dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
            dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0, words=256),
            dict(slot=4, name="ide.Boot", kind="lump", policy="Lazy", sequence=0, boot=True),
        ])
    original["rows"].append(dict(slot=3, name="Artix7", kind="mmio",
        policy="Hardware", sequence=0, boot=False, address=None, limit=None,
        authoring={"kind": "entry"}))
    path = tmp_path / "design.json"
    path.write_text(json.dumps(original))
    store = DesignStore(path, root / "server/lumps", tmp_path / "ns-state.json")
    before = store.read()
    saved = store.save(dict(fingerprint=before["fingerprint"], document=original, bind=False))
    row = next(r for r in saved["projection"]["rows"] if r["slot"] == 3)
    assert row["unresolved"] and row["location"] is None and row["limit"] is None
    assert row["allocationWords"] == 0
    assert any("MMIO register range" in w for w in saved["projection"]["warnings"])
    exact = path.read_bytes()
    with pytest.raises(ValueError, match="MMIO register range"):
        store.save(dict(fingerprint=saved["fingerprint"], document=original, bind=True))
    assert path.read_bytes() == exact
    partial = copy.deepcopy(original)
    partial["rows"][-1]["address"] = 0x40000000
    with pytest.raises(ValueError, match="MMIO address"):
        validate(partial)
