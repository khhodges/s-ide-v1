"""Offline IDE inspection tests for the prepared Pocket FPGA candidate.

Verifies that the IDE exposes exact artifact selections, portable vs localized
hashes, destination-local bindings, Thread heap/scratch allocation, residency,
total image footprint, explicit GenesisUART output binding (with zero device
authority on Display/example.PocketV1), and the bounded physical-run checklist
in read-only mode without mutating server/lumps/ or live designs.
"""
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from flask import Flask
import pytest

from server import pocket_fpga_candidate as pocket_candidate
from server.artifact_revisions import RevisionStore
from server.development_image_view import inspect as inspect_image, register
from server.namespace_design_copies import resolve_store, viewer_catalog
from server.testing_build_dna import install


@pytest.fixture
def backend(tmp_path):
    state = tmp_path / "ns-state.json"
    state.write_text('{"abstractions":[]}')
    return SimpleNamespace(
        NS_STATE_PATH=str(state),
        LUMPS_DIR=str(tmp_path),
        _BUILD_SNAPSHOTS_DIR=str(tmp_path / "builds"),
        _artifact_revision_store=lambda: RevisionStore(str(tmp_path / "revisions")),
        _namespace_commit_guard=nullcontext,
    )


def test_capsule_integrity_and_read_only_catalog(backend):
    raw, payload, capsule = pocket_candidate.read_capsule()
    assert len(raw) == 131072
    assert len(payload) == 32768
    assert hashlib.sha256(raw).hexdigest() == pocket_candidate.IMAGE_HASH
    assert hashlib.sha256(payload).hexdigest() == pocket_candidate.PAYLOAD_HASH
    assert capsule["format"] == "church.pocket-fpga-inspection/v1"

    cid = pocket_candidate.identifier()
    entries = viewer_catalog(backend.NS_STATE_PATH)
    entry = next(item for item in entries if item["id"] == cid)
    assert entry["name"] == "PocketFPGACandidate"
    assert entry["inspectionOnly"] is True

    # Editable design store must reject mutation of the read-only candidate.
    with pytest.raises(ValueError, match="not an editable"):
        resolve_store("ascending", cid, backend.LUMPS_DIR, backend.NS_STATE_PATH)


def test_ide_inspection_shows_selections_bindings_heap_footprint_and_output_isolation(backend):
    cid = pocket_candidate.identifier()
    view = pocket_candidate.editor_view(cid)
    assert view["ok"] is True
    ins = view["inspection"]
    assert ins["inspectionOnly"] is True and ins["readOnly"] is True
    assert ins["releaseApproved"] is False and ins["image"] is None

    summary = ins["candidateSummary"]
    assert summary["boardProfile"]["wireProtocol"] == "genesis-framed-v1"
    assert summary["boardProfile"]["bitstreamChangesRequired"] is False

    # Artifact selections distinguish portable saved binaries from localized derivatives.
    by_name = {a["name"]: a for a in summary["artifactSelections"]}
    assert set(by_name) == {"example.PocketV1", "calculator.Pocket"}
    assert by_name["example.PocketV1"]["policy"] == "Resident"
    assert by_name["calculator.Pocket"]["policy"] == "Lazy"
    for item in by_name.values():
        assert item["deviceAuthority"] == "none"
        assert item["portableBinarySha256"] != item["localizedDerivativeSha256"]

    # Output transport is explicitly bound to calculator.System only.
    out = summary["outputInterface"]
    assert out["uartTxHex"] == "0x40000040"
    assert out["uartStatusHex"] == "0x40000044"
    assert out["boundObserver"] == {"slot": 7, "name": "calculator.System"}
    assert "NONE" in out["displayDeviceAuthority"]

    # Boot.Thread CR5 heap reservations & footprint capacity checks.
    heap = summary["heapAllocations"]
    assert heap["threadName"] == "Boot.Thread"
    assert heap["reservedWords"] == 102 and heap["usableHeapWords"] == 962
    fp = summary["footprint"]
    assert fp["capacityChecksPassed"] is True
    assert fp["envelopeBytes"] == 131072
    assert fp["primaryAllocatedBytes"] <= fp["primaryCapacityBytes"] == 65536
    assert len(summary["physicalRunChecklist"]) >= 5

    # Verify retained physical FPGA qualification evidence is linked in read-only IDE inspection.
    pq = ins["physicalQualification"]
    assert pq["verdict"] == "PASS_BOUNDED_PHYSICAL_QUALIFICATION"
    assert pq["boardSession"]["bridgeSessionId"] == "9edfdd2f4ed04d75a1f34da9644329d3"
    by_trial = {t["id"]: t for t in pq["trials"]}
    assert by_trial["trial-1-reviewed-success"]["imageSha256"] == pocket_candidate.IMAGE_HASH
    assert "PKT1|20261209c001cafe|RESULT|status=0|text=386.5" in by_trial["trial-1-reviewed-success"]["observedLines"]
    assert "PKT2|DIV0=0x3" in by_trial["trial-2-intermediates-and-numeric-error"]["observedLines"]
    assert by_trial["trial-3-integrity-hard-fault"]["unexpectedReturnSeen"] is False
    t4 = by_trial["trial-4-relocated-upper-namespace-portability"]
    assert t4["result"] == "PASS" and t4["epoch"] == 10
    assert t4["roles"] == {"namespace_base": 65536, "system_slot": 10, "sr_slot": 6}
    assert t4["commands"]["lazy"]["genesis_lazy"] == "ram-verified"
    assert "PKTP|20261209c004a1b2|RESULT|status=0|text=386.5" in t4["observedLines"]
    t5 = by_trial["trial-5-relocated-upper-intermediates-and-numeric-error"]
    assert t5["result"] == "PASS" and t5["epoch"] == 11
    assert t5["roles"] == {"namespace_base": 65536, "system_slot": 10, "sr_slot": 6}
    assert t5["lazyPacketSha256"] == t4["lazyPacketSha256"]
    assert t5["commands"]["lazy"]["genesis_lazy"] == "ram-verified"
    assert "PKTP2|DIV0=0x3" in t5["observedLines"] and "PKTP2|DONE" in t5["observedLines"]
    t6 = by_trial["trial-6-relocated-upper-integrity-hard-fault"]
    assert t6["result"] == "PASS" and t6["epoch"] == 12
    assert t6["roles"] == {"namespace_base": 65536, "system_slot": 10, "sr_slot": 6}
    assert t6["lazyPacketSha256"] == t4["lazyPacketSha256"]
    assert t6["commands"]["lazy"]["genesis_lazy"] == "ram-verified"
    assert t6["unexpectedReturnSeen"] is False
    assert "PKTP3|20261209c006f010|FAULT_TEST_START" in t6["observedLines"]

    # Slot artifacts and capability graph endpoints serve exact candidate bytes.
    app = Flask(__name__)
    register(app, backend)
    install(app, backend._artifact_revision_store)
    client = app.test_client()

    dev_catalog = client.get("/api/development-image/catalog").get_json()
    assert any(e["id"] == cid and e["name"] == "PocketFPGACandidate" for e in dev_catalog["entries"])
    assert inspect_image(backend, cid)["imageSha256"] == pocket_candidate.IMAGE_HASH

    for slot in (3, 4, 5, 7):
        resp = client.get(f"/api/namespace/diagnostic/{cid}/slot/{slot}")
        assert resp.status_code == 200
        data = resp.get_json()
        assert data["binary_hash"] == hashlib.sha256(
            struct.pack(f"<{len(data['words'])}I", *data["words"])
        ).hexdigest()
        if slot == 5:
            assert "absent from initial 128 KiB image" in data["provenance"]

    dna = client.get(f"/api/testing/build-dna?namespace={cid}").get_json()
    assert dna["ok"] is True and dna["inspectionOnly"] is True
    assert any(n["slot"] == 5 and n["availability"] == "descriptor-only" for n in dna["nodes"])
    # Verify neither example.PocketV1 (slot 3) nor calculator.Pocket (slot 5) has an edge to slot 14 (MMIO).
    assert not any(
        e.get("source") in ("slot-3", "slot-5") and e.get("targetSlot") == 14
        for e in dna["edges"]
    )


