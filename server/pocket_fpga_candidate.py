"""Read-only IDE inspection for the prepared Pocket calculator FPGA candidate.

Serves exact verified bytes and provenance from server/namespace-inspections/
pocket-fpga-candidate.json without mutating server/lumps/, existing user
designs, bitstreams, or physical hardware.
"""
import base64
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

from shared.namespace_header import unpack_namespace_word0

CAPSULE = Path(__file__).with_name("namespace-inspections") / "pocket-fpga-candidate.json"
COMPACT_CAPSULE = Path(__file__).with_name("namespace-inspections") / "pocket-fpga-compact-candidate.json"
QUALIFICATION_EVIDENCE = Path(__file__).resolve().parents[1] / "docs/reviews/pocket-fpga-qualification-evidence.json"
NAME = "PocketFPGACandidate"
IMAGE_HASH = "6ec4661feb02a27fa666116d6eedbd2196484e9c9c12bd3aa9b3c76ace184b55"
PAYLOAD_HASH = "1da4ea8a7a91e9e079cbe2e609f970ae45d24db0a79990e13b4faa2a90d215bf"
COMPACT_NAME = "PocketFPGACompactCandidate"
COMPACT_IMAGE_HASH = "e2d0215076375933b00ecc1486cafaeeb1f7c13482c430c4aec5e6b1d59eb6d5"
COMPACT_PAYLOAD_HASH = "80bc9188bfbd9e9716e7fe6541ae9c4037cdbcb8bfab76d02ff85696eacf4dd5"
LABELS = {
    0: "PocketFPGACandidate",
    1: "Boot.Thread",
    3: "example.PocketV1",
    4: "ide.SecurityRegulator",
    5: "calculator.Pocket",
    7: "calculator.System",
    12: "Receive destination",
    13: "M_BIT_DEV",
    14: "ARTIX7_MMIO_V1 (GenesisUART + GenesisReceiver)",
    15: "Peer Namespace (idle)",
}


def identifier():
    return hashlib.sha256(f"{IMAGE_HASH}:pocket-fpga-candidate".encode()).hexdigest()[:32]


def compact_identifier():
    return hashlib.sha256(f"{COMPACT_IMAGE_HASH}:pocket-fpga-compact-candidate".encode()).hexdigest()[:32]


def _spec_for(value):
    if value == identifier():
        return dict(
            id=value, name=NAME, capsule=CAPSULE, image_hash=IMAGE_HASH,
            payload_hash=PAYLOAD_HASH, payload_bytes=32768, packaging="api-only",
            include_qualification=True,
        )
    if value == compact_identifier():
        return dict(
            id=value, name=COMPACT_NAME, capsule=COMPACT_CAPSULE,
            image_hash=COMPACT_IMAGE_HASH, payload_hash=COMPACT_PAYLOAD_HASH,
            payload_bytes=16384, packaging="compact-runtime",
            include_qualification=False,
        )
    return None


def contains(value):
    return _spec_for(value) is not None


def catalog():
    entries = []
    if CAPSULE.is_file():
        entries.append(dict(id=identifier(), name=NAME, profile="ascending",
                            inspectionOnly=True, tested=False))
    if COMPACT_CAPSULE.is_file():
        entries.append(dict(id=compact_identifier(), name=COMPACT_NAME, profile="ascending",
                            inspectionOnly=True, tested=False))
    return entries


def read_capsule(path=CAPSULE, *, expected_image_hash=None, expected_payload_hash=None, expected_payload_bytes=None):
    path = Path(path)
    is_compact = path.resolve() == COMPACT_CAPSULE.resolve()
    img_hash = expected_image_hash or (COMPACT_IMAGE_HASH if is_compact else IMAGE_HASH)
    pay_hash = expected_payload_hash or (COMPACT_PAYLOAD_HASH if is_compact else PAYLOAD_HASH)
    pay_bytes = expected_payload_bytes or (16384 if is_compact else 32768)

    capsule = json.loads(path.read_text())
    if capsule.get("format") != "church.pocket-fpga-inspection/v1":
        raise ValueError("Unknown Pocket FPGA candidate inspection capsule")
    packed_img = base64.b64decode(capsule["imageZlibBase64"], validate=True)
    dec_img = zlib.decompressobj()
    raw = dec_img.decompress(packed_img, 131073)
    if (len(raw) != 131072 or not dec_img.eof or dec_img.unused_data
            or hashlib.sha256(raw).hexdigest() != img_hash
            or capsule.get("imageSha256") != img_hash):
        raise ValueError("Pocket FPGA candidate image integrity verification failed")
    packed_pay = base64.b64decode(capsule["payloadZlibBase64"], validate=True)
    dec_pay = zlib.decompressobj()
    payload = dec_pay.decompress(packed_pay, pay_bytes + 1)
    if (len(payload) != pay_bytes or not dec_pay.eof or dec_pay.unused_data
            or hashlib.sha256(payload).hexdigest() != pay_hash
            or capsule.get("payloadSha256") != pay_hash):
        raise ValueError("Pocket FPGA candidate Lazy payload integrity verification failed")
    return raw, payload, capsule


