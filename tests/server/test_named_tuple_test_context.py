import copy
import json

import pytest

from scripts.prepare_named_tuple_test_context import ROOT, repair


def test_repairs_only_explicit_disposable_layout(tmp_path):
    folder = tmp_path / "lumps"
    folder.mkdir()
    rows = [{"slot": 0, "name": "Boot.NS", "type": "Inform"}]
    rows += [{"slot": s, "name": n, "type": "Inform", "seq": 7, "resident": True}
             for s, n in [(1, "Boot.Thread"), (11, "Thread.2"), (12, "Thread.3")]]
    rows += [{"slot": s, "name": n, "type": "Inform", "seq": 8,
              "filename": n + ".lump", "binary_hash": "a" * 64, "resident": True}
             for s, n in [(16, "ide.Alice"), (17, "ide.Mallory")]]
    original = copy.deepcopy(rows)
    state = folder / "ns-state.json"
    state.write_text(json.dumps({"abstractions": rows}))
    config = tmp_path / "boot-config.json"
    config.write_text(json.dumps({"step1": {"threadCount": 3}}))
    image = folder / "boot-image.bin"
    image.write_bytes(b"retained image is not replaced")
    before_config = config.read_bytes()
    assert len(repair(tmp_path)) == 5
    after = json.loads(state.read_text())["abstractions"]
    assert after[0] == original[0]
    for a, b in zip(after[1:4], original[1:4]):
        assert a == {**b, "type": "Thread"}
    for a, b in zip(after[4:], original[4:]):
        assert a == {**b, "resident": False, "boot_resident": False, "load_policy": "Lazy"}
    assert image.read_bytes() == b"retained image is not replaced"
    assert config.read_bytes() == before_config


def test_workspace_and_aliased_source_are_refused(tmp_path):
    with pytest.raises(ValueError, match="outside the workspace"):
        repair(ROOT)
    (tmp_path / "lumps").mkdir()
    (tmp_path / "lumps/ns-state.json").symlink_to(ROOT / "server/lumps/ns-state.json")
    (tmp_path / "boot-config.json").write_bytes(b"{}")
    with pytest.raises(ValueError, match="ordinary private copies"):
        repair(tmp_path)
