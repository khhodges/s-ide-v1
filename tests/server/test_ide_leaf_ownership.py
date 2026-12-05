"""Real compile/save requests against disposable artifacts, never the live library."""
import copy
import json
import subprocess
from pathlib import Path

import pytest
from bootstrap_test_support import isolate_application, reviewed_post

isolate_application()
from test_lump_save_endpoint import isolated_lumps
import server.app as app_module
from server import ide_leaf_policy


HIERARCHY_CASES = json.loads(
    (Path(__file__).resolve().parents[2] / "simulator" / "ide_hierarchy_cases.json").read_text())


@pytest.fixture
def setup(isolated_lumps, monkeypatch):
    monkeypatch.setenv("COMPILER_SIGNING_SECRET", "leaf-fixture-only-" + "x" * 40)
    config_path = isolated_lumps / "ide-hierarchy.json"
    config_path.write_text(json.dumps({
        "node": "global.local",
        "aliases": {"remote.UART": "global.remote.UART_TX"},
        "definitions": {"global.remote.UART_TX": ["W"]},
    }))
    monkeypatch.setenv("CHURCH_TEST_IDE_HIERARCHY_PATH", str(config_path))
    before = (isolated_lumps / "ns-state.json").read_bytes()
    with app_module.app.test_client() as client:
        yield client, isolated_lumps, config_path
    assert (isolated_lumps / "ns-state.json").read_bytes() == before


def compile_candidate(client, declaration, extra=None):
    # Current callable LUMPs need canonical names and explicit methods.
    declaration = declaration.replace("UART_TX", "global.local.UART_TX")
    source = f"""abstraction fixture.Permissions {{
capabilities {{ SELF E, {declaration} }}
method Run() {{
    RETURNAL #0
}}
}}"""
    response = client.post("/api/compile", json={
        "source": source, "language": "english", **(extra or {})})
    assert response.status_code == 200
    return source, response.get_json()

def test_project_thread_design_ownership_compiles(setup):
    """Reproduce the operator-approved, instance-local Thread design mappings."""
    client, _, config_path = setup
    # Instance provisioning is deliberately untracked; clean checkouts must not
    # inherit this IDE's ownership merely by cloning the repository.
    project_config = {
        "node": "kjhh1",
        "aliases": {"Thread.2": "kjhh1.Thread2", "Thread.3": "kjhh1.Thread3",
                    "Boot.Thread": "kjhh1.BootThread"},
        "definitions": {},
    }
    config_path.write_text(json.dumps(project_config))
    _, compiled = compile_candidate(client, "Thread.2, Thread.3, Boot.Thread")
    assert compiled["ok"], compiled
    caps = compiled["capabilities"][1:]
    assert [cap["canonical_leaf"] for cap in caps] == [
        "kjhh1.Thread2", "kjhh1.Thread3", "kjhh1.BootThread"]
    assert all(cap["rights"] == [] for cap in caps)
    decisions = ide_leaf_policy.validate(caps)
    assert all(item["ownership"] == "local" for item in decisions)


def test_boot_services_reference_does_not_require_a_local_definition(setup):
    """Importing a peer is not authoring the peer's permission definition."""
    client, _, config_path = setup
    config = {
        "node": "ide",
        "aliases": {"Thread.2": "ide.Thread2", "Thread.3": "ide.Thread3"},
        "definitions": {},
    }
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

    def compile_source(text):
        response = client.post("/api/compile", json={
            "source": text, "language": "english"})
        assert response.status_code == 200, response.get_json()
        return response.get_json()

    config_path.write_text(json.dumps(config))
    compiled = compile_source(source)
    assert compiled["ok"], compiled
    peer = next(cap for cap in compiled["capabilities"] if cap["name"] == "Boot.Services")
    assert ide_leaf_policy.validate_references([peer])[0]["ownership"] == "foreign"
    with pytest.raises(ValueError, match="Foreign leaf"):
        ide_leaf_policy.validate([peer])

    # Change only trusted configuration: the same source must be revalidated,
    # not served from a previous compile-cache decision.
    config["definitions"]["Boot.Services"] = []
    config_path.write_text(json.dumps(config))
    compiled = compile_source(source)
    assert compiled["ok"], compiled
    peer = next(cap for cap in compiled["capabilities"]
                if cap["name"] == "Boot.Services")
    assert peer["canonical_leaf"] == "Boot.Services"
    assert peer["rights"] == []
    assert ide_leaf_policy.validate([peer])[0]["ownership"] == "foreign"

    for replacement in ("Boot.Services E", "Boot.OtherServices"):
        changed = (source.replace("Boot.Services", replacement) if
                   replacement == "Boot.OtherServices" else source.replace(
                       "Thread.3, Boot.Services }", f"Thread.3, {replacement} }}"))
        referenced = compile_source(changed)
        assert referenced["ok"], referenced

    # Removing a local definition must not prohibit using a foreign reference.
    config["definitions"] = {}
    config_path.write_text(json.dumps(config))
    assert compile_source(source)["ok"]


