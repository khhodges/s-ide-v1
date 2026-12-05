"""Named, immutable inspection of the owner's physical Lazy CALL diagnostic.

Names are IDE metadata, never a rewrite of the tested Namespace or its tokens.
The capsule preserves both original Namespace regions and the separate payload.
"""
import base64
import hashlib
import json
import re
from pathlib import Path
import struct
import zlib

from shared.namespace_header import unpack_namespace_word0

CAPSULE = Path(__file__).with_name("namespace-inspections") / "free-running-lazy.json"
NAMES = ("NamespaceOne", "NamespaceTwo")
IMAGE_HASH = "4d5c9391cbd7abca5dafd2c0de54dba97b6d18ce9ba216b1e579053fb5aea800"
SOURCE_HASH = "4697832ee18ecb1e30c2a9bbc9269dc8d81f8e53691fee9efdcb415db5edfb2f"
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
    for row in rows:
        if row["kind"] == "lump":
            body = payload if index == 0 and row["slot"] == 5 else raw[
                row["byteAddress"]:row["byteAddress"] + row["sizeBytes"]]
            row["diagnosticArtifact"] = dict(
                namespace=value, slot=row["slot"],
                token=f"diagnostic-{value}-{row['slot']}",
                filename=f"{NAMES[index]}.{row['slot']}.snapshot.lump",
                abstraction=row["name"], binary_hash=hashlib.sha256(body).hexdigest())
    warnings = [
        "Exact original diagnostic image, not a live RAM readback. Naming does not alter the FPGA.",
        "NamespaceOne is the active diagnostic region; NamespaceTwo is inactive in this trial.",
        "The original image reserves test.Installed but omits its body. The reviewed 256-byte Lazy payload is separate.",
        "Names are retained diagnostic labels, not a replacement for the bytes' embedded API or capability evidence.",
    ]
    return dict(ok=True, id=value, name=NAMES[index], rows=rows, layoutRows=rows,
                layoutSource="frozen-image", fingerprint=IMAGE_HASH,
                objectEditorFingerprint=IMAGE_HASH,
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


def slot_artifact(value, slot):
    """An exact frozen body, never a name lookup in the mutable LUMP library."""
    view = inspect(value)
    row = next((r for r in view["rows"] if r["slot"] == slot), None)
    if not row or row["kind"] != "lump":
        raise ValueError("This slot is not a diagnostic code LUMP")
    index = NAMES.index(view["name"])
    raw, payload = read_capsule()
    separate = index == 0 and slot == 5
    body = payload if separate else raw[row["byteAddress"]:row["byteAddress"] + row["sizeBytes"]]
    packed = json.loads(CAPSULE.with_name("free-running-lazy-sources.json").read_text())
    decoder = zlib.decompressobj()
    source_bytes = decoder.decompress(base64.b64decode(packed["sourceZlibBase64"], validate=True), 262145)
    if (len(source_bytes) > 262144 or not decoder.eof or decoder.unused_data
            or hashlib.sha256(source_bytes).hexdigest() != SOURCE_HASH):
        raise ValueError("Diagnostic source snapshot integrity verification failed")
    snapshots = json.loads(source_bytes)
    if snapshots["imageSha256"] != IMAGE_HASH or snapshots["format"] != "church.diagnostic-source/v1":
        raise ValueError("Diagnostic source snapshot belongs to another image")
    snapshot = snapshots["sources"][f"{index}:{slot}"]
    source = snapshot["source"]
    words = list(struct.unpack(f"<{len(body)//4}I", body))
    cw = (words[0] >> 10) & 8191
    if (hashlib.sha256(source.encode()).hexdigest() != snapshot["sha256"]
            or hashlib.sha256(body[:(cw+1)*4]).hexdigest() != snapshot["codeSha256"]):
        raise ValueError("Diagnostic source does not match the selected code")
    declared = re.search(r"\bcapabilities\s*\{([^}]+)\}", source)
    names = [entry.strip().split()[0] for entry in declared[1].split(",")] if declared else []
    from server.testing_build_dna import decode_gt
    entries = {r["slot"]: dict(zip(("w0", "w1", "w2", "w3"), r["rawWords"]))
               for r in view["rows"] if r["kind"] != "namespace-reference"}
    labels = {r["slot"]: r["name"] for r in view["rows"]}
    cc = words[0] & 255
    if cc != len(names):
        raise ValueError("Retained capability names do not match the exact C-list")
    edges = []
    for i in range(cc):
        edge = decode_gt(words[len(words)-cc+i], f"slot-{slot}", f"C-list[{i}]", entries, i)
        edges.append(dict(edge, name=names[i],
                          targetName=labels.get(edge.get("targetSlot"), "NULL or unresolved")))
    return dict(ok=True, **row["diagnosticArtifact"], words=words,
                namespaceName=view["name"], imageSha256=IMAGE_HASH,
                inspectionOnly=True, byte_count=len(body), raw_tail_hex="",
                source_snapshot=source, source_sha256=snapshot["sha256"],
                source_provenance="Separately retained source; exact compiled instruction words verified. Not embedded source.",
                api_snapshot=re.findall(r"^\s*(?:main\s+)?method\s+[^\n{]+", source, re.M),
                capability_names=names, diagnostic_edges=edges,
                provenance="Separate reviewed Lazy payload; absent from original image, not a live RAM readback."
                if separate else "Exact original diagnostic image; not a live RAM readback.")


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
