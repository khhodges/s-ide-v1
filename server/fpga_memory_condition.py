"""Read-only FPGA memory condition view from correlated Genesis install state.

The active genesis-framed-v1 bitstream has no UART RAM readback channel. When
the FPGA is connected and the IDE server holds an exact correlated Genesis
image (READY or RUNNING for the current board session) and any confirmed DRX1
Lazy receipt, this module parses the exact 128 KiB image bytes to report:
  - 1 or 2 (or more) V2 Namespaces at their exact RAM locations
  - every occupied Namespace slot with exact word/byte bounds and residency
  - any confirmed (or retained-not-yet-delivered) Lazy Load at its exact location
  - a unified sorted 128 KiB memory map for visual inspection.

When the FPGA is connected without a correlated install in this server session,
it reports condition="unconfirmed" explicitly rather than guessing or falling
back to simulator memory.
"""
import hashlib
import re
import struct
import time

from shared.genesis_image import IMAGE_BYTES, PROTOCOL
from shared.namespace_header import (
    NAMESPACE_HEADER_V2_TAG,
    NAMESPACE_HEADER_V2_WORDS,
    unpack_namespace_word0,
)

TOTAL_WORDS = IMAGE_BYTES // 4  # 32,768 words = 128 KiB
_MMIO_BASE = 0x40000000
_NAME_RE = re.compile(rb"[A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*")
_JSON_NAME_RE = re.compile(rb'"name"\s*:\s*"([A-Za-z][A-Za-z0-9_]*\.[A-Za-z][A-Za-z0-9_]*)"')


def _rol32(value, amount):
    return ((value << amount) | (value >> (32 - amount))) & 0xFFFFFFFF


def _v2_seal(location, authority):
    return _rol32(location, 7) ^ _rol32(authority & 0x3FFFFFFF, 13) ^ 0xDEADBEEF


def _try_parse_v2_namespace_header(words, base_word):
    """Validate and decode a V2 Namespace header at base_word, or return None."""
    if base_word < 0 or base_word + NAMESPACE_HEADER_V2_WORDS > len(words):
        return None
    if words[base_word + 1] != NAMESPACE_HEADER_V2_TAG:
        return None
    try:
        w0 = unpack_namespace_word0(words[base_word])
    except ValueError:
        return None
    slots = w0["slots"]
    extent = w0["total_words"]
    table_offset = extent - slots * 4
    base_byte = base_word * 4
    if (
        slots < 2
        or extent < 8192
        or base_word + extent > len(words)
        or table_offset < NAMESPACE_HEADER_V2_WORDS
        or words[base_word + 2] != base_byte
        or words[base_word + 3] != table_offset
        or words[base_word + 4] % 4 != 0
        or not (base_byte + 64 <= words[base_word + 4] < (base_word + table_offset) * 4)
        or words[base_word + 5] != 6
        or any(words[base_word + 6 : base_word + 16])
    ):
        return None

    # Verify slot 0 (Namespace root) and slot 1 (Boot.Thread) seals.
    root_at = base_word + extent - 4
    thread_at = base_word + extent - 8
    root_loc, root_auth, root_seal, _ = words[root_at : root_at + 4]
    thr_loc, thr_auth, thr_seal, _ = words[thread_at : thread_at + 4]
    if root_loc != base_word or (root_auth & 0x80000000):
        return None
    if root_seal != _v2_seal(root_loc, root_auth):
        return None
    if (thr_auth & 0x80000000) or thr_seal != _v2_seal(thr_loc, thr_auth):
        return None

    root_version = (root_auth >> 21) & 511
    root_id = 0x02000000 | (root_version << 16) | (base_byte << 32) | (root_auth << 64)
    return {
        "baseWord": base_word,
        "baseByte": base_byte,
        "totalWords": extent,
        "totalBytes": extent * 4,
        "endWord": base_word + extent,
        "endByte": (base_word + extent) * 4,
        "slots": slots,
        "tableOffsetWords": table_offset,
        "tableStartWord": base_word + table_offset,
        "tableStartByte": (base_word + table_offset) * 4,
        "bootEntryByte": words[base_word + 4],
        "bootEntryWord": words[base_word + 4] // 4,
        "namespaceIdHex": f"{root_id:024x}",
        "rootVersion": root_version,
    }


