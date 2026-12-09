"""End-to-end isolated verification of saved Pocket calculator LUMPs.

Proves the normal IDE compile/save/open/bind/prepare workflow preserves and
executes the exact saved calculator and example LUMPs without modifying live
library files, existing user designs, or physical hardware.
"""
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import pytest

from bootstrap_test_support import isolate_application, reviewed_post

isolate_application()
from test_idx1_save_endpoint import client, isolated_lumps, app_module
from server.lump_variants import read_variant
from server.symbolic_binding import embedded

ROOT = Path(__file__).resolve().parents[2]
LIVE_LUMPS = ROOT / "server/lumps"

EXPECTED_LIVE = {
    "calculator.Pocket": {
        "filename": "calculator.Pocket.1.cb5251ef.lump",
        "binary_hash": "a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544",
        "source_hash": "e9493d577c879bb13b145fbd8fa4b5e56433d3c6dce67948adb52f359b9314f8",
        "cw": 3833,
        "cc": 1,
        "lump_size": 8192,
        "profile_bytes": {"api": 32768, "compact": 65536, "full": 65536},
        "accesses": 656,
        "heap_words": 78,
    },
    "example.PocketV1": {
        "filename": "example.PocketV1.1.dca1d286.lump",
        "binary_hash": "89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36",
        "source_hash": "a09d986b0dbc2d0627c3097477e3d6aaac89fb8afb2f03dc5d0f00671b3219b8",
        "cw": 433,
        "cc": 2,
        "lump_size": 2048,
        "profile_bytes": {"api": 8192, "compact": 8192, "full": 16384},
        "accesses": 118,
        "heap_words": 24,
    },
}


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _save_via_normal_routes(client, name: str, source: str):
    compiled = client.post("/api/compile", json={
        "source": source, "language": "javascript", "tier": 0,
    }).get_json()
    assert compiled.get("ok"), compiled
    record = compiled["compiler_record"]
    metadata = {
        "abstraction": name,
        "language": "javascript",
        "content_type": "code",
        "artifact_only": True,
        "grants": ["E"],
        "capabilities": compiled["capabilities"],
        "submitted_source": None,
        "original_source": source,
        "source_required": True,
        "save_variants": True,
        "trust_origin": compiled["trust_origin"],
        "compiler_record": record,
        "compiler_identity": record["compiler_identity"],
        "compiler_version": record["compiler_version"],
    }
    plan_resp = client.post("/api/lumps/save-plan", json={
        "binary": compiled["words"], "metadata": metadata,
    })
    assert plan_resp.status_code == 201, plan_resp.get_json()
    plan = plan_resp.get_json()
    intent_resp = client.post("/api/lumps/approval-intent", json={
        "digest": plan["digest"],
        "action": plan["action"],
        "plan_id": plan["plan_id"],
        "confirmation": True,
        "approval": {"grants": ["E"], "capability_type": "inform"},
    })
    assert intent_resp.status_code == 201, intent_resp.get_json()
    save_resp = reviewed_post(client, "/api/lumps/save", {
        "binary": plan["final_binary"],
        "metadata": dict(
            metadata,
            compiler_record=plan["compiler_record"],
            save_plan_id=plan["plan_id"],
            approval_intent=intent_resp.get_json()["intent"],
        ),
    })
    assert save_resp.status_code == 200, save_resp.get_json()
    return save_resp.get_json(), plan


def _ensure_isolated_base_design(client, seed_saved: dict):
    draft = Path(app_module.NS_STATE_PATH).parent / "design-drafts" / "ascending-v1.json"
    if not draft.is_file():
        draft.parent.mkdir(parents=True, exist_ok=True)
        from server.namespace_design_v1 import FORMAT
        draft.write_text(json.dumps({
            "format": FORMAT,
            "capacityWords": 16384,
            "slotCount": 64,
            "outputProfile": "api",
            "rows": [
                {"slot": 1, "name": "Boot.NS", "kind": "namespace", "policy": "Resident", "sequence": 0},
                {"slot": 2, "name": "Boot.Thread", "kind": "thread", "policy": "Resident", "sequence": 0, "words": 1024},
                {
                    "slot": 3, "name": seed_saved["abstraction"], "kind": "lump",
                    "policy": "Resident", "sequence": 0, "boot": True,
                    "selection": {
                        "filename": seed_saved["filename"],
                        "binaryHash": seed_saved["binary_hash"],
                        "token": seed_saved["token"],
                        "revision": seed_saved["lump_version"],
                    },
                },
            ],
        }, indent=2))
    original = client.get("/api/namespace/design-v1?profile=ascending")
    assert original.status_code == 200, original.get_json()
    return original.get_json()


