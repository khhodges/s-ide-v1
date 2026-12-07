"""Compile, review, save and reopen Pocket using private application storage."""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import pytest

from bootstrap_test_support import isolate_application, reviewed_post

isolate_application()
from test_idx1_save_endpoint import client, isolated_lumps, app_module
from server.symbolic_binding import embedded
from server.lump_variants import read_variant


@pytest.mark.parametrize("name,code_words,accesses,allocation", [
    ("calculator.Pocket", 3833, 656, 8192),
    ("example.PocketV1", 433, 118, 2048),
])
def test_pocket_save_retains_all_three_exact_revision_profiles(
        client, isolated_lumps, name, code_words, accesses, allocation):
    source = subprocess.check_output([
        "node", "-e",
        "process.stdout.write(require('./scripts/pocket_native_source').buildSource())",
    ], text=True) if name == "calculator.Pocket" else Path(
        "simulator/cloomc/pocket_v1_named_values.cloomc").read_text()
    compiled = client.post("/api/compile", json={
        "source": source, "language": "javascript", "tier": 0,
    }).get_json()
    assert compiled.get("ok"), compiled
    record = compiled["compiler_record"]
    metadata = {
        "abstraction": name, "language": "javascript",
        "content_type": "code", "artifact_only": True, "grants": ["E"],
        "capabilities": compiled["capabilities"], "submitted_source": None,
        "original_source": source, "source_required": True, "save_variants": True,
        "trust_origin": compiled["trust_origin"], "compiler_record": record,
        "compiler_identity": record["compiler_identity"],
        "compiler_version": record["compiler_version"],
    }
    response = client.post("/api/lumps/save-plan", json={
        "binary": compiled["words"], "metadata": metadata})
    assert response.status_code == 201, response.get_json()
    plan = response.get_json()
    intent = client.post("/api/lumps/approval-intent", json={
        "digest": plan["digest"], "action": plan["action"],
        "plan_id": plan["plan_id"], "confirmation": True,
        "approval": {"grants": ["E"], "capability_type": "inform"},
    })
    assert intent.status_code == 201, intent.get_json()
    response = reviewed_post(client, "/api/lumps/save", {
        "binary": plan["final_binary"],
        "metadata": dict(metadata, compiler_record=plan["compiler_record"],
                         save_plan_id=plan["plan_id"],
                         approval_intent=intent.get_json()["intent"]),
    })
    assert response.status_code == 200, response.get_json()
    saved = response.get_json()
    raw = (isolated_lumps / saved["filename"]).read_bytes()
    words = list(struct.unpack(f">{len(raw)//4}I", raw))
    assert len(words) == allocation
    assert (words[0] >> 10) & 8191 == code_words
    contract = embedded(words)
    assert len(contract["tuples"]["accesses"]) == accesses
    manifest = json.loads((isolated_lumps / "manifest.json").read_text())
    entry = next(row for row in manifest if row["filename"] == saved["filename"])
    bundle_id = entry["variant_bundle_id"]
    for profile in ("api", "compact", "full"):
        data, bundle = read_variant(isolated_lumps, bundle_id, profile)
        array = list(struct.unpack(f">{len(data)//4}I", data))
        assert embedded(array) == contract
        assert array[1:code_words + 1] == words[1:code_words + 1]
        content = app_module._parse_intrinsic_lump_content(array)
        if profile == "api":
            assert data == raw
            assert content["source"] is None
        else:
            assert bool(content["flags"] & 4) == (name == "calculator.Pocket")
            if profile == "full":
                assert content["source"] == source
        reopened = client.get(f"/api/lump-variants/{bundle_id}/{profile}")
        assert reopened.status_code == 200
        assert reopened.data == data
    assert bundle["source_sha256"] == hashlib.sha256(source.encode()).hexdigest()
    assert bundle["compact_rebuild"]["full_source_sha256"] == bundle["source_sha256"]
    assert (bundle["compact_rebuild"]["full_rebuild_binary_sha256"] ==
            bundle["compact_rebuild"]["compact_rebuild_binary_sha256"])
    latest = client.get(f"/api/lumps/latest-primary/{name}")
    assert latest.status_code == 200, latest.get_json()
    assert latest.json["source"] == source
    assert latest.json["verified_bundle_source"] is True
    assert latest.json["intrinsic_source"] is False
    assert latest.json["words"] == plan["final_binary"]
