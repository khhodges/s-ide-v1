"""Tests for server/fpga_memory_condition.py — 1 & 2 Namespaces + Lazy Load."""
import hashlib
import struct
import threading
import time
from types import SimpleNamespace

from hardware.direct_receive_protocol import frame as direct_frame
from server.fpga_memory_condition import (
    build_fpga_memory_condition,
    parse_genesis_image_memory,
)
from server.pocket_fpga_candidate import read_capsule
from shared.genesis_image import IMAGE_BYTES, PROTOCOL, image_metadata
from shared.namespace_header import encode_namespace_header


def _rol32(value, amount):
    return ((value << amount) | (value >> (32 - amount))) & 0xFFFFFFFF


def _seal(loc, auth):
    return _rol32(loc, 7) ^ _rol32(auth & 0x3FFFFFFF, 13) ^ 0xDEADBEEF


def _build_two_namespace_image():
    """Build a valid 128 KiB image containing two 64 KiB V2 Namespaces."""
    words = [0] * (IMAGE_BYTES // 4)

    def populate_ns(base_word, slots=64, total_words=16384):
        base_byte = base_word * 4
        boot_entry_byte = (base_word + 16) * 4
        hdr = encode_namespace_header(base_byte, total_words, slots, boot_entry_byte)
        words[base_word : base_word + 16] = hdr

        # Slot 0: root Namespace descriptor
        root_auth = (1 << 21) | (slots * 4 - 1)
        root_at = base_word + total_words - 4
        words[root_at : root_at + 4] = [base_word, root_auth, _seal(base_word, root_auth), 0]

        # Slot 1: Boot.Thread resident at base_word + 16, 128 words
        thr_loc = base_word + 16
        thr_auth = (1 << 21) | 127
        thr_at = base_word + total_words - 8
        words[thr_at : thr_at + 4] = [thr_loc, thr_auth, _seal(thr_loc, thr_auth), 0]

        # Slot 3: Resident executable LUMP at base_word + 256, 64 words
        lump_loc = base_word + 256
        lump_hdr = (0x1F << 27) | (0 << 23) | (12 << 10) | (0 << 8) | 0
        words[lump_loc] = lump_hdr
        lump_auth = (2 << 21) | 63
        lump_at = base_word + total_words - 4 * 4
        words[lump_at : lump_at + 4] = [lump_loc, lump_auth, _seal(lump_loc, lump_auth), 0]

    populate_ns(0, slots=64, total_words=16384)
    populate_ns(16384, slots=64, total_words=16384)
    return struct.pack("<32768I", *words)


def test_parse_pocket_candidate_two_namespaces_and_lazy_load():
    raw, payload, _capsule = read_capsule()
    meta = image_metadata(raw, namespace_base=0, system_slot=7, sr_slot=4)
    ns_int = int(meta["boot_namespace"], 16)
    drx_packet = direct_frame(
        namespace=ns_int,
        slot=5,
        session=1,
        request=1,
        ticket=1,
        payload=payload,
    )
    packet_sha = hashlib.sha256(drx_packet).hexdigest()

    # Before Lazy delivery: PocketFPGACandidate has 2 Namespaces (Primary + Peer),
    # Slot 5 is an unadmitted Lazy Outform ("calc.Pocket"), and DRX1 is retained-not-delivered.
    before = parse_genesis_image_memory(
        raw,
        namespace_base=0,
        system_slot=7,
        sr_slot=4,
        lazy_packet=drx_packet,
        lazy_receipt=None,
    )
    assert before["namespaceCount"] == 2
    assert before["totalBytes"] == IMAGE_BYTES
    ns1_before = {e["slot"]: e for e in before["namespaces"][0]["entries"]}
    assert ns1_before[3]["name"] == "example.PocketV1"
    assert ns1_before[5]["kind"] == "lazy-outform"
    assert ns1_before[5]["name"] == "calc.Pocket"
    assert ns1_before[13]["name"] == "M_BIT_DEV"
    assert ns1_before[14]["name"].startswith("ARTIX7_MMIO_V1")
    assert len(before["lazyLoads"]) == 1
    assert before["lazyLoads"][0]["status"] == "retained-not-delivered"
    assert before["lazyLoads"][0]["ramVerified"] is False
    assert before["lazyLoads"][0]["bytes"] == 32768

    # After confirmed RAM-verified Lazy delivery at exact 0x7400 location:
    after = parse_genesis_image_memory(
        raw,
        namespace_base=0,
        system_slot=7,
        sr_slot=4,
        lazy_packet=drx_packet,
        lazy_receipt={
            "lazy_packet_sha256": packet_sha,
            "ram_verified": True,
            "epoch": 4,
            "destination_byte": 0x7400,
            "received_ts": time.time(),
        },
    )
    assert after["namespaceCount"] == 2
    assert after["lazyLoads"][0]["status"] == "ram-verified"
    assert after["lazyLoads"][0]["ramVerified"] is True
    assert after["lazyLoads"][0]["destinationByte"] == 0x7400
    assert after["lazyLoads"][0]["destinationWord"] == 0x1D00
    lazy_regions = [r for r in after["regions"] if r["kind"] == "lazy-lump"]
    assert len(lazy_regions) == 1
    assert lazy_regions[0]["startByte"] == 0x7400
    assert lazy_regions[0]["bytes"] == 32768
    ns1_slots = {e["slot"]: e for e in after["namespaces"][0]["entries"]}
    assert ns1_slots[5]["residency"] == "Lazy (RAM-verified)"
    assert ns1_slots[5]["startByte"] == 0x7400


def test_parse_single_namespace_only():
    words = [0] * (IMAGE_BYTES // 4)
    hdr = encode_namespace_header(0, 16384, 64, 64)
    words[0:16] = hdr
    root_auth = (1 << 21) | (64 * 4 - 1)
    words[16384 - 4 : 16384] = [0, root_auth, _seal(0, root_auth), 0]
    thr_auth = (1 << 21) | 127
    words[16384 - 8 : 16384 - 4] = [16, thr_auth, _seal(16, thr_auth), 0]
    raw = struct.pack("<32768I", *words)
    parsed = parse_genesis_image_memory(raw, namespace_base=0)
    assert parsed["namespaceCount"] == 1
    assert parsed["namespaces"][0]["baseByte"] == 0x00000
    assert parsed["namespaces"][0]["endByte"] == 0x10000


def test_parse_two_namespaces_exact_locations():
    raw = _build_two_namespace_image()
    parsed = parse_genesis_image_memory(raw, namespace_base=0)
    assert parsed["namespaceCount"] == 2
    ns1, ns2 = parsed["namespaces"]
    assert ns1["baseByte"] == 0x00000
    assert ns1["endByte"] == 0x10000
    assert ns1["isPrimary"] is True
    assert ns2["baseByte"] == 0x10000
    assert ns2["endByte"] == 0x20000
    assert ns2["isPrimary"] is False
    ns2_slots = {e["slot"]: e for e in ns2["entries"]}
    assert ns2_slots[3]["startWord"] == 16384 + 256
    assert ns2_slots[3]["startByte"] == (16384 + 256) * 4


def _make_backend(*, connected=False, running=None, lazy_receipt=None):
    now = time.time()
    return SimpleNamespace(
        _wukong_last_bridge_poll=(now if connected else None),
        _wukong_bridge_lock=threading.Lock(),
        _wukong_bridge_info=(
            {
                "device_uid": "wukong-test-1",
                "session_id": "sess-abc123",
                "protocol": PROTOCOL,
                "bridge_version": 34,
                "serial_port": "COM4",
                "state": "connected",
                "updated_ts": now,
            }
            if connected
            else {}
        ),
        _wukong_upload_ack_lock=threading.Lock(),
        _wukong_upload_ack={},
        _wukong_boot_info_lock=threading.Lock(),
        _wukong_boot_info={},
        _wukong_command_lock=threading.Lock(),
        _wukong_genesis_running=running,
        _wukong_genesis_ready=None,
        _wukong_genesis_pending=None,
        _wukong_genesis_selected=running,
        _wukong_genesis_last_lazy_receipt=lazy_receipt,
        _WUKONG_TARGET_FRESH_SECONDS=10.0,
    )


def test_build_fpga_memory_condition_states():
    # 1. Disconnected
    disc = build_fpga_memory_condition(_make_backend(connected=False))
    assert disc["connected"] is False
    assert disc["condition"] == "disconnected"
    assert disc["namespaceCount"] == 0

    # 2. Connected without correlated install -> unconfirmed (never guesses)
    unconf = build_fpga_memory_condition(_make_backend(connected=True, running=None))
    assert unconf["connected"] is True
    assert unconf["condition"] == "unconfirmed"
    assert unconf["namespaceCount"] == 0
    assert "no UART RAM readback" in unconf["reason"]

    # 3. Connected with correlated 2-Namespace RUNNING image -> confirmed
    raw = _build_two_namespace_image()
    prepared = image_metadata(raw, namespace_base=0)
    target = {"device_uid": "wukong-test-1", "bridge_session": "sess-abc123"}
    running = {"raw": raw, "prepared": prepared, "target": target, "epoch": 7}
    conf = build_fpga_memory_condition(_make_backend(connected=True, running=running))
    assert conf["connected"] is True
    assert conf["condition"] == "confirmed"
    assert conf["lifecycle"] == "running"
    assert conf["epoch"] == 7
    assert conf["namespaceCount"] == 2


def test_parse_compact_pocket_candidate_with_provenance():
    from server.pocket_fpga_candidate import COMPACT_CAPSULE
    raw, payload, capsule = read_capsule(COMPACT_CAPSULE)
    report = capsule["candidateReport"]
    provenance = [a["runtimeProvenance"] for a in report["artifactSelections"]]
    meta = image_metadata(raw, namespace_base=0, system_slot=7, sr_slot=4)
    ns_int = int(meta["boot_namespace"], 16)
    drx_packet = direct_frame(
        namespace=ns_int, slot=5, session=9, request=4, ticket=1, payload=payload,
    )
    packet_sha = hashlib.sha256(drx_packet).hexdigest()

    # After confirmed RAM-verified Lazy delivery with matching provenance:
    parsed = parse_genesis_image_memory(
        raw,
        namespace_base=0,
        system_slot=7,
        sr_slot=4,
        lazy_packet=drx_packet,
        lazy_receipt={
            "lazy_packet_sha256": packet_sha,
            "ram_verified": True,
            "epoch": 11,
            "destination_byte": 0x7400,
            "received_ts": time.time(),
        },
        runtime_provenance=provenance,
    )
    ns1 = {e["slot"]: e for e in parsed["namespaces"][0]["entries"]}
    # Slot 3 (example.PocketV1): stripped of embedded JSON, name & provenance recovered by exact hash!
    assert ns1[3]["bytes"] == 2048
    assert ns1[3]["packaging"] == "compact-runtime"
    assert ns1[3]["name"] == "example.PocketV1"
    assert ns1[3]["provenance"]["savedFilename"] == "example.PocketV1.1.dca1d286.lump"
    assert ns1[3]["provenance"]["bytesSavedVsApiOnly"] == 6144
    # Slot 5 (calculator.Pocket): 16 KiB compact Lazy payload, RAM-verified at 0x7400!
    assert ns1[5]["bytes"] == 16384
    assert ns1[5]["packaging"] == "compact-runtime"
    assert ns1[5]["name"] == "calculator.Pocket (Lazy)"
    assert ns1[5]["provenance"]["savedFilename"] == "calculator.Pocket.1.cb5251ef.lump"
    assert ns1[5]["provenance"]["bytesSavedVsApiOnly"] == 16384
    assert parsed["lazyLoads"][0]["packaging"] == "compact-runtime"
    assert parsed["lazyLoads"][0]["bytes"] == 16384

    # Fail-closed provenance check: tampered hash must NOT attach provenance.
    tampered = [dict(p, runtimeLittleEndianSha256="0" * 64, lazyPayloadSha256="0" * 64) for p in provenance]
    unmatched = parse_genesis_image_memory(
        raw, namespace_base=0, system_slot=7, sr_slot=4,
        lazy_packet=drx_packet, runtime_provenance=tampered,
    )
    ns1_unmatched = {e["slot"]: e for e in unmatched["namespaces"][0]["entries"]}
    assert ns1_unmatched[3]["packaging"] == "compact-runtime"
    assert ns1_unmatched[3]["provenance"] is None
    assert unmatched["lazyLoads"][0]["provenance"] is None