def test_hierarchy_read_only_route_contract(setup):
    client, root, config_path = setup
    before = {p.name: p.read_bytes() for p in root.iterdir() if p.is_file()}
    valid = json.loads(config_path.read_text())
    response = client.get("/api/ide-hierarchy")
    assert response.status_code == 200 and response.is_json
    assert response.get_json() == valid
    for name, content in before.items():
        assert (root / name).read_bytes() == content
    config_path.write_text("{bad")
    response = client.get("/api/ide-hierarchy")
    assert response.status_code == 422 and response.is_json
    assert f"Correct {config_path}" in response.json["error"]
    assert "no leaf ownership was inferred" in response.json["error"]
    config_path.unlink()
    response = client.get("/api/ide-hierarchy")
    assert response.status_code == 422 and response.is_json
    assert "existing private configuration file" in response.get_json()["error"]
    assert not config_path.exists()
    for name, content in before.items():
        if name != config_path.name:
            assert (root / name).read_bytes() == content


def payload(source, compiled):
    record = compiled["compiler_record"]
    return {"binary": compiled["words"], "metadata": {
        "abstraction": compiled["abstractionName"], "language": "english",
        "content_type": "code", "artifact_only": True,
        "capabilities": compiled["capabilities"], "submitted_source": source,
        "trust_origin": compiled["trust_origin"], "compiler_record": record,
        "compiler_identity": record["compiler_identity"],
        "compiler_version": record["compiler_version"],
    }}


def browser_save_gates(words, capabilities, config, final_plan=False):
    result = subprocess.run(["node", "simulator/test_thread_leaf_save_validation.js"],
                            input=json.dumps({"words": words, "capabilities": capabilities,
                                              "config": config, "finalPlan": final_plan}),
                            text=True, capture_output=True)
    assert result.returncode == 0, result.stderr


def save(client, candidate, browser_config=None):
    response = client.post("/api/lumps/save-plan", json=candidate)
    assert response.status_code == 201, response.get_json()
    plan = response.get_json()
    if browser_config is not None:
        browser_save_gates(plan["final_binary"], candidate["metadata"]["capabilities"],
                           browser_config, final_plan=True)
    intent = client.post("/api/lumps/approval-intent", json={
        "digest": plan["digest"], "action": plan["action"],
        "plan_id": plan["plan_id"], "confirmation": True,
        "approval": {"grants": ["E"], "capability_type": "inform"},
    })
    assert intent.status_code == 201, intent.get_json()
    result = reviewed_post(client, "/api/lumps/save", {
        "binary": plan["final_binary"],
        "metadata": dict(candidate["metadata"], compiler_record=plan.get("compiler_record", candidate["metadata"]["compiler_record"]),
                         save_plan_id=plan["plan_id"],
                         approval_intent=intent.get_json()["intent"]),
    })
    assert result.status_code == 200, result.get_json()
    return result.get_json()


def test_local_uart_permission_revision_and_history(setup):
    client, root, _ = setup
    source, compiled = compile_candidate(client, "UART_TX W")
    assert compiled["ok"], compiled
    first = save(client, payload(source, compiled))
    original = (root / first["filename"]).read_bytes()
    source, compiled = compile_candidate(client, "UART_TX RW")
    assert compiled["ok"], compiled
    assert compiled["capabilities"][1]["canonical_leaf"] == "global.local.UART_TX"
    second = save(client, payload(source, compiled))
    inspection = app_module._inspect_lump_binary(root / second["filename"])
    assert inspection["api_definition"]["capabilities"][1]["rights"] == ["R", "W"]
    assert any(path.read_bytes() == original for path in root.glob("*.lump"))
    assert second["filename"] != first["filename"]