def _ide_post(client, url: str, payload: dict):
    headers = {"X-Requested-With": "NamespaceDesign"}
    resp = client.post(url, json=payload, headers=headers)
    if resp.status_code == 428:
        cid = resp.get_json()["change_confirmation"]["id"]
        resp = client.post(url, json=payload, headers={**headers, "X-Change-Confirmation": cid})
    return resp


def _bind_and_prepare_disposable_design(client, design_name: str, caller_saved: dict,
                                        pocket_saved: dict, caller_name: str):
    original = _ensure_isolated_base_design(client, caller_saved)
    copied = _ide_post(client, "/api/namespace/design-copies", {
        "profile": "ascending",
        "sourceId": "",
        "fingerprint": original["fingerprint"],
        "name": design_name,
    })
    assert copied.status_code in (200, 201), copied.get_json()
    design_id = copied.get_json()["copy"]["id"]

    design_url = f"/api/namespace/design-v1?profile=ascending&design={design_id}"
    current = client.get(design_url).get_json()
    document = {
        "format": current["document"]["format"],
        "capacityWords": 16384,
        "slotCount": 64,
        "outputProfile": "api",
        "rows": [
            {"slot": 1, "name": "Boot.NS", "kind": "namespace",
             "policy": "Resident", "sequence": 0},
            {
                "slot": 2, "name": "Boot.Thread", "kind": "thread",
                "policy": "Resident", "sequence": 0, "words": 1024,
                "heapReservations": [
                    {
                        "slot": 3, "name": caller_name,
                        "filename": caller_saved["filename"],
                        "binaryHash": caller_saved["binary_hash"],
                        "baseOffset": 0, "words": 24, "policy": "initialize",
                    },
                    {
                        "slot": 4, "name": "calculator.Pocket",
                        "filename": pocket_saved["filename"],
                        "binaryHash": pocket_saved["binary_hash"],
                        "baseOffset": 24, "words": 78, "policy": "initialize",
                    },
                ],
            },
            {
                "slot": 3, "name": caller_name, "kind": "lump",
                "policy": "Resident", "sequence": 0, "boot": True,
                "authoring": {"kind": "assigned-artifact"},
                "selection": {
                    "filename": caller_saved["filename"],
                    "binaryHash": caller_saved["binary_hash"],
                    "token": caller_saved["token"],
                    "revision": caller_saved["lump_version"],
                },
            },
            {
                "slot": 4, "name": "calculator.Pocket", "kind": "lump",
                "policy": "Resident", "sequence": 0, "boot": False,
                "authoring": {"kind": "assigned-artifact"},
                "selection": {
                    "filename": pocket_saved["filename"],
                    "binaryHash": pocket_saved["binary_hash"],
                    "token": pocket_saved["token"],
                    "revision": pocket_saved["lump_version"],
                },
            },
        ],
    }

    # Normal PUT with explicit bind=True resolves C-lists, named calls, and CR5 heaps.
    put_resp = client.put(
        design_url,
        json={"fingerprint": current["fingerprint"], "document": document, "bind": True},
        headers={"X-Requested-With": "NamespaceDesign"},
    )
    if put_resp.status_code == 428:
        cid = put_resp.get_json()["change_confirmation"]["id"]
        put_resp = client.put(
            design_url,
            json={"fingerprint": current["fingerprint"], "document": document, "bind": True},
            headers={"X-Requested-With": "NamespaceDesign", "X-Change-Confirmation": cid},
        )
    assert put_resp.status_code == 200, put_resp.get_json()
    bound = put_resp.get_json()
    assert bound["bindingReport"]["status"] == "complete", bound["bindingReport"]
    for item in bound["bindingReport"]["lists"]:
        assert all(r["status"] == "bound" for r in item["rows"])
        assert all(c["status"] == "bound" for c in item["calls"])
        assert item["tuples"]["status"] == "bound"
    return design_id, bound