def test_compact_candidate_capsule_and_ide_inspection(backend):
    raw, payload, capsule = pocket_candidate.read_capsule(pocket_candidate.COMPACT_CAPSULE)
    assert len(raw) == 131072
    assert len(payload) == 16384
    assert hashlib.sha256(raw).hexdigest() == pocket_candidate.COMPACT_IMAGE_HASH
    assert hashlib.sha256(payload).hexdigest() == pocket_candidate.COMPACT_PAYLOAD_HASH
    assert capsule["packaging"] == "compact-runtime"

    cid = pocket_candidate.compact_identifier()
    entries = viewer_catalog(backend.NS_STATE_PATH)
    entry = next(item for item in entries if item["id"] == cid)
    assert entry["name"] == "PocketFPGACompactCandidate"
    assert entry["inspectionOnly"] is True

    with pytest.raises(ValueError, match="not an editable"):
        resolve_store("ascending", cid, backend.LUMPS_DIR, backend.NS_STATE_PATH)

    view = pocket_candidate.editor_view(cid)
    ins = view["inspection"]
    assert ins["name"] == "PocketFPGACompactCandidate"
    assert ins["packaging"] == "compact-runtime"
    assert ins["physicalQualification"] is None  # Offline verified only; not yet run on physical hardware
    fp = ins["candidateSummary"]["footprint"]
    assert fp["calculatorTotalBytes"] == 18432
    assert fp["bytesSavedByCompaction"] == 22528
    assert fp["primaryFreeHeadroomBytes"] >= 25536

    rows_by_slot = {r["slot"]: r for r in ins["rows"]}
    assert rows_by_slot[3]["sizeBytes"] == 2048
    assert rows_by_slot[3]["packaging"] == "compact-runtime"
    assert rows_by_slot[3]["runtimeProvenance"]["portableBinarySha256"] != rows_by_slot[3]["runtimeProvenance"]["runtimeLittleEndianSha256"]
    assert rows_by_slot[5]["sizeBytes"] == 16384
    assert rows_by_slot[5]["packaging"] == "compact-runtime"
    assert rows_by_slot[5]["runtimeProvenance"]["lazyPayloadSha256"] == pocket_candidate.COMPACT_PAYLOAD_HASH

    app = Flask(__name__)
    register(app, backend)
    install(app, backend._artifact_revision_store)
    client = app.test_client()

    dev_catalog = client.get("/api/development-image/catalog").get_json()
    assert any(e["id"] == cid and e["name"] == "PocketFPGACompactCandidate" for e in dev_catalog["entries"])
    slot3 = client.get(f"/api/namespace/diagnostic/{cid}/slot/3").get_json()
    assert slot3["byte_count"] == 2048
    assert slot3["packaging"] == "compact-runtime"
    assert slot3["runtime_provenance"]["savedFilename"] == "example.PocketV1.1.dca1d286.lump"
    slot5 = client.get(f"/api/namespace/diagnostic/{cid}/slot/5").get_json()
    assert slot5["byte_count"] == 16384
    assert slot5["runtime_provenance"]["savedFilename"] == "calculator.Pocket.1.cb5251ef.lump"
