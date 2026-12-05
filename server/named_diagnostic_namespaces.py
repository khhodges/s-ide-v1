"""Named, immutable inspection of the owner's physical Lazy CALL diagnostic.

Names are IDE metadata, never a rewrite of the tested Namespace or its tokens.
The capsule preserves both original Namespace regions and the separate payload.
"""
import base64
import hashlib
import json
from pathlib import Path
import struct
import zlib

from shared.namespace_header import unpack_namespace_word0

CAPSULE = Path(__file__).with_name("namespace-inspections") / "free-running-lazy.json"
NAMES = ("NamespaceOne", "NamespaceTwo")
IMAGE_HASH = "4d5c9391cbd7abca5dafd2c0de54dba97b6d18ce9ba216b1e579053fb5aea800"
LABELS = {
    0: {0: "NamespaceOne", 1: "Boot.Thread", 2: "SYSTEM.Thread",
        3: "test.DualBoot", 4: "ide.SecurityRegulator", 5: "test.Installed",
        6: "test.LazyPeer", 7: "test.System", 8: "Requester.Thread",
        9: "Worker.Thread", 10: "test.Requester", 11: "test.Worker",
        12: "Receive destination", 13: "Receive controller", 14: "UART",
        17: "Progress"},
    1: {0: "NamespaceTwo", 1: "Boot.Thread", 7: "test.System"},
}


def identifier(index):
    return hashlib.sha256(f"{IMAGE_HASH}:{index}".encode()).hexdigest()[:32]


def contains(value):
    return value in {identifier(0), identifier(1)}


def catalog():
    return [dict(id=identifier(i), name=name, profile="ascending",
                 inspectionOnly=True, tested=False)
            for i, name in enumerate(NAMES)]


def read_capsule(path=CAPSULE):
    capsule = json.loads(Path(path).read_text())
    if capsule["format"] != "church.named-inspection/v1":
        raise ValueError("Unknown diagnostic inspection capsule")
    packed = base64.b64decode(capsule["imageZlibBase64"], validate=True)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(packed, 131073)
    if (len(raw) != 131072 or not decoder.eof or decoder.unused_data
            or hashlib.sha256(raw).hexdigest() != IMAGE_HASH
            or capsule["imageSha256"] != IMAGE_HASH):
        raise ValueError("Named Namespace image integrity verification failed")
    payload = base64.b64decode(capsule["payloadBase64"], validate=True)
    if (len(payload) != 256 or hashlib.sha256(payload).hexdigest()
            != capsule["payloadSha256"]):
        raise ValueError("Named Namespace Lazy payload integrity verification failed")
    return raw, payload


def inspect(value):
    if not contains(value):
        raise ValueError("Unknown named diagnostic Namespace")
    index = next(i for i in range(2) if identifier(i) == value)
    raw, payload = read_capsule()
    base = index * 65536
    words = struct.unpack_from("<16384I", raw, base)
    header = unpack_namespace_word0(words[0])
    slots = header["slots"]
    table = words[3]
    if (header["total_words"] != 16384 or slots != 64 or words[2] != base
            or table != 16384 - slots * 4):
        raise ValueError("Named Namespace header geometry mismatch")
    rows = []
    for slot in range(slots):
        descriptor = words[16384 - (slot + 1) * 4:16384 - slot * 4]
        if not any(descriptor):
            continue
        location, authority, seal, extra = descriptor
        symbolic = index == 0 and slot == 6
        hardware = index == 0 and slot in (13, 14)
        memory_range = index == 0 and slot == 12
        kind = ("namespace" if slot == 0 else "thread" if slot == 1 or
                index == 0 and slot in (2, 8, 9) else "mmio" if hardware else
                "memory-range" if memory_range else "namespace-reference" if symbolic else
                "data" if slot == 17 else "lump")
        allocated = None if symbolic else (authority & 0x1ffff) + 1
        # Descriptor hardware locations are already device addresses; ordinary
        # allocations use word addresses in this diagnostic's exact ABI.
        byte_address = None if symbolic else location if hardware else location * 4
        rows.append(dict(slot=slot, name=LABELS[index].get(slot, f"Slot {slot}"),
                         kind=kind, policy="Lazy" if index == 0 and slot == 5 else
                         "Hardware" if hardware else "Resident",
                         location=None if symbolic else location,
                         byteAddress=byte_address, allocationWords=allocated,
                         sizeBytes=None if allocated is None else allocated * 4,
                         limit=None if symbolic else authority & 0x1ffff,
                         sequence=(authority >> 21) & 511,
                         rawWords=list(descriptor),
                         residency="Symbolic reference" if symbolic else
                         "Absent in original image; separate Lazy payload" if index == 0 and slot == 5
                         else "Device mapping" if hardware else
                         "RAM authority range; not another allocation" if memory_range else "Preloaded",
                         boot=not symbolic and not hardware and byte_address == words[4]))
    warnings = [
        "Exact original diagnostic image, not a live RAM readback. Naming does not alter the FPGA.",
        "NamespaceOne is the active diagnostic region; NamespaceTwo is inactive in this trial.",
        "The original image reserves test.Installed but omits its body. The reviewed 256-byte Lazy payload is separate.",
        "Names are retained diagnostic labels, not a replacement for the bytes' embedded API or capability evidence.",
    ]
    return dict(ok=True, id=value, name=NAMES[index], rows=rows, layoutRows=rows,
                layoutSource="frozen-image", fingerprint=IMAGE_HASH,
                capacityWords=16384, capacitySource="Exact diagnostic Namespace region",
                baseWord=base // 4, image=None, imageSha256=IMAGE_HASH,
                imageBytes=len(raw), inspectionOnly=True, releaseApproved=False,
                readOnly=True, hardwareError="Read-only diagnostic inspection; preparing or sending is disabled.",
                warnings=warnings, metadata=dict(namespaceName=NAMES[index],
                    namespaceBaseByte=base, namespaceTableWord=base // 4 + table,
                    bootEntryByte=words[4], lazyPayloadBytes=len(payload),
                    source="Free-running Lazy CALL diagnostic — 0102030405060708"))


