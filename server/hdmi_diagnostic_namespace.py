"""Read-only IDE inspection for the Genesis HDMI monitor diagnostic Namespace.

Serves exact verified bytes from server/namespace-inspections/
hdmi-monitor-diagnostic.json without mutating server/lumps/, user designs,
bitstreams, or physical hardware.
"""
import base64
import hashlib
import json
from pathlib import Path
import struct
import zlib

from shared.namespace_header import unpack_namespace_word0

CAPSULE = Path(__file__).with_name("namespace-inspections") / "hdmi-monitor-diagnostic.json"
NAME = "HDMIMonitorDiagnostic"
IMAGE_HASH = "ea17e9f6e865733a62a6ea0dfc08f2f06c894ebf953ee7112489467d09e39b4e"
LABELS = {
    0: "HDMIMonitorDiagnostic",
    1: "Boot.Thread",
    3: "GenesisHDMI (0x40000500..0x40000514)",
    4: "GenesisUART (0x40000040..0x40000044)",
    6: "hdmi.DiagnosticEntry (SYSTEM)",
    9: "ide.SecurityRegulator",
}
CAPABILITY_NAMES = {
    6: ["self", "GenesisHDMI", "GenesisUART"],
}


def identifier():
    return hashlib.sha256(f"{IMAGE_HASH}:hdmi-monitor-diagnostic".encode()).hexdigest()[:32]


def contains(value):
    return value == identifier()


def catalog():
    if not CAPSULE.is_file():
        return []
    return [dict(id=identifier(), name=NAME, profile="ascending",
                 inspectionOnly=True, tested=True)]


def read_capsule(path=CAPSULE):
    capsule = json.loads(Path(path).read_text())
    if capsule.get("format") != "church.hdmi-diagnostic-inspection/v1":
        raise ValueError("Unknown HDMI diagnostic inspection capsule")
    packed = base64.b64decode(capsule["imageZlibBase64"], validate=True)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(packed, 131073)
    if (len(raw) != 131072 or not decoder.eof or decoder.unused_data
            or hashlib.sha256(raw).hexdigest() != IMAGE_HASH
            or capsule.get("imageSha256") != IMAGE_HASH):
        raise ValueError("HDMI diagnostic image integrity verification failed")
    return raw, capsule


def inspect(value):
    if not contains(value):
        raise ValueError("Unknown HDMI diagnostic Namespace")
    raw, capsule = read_capsule()
    words = struct.unpack_from("<32768I", raw, 0)
    header = unpack_namespace_word0(words[0])
    slots = header["slots"]
    table = words[3]
    if (header["total_words"] != 32768 or slots != 256 or words[2] != 0
            or table != 32768 - slots * 4):
        raise ValueError("HDMI diagnostic Namespace header geometry mismatch")
    rows = []
    for slot in range(slots):
        descriptor = words[32768 - (slot + 1) * 4:32768 - slot * 4]
        if not any(descriptor):
            continue
        location, authority, seal, extra = descriptor
        hardware = slot in (3, 4)
        kind = (
            "namespace" if slot == 0 else
            "thread" if slot == 1 else
            "mmio" if hardware else
            "lump"
        )
        allocated = (authority & 0x1ffff) + 1
        byte_address = location if hardware else location * 4
        rows.append(dict(
            slot=slot,
            name=LABELS.get(slot, f"Slot {slot}"),
            kind=kind,
            policy="Hardware" if hardware else "Resident",
            location=location,
            byteAddress=byte_address,
            allocationWords=allocated,
            sizeBytes=allocated * 4,
            limit=authority & 0x1ffff,
            sequence=(authority >> 21) & 511,
            rawWords=list(descriptor),
            residency="Device mapping" if hardware else "Preloaded",
            boot=not hardware and byte_address == words[4],
        ))
    for row in rows:
        if row["kind"] == "lump":
            body = raw[row["byteAddress"]:row["byteAddress"] + row["sizeBytes"]]
            row["diagnosticArtifact"] = dict(
                namespace=value,
                slot=row["slot"],
                token=f"diagnostic-{value}-{row['slot']}",
                filename=f"{NAME}.{row['slot']}.snapshot.lump",
                abstraction=row["name"],
                binary_hash=hashlib.sha256(body).hexdigest(),
            )
    warnings = [
        "Exact frozen HDMI monitor diagnostic image (SHA-256 ea17e9f6…), not a live RAM readback.",
        "Physical Board 1 run emitted HDMI STATUS=0100101000000011 (enable=1, HPD=1, frame_count=74) with monitor at no signal; OSERDESE2 post-lock reset fix is deferred to the next bitstream.",
        "Read-only inspection; does not modify bitstreams, saved designs, or physical hardware.",
    ]
    return dict(
        ok=True,
        id=value,
        name=NAME,
        rows=rows,
        layoutRows=rows,
        layoutSource="frozen-image",
        fingerprint=IMAGE_HASH,
        objectEditorFingerprint=IMAGE_HASH,
        capacityWords=32768,
        capacitySource="Exact 128 KiB Genesis V2 Namespace image",
        baseWord=0,
        image=None,
        imageSha256=IMAGE_HASH,
        imageBytes=len(raw),
        inspectionOnly=True,
        releaseApproved=False,
        readOnly=True,
        hardwareError="Read-only diagnostic inspection; preparing or sending is disabled.",
        warnings=warnings,
        metadata=dict(
            namespaceName=NAME,
            namespaceBaseByte=0,
            namespaceTableWord=table,
            bootEntryByte=words[4],
            systemSlot=capsule["systemSlot"],
            srSlot=capsule["srSlot"],
            source="Extended HDMI monitor diagnostic (scripts/prepare_hdmi_monitor_image.py)",
        ),
    )


