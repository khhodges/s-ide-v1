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
QUALIFICATION_EVIDENCE = Path(__file__).resolve().parents[1] / "docs/reviews/pocket-fpga-qualification-evidence.json"
NAME = "PocketFPGACandidate"
IMAGE_HASH = "6ec4661feb02a27fa666116d6eedbd2196484e9c9c12bd3aa9b3c76ace184b55"
PAYLOAD_HASH = "1da4ea8a7a91e9e079cbe2e609f970ae45d24db0a79990e13b4faa2a90d215bf"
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


def contains(value):
    return value == identifier()


def catalog():
    if not CAPSULE.is_file():
        return []
    return [dict(id=identifier(), name=NAME, profile="ascending",
                 inspectionOnly=True, tested=False)]


def read_capsule(path=CAPSULE):
    capsule = json.loads(Path(path).read_text())
    if capsule.get("format") != "church.pocket-fpga-inspection/v1":
        raise ValueError("Unknown Pocket FPGA candidate inspection capsule")
    packed_img = base64.b64decode(capsule["imageZlibBase64"], validate=True)
    dec_img = zlib.decompressobj()
    raw = dec_img.decompress(packed_img, 131073)
    if (len(raw) != 131072 or not dec_img.eof or dec_img.unused_data
            or hashlib.sha256(raw).hexdigest() != IMAGE_HASH
            or capsule.get("imageSha256") != IMAGE_HASH):
        raise ValueError("Pocket FPGA candidate image integrity verification failed")
    packed_pay = base64.b64decode(capsule["payloadZlibBase64"], validate=True)
    dec_pay = zlib.decompressobj()
    payload = dec_pay.decompress(packed_pay, 32769)
    if (len(payload) != 32768 or not dec_pay.eof or dec_pay.unused_data
            or hashlib.sha256(payload).hexdigest() != PAYLOAD_HASH
            or capsule.get("payloadSha256") != PAYLOAD_HASH):
        raise ValueError("Pocket FPGA candidate Lazy payload integrity verification failed")
    return raw, payload, capsule


def inspect(value):
    if not contains(value):
        raise ValueError("Unknown Pocket FPGA candidate inspection")
    raw, payload, capsule = read_capsule()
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
        row = dict(
            slot=slot,
            name=LABELS.get(slot, f"Slot {slot}"),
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
                "Absent in initial image; delivered via DRX1 Lazy packet (32,768 B)" if lazy_pocket else
                "Device mapping (explicitly bound to calculator.System/SR only)" if hardware else
                "RAM authority range (SR-only); not another allocation" if memory_range else
                "Inactive peer Namespace reference" if peer_ref else
                "Preloaded Resident"
            ),
            boot=not lazy_pocket and not hardware and not peer_ref and byte_address == words[4],
        )
        if slot in artifact_by_slot:
            row["savedSelection"] = artifact_by_slot[slot]
        if kind == "lump":
            body = payload if lazy_pocket else raw[byte_address:byte_address + allocated * 4]
            row["diagnosticArtifact"] = dict(
                namespace=value, slot=slot,
                token=f"pocket-fpga-{value}-{slot}",
                filename=f"{NAME}.{slot}.snapshot.lump",
                abstraction=row["name"],
                binary_hash=hashlib.sha256(body).hexdigest(),
            )
        rows.append(row)

    warnings = [
        "Disposable Genesis V2 FPGA software-image candidate — physically qualified on Artix-7 Wukong V3 (2026-12-09), including relocated upper-Namespace (0x10000) and slot-layout portability (Trial 4); second physical board remains separate.",
        "calculator.Pocket (32,768 bytes) is Lazy: absent in the initial 128 KiB image and delivered via the bundled DRX1 packet.",
        "Output isolation: calculator.Pocket.Display and example.PocketV1 retain ZERO MMIO/device authority. Only calculator.System holds ARTIX7_MMIO_V1 to emit returned Text over GenesisUART (0x40000040/0x40000044).",
        "Portable library bytes in server/lumps/ remain unmodified; destination-local bindings are separate derivatives.",
    ]
    physical_qualification = (
        json.loads(QUALIFICATION_EVIDENCE.read_text())
        if QUALIFICATION_EVIDENCE.is_file() else None
    )
    return dict(
        ok=True, id=value, name=NAME, rows=rows, layoutRows=rows,
        layoutSource="frozen-image", fingerprint=IMAGE_HASH,
        objectEditorFingerprint=IMAGE_HASH,
        capacityWords=16384, capacitySource="Genesis V2 primary Namespace (64 KiB of 128 KiB envelope)",
        baseWord=0, image=None, imageSha256=IMAGE_HASH,
        imageBytes=len(raw), inspectionOnly=True, releaseApproved=False,
        readOnly=True,
        hardwareError="Read-only candidate inspection; uploading, START, and live activation are out of scope here.",
        warnings=warnings,
        physicalQualification=physical_qualification,
        candidateSummary=dict(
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
            namespaceName=NAME,
            namespaceBaseByte=0,
            namespaceTableWord=table,
            bootEntryByte=words[4],
            lazyPayloadBytes=len(payload),
            lazyPacketSha256=capsule["lazyPacketSha256"],
            systemSlot=7,
            srSlot=4,
            source=f"Pocket Calculator FPGA Candidate — {report['runTag']}",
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
    view = inspect(value)
    row = next((r for r in view["rows"] if r["slot"] == slot), None)
    if not row or row["kind"] != "lump":
        raise ValueError("This slot is not a candidate code LUMP")
    raw, payload, capsule = read_capsule()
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
    return dict(
        ok=True, **row["diagnosticArtifact"], words=words,
        namespaceName=NAME, imageSha256=IMAGE_HASH,
        inspectionOnly=True, byte_count=len(body), raw_tail_hex="",
        source_snapshot=source_text, source_sha256=source_sha,
        source_provenance=(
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


def graph(value):
    from hardware.thread_design import thread_layout
    from server.testing_build_dna import decode_gt
    view = inspect(value)
    raw, _payload, _capsule = read_capsule()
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
            nameSource="Pocket FPGA candidate inspection label",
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
        reason="Exact prepared Pocket FPGA candidate image, not live RAM.",
        imageHash=IMAGE_HASH, imageKind="diagnostic-image", imageLayout="namespace-header-v2",
        nodes=nodes, edges=edges, issues=view["warnings"], metadataWords=None,
        scope="Selected Pocket FPGA candidate Namespace only; no live hardware installation.",
    )