def editor_view(value):
    result = inspect(value)
    return dict(ok=True, persisted=True, fingerprint=result["fingerprint"],
                inspection=result, projection=dict(rows=result["rows"], warnings=result["warnings"]),
                document=dict(format="church.named-inspection/v1", capacityWords=16384,
                              slotCount=64, rows=result["rows"]))


def graph(value):
    """Decode capabilities only from this selected region's exact saved bodies."""
    from hardware.thread_design import thread_layout
    from server.testing_build_dna import decode_gt
    view = inspect(value)
    raw, _payload = read_capsule()
    entries = {r["slot"]: dict(zip(("w0", "w1", "w2", "w3"), r["rawWords"]))
               for r in view["rows"] if r["kind"] != "namespace-reference"}
    nodes, edges = [], []
    for row in view["rows"]:
        kind = row["kind"]
        address, size = row["byteAddress"], row["sizeBytes"]
        resident = row["residency"] == "Preloaded"
        body = raw[address:address + size] if resident and address is not None else b""
        node = dict(id=f"slot-{row['slot']}", slot=row["slot"], name=row["name"],
                    kind={"namespace": "Namespace", "thread": "Thread", "mmio": "Hardware",
                          "lump": "Abstraction"}.get(kind, "Unclassified"),
                    location=row["location"], sizeWords=row["allocationWords"],
                    binaryHash=hashlib.sha256(body).hexdigest() if body else None,
                    availability="in-image" if resident else "descriptor-only",
                    rawDescriptor=row["rawWords"], initialDataRegisters=[],
                    nameSource="Retained diagnostic source label")
        nodes.append(node)
        if kind not in ("thread", "lump") or len(body) < 4:
            continue
        words = struct.unpack(f"<{len(body)//4}I", body)
        homes = []
        if kind == "thread":
            layout = thread_layout(len(words), (words[0] >> 10) & 8191)
            if layout["valid"]:
                homes = [(f"CR{i}", layout["caps_start"] + i) for i in range(12)]
                node["initialDataRegisters"] = list(words[layout["dr_start"]:layout["dr_start"]+16])
        else:
            cc = words[0] & 255
            if cc <= len(words) - 1:
                homes = [(f"C-list[{i}]", len(words)-cc+i) for i in range(cc)]
        for register, offset in homes:
            if offset < len(words):
                edges.append(decode_gt(words[offset], node["id"], register, entries, len(edges)))
    return dict(status="available", reason="Exact original diagnostic region, not live RAM.",
                imageHash=IMAGE_HASH, imageKind="diagnostic-image", imageLayout="namespace-header-v2",
                nodes=nodes, edges=edges, issues=view["warnings"], metadataWords=None,
                scope="Selected named Namespace only; no cross-Namespace reference inference.")