def editor_view(value):
    result = inspect(value)
    return dict(
        ok=True,
        persisted=True,
        fingerprint=result["fingerprint"],
        inspection=result,
        projection=dict(rows=result["rows"], warnings=result["warnings"]),
        document=dict(
            format="church.hdmi-diagnostic-inspection/v1",
            capacityWords=32768,
            slotCount=256,
            rows=result["rows"],
        ),
    )


def slot_artifact(value, slot):
    view = inspect(value)
    row = next((r for r in view["rows"] if r["slot"] == slot), None)
    if not row or row["kind"] != "lump":
        raise ValueError("This slot is not a diagnostic code LUMP")
    raw, _capsule = read_capsule()
    body = raw[row["byteAddress"]:row["byteAddress"] + row["sizeBytes"]]
    words = list(struct.unpack(f"<{len(body) // 4}I", body))
    cc = words[0] & 255
    from server.testing_build_dna import decode_gt
    entries = {r["slot"]: dict(zip(("w0", "w1", "w2", "w3"), r["rawWords"]))
               for r in view["rows"]}
    labels = {r["slot"]: r["name"] for r in view["rows"]}
    names = CAPABILITY_NAMES.get(slot, [f"C-list[{i}]" for i in range(cc)])
    edges = []
    for i in range(cc):
        edge = decode_gt(words[len(words) - cc + i], f"slot-{slot}", f"C-list[{i}]", entries, i)
        name = names[i] if i < len(names) else f"C-list[{i}]"
        edges.append(dict(edge, name=name,
                          targetName=labels.get(edge.get("targetSlot"), "NULL or unresolved")))
    return dict(
        ok=True,
        **row["diagnosticArtifact"],
        words=words,
        namespaceName=NAME,
        imageSha256=IMAGE_HASH,
        inspectionOnly=True,
        byte_count=len(body),
        raw_tail_hex="",
        source_snapshot="",
        source_sha256="",
        source_provenance="Generated directly by hardware/export_compare/hdmi_program.py; no separate CLOOMC source file.",
        api_snapshot=[],
        capability_names=names[:cc],
        diagnostic_edges=edges,
        provenance="Exact frozen HDMI monitor diagnostic image; not a live RAM readback.",
    )


def graph(value):
    """Decode capabilities only from this frozen image's exact saved bodies."""
    from hardware.thread_design import thread_layout
    from server.testing_build_dna import decode_gt
    view = inspect(value)
    raw, _capsule = read_capsule()
    entries = {r["slot"]: dict(zip(("w0", "w1", "w2", "w3"), r["rawWords"]))
               for r in view["rows"]}
    nodes, edges = [], []
    for row in view["rows"]:
        kind = row["kind"]
        address, size = row["byteAddress"], row["sizeBytes"]
        resident = row["residency"] == "Preloaded"
        body = raw[address:address + size] if resident and address is not None else b""
        node = dict(
            id=f"slot-{row['slot']}",
            slot=row["slot"],
            name=row["name"],
            kind={"namespace": "Namespace", "thread": "Thread", "mmio": "Hardware",
                  "lump": "Abstraction"}.get(kind, "Unclassified"),
            location=row["location"],
            sizeWords=row["allocationWords"],
            binaryHash=hashlib.sha256(body).hexdigest() if body else None,
            availability="in-image" if resident else "descriptor-only",
            rawDescriptor=row["rawWords"],
            initialDataRegisters=[],
            nameSource="Retained HDMI diagnostic label",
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
        reason="Exact frozen HDMI monitor diagnostic image, not live RAM.",
        imageHash=IMAGE_HASH,
        imageKind="diagnostic-image",
        imageLayout="namespace-header-v2",
        nodes=nodes,
        edges=edges,
        issues=view["warnings"],
        metadataWords=None,
        scope="Frozen HDMI monitor diagnostic Namespace only; GT fields in C-lists and Thread homes.",
    )
