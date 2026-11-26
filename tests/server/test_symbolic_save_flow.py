"""Compile forward method references; reopen/bind portable saved bytes in isolation."""
from test_idx1_save_endpoint import client, isolated_lumps
from test_symbolic_binding import historical_words


def test_missing_target_compile_issues_portable_save_evidence(client, isolated_lumps):
    source = ("abstraction test.SymbolicCaller {\n"
              "capabilities { SELF E, ide.SelfTest E, ide.WukongCallHome E, ide.LED_DEV RW, ide.Thread.2, ide.Thread.3 }\n"
              "method Run() {\nCALL ide.SelfTest.Run\nCALL ide.WukongCallHome.Run\nRETURN\n}\n}\n")
    response = client.post("/api/compile", json={
        "source": source, "language": "javascript", "tier": 2})
    compiled = response.get_json()
    assert compiled["ok"], compiled
    assert compiled["words"]
    assert compiled.get("compiler_record")
    assert any("unresolved until binding" in w["message"]
               for w in compiled.get("warnings", []))


def test_forward_run_next_survives_real_save_and_reload(client, isolated_lumps):
    from bootstrap_test_support import reviewed_post
    from server.symbolic_binding import embedded, bind, FAULT
    import struct
    source = ("abstraction ide.ForwardCaller {\n"
              "capabilities { SELF E, ide.threads E }\n"
              "method Start() {\nCALL ide.threads.runNext\nRETURN\n}\n}\n")
    compiled = client.post("/api/compile", json={
        "source": source, "language": "javascript", "tier": 2}).get_json()
    assert compiled["ok"], compiled
    record = compiled["compiler_record"]
    metadata = {
        "abstraction": "ide.ForwardCaller", "language": "javascript",
        "content_type": "code", "artifact_only": True, "grants": ["E"],
        "capabilities": compiled["capabilities"], "submitted_source": source,
        "trust_origin": compiled["trust_origin"], "compiler_record": record,
        "compiler_identity": record["compiler_identity"],
        "compiler_version": record["compiler_version"],
    }
    response = client.post("/api/lumps/save-plan", json={
        "binary": compiled["words"], "metadata": metadata})
    assert response.status_code == 201, response.get_json()
    plan = response.get_json()
    response = client.post("/api/lumps/approval-intent", json={
        "digest": plan["digest"], "action": plan["action"],
        "plan_id": plan["plan_id"], "confirmation": True,
        "approval": {"grants": ["E"], "capability_type": "inform"},
    })
    assert response.status_code == 201, response.get_json()
    response = reviewed_post(client, "/api/lumps/save", {
        "binary": plan["final_binary"],
        "metadata": dict(metadata, compiler_record=plan["compiler_record"],
                         save_plan_id=plan["plan_id"],
                         approval_intent=response.get_json()["intent"]),
    })
    assert response.status_code == 200, response.get_json()
    saved = response.get_json()
    raw = (isolated_lumps / saved["filename"]).read_bytes()
    words = list(struct.unpack(f">{len(raw)//4}I", raw))
    contract = embedded(words)
    call = contract["calls"][0]
    assert call["full_name"] == "ide.threads.runNext"
    assert words[call["word_offset"]] == FAULT
    owner = dict(name="ide.ForwardCaller", slot=16, seq=1, rights=["E"])
    target = dict(name="ide.threads", slot=19, seq=2, rights=["E"],
                  methods=[dict(name="runNext", index=5)])
    local, report = bind(words, contract, owner, [target])
    assert report["status"] == "bound"
    assert report["calls"][0]["methodSelector"] == 6
    assert local[call["word_offset"]] != FAULT
    assert (isolated_lumps / saved["filename"]).read_bytes() == raw


def test_historical_saved_lump_bind_and_reopen(client, isolated_lumps, monkeypatch):
    from server.symbolic_binding import embedded
    from server.lump_integrity import compute_number
    from server.lump_approvals import (
        configured_compiler_tcb_key, sign_compiler_record, write_approvals)
    import hashlib
    import struct
    words = historical_words()
    raw = struct.pack(f">{len(words)}I", *words)
    token = compute_number("ide.Probe", raw)
    saved = {"filename": f"ide.Probe.1.{token}.lump", "token": token}
    (isolated_lumps / saved["filename"]).write_bytes(raw)
    digest = hashlib.sha256(raw).hexdigest()
    # Model an already admitted historical artifact, not a new compile/save.
    # Sign only with the private fixture key; production verification stays real.
    write_approvals(str(isolated_lumps / "approvals.json"), {digest: {
        "binary_hash": digest, "filename": saved["filename"],
        "dot_name": "ide.Probe", "issue_n": 1,
        "portable_binding": embedded(words),
        "trust_origin": "trusted-home-ide",
        "compiler_identity": "historical-test-fixture", "compiler_version": "legacy",
        "compiler_record": sign_compiler_record(
            {"binary_hash": digest}, signing_key=configured_compiler_tcb_key()),
    }})
    assert embedded(words)["calls"][0]["full_name"] == "ide.SelfTest.Run"
    from server.simulation_preparation import artifact_bindings, _localize_symbolic
    row = {"slot": 16, "seq": 1, "name": "ide.Probe", "type": "Inform",
           "resident": True, "boot_resident": True, "load_policy": "Resident",
           "filename": saved["filename"], "binary_hash": hashlib.sha256(raw).hexdigest(),
           "token": saved["token"]}
    bindings = artifact_bindings([row], isolated_lumps)
    assert bindings[0]["portableBinding"]["schema"] == "church.symbolic-lump-binding/v1"
    # Preparation/loading without an explicit Bind preserves every portable
    # byte, including NULL SELF; it must not produce a local 4A... token.
    unbound, self_gt = _localize_symbolic(raw, bindings[0], [row], bindings, isolated_lumps)
    assert unbound == raw
    assert self_gt == 0
    assert not (isolated_lumps / ".symbolic-bindings").exists()
    bound, _ = _localize_symbolic(raw, bindings[0], [row], bindings, isolated_lumps, bind_now=True)
    assert bindings[0]["symbolicReport"]["status"] == "unresolved"
    from server.namespace_binding_report import binding_report
    document = {"rows": [dict(slot=16, sequence=1, name="ide.Probe", kind="lump",
        selection=dict(filename=saved["filename"], token=saved["token"],
                       binaryHash=hashlib.sha256(raw).hexdigest()))]}
    report = binding_report(document, isolated_lumps, "selected")
    assert report["status"] == "unresolved"
    item = report["lists"][0]
    assert item["words"] == list(struct.unpack(f">{len(bound)//4}I", bound))
    assert item["sourceWords"] == words
    assert item["derivativeHash"] == hashlib.sha256(bound).hexdigest()
    monkeypatch.setattr("server.symbolic_binding.bind",
                        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("Unexpected rebind")))
    loaded, _ = _localize_symbolic(raw, bindings[0], [row], bindings, isolated_lumps)
    assert loaded == bound
    reopened = binding_report(document, isolated_lumps, "selected", bind_now=False)
    assert reopened == report
    document["rows"][0]["sequence"] = 2
    stale = binding_report(document, isolated_lumps, "changed", bind_now=False)
    assert stale["status"] == "blocked"
    assert "words" not in stale["lists"][0]
    assert "No binding snapshot" in stale["lists"][0]["reason"]
    assert (isolated_lumps / saved["filename"]).read_bytes() == raw