def _prepare_and_activate(client, design_id: str):
    doc = client.get(f"/api/namespace/design-v1?profile=ascending&design={design_id}").get_json()
    suffix = f"?design={design_id}"
    prep = _ide_post(client, "/api/simulation/design/ascending/prepare" + suffix, {
        "namespaceFingerprint": doc["fingerprint"],
    })
    assert prep.status_code == 200, prep.get_json()
    review = prep.get_json()
    assert review["hardwareCertified"] is False
    ids = {k: review[k] for k in ("preparationId", "configurationHash")}
    appr = _ide_post(client, "/api/simulation/design/ascending/approve" + suffix, ids)
    assert appr.status_code == 200 and appr.get_json()["approved"] is True
    assert appr.get_json()["imageHash"] == review["imageHash"]
    act = _ide_post(client, "/api/simulation/design/ascending/activate" + suffix, ids)
    assert act.status_code == 200 and act.get_json()["activated"] is True
    active = act.get_json()
    assert active["hardwareCertified"] is False
    assert active["imageHash"] == review["imageHash"]
    raw = struct.pack(f"<{len(active['words'])}I", *active["words"])
    assert _sha256(raw) == review["imageHash"]
    return doc, review, active


def test_live_saved_pocket_library_identity_and_footprints():
    """Read-only check of the owner-reviewed saved library revisions and footprints."""
    manifest = json.loads((LIVE_LUMPS / "manifest.json").read_text())
    approvals = json.loads((LIVE_LUMPS / "approvals.json").read_text())["approvals"]
    for name, spec in EXPECTED_LIVE.items():
        path = LIVE_LUMPS / spec["filename"]
        assert path.is_file(), f"Missing live saved LUMP {spec['filename']}"
        raw = path.read_bytes()
        assert _sha256(raw) == spec["binary_hash"]
        words = list(struct.unpack(f">{len(raw) // 4}I", raw))
        hdr = words[0]
        assert ((hdr >> 27) & 0x1F) == 0x1F
        assert ((hdr >> 10) & 0x1FFF) == spec["cw"]
        assert (hdr & 0xFF) == spec["cc"]
        assert (1 << (((hdr >> 23) & 0xF) + 6)) == spec["lump_size"] == len(words)
        assert len(embedded(words)["tuples"]["accesses"]) == spec["accesses"]

        entry = next(r for r in manifest if r.get("filename") == spec["filename"])
        assert entry.get("abstraction") == name
        assert entry.get("ns_slot") is None
        assert entry.get("boot_resident") is not True
        assert spec["binary_hash"] in approvals
        assert entry["variant_compiler_record"]["source_hash"] == spec["source_hash"]
        assert len(entry["variant_compiler_record"]["hardfault_sites"]) > 0

        for profile, expected_bytes in spec["profile_bytes"].items():
            data, _ = read_variant(LIVE_LUMPS, entry["variant_bundle_id"], profile)
            assert len(data) == expected_bytes