@pytest.mark.parametrize("name", ["test.Installed", "test.LazyLoad"])
def test_lazy_foreign_reference_compile_format_and_save(setup, name):
    client, root, config_path = setup
    original_config = config_path.read_bytes()
    source = f"""abstraction {name} {{
capabilities {{ SELF E, test.LazyPeer E }}
method Run() {{
    IADD DR2, DR0, #70
    IADD DR2, DR2, #8
    IADD DR1, DR0, #0
    RETURNAL #0
}}
}}"""
    response = client.post("/api/compile", json={"source": source, "language": "english"})
    assert response.status_code == 200
    compiled = response.get_json()
    assert compiled["ok"], compiled
    peer = compiled["capabilities"][1]
    assert peer["name"] == "test.LazyPeer" and peer["rights"] == ["E"]
    assert peer["canonical_leaf"] == "test.LazyPeer"
    assert compiled["leaf_ownership"][1]["ownership"] == "foreign"
    config = json.loads(original_config)
    browser_save_gates(compiled["words"], compiled["capabilities"], config)
    candidate = payload(source, compiled)
    candidate["metadata"].update(abstraction=name, language="english")
    saved = save(client, candidate, browser_config=config)
    api = app_module._inspect_lump_binary(root / saved["filename"])["api_definition"]
    assert api["name"] == name
    assert api["capabilities"][1]["canonical_leaf"] == "test.LazyPeer"
    assert api["capabilities"][1]["rights"] == ["E"]
    assert config_path.read_bytes() == original_config
    with pytest.raises(ValueError, match="Foreign leaf"):
        ide_leaf_policy.validate([peer])


def test_foreign_and_client_configuration_tampering(setup):
    client, root, config_path = setup
    _, good = compile_candidate(client, "remote.UART W")
    assert good["ok"], good
    assert good["capabilities"][1]["canonical_leaf"] == "global.remote.UART_TX"
    _, referenced = compile_candidate(client, "remote.UART RW", {
        "_ide_hierarchy": {"node": "global.remote"},
        "ideHierarchy": {"node": "global.remote"},
    })
    assert referenced["ok"], referenced
    assert referenced["capabilities"][1]["canonical_leaf"] == "global.remote.UART_TX"
    assert json.loads(config_path.read_text())["definitions"] == {"global.remote.UART_TX": ["W"]}
    with pytest.raises(ValueError, match="Foreign leaf"):
        ide_leaf_policy.validate(referenced["capabilities"])
    # Compile locally, then move to a different configured IDE. Its signed
    # binary still names the original leaf even if client metadata is replaced.
    source, compiled = compile_candidate(client, "UART_TX RW")
    candidate = payload(source, compiled)
    config_path.write_text(json.dumps({
        "node": "global.other", "definitions": {"global.local.UART_TX": ["W"]}}))
    forged = copy.deepcopy(candidate)
    forged["metadata"]["capabilities"][1]["canonical_leaf"] = "global.other.UART_TX"
    forged["metadata"]["ideHierarchy"] = {"node": "global.local"}
    reviewed = client.post("/api/lumps/save-plan", json=forged)
    assert reviewed.status_code == 201, reviewed.get_json()
    # Client metadata cannot rename the authenticated reference. Using the
    # original foreign reference is allowed; it does not redefine its rights.
    exact_api = app_module._parse_intrinsic_lump_content(
        reviewed.get_json()["final_binary"])["api_definition"]
    assert exact_api["capabilities"][1]["canonical_leaf"] == "global.local.UART_TX"
    assert exact_api["capabilities"][1]["rights"] == ["R", "W"]
    assert json.loads((root / "manifest.json").read_text()) == []


def test_missing_malformed_configuration_and_self(setup):
    client, _, config_path = setup
    # A missing hierarchy is JSON null in an explicitly provisioned private
    # file. A missing test file itself is an isolation setup failure.
    config_path.write_text("null")
    _, result = compile_candidate(client, "UART_TX RW")
    assert result["ok"], result  # fully named reference, no local ownership claim
    config_path.write_text('{"node":"bad..path"}')
    _, result = compile_candidate(client, "UART_TX RW")
    assert not result["ok"] and "Configure" in result["error"]
    config_path.write_text('{"node":"global.local"}')
    for self_decl in ["SELF", "SELF E", "__SELF__"]:
        response = client.post("/api/compile", json={
            "language": "assembly",
            "source": f"abstraction test.SelfRule {{\ncapabilities {{ {self_decl} }}\nmethod Run() {{\nRETURNAL #0\n}}\n}}",
        }).get_json()
        assert response["ok"], response
        assert response["capabilities"][0]["rights"] == ["E"]
    response = client.post("/api/compile", json={
        "language": "assembly",
        "source": "abstraction test.SelfRule {\ncapabilities { SELF RW }\nmethod Run() {\nRETURNAL #0\n}\n}",
    }).get_json()
    assert not response["ok"]