def _parse_lump_header(word):
    """Decode a 32-bit Church Machine LUMP header word if magic matches."""
    if ((word >> 27) & 0x1F) != 0x1F:
        return None
    n_minus_6 = (word >> 23) & 0xF
    cw = (word >> 10) & 0x1FFF
    typ = (word >> 8) & 0x3
    cc = word & 0xFF
    lump_size = 1 << (n_minus_6 + 6)
    if lump_size > TOTAL_WORDS:
        return None
    return {
        "valid": True,
        "cw": cw,
        "cc": cc,
        "typ": typ,
        "nMinus6": n_minus_6,
        "lumpSize": lump_size,
        "lumpBytes": lump_size * 4,
    }


def _extract_embedded_name(raw_slice):
    """Best-effort human-readable dot.Name extraction from embedded source/API.

    Church Machine embeds ASCII source/API text packed big-endian per 32-bit
    word (high byte first inside each little-endian u32 RAM word), while some
    payloads/headers also contain plain little-endian ASCII. Check big-endian
    word-unpacked text first, then plain bytes.
    """
    if not raw_slice:
        return None
    candidates = []
    if len(raw_slice) >= 4:
        n_words = len(raw_slice) // 4
        words = struct.unpack_from(f"<{n_words}I", raw_slice, 0)
        be_bytes = struct.pack(f">{n_words}I", *words)
        candidates.append(be_bytes)
    candidates.append(raw_slice)
    for buf in candidates:
        m_json = _JSON_NAME_RE.search(buf)
        if m_json:
            return m_json.group(1).decode("ascii", errors="ignore")
    for buf in candidates:
        for match in _NAME_RE.finditer(buf):
            candidate = match.group(0).decode("ascii", errors="ignore")
            if len(candidate) >= 5 and "." in candidate:
                prefix = candidate.split(".", 1)[0]
                if prefix not in ("e", "i", "v", "x", "0"):
                    return candidate
    return None


def _decode_outform_ascii(location, authority, seal):
    """Decode an unadmitted Lazy Outform's 12-byte ASCII pet-name if present."""
    raw = struct.pack("<3I", location, authority, seal)
    text = raw.split(b"\x00", 1)[0]
    if len(text) >= 3 and all(32 <= b < 127 for b in text):
        decoded = text.decode("ascii", errors="ignore").strip()
        if "." in decoded or decoded.isalnum():
            return decoded
    return None


def _detect_lump_packaging(raw_slice, lump_hdr):
    """Classify an executable LUMP's packaging directly from its exact RAM bytes.

    Returns 'compact-runtime' when build-time 0xAB API/source frames are absent
    and all words between the code section and tail C-list are zero; returns
    'api-only' when a 0xAB API frame is present at word cw+1.
    """
    if not lump_hdr or not raw_slice or len(raw_slice) < 4:
        return None
    n_words = len(raw_slice) // 4
    cw = lump_hdr["cw"]
    cc = lump_hdr["cc"]
    lump_size = lump_hdr["lumpSize"]
    if n_words < lump_size or cw + 1 > lump_size - cc:
        return None
    words = struct.unpack_from(f"<{lump_size}I", raw_slice, 0)
    mid_start = cw + 1
    mid_end = lump_size - cc
    if mid_start < mid_end and (words[mid_start] >> 24) == 0xAB:
        return "api-only"
    if all(words[i] == 0 for i in range(mid_start, mid_end)):
        return "compact-runtime"
    return "executable"


def _index_runtime_provenance(runtime_provenance):
    """Index optional cryptographic runtime provenance records by exact LE/Lazy hash."""
    by_hash = {}
    if not isinstance(runtime_provenance, list):
        return by_hash
    for item in runtime_provenance:
        if not isinstance(item, dict):
            continue
        for key in ("runtimeLittleEndianSha256", "lazyPayloadSha256"):
            digest = item.get(key)
            if isinstance(digest, str) and len(digest) == 64:
                by_hash[digest] = item
    return by_hash