def test_isolated_saved_lump_workflow_no_substitution_and_native_suite(
        client, isolated_lumps, tmp_path):
    """Compile -> save -> reopen -> disposable bind -> no v2 substitution -> native suite."""
    pocket_source = (ROOT / "simulator/cloomc/calculator_pocket_native.cloomc").read_text()
    example_source = (ROOT / "simulator/cloomc/pocket_v1_named_values.cloomc").read_text()
    assert _sha256(pocket_source.encode()) == EXPECTED_LIVE["calculator.Pocket"]["source_hash"]
    assert _sha256(example_source.encode()) == EXPECTED_LIVE["example.PocketV1"]["source_hash"]

    # 1. Compile and save both exact v1 revisions through normal signed routes.
    pocket_saved, pocket_plan = _save_via_normal_routes(client, "calculator.Pocket", pocket_source)
    example_saved, example_plan = _save_via_normal_routes(client, "example.PocketV1", example_source)
    assert pocket_saved["binary_hash"] == EXPECTED_LIVE["calculator.Pocket"]["binary_hash"]
    assert example_saved["binary_hash"] == EXPECTED_LIVE["example.PocketV1"]["binary_hash"]

    # 2. Reopen via latest-primary and verify exact source/API/binary identity.
    for name, src, plan in (
        ("calculator.Pocket", pocket_source, pocket_plan),
        ("example.PocketV1", example_source, example_plan),
    ):
        reopened = client.get(f"/api/lumps/latest-primary/{name}").get_json()
        assert reopened["source"] == src
        assert reopened["verified_bundle_source"] is True
        assert reopened["words"] == plan["final_binary"]

    # 3. Bind exact v1 selections in a disposable isolated Namespace design.
    design_id, bound = _bind_and_prepare_disposable_design(
        client, "PocketVerifyDisposable", example_saved, pocket_saved, "example.PocketV1",
    )

    # 4. Save a newer v2 of example.PocketV1 (delivery: 999) into the isolated library
    #    and prove the disposable design does NOT substitute v2 on prepare/activate.
    v2_source = example_source.replace("delivery: 10", "delivery: 999")
    assert v2_source != example_source
    v2_saved, _ = _save_via_normal_routes(client, "example.PocketV1", v2_source)
    assert v2_saved["lump_version"] == 2
    assert v2_saved["binary_hash"] != example_saved["binary_hash"]

    doc, review, active = _prepare_and_activate(client, design_id)
    selected_hashes = {
        r["name"]: r["selection"]["binaryHash"]
        for r in doc["document"]["rows"] if r["kind"] == "lump"
    }
    assert selected_hashes == {
        "example.PocketV1": example_saved["binary_hash"],
        "calculator.Pocket": pocket_saved["binary_hash"],
    }, "Disposable design must retain exact selected v1 hashes, never substitute v2"

    # Extract calculator.Pocket's signed hardfault_sites from the isolated manifest.
    manifest = json.loads((isolated_lumps / "manifest.json").read_text())
    pocket_entry = next(r for r in manifest if r["filename"] == pocket_saved["filename"])
    hardfault_sites = pocket_entry["variant_compiler_record"]["hardfault_sites"]

    # 5. Run native simulation on exact prepared image: example + ordinary errors + integrity faults.
    image_record = {
        "words": active["words"],
        "slotCount": review["slotCount"],
        "imageHash": review["imageHash"],
        "bindingReport": bound["bindingReport"],
        "hardfaultSites": hardfault_sites,
    }
    image_file = tmp_path / "pocket_prepared_image.json"
    image_file.write_text(json.dumps(image_record))

    proc = subprocess.run(
        ["node", str(ROOT / "tests/simulator/verify_pocket_saved_image.js"), str(image_file)],
        capture_output=True, text=True, check=False,
    )
    assert proc.returncode == 0, f"Native verifier failed:\nSTDOUT:\n{proc.stdout}\nSTDERR:\n{proc.stderr}"
    print("\n--- POCKET SAVED IMAGE VERIFICATION EVIDENCE ---\n" + proc.stdout)
    results = json.loads(proc.stdout)
    assert results["ok"] is True
    assert results["example"]["displayText"] == "386.5"
    assert results["example"]["dr1"] == 0
    assert [e["dr1"] for e in results["ordinaryErrors"]] == [3, 4, 5]
    assert [f["correlatedReason"] for f in results["integrityFaults"]] == [
        "R1_CHECK", "R1_TYPE", "R1_ENCODING", "POCKET_WORKSPACE_ACTIVE",
    ]

    # 6. Compile & bind the review-only failure caller against the exact saved v1 calculator.Pocket.
    failure_source = example_source.replace(
        "return Display(total)",
        "Set({goodsOnly: 7, halfTotal: Divide(total, 0)})\n        return Display(total)",
    ).replace("abstraction example.PocketV1", "abstraction example.PocketV1Failure")
    fail_saved, _ = _save_via_normal_routes(client, "example.PocketV1Failure", failure_source)
    fail_design_id, fail_bound = _bind_and_prepare_disposable_design(
        client, "PocketFailureDisposable", fail_saved, pocket_saved, "example.PocketV1Failure",
    )
    _, fail_review, fail_active = _prepare_and_activate(client, fail_design_id)
    fail_image_file = tmp_path / "pocket_failure_image.json"
    fail_image_file.write_text(json.dumps({
        "words": fail_active["words"],
        "slotCount": fail_review["slotCount"],
        "imageHash": fail_review["imageHash"],
        "bindingReport": fail_bound["bindingReport"],
    }))
    fail_proc = subprocess.run(
        ["node", str(ROOT / "tests/simulator/verify_pocket_saved_image.js"),
         str(fail_image_file), "--mode=failure-caller"],
        capture_output=True, text=True, check=False,
    )
    assert fail_proc.returncode == 0, (
        f"Failure-caller verifier failed:\nSTDOUT:\n{fail_proc.stdout}\nSTDERR:\n{fail_proc.stderr}"
    )
    fail_results = json.loads(fail_proc.stdout)
    assert fail_results["ok"] is True
    assert fail_results["failureCaller"]["dr1"] == 3
    assert fail_results["failureCaller"]["statusLabel"] == "Division by zero"
    assert fail_results["failureCaller"]["displayText"] is None
