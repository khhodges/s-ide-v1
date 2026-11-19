import copy
import json

import pytest
from server.namespace_design_v1 import DesignStore, FORMAT, validate, project


def document():
    return dict(format=FORMAT, capacityWords=16384, slotCount=32, outputProfile="api",
                rows=[
                    dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
                    dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0, words=256),
                    dict(slot=3, name="Artix7", kind="mmio", policy="Hardware", sequence=0, address=None, limit=None),
                    dict(slot=4, name="Entry", kind="lump", policy="Resident", sequence=0, boot=True),
                ])


def test_read_resolves_hardware_and_normal_save_persists_without_binding(tmp_path):
    path = tmp_path / "design.json"
    original = document()
    path.write_text(json.dumps(original))
    store = DesignStore(path, tmp_path, tmp_path / "legacy.json")
    response = store.read()
    row = response["document"]["rows"][2]
    assert (row["address"], row["limit"]) == (0x40000000, 0x3ff)
    assert json.loads(path.read_text()) == original, "GET must not write the saved draft"
    projected = response["projection"]["rows"][2]
    assert projected["location"] == 0x40000000
    assert not projected.get("unresolved")
    result = store.save(dict(document=response["document"], fingerprint=response["fingerprint"], bind=False))
    assert result["bindingRequested"] is False
    assert json.loads(path.read_text())["rows"][2] == row
    assert not result["projection"]["activationAllowed"]
    assert store.read()["fingerprint"] == result["fingerprint"]


@pytest.mark.parametrize("field,value", [("address", 0x40000040), ("limit", 7)])
def test_conflicting_explicit_values_are_not_overwritten(field, value):
    draft = document()
    draft["rows"][2][field] = value
    before = copy.deepcopy(draft["rows"][2])
    with pytest.raises(ValueError, match="hardware definition conflict"):
        validate(draft)
    assert draft["rows"][2] == before


def test_unknown_hardware_remains_unresolved_and_partial_artix_is_completed(tmp_path):
    draft = document()
    draft["rows"][2]["name"] = "OtherHardware"
    assert project(draft, tmp_path)["rows"][2]["unresolved"]
    draft = document()
    draft["rows"][2]["address"] = 0x40000000
    validate(draft)
    assert draft["rows"][2]["limit"] == 0x3ff