def _parse_drx1_packet(packet_bytes, receipt=None, provenance_by_hash=None):
    """Decode a reviewed DRX1 Lazy packet and correlate with any receipt."""
    if not isinstance(packet_bytes, (bytes, bytearray)) or len(packet_bytes) < 48:
        return None
    if packet_bytes[:4] != b"DRX1":
        return None
    ns_int = int.from_bytes(packet_bytes[4:20], "little")
    slot, session, request_id, ticket, word_count = struct.unpack_from("<IQIQI", packet_bytes, 20)
    payload = bytes(packet_bytes[48:])
    if word_count * 4 != len(payload):
        return None

    packet_sha256 = hashlib.sha256(packet_bytes).hexdigest()
    payload_sha256 = hashlib.sha256(payload).hexdigest()
    first_word = struct.unpack_from("<I", payload, 0)[0] if len(payload) >= 4 else 0
    lump_hdr = _parse_lump_header(first_word)
    packaging = _detect_lump_packaging(payload, lump_hdr)
    provenance = (provenance_by_hash or {}).get(payload_sha256)
    embedded_name = _extract_embedded_name(payload)
    resolved_name = (
        embedded_name
        or (provenance.get("name") if isinstance(provenance, dict) else None)
        or f"Lazy Slot {slot}"
    )

    status = "retained-not-delivered"
    error_msg = None
    received_ts = None
    epoch = None
    if isinstance(receipt, dict) and receipt.get("lazy_packet_sha256") == packet_sha256:
        received_ts = receipt.get("received_ts")
        epoch = receipt.get("epoch")
        if receipt.get("ram_verified") is True:
            status = "ram-verified"
        else:
            status = "failed"
            error_msg = receipt.get("error") or "Lazy delivery failed"

    return {
        "slot": slot,
        "namespaceIdHex": f"{ns_int:024x}",
        "session": session,
        "requestId": request_id,
        "ticket": ticket,
        "words": word_count,
        "bytes": len(payload),
        "packetSha256": packet_sha256,
        "payloadSha256": payload_sha256,
        "name": resolved_name,
        "lumpHeader": lump_hdr,
        "packaging": packaging,
        "provenance": provenance,
        "status": status,
        "ramVerified": status == "ram-verified",
        "error": error_msg,
        "receivedTs": received_ts,
        "epoch": epoch,
        "destinationWord": None,
        "destinationByte": None,
    }