def inspect(value):
    spec = _spec_for(value)
    if spec is None:
        raise ValueError("Unknown Pocket FPGA candidate inspection")
    raw, payload, capsule = read_capsule(
        spec["capsule"],
        expected_image_hash=spec["image_hash"],
        expected_payload_hash=spec["payload_hash"],
        expected_payload_bytes=spec["payload_bytes"],
    )
    cand_name = spec["name"]
    img_hash = spec["image_hash"]
    packaging = spec["packaging"]
    report = capsule["candidateReport"]
    words = struct.unpack_from("<16384I", raw, 0)
    header = unpack_namespace_word0(words[0])
    slots = header["slots"]
    table = words[3]
    if header["total_words"] != 16384 or slots != 64 or words[2] != 0 or table != 16384 - slots * 4:
        raise ValueError("Pocket FPGA candidate Namespace header geometry mismatch")

    artifact_by_slot = {a["slot"]: a for a in report["artifactSelections"]}
    rows = []
    for slot in range(slots):
        descriptor = words[16384 - (slot + 1) * 4:16384 - slot * 4]
        if not any(descriptor):
            continue
        location, authority, seal, extra = descriptor
        lazy_pocket = slot == 5
        hardware = slot in (13, 14)
        memory_range = slot == 12
        peer_ref = slot == 15
        kind = (
            "namespace" if slot == 0 else
            "thread" if slot == 1 else
            "mmio" if hardware else
            "memory-range" if memory_range else
            "namespace-reference" if peer_ref else
            "lump"
        )
        if lazy_pocket:
            allocated = len(payload) // 4
            byte_address = report["artifactSelections"][1]["lazyDelivery"]["byteAddress"]
            limit = allocated - 1
            sequence = 7
        else:
            allocated = None if peer_ref else (authority & 0x1FFFFF) + 1
            byte_address = None if peer_ref else (location if hardware else location * 4)
            limit = None if peer_ref else (authority & 0x1FFFFF)
            sequence = 0 if peer_ref else ((authority >> 21) & 511)
        row_label = cand_name if slot == 0 else LABELS.get(slot, f"Slot {slot}")
        row = dict(
            slot=slot,
            name=row_label,
            kind=kind,
            policy="Lazy" if lazy_pocket else "Hardware" if hardware else "Resident",
            location=None if peer_ref else (byte_address // 4 if lazy_pocket else location),
            byteAddress=byte_address,
            allocationWords=allocated,
            sizeBytes=None if allocated is None else allocated * 4,
            limit=limit,
            sequence=sequence,
            rawWords=list(descriptor),
            residency=(
                f"Absent in initial image; delivered via DRX1 Lazy packet ({len(payload):,} B)" if lazy_pocket else
                "Device mapping (explicitly bound to calculator.System/SR only)" if hardware else
                "RAM authority range (SR-only); not another allocation" if memory_range else
                "Inactive peer Namespace reference" if peer_ref else
                "Preloaded Resident"
            ),
            boot=not lazy_pocket and not hardware and not peer_ref and byte_address == words[4],
        )
        if slot in artifact_by_slot:
            sel = artifact_by_slot[slot]
            row["savedSelection"] = sel
            row["packaging"] = sel.get("packaging", packaging)
            if "runtimeProvenance" in sel:
                row["runtimeProvenance"] = sel["runtimeProvenance"]
        if kind == "lump":
            body = payload if lazy_pocket else raw[byte_address:byte_address + allocated * 4]
            row["diagnosticArtifact"] = dict(
                namespace=value, slot=slot,
                token=f"pocket-fpga-{value}-{slot}",
                filename=f"{cand_name}.{slot}.snapshot.lump",
                abstraction=row["name"],
                binary_hash=hashlib.sha256(body).hexdigest(),
            )
        rows.append(row)

    if packaging == "compact-runtime":
        fp = report["footprint"]
        warnings = [
            f"Memory-saving compact runtime Genesis V2 candidate — strips build-time API/relocation JSON from localized calculator derivatives (calculator footprint {fp['calculatorTotalBytes']:,} B vs {fp['apiOnlyCalculatorBytes']:,} B; saves {fp['bytesSavedByCompaction']:,} B; {fp['primaryFreeHeadroomBytes']:,} B free in Primary Namespace). Zero bitstream changes; offline RTL verified, physical run separate.",
            f"calculator.Pocket ({len(payload):,} bytes, compact-runtime) is Lazy: absent in the initial 128 KiB image and delivered via the bundled DRX1 packet.",
            "Output isolation: calculator.Pocket.Display and example.PocketV1 retain ZERO MMIO/device authority. Only calculator.System holds ARTIX7_MMIO_V1 to emit returned Text over GenesisUART (0x40000040/0x40000044).",
            "Portable library bytes in server/lumps/ remain unmodified; every stripped runtime derivative carries explicit cryptographic provenance linking its runtime hash back to the immutable portable original and exact binding plan.",
        ]
    else:
        warnings = [
            "Disposable Genesis V2 FPGA software-image candidate — physically qualified on Artix-7 Wukong V3 (2026-12-09), including relocated upper-Namespace (0x10000) and slot-layout portability across success, numeric error, and Hard Fault paths (Trials 4-6); second physical board remains separate.",
            "calculator.Pocket (32,768 bytes) is Lazy: absent in the initial 128 KiB image and delivered via the bundled DRX1 packet.",
            "Output isolation: calculator.Pocket.Display and example.PocketV1 retain ZERO MMIO/device authority. Only calculator.System holds ARTIX7_MMIO_V1 to emit returned Text over GenesisUART (0x40000040/0x40000044).",
            "Portable library bytes in server/lumps/ remain unmodified; destination-local bindings are separate derivatives.",
        ]
    physical_qualification = (
        json.loads(QUALIFICATION_EVIDENCE.read_text())
        if spec["include_qualification"] and QUALIFICATION_EVIDENCE.is_file() else None
    )
    return dict(
        ok=True, id=value, name=cand_name, packaging=packaging, rows=rows, layoutRows=rows,
        layoutSource="frozen-image", fingerprint=img_hash,
        objectEditorFingerprint=img_hash,
        capacityWords=16384, capacitySource="Genesis V2 primary Namespace (64 KiB of 128 KiB envelope)",
        baseWord=0, image=None, imageSha256=img_hash,
        imageBytes=len(raw), inspectionOnly=True, releaseApproved=False,
        readOnly=True,
        hardwareError="Read-only candidate inspection; uploading, START, and live activation are out of scope here.",
        warnings=warnings,
        physicalQualification=physical_qualification,
        candidateSummary=dict(
            packaging=packaging,
            boardProfile=report["boardProfile"],
            outputInterface=report["outputInterface"],
            artifactSelections=report["artifactSelections"],
            residentDependencies=report["residentDependencies"],
            heapAllocations=report["heapAllocations"],
            footprint=report["footprint"],
            genesisImage=report["genesisImage"],
            physicalRunChecklist=report["physicalRunChecklist"],
            evidenceBoundary=report["evidenceBoundary"],
        ),
        metadata=dict(
            namespaceName=cand_name,
            packaging=packaging,
            namespaceBaseByte=0,
            namespaceTableWord=table,
            bootEntryByte=words[4],
            lazyPayloadBytes=len(payload),
            lazyPacketSha256=capsule["lazyPacketSha256"],
            systemSlot=7,
            srSlot=4,
            source=f"{cand_name} — {report['runTag']}",
        ),
    )


def editor_view(value):
    result = inspect(value)
    return dict(
        ok=True, persisted=True, fingerprint=result["fingerprint"],
        inspection=result,
        projection=dict(rows=result["rows"], warnings=result["warnings"]),
        document=dict(
            format="church.pocket-fpga-inspection/v1",
            capacityWords=16384, slotCount=64, rows=result["rows"],
        ),
    )


def slot_artifact(value, slot):
    spec = _spec_for(value)
    if spec is None:
        raise ValueError("Unknown Pocket FPGA candidate inspection")
    view = inspect(value)
    row = next((r for r in view["rows"] if r["slot"] == slot), None)
    if not row or row["kind"] != "lump":
        raise ValueError("This slot is not a candidate code LUMP")
    raw, payload, capsule = read_capsule(
        spec["capsule"],
        expected_image_hash=spec["image_hash"],
        expected_payload_hash=spec["payload_hash"],
        expected_payload_bytes=spec["payload_bytes"],
    )
    separate = slot == 5
    body = payload if separate else raw[row["byteAddress"]:row["byteAddress"] + row["sizeBytes"]]
    words = list(struct.unpack(f"<{len(body) // 4}I", body))
    from server.testing_build_dna import decode_gt
    entries = {r["slot"]: dict(zip(("w0", "w1", "w2", "w3"), r["rawWords"]))
               for r in view["rows"] if r["kind"] != "namespace-reference"}
    labels = {r["slot"]: r["name"] for r in view["rows"]}
    cc = words[0] & 255
    edges = []
    for i in range(cc):
        edge = decode_gt(words[len(words) - cc + i], f"slot-{slot}", f"C-list[{i}]", entries, i)
        edges.append(dict(edge, name=f"C-list[{i}]",
                          targetName=labels.get(edge.get("targetSlot"), "NULL or SR-localized at delivery")))
    src_entry = capsule.get("sources", {}).get(str(slot))
    source_text = src_entry["source"] if src_entry else ""
    source_sha = src_entry["sha256"] if src_entry else None
    result = dict(
        ok=True, **row["diagnosticArtifact"], words=words,
        namespaceName=spec["name"], imageSha256=spec["image_hash"],
        packaging=row.get("packaging", spec["packaging"]),
        inspectionOnly=True, byte_count=len(body), raw_tail_hex="",
        source_snapshot=source_text, source_sha256=source_sha,
        source_provenance=(
            "Compact runtime derivative (code + C-list only) of exact approved saved library artifact (immutable portable original in server/lumps/)."
            if slot in (3, 5) and spec["packaging"] == "compact-runtime" else
            "Localized derivative of exact approved saved library artifact (immutable portable original in server/lumps/)."
            if slot in (3, 5) else
            "Retained resident bootstrap/runtime source for this disposable FPGA candidate."
        ),
        api_snapshot=re.findall(r"^\s*(?:main\s+)?method\s+[^\n{]+", source_text, re.M) if source_text else [],
        capability_names=[e["name"] for e in edges],
        diagnostic_edges=edges,
        provenance=(
            "Separate reviewed DRX1 Lazy payload; absent from initial 128 KiB image, not a live RAM readback."
            if separate else
            "Exact localized candidate image body; not a live RAM readback."
        ),
    )
    if "runtimeProvenance" in row:
        result["runtime_provenance"] = row["runtimeProvenance"]
    return result


def graph(value):
    from hardware.thread_design import thread_layout
    from server.testing_build_dna import decode_gt
    spec = _spec_for(value)
    if spec is None:
        raise ValueError("Unknown Pocket FPGA candidate inspection")
    view = inspect(value)
    raw, _payload, _capsule = read_capsule(
        spec["capsule"],
        expected_image_hash=spec["image_hash"],
        expected_payload_hash=spec["payload_hash"],
        expected_payload_bytes=spec["payload_bytes"],
    )
    entries = {r["slot"]: dict(zip(("w0", "w1", "w2", "w3"), r["rawWords"]))
               for r in view["rows"] if r["kind"] != "namespace-reference"}
    nodes, edges = [], []
    for row in view["rows"]:
        kind = row["kind"]
        address, size = row["byteAddress"], row["sizeBytes"]
        resident = row["policy"] != "Lazy" and row["kind"] not in ("mmio", "memory-range", "namespace-reference")
        body = raw[address:address + size] if resident and address is not None and size is not None else b""
        node = dict(
            id=f"slot-{row['slot']}", slot=row["slot"], name=row["name"],
            kind={"namespace": "Namespace", "thread": "Thread", "mmio": "Hardware",
                  "lump": "Abstraction"}.get(kind, "Unclassified"),
            location=row["location"], sizeWords=row["allocationWords"],
            binaryHash=hashlib.sha256(body).hexdigest() if body else None,
            availability="in-image" if resident else "descriptor-only",
            rawDescriptor=row["rawWords"], initialDataRegisters=[],
            nameSource=f"{spec['name']} inspection label",
        )
        nodes.append(node)
        if kind not in ("thread", "lump") or len(body) < 4:
            continue
        words = struct.unpack(f"<{len(body) // 4}I", body)
        homes = []
        if kind == "thread":
            layout = thread_layout(len(words), (words[0] >> 10) & 8191)
            if layout["valid"]:
                homes = [(f"CR{i}", layout["caps_start"] + i) for i in range(12)]
                node["initialDataRegisters"] = list(words[layout["dr_start"]:layout["dr_start"] + 16])
        else:
            cc = words[0] & 255
            if cc <= len(words) - 1:
                homes = [(f"C-list[{i}]", len(words) - cc + i) for i in range(cc)]
        for register, offset in homes:
            if offset < len(words):
                edges.append(decode_gt(words[offset], node["id"], register, entries, len(edges)))
    return dict(
        status="available",
        reason=f"Exact prepared {spec['name']} image, not live RAM.",
        imageHash=spec["image_hash"], imageKind="diagnostic-image", imageLayout="namespace-header-v2",
        nodes=nodes, edges=edges, issues=view["warnings"], metadataWords=None,
        scope=f"Selected {spec['name']} Namespace only; no live hardware installation.",
    )
