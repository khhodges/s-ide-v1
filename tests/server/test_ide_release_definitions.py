"""Read-only release imports: never access the server or the live library."""
import copy
import json
import subprocess
from pathlib import Path

import pytest

from server import ide_leaf_policy as policy


@pytest.fixture
def instance(tmp_path, monkeypatch):
    path = tmp_path / "ide-hierarchy.json"
    config = {
        "node": "ide",
        "aliases": {"Thread.2": "ide.Thread2", "Thread.3": "ide.Thread3",
                    "Remote": "foreign.Service"},
        "definitions": {"foreign.Service": ["E"]},
        "operator_setting": {"preserve": True},
    }
    path.write_text(json.dumps(config))
    # Exercise the ordinary production reader, but against a private temp file.
    monkeypatch.setattr(policy, "CONFIG_PATH", str(path))
    for key in ("CHURCH_TEST_IDE_HIERARCHY_PATH", "CHURCH_TEST_ISOLATED_MODE",
                "CHURCH_TEST_ISOLATED"):
        monkeypatch.delenv(key, raising=False)
    return path, config


def test_packaged_import_is_exact_and_preserves_instance_bytes(instance):
    path, config = instance
    before = path.read_bytes()
    release = json.loads(Path(policy.RELEASE_DEFINITIONS_PATH).read_text())
    assert release == {"node": "ide", "definitions": {"Boot.Services": []}}
    effective = policy.configuration()
    expected = copy.deepcopy(config)
    expected["definitions"]["Boot.Services"] = []
    assert effective == expected
    assert policy.configuration() == effective
    assert path.read_bytes() == before
    effective["definitions"]["Boot.Services"].append("E")
    assert policy.configuration() == expected
    assert policy.validate([{"name": "Boot.Services", "rights": []}])[0][
        "ownership"] == "foreign"
    for cap in ({"name": "Boot.Services", "rights": ["E"]},
                {"name": "Boot.OtherServices", "rights": []}):
        with pytest.raises(ValueError, match="Foreign leaf"):
            policy.validate([cap])


@pytest.mark.parametrize("change", [
    {"definitions": {"Boot.Services": ["E"]}},
    {"aliases": {"Boot.Services": "other.Services"}},
    {"definitions": []},
    {"aliases": []},
])
def test_conflicts_fail_without_changing_settings(instance, change):
    path, config = instance
    config.update(change)
    path.write_text(json.dumps(config))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="conflicts|malformed"):
        policy.configuration()
    assert path.read_bytes() == before


def test_no_provisioning_or_cross_ide_import(instance):
    path, config = instance
    config["node"] = "another.ide"
    path.write_text(json.dumps(config))
    assert policy.configuration() == config
    path.unlink()
    assert policy.configuration() is None


def test_private_tests_do_not_inherit_release_configuration(instance, monkeypatch):
    path, config = instance
    monkeypatch.setenv("CHURCH_TEST_IDE_HIERARCHY_PATH", str(path))
    monkeypatch.setenv("CHURCH_TEST_ISOLATED_MODE", "1")
    assert policy.configuration() == config
    with pytest.raises(ValueError, match="Foreign leaf"):
        policy.validate([{"name": "Boot.Services", "rights": []}])


@pytest.mark.parametrize("raw", [
    None, "{bad", '{"node":"ide","definitions":{"Boot.Services":["E"]}}',
])
def test_missing_or_malformed_release_input_fails_closed(instance, monkeypatch, raw):
    path, _ = instance
    release = path.with_name("release.json")
    if raw is not None:
        release.write_text(raw)
    monkeypatch.setattr(policy, "RELEASE_DEFINITIONS_PATH", str(release))
    before = path.read_bytes()
    with pytest.raises(ValueError, match="release definitions"):
        policy.configuration()
    assert path.read_bytes() == before


def test_save_node_uses_effective_configuration_for_cas(instance):
    path, config = instance
    stale = copy.deepcopy(config)
    effective = policy.configuration()
    with pytest.raises(ValueError, match="another session"):
        policy.save_node({"node": "otheride", "expected": stale, "confirmed": True})
    saved = policy.save_node({
        "node": "otheride", "expected": effective, "confirmed": True})
    assert saved == policy.configuration() == json.loads(path.read_text())
    assert saved["aliases"]["Thread.2"] == "otheride.Thread2"
    assert saved["aliases"]["Remote"] == config["aliases"]["Remote"]
    assert saved["definitions"] == effective["definitions"]


def test_real_compiler_uses_release_definition_without_rewriting_instance(instance):
    path, _ = instance
    before = path.read_bytes()
    source = """abstraction ide.ActorManager {
    capabilities { SELF E, Thread.2, Thread.3, Boot.Services }
    method Run() {
    Start:
        LOAD CR2, Thread.2
        CHANGE CR2
        LOAD CR3, Thread.3
        CHANGE CR3
        SWITCH CR15, Boot.Services
    }
}"""
    effective = policy.configuration()
    root = Path(policy.__file__).resolve().parents[1]
    result = subprocess.run(
        ["node", str(root / "server/compile_worker.js")],
        input=json.dumps({"source": source, "language": "english",
                         "_ide_hierarchy": effective}),
        capture_output=True, text=True, timeout=30, check=True)
    compiled = json.loads(result.stdout)
    assert compiled["ok"], compiled
    assert not compiled.get("warnings"), compiled
    peer = next(cap for cap in compiled["capabilities"]
                if cap["name"] == "Boot.Services")
    assert peer["canonical_leaf"] == "Boot.Services"
    assert peer["rights"] == []
    assert path.read_bytes() == before