def parse_genesis_image_memory(
    raw,
    *,
    namespace_base=0,
    system_slot=None,
    sr_slot=None,
    lazy_packet=None,
    lazy_receipt=None,
    lazy_destination_byte=None,
    runtime_provenance=None,
):
    """Parse exact 128 KiB Genesis image bytes into 1+ Namespaces and regions."""
    if not isinstance(raw, (bytes, bytearray)) or len(raw) != IMAGE_BYTES:
        raise ValueError("Expected exactly 131,072 bytes (128 KiB) for Genesis image")

    words = struct.unpack("<32768I", raw)
    primary_base_word = (namespace_base // 4) if isinstance(namespace_base, int) else 0

    # 1. Discover primary Namespace + any additional V2 Namespaces in RAM.
    discovered = []
    seen_bases = set()

    primary_hdr = _try_parse_v2_namespace_header(words, primary_base_word)
    if primary_hdr:
        primary_hdr["isPrimary"] = True
        discovered.append(primary_hdr)
        seen_bases.add(primary_base_word)

    # Scan aligned 1K-word boundaries across the 32K-word RAM for other flexible Namespaces.
    for candidate_word in range(0, TOTAL_WORDS, 1024):
        if candidate_word in seen_bases:
            continue
        hdr = _try_parse_v2_namespace_header(words, candidate_word)
        if hdr:
            hdr["isPrimary"] = False
            discovered.append(hdr)
            seen_bases.add(candidate_word)

    discovered.sort(key=lambda item: item["baseWord"])
    ns_by_base = {ns["baseWord"]: idx + 1 for idx, ns in enumerate(discovered)}

    # 2. Index optional cryptographic runtime provenance & decode any DRX1 Lazy packet.
    provenance_by_hash = _index_runtime_provenance(runtime_provenance)
    lazy_info = (
        _parse_drx1_packet(lazy_packet, lazy_receipt, provenance_by_hash=provenance_by_hash)
        if lazy_packet
        else None
    )

    # 3. Parse every occupied Namespace table entry for each Namespace.
    namespaces_out = []
    regions = []

    for idx, ns in enumerate(discovered):
        ns_num = idx + 1
        base = ns["baseWord"]
        extent = ns["totalWords"]
        table_start = ns["tableStartWord"]
        ns_slots = []
        receive_window_candidates = []

        # Record the Namespace header block itself.
        regions.append({
            "namespaceIndex": ns_num,
            "slot": None,
            "name": f"Namespace {ns_num} Header (NSH2)",
            "kind": "ns-header",
            "residency": "Resident",
            "startWord": base,
            "endWord": base + NAMESPACE_HEADER_V2_WORDS,
            "startByte": base * 4,
            "endByte": (base + NAMESPACE_HEADER_V2_WORDS) * 4,
            "words": NAMESPACE_HEADER_V2_WORDS,
            "bytes": NAMESPACE_HEADER_V2_WORDS * 4,
        })

        for slot in range(ns["slots"]):
            at = base + extent - (slot + 1) * 4
            location, authority, seal, extra = words[at : at + 4]
            if location == 0 and authority == 0 and seal == 0 and extra == 0:
                continue

            seal_ok = seal == _v2_seal(location, authority)
            limit = authority & 0x1FFFFF
            alloc_words = limit + 1
            sequence = (authority >> 21) & 511
            outform_name = (not seal_ok) and _decode_outform_ascii(location, authority, seal)
            is_mmio = (not outform_name) and (location >= _MMIO_BASE)
            is_in_ram = (not outform_name) and (not is_mmio) and (location < TOTAL_WORDS)

            # Classify entry truthfully from exact bytes.
            kind = "lump"
            residency = "Resident"
            label = f"Slot {slot}"
            lump_hdr = None
            packaging = None
            provenance = None
            start_word = location if is_in_ram else None
            end_word = (location + alloc_words) if is_in_ram else None
            start_byte = (location * 4) if is_in_ram else (location if is_mmio else None)
            end_byte = ((location + alloc_words) * 4) if is_in_ram else ((location + alloc_words * 4) if is_mmio else None)

            if slot == 0:
                kind = "namespace"
                label = f"Namespace {ns_num} Table"
                start_word = table_start
                end_word = base + extent
                start_byte = start_word * 4
                end_byte = end_word * 4
                alloc_words = end_word - start_word
            elif slot == 1:
                kind = "thread"
                label = "Boot.Thread" if ns["isPrimary"] else f"Namespace{ns_num}.Thread"
            elif outform_name:
                kind = "lazy-outform"
                residency = "Lazy (Outform · Not Yet Loaded)"
                label = outform_name
            elif is_mmio:
                kind = "mmio"
                residency = "Hardware MMIO"
                if location == 0xFFFFFF1C:
                    label = "M_BIT_DEV"
                elif location in (0x40000000, 0x40000040):
                    label = "ARTIX7_MMIO_V1 (UART / Receiver)"
                else:
                    label = f"MMIO @ 0x{location:08X}"
            elif location in ns_by_base and ns_by_base[location] != ns_num:
                kind = "peer-namespace"
                residency = "Peer Reference"
                label = f"Peer Namespace {ns_by_base[location]}"
            elif is_in_ram and location == base and alloc_words == extent:
                kind = "memory-range"
                residency = "Memory Range (Enclosing Namespace)"
                label = f"Receive / Memory Range (Slot {slot})"
            elif is_in_ram:
                first_w = words[location]
                lump_hdr = _parse_lump_header(first_w)
                if lump_hdr:
                    kind = "lump"
                    residency = "Resident"
                    byte_slice = raw[location * 4 : min(IMAGE_BYTES, (location + alloc_words) * 4)]
                    packaging = _detect_lump_packaging(byte_slice, lump_hdr)
                    slice_sha = hashlib.sha256(byte_slice).hexdigest()
                    provenance = provenance_by_hash.get(slice_sha)
                    embedded = _extract_embedded_name(byte_slice)
                    resolved = embedded or (provenance.get("name") if isinstance(provenance, dict) else None)
                    if ns["isPrimary"] and system_slot is not None and slot == system_slot:
                        label = f"{resolved} (SYSTEM)" if resolved else f"SYSTEM (Slot {slot})"
                    elif ns["isPrimary"] and sr_slot is not None and slot == sr_slot:
                        label = f"{resolved} (SecurityRegulator)" if resolved else f"SecurityRegulator (Slot {slot})"
                    elif resolved:
                        label = resolved
                    else:
                        label = f"Resident LUMP (Slot {slot})"
                else:
                    # Non-LUMP RAM span (e.g. dedicated Receive destination window or data buffer)
                    is_all_zero = all(
                        words[w] == 0
                        for w in range(location, min(TOTAL_WORDS, location + min(alloc_words, 64)))
                    )
                    if is_all_zero and alloc_words >= 64:
                        kind = "receive-window"
                        residency = "Lazy / Receive Window"
                        label = f"Receive Window (Slot {slot})"
                        receive_window_candidates.append((slot, location, alloc_words))
                    else:
                        kind = "data"
                        residency = "Resident"
                        label = f"Data Buffer (Slot {slot})"
            else:
                kind = "peer-namespace"
                residency = "External / Unmapped"
                label = f"External Ref (Slot {slot})"

            slot_entry = {
                "slot": slot,
                "name": label,
                "kind": kind,
                "residency": residency,
                "startWord": start_word,
                "endWord": end_word,
                "startByte": start_byte,
                "endByte": end_byte,
                "words": alloc_words if (is_in_ram or slot == 0) else None,
                "bytes": (alloc_words * 4) if (is_in_ram or slot == 0) else None,
                "sequence": sequence if not outform_name else None,
                "limit": limit if not outform_name else None,
                "sealValid": seal_ok if not outform_name else None,
                "lumpHeader": lump_hdr,
                "packaging": packaging,
                "provenance": provenance,
                "isSystem": bool(ns["isPrimary"] and system_slot is not None and slot == system_slot),
                "isSR": bool(ns["isPrimary"] and sr_slot is not None and slot == sr_slot),
                "rawLocation": location,
            }
            ns_slots.append(slot_entry)

            # Add RAM-resident regions to the visual map (skip MMIO, peer refs, and full-NS memory ranges).
            if start_word is not None and end_word is not None and end_word > start_word:
                if end_word <= TOTAL_WORDS and kind not in ("peer-namespace", "memory-range"):
                    regions.append({
                        "namespaceIndex": ns_num,
                        "slot": slot,
                        "name": label,
                        "kind": "ns-table" if slot == 0 else kind,
                        "residency": residency,
                        "startWord": start_word,
                        "endWord": end_word,
                        "startByte": start_word * 4,
                        "endByte": end_word * 4,
                        "words": end_word - start_word,
                        "bytes": (end_word - start_word) * 4,
                    })

        # Correlate any DRX1 Lazy Load belonging to this Namespace.
        if lazy_info and (
            lazy_info["namespaceIdHex"] == ns["namespaceIdHex"]
            or (ns["isPrimary"] and not any(d["namespaceIdHex"] == lazy_info["namespaceIdHex"] for d in discovered))
        ):
            lazy_info["namespaceIndex"] = ns_num
            # Find the exact destination in RAM:
            # 1) Explicit receipt/caller destination byte if provided;
            # 2) Target slot RAM descriptor if present;
            # 3) Dedicated Receive Window matching the Lazy payload size.
            dest_word = None
            explicit_dest = lazy_destination_byte
            if explicit_dest is None and isinstance(lazy_receipt, dict):
                explicit_dest = lazy_receipt.get("destination_byte")
            if isinstance(explicit_dest, int) and explicit_dest >= 0 and explicit_dest % 4 == 0:
                dest_word = explicit_dest // 4
            target_slot_entry = next((s for s in ns_slots if s["slot"] == lazy_info["slot"]), None)
            if dest_word is None and target_slot_entry and target_slot_entry["startWord"] is not None:
                dest_word = target_slot_entry["startWord"]
            if dest_word is None:
                for _rw_slot, rw_loc, rw_words in receive_window_candidates:
                    if rw_words == lazy_info["words"]:
                        dest_word = rw_loc
                        break
                if dest_word is None and receive_window_candidates:
                    for _rw_slot, rw_loc, rw_words in receive_window_candidates:
                        if rw_words >= lazy_info["words"]:
                            dest_word = rw_loc
                            break

            if dest_word is not None:
                lazy_info["destinationWord"] = dest_word
                lazy_info["destinationByte"] = dest_word * 4
                lazy_info["endWord"] = dest_word + lazy_info["words"]
                lazy_info["endByte"] = (dest_word + lazy_info["words"]) * 4

                # If RAM-verified, overlay directly onto the Namespace slot list and region map!
                if lazy_info["ramVerified"]:
                    if target_slot_entry:
                        target_slot_entry["name"] = f"{lazy_info['name']} (Lazy)"
                        target_slot_entry["kind"] = "lazy-lump"
                        target_slot_entry["residency"] = "Lazy (RAM-verified)"
                        target_slot_entry["startWord"] = dest_word
                        target_slot_entry["endWord"] = dest_word + lazy_info["words"]
                        target_slot_entry["startByte"] = dest_word * 4
                        target_slot_entry["endByte"] = (dest_word + lazy_info["words"]) * 4
                        target_slot_entry["words"] = lazy_info["words"]
                        target_slot_entry["bytes"] = lazy_info["bytes"]
                        target_slot_entry["lumpHeader"] = lazy_info["lumpHeader"]
                        target_slot_entry["packaging"] = lazy_info.get("packaging")
                        target_slot_entry["provenance"] = lazy_info.get("provenance")
                    else:
                        ns_slots.append({
                            "slot": lazy_info["slot"],
                            "name": f"{lazy_info['name']} (Lazy)",
                            "kind": "lazy-lump",
                            "residency": "Lazy (RAM-verified)",
                            "startWord": dest_word,
                            "endWord": dest_word + lazy_info["words"],
                            "startByte": dest_word * 4,
                            "endByte": (dest_word + lazy_info["words"]) * 4,
                            "words": lazy_info["words"],
                            "bytes": lazy_info["bytes"],
                            "sequence": None,
                            "limit": lazy_info["words"] - 1,
                            "sealValid": True,
                            "lumpHeader": lazy_info["lumpHeader"],
                            "packaging": lazy_info.get("packaging"),
                            "provenance": lazy_info.get("provenance"),
                            "isSystem": False,
                            "isSR": False,
                            "rawLocation": dest_word,
                        })
                        ns_slots.sort(key=lambda s: s["slot"])

                    # Replace any matching receive-window region with the confirmed Lazy LUMP.
                    regions = [
                        r
                        for r in regions
                        if not (
                            r["namespaceIndex"] == ns_num
                            and r["kind"] == "receive-window"
                            and r["startWord"] == dest_word
                            and r["words"] == lazy_info["words"]
                        )
                    ]
                    regions.append({
                        "namespaceIndex": ns_num,
                        "slot": lazy_info["slot"],
                        "name": f"{lazy_info['name']} (Lazy · RAM-verified)",
                        "kind": "lazy-lump",
                        "residency": "Lazy (RAM-verified)",
                        "startWord": dest_word,
                        "endWord": dest_word + lazy_info["words"],
                        "startByte": dest_word * 4,
                        "endByte": (dest_word + lazy_info["words"]) * 4,
                        "words": lazy_info["words"],
                        "bytes": lazy_info["bytes"],
                    })

        namespaces_out.append({
            "index": ns_num,
            "role": "Primary (Boot)" if ns["isPrimary"] else f"Namespace {ns_num}",
            "isPrimary": ns["isPrimary"],
            "baseWord": ns["baseWord"],
            "baseByte": ns["baseByte"],
            "endWord": ns["endWord"],
            "endByte": ns["endByte"],
            "totalWords": ns["totalWords"],
            "totalBytes": ns["totalBytes"],
            "slotsTotal": ns["slots"],
            "tableStartWord": ns["tableStartWord"],
            "tableStartByte": ns["tableStartByte"],
            "bootEntryWord": ns["bootEntryWord"],
            "bootEntryByte": ns["bootEntryByte"],
            "namespaceIdHex": ns["namespaceIdHex"],
            "rootVersion": ns["rootVersion"],
            "entries": ns_slots,
        })

    # Sort all regions by physical start address.
    regions.sort(key=lambda r: (r["startWord"], r["endWord"]))

    # Compute exact free/unallocated spans so the 128 KiB map has no blind spots.
    full_map = []
    cursor = 0
    for r in regions:
        if r["startWord"] > cursor:
            full_map.append({
                "namespaceIndex": None,
                "slot": None,
                "name": "Free / Unallocated RAM",
                "kind": "free",
                "residency": "Free",
                "startWord": cursor,
                "endWord": r["startWord"],
                "startByte": cursor * 4,
                "endByte": r["startWord"] * 4,
                "words": r["startWord"] - cursor,
                "bytes": (r["startWord"] - cursor) * 4,
            })
        full_map.append(r)
        if r["endWord"] > cursor:
            cursor = r["endWord"]
    if cursor < TOTAL_WORDS:
        full_map.append({
            "namespaceIndex": None,
            "slot": None,
            "name": "Free / Unallocated RAM",
            "kind": "free",
            "residency": "Free",
            "startWord": cursor,
            "endWord": TOTAL_WORDS,
            "startByte": cursor * 4,
            "endByte": TOTAL_WORDS * 4,
            "words": TOTAL_WORDS - cursor,
            "bytes": (TOTAL_WORDS - cursor) * 4,
        })

    return {
        "totalWords": TOTAL_WORDS,
        "totalBytes": IMAGE_BYTES,
        "namespaceCount": len(namespaces_out),
        "namespaces": namespaces_out,
        "lazyLoads": [lazy_info] if lazy_info else [],
        "regions": full_map,
    }


def build_fpga_memory_condition(backend):
    """Build non-consuming live FPGA memory condition JSON for the IDE."""
    from server.genesis_image_install import control_status

    now = time.time()
    last_poll = getattr(backend, "_wukong_last_bridge_poll", None)
    bridge_age = (now - last_poll) if last_poll else None
    connected = bridge_age is not None and bridge_age < 3.0

    with backend._wukong_bridge_lock:
        bridge_info = dict(getattr(backend, "_wukong_bridge_info", {}) or {})
    with backend._wukong_upload_ack_lock:
        upload_ack = dict(getattr(backend, "_wukong_upload_ack", {}) or {})
    with backend._wukong_boot_info_lock:
        boot_info = dict(getattr(backend, "_wukong_boot_info", {}) or {})

    target = {
        "device_uid": bridge_info.get("device_uid", ""),
        "bridge_session": bridge_info.get("session_id", ""),
    }
    fresh_sec = getattr(backend, "_WUKONG_TARGET_FRESH_SECONDS", 10.0)
    target_live = bool(
        bridge_info.get("device_uid")
        and bridge_info.get("session_id")
        and bridge_info.get("updated_ts")
        and now - float(bridge_info["updated_ts"]) < fresh_sec
        and bridge_info.get("state") not in ("reconnecting", "serial_error", "network_error")
    )
    controls = control_status(backend, target, bridge_info, upload_ack)

    base_payload = {
        "server_time": now,
        "connected": connected,
        "bridge_poll_age": bridge_age,
        "physical_target": {
            "device_uid": target["device_uid"],
            "session_id": target["bridge_session"],
            "live": target_live,
        },
        "bridge": {
            "protocol": bridge_info.get("protocol", ""),
            "bridge_version": bridge_info.get("bridge_version"),
            "serial_port": bridge_info.get("serial_port", ""),
            "state": bridge_info.get("state", ""),
        },
        "hardware_controls": controls,
        "boot_info": boot_info,
    }

    if not connected:
        return {
            **base_payload,
            "condition": "disconnected",
            "lifecycle": "disconnected",
            "evidence_source": "none",
            "reason": "No Wukong FPGA bridge is currently connected.",
            "namespaceCount": 0,
            "namespaces": [],
            "lazyLoads": [],
            "regions": [],
            "totalWords": TOTAL_WORDS,
            "totalBytes": IMAGE_BYTES,
        }

    # Check for correlated Genesis install state for the active board/session.
    with backend._wukong_command_lock:
        running = getattr(backend, "_wukong_genesis_running", None)
        ready = getattr(backend, "_wukong_genesis_ready", None)
        selected = getattr(backend, "_wukong_genesis_selected", None)
        lazy_receipt = getattr(backend, "_wukong_genesis_last_lazy_receipt", None)
        last_inspect = getattr(backend, "_wukong_genesis_last_inspect", None)
        inspect_match = (
            last_inspect if last_inspect and last_inspect.get("target") == target else None
        )

        active = None
        lifecycle = "unconfirmed"
        if running and running.get("target") == target:
            active = running
            lifecycle = "running"
        elif ready and ready.get("target") == target:
            active = ready
            lifecycle = "ready"
        elif selected and selected.get("target") == target and controls.get("state") in ("ready", "running"):
            active = selected
            lifecycle = controls["state"]

    if active and isinstance(active.get("raw"), (bytes, bytearray)):
        prepared = active.get("prepared") or {}
        parsed = parse_genesis_image_memory(
            active["raw"],
            namespace_base=prepared.get("namespace_base", 0),
            system_slot=prepared.get("system_slot"),
            sr_slot=prepared.get("sr_slot"),
            lazy_packet=active.get("lazy_packet"),
            lazy_receipt=lazy_receipt,
            runtime_provenance=active.get("runtime_provenance"),
        )
        return {
            **base_payload,
            "condition": "confirmed",
            "lifecycle": lifecycle,
            "epoch": active.get("epoch"),
            "image_sha256": prepared.get("artifact_sha256"),
            "artifact_identity": prepared.get("artifact_identity"),
            "system_slot": prepared.get("system_slot"),
            "sr_slot": prepared.get("sr_slot"),
            "live_header": (
                inspect_match.get("live_header")
                if inspect_match and inspect_match.get("epoch") == active.get("epoch")
                else None
            ),
            "evidence_source": "correlated_genesis_install",
            "reason": (
                f"Correlated Genesis {lifecycle.upper()} image "
                f"(epoch {active.get('epoch')}) with {parsed['namespaceCount']} "
                f"Namespace{'s' if parsed['namespaceCount'] != 1 else ''}."
            ),
            **parsed,
        }

    if inspect_match and isinstance(inspect_match.get("live_header"), dict):
        lh = inspect_match["live_header"]
        return {
            **base_payload,
            "condition": "live_header_only",
            "lifecycle": inspect_match.get("state", "unconfirmed"),
            "epoch": inspect_match.get("epoch"),
            "image_sha256": controls.get("image_sha256"),
            "live_header": lh,
            "evidence_source": "live_uart_inspect",
            "reason": (
                f"Live FPGA RAM header read over UART ({inspect_match.get('state', 'unknown').upper()}, "
                f"epoch {inspect_match.get('epoch')}); no full 128 KiB image bytes are retained in this server session."
            ),
            "namespaceCount": 1 if lh.get("binding_valid") and lh.get("header_tag_valid") else 0,
            "namespaces": [],
            "lazyLoads": [],
            "regions": [],
            "totalWords": TOTAL_WORDS,
            "totalBytes": IMAGE_BYTES,
        }

    return {
        **base_payload,
        "condition": "unconfirmed",
        "lifecycle": controls.get("state", "unconfirmed"),
        "epoch": None,
        "image_sha256": controls.get("image_sha256"),
        "live_header": None,
        "evidence_source": "none",
        "reason": (
            "FPGA is connected, but no Genesis image install is correlated in this server session "
            "and no UART RAM readback has been captured yet. Run live header inspection or install "
            "an image through Genesis to populate memory condition."
        ),
        "namespaceCount": 0,
        "namespaces": [],
        "lazyLoads": [],
        "regions": [],
        "totalWords": TOTAL_WORDS,
        "totalBytes": IMAGE_BYTES,
    }