@pytest.mark.parametrize("name", ["Thread.1", "Boot.Thread"])
def test_permissionless_thread_alias_compile_save_and_foreign_guard(setup, name):
    client, root, config_path = setup
    for node, target in [("global.local", "global.local.Thread1"),
                         ("global.other", "global.local.Thread1")]:
        config_path.write_text(json.dumps({
            "node": node, "aliases": {name: target},
            "definitions": {target: []},
        }))
        source, compiled = compile_candidate(client, name)
        assert compiled["ok"], compiled
        assert compiled["capabilities"][1]["canonical_leaf"] == target
        assert compiled["capabilities"][1]["rights"] == []
        config = json.loads(config_path.read_text())
        browser_save_gates(compiled["words"], compiled["capabilities"], config)
        saved = save(client, payload(source, compiled), browser_config=config)
        cap = app_module._inspect_lump_binary(
            root / saved["filename"])["api_definition"]["capabilities"][1]
        assert cap["canonical_leaf"] == target and cap["rights"] == []
        # A legacy alias never turns the foreign leaf into a locally owned one.
        if node == "global.other":
            _, referenced = compile_candidate(client, name + " RW")
            assert referenced["ok"], referenced
            with pytest.raises(ValueError, match="Foreign leaf"):
                ide_leaf_policy.validate([{"name": target, "rights": ["R", "W"]}])
        # A valid legacy alias must not poison unrelated local declarations.
        _, unrelated = compile_candidate(client, "UART_TX RW")
        assert unrelated["ok"], unrelated

@pytest.mark.parametrize("case", HIERARCHY_CASES, ids=lambda case: case["name"])
def test_hierarchy_settings_authoring_parity(setup, case):
    client, _, config_path = setup
    config_path.write_text(json.dumps(case["config"]))
    # The GET contract remains the raw parsed file (even semantically invalid),
    # not a validation envelope or a browser-derived authority object.
    response = client.get("/api/ide-hierarchy")
    assert response.status_code == 200
    assert response.get_json() == case["config"]
    check = json.loads(subprocess.run(
        ["node", "-e",
         "const p=require('./simulator/capability_tokens.js');"
         "process.stdout.write(JSON.stringify(p.validateHierarchyConfiguration(JSON.parse(process.argv[1]))));",
         json.dumps(case["config"])],
        capture_output=True, text=True, check=True).stdout)
    assert check["ok"] == case["valid"]
    caps = [{"name": "UART_TX", "rights": ["W"]}]
    if case["valid"]:
        assert ide_leaf_policy.validate(caps)[0]["ownership"] == "local"
        assert ide_leaf_policy.validate([]) == []
    else:
        with pytest.raises(ValueError) as error:
            ide_leaf_policy.validate(caps)
        assert str(error.value) == check["error"]
    # Compiler-owned SELF and null rows make no IDE ownership claim.
    assert ide_leaf_policy.validate([]) == []
    assert ide_leaf_policy.validate([{"name": "SELF", "rights": ["E"]}])[0]["error"] is None
    assert ide_leaf_policy.validate([{"name": "NULL"}])[0]["error"] is None
    _, compiled = compile_candidate(client, "UART_TX W", {
        "_ide_hierarchy": {"node": "global.local"},
        "ideHierarchy": {"node": "global.local"},
    })
    reference_valid = case["valid"] or case["config"] is None
    assert compiled["ok"] == reference_valid, compiled
    if not reference_valid:
        assert check["error"] in compiled["error"]

def test_hierarchy_get_missing_and_unreadable_contract(setup):
    client, _, config_path = setup
    config_path.unlink()
    response = client.get("/api/ide-hierarchy")
    assert response.status_code == 422
    assert "existing private configuration file" in response.get_json()["error"]
    config_path.write_text("{broken")
    response = client.get("/api/ide-hierarchy")
    assert response.status_code == 422
    assert "unreadable" in response.get_json()["error"]
