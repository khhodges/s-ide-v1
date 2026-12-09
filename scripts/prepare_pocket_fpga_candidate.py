#!/usr/bin/env python3
"""Prepare a disposable Genesis V2 calculator FPGA software-image candidate.

Composes a 128 KiB Genesis V2 RAM image and a separate DRX1 Lazy packet from
the exact approved saved calculator LUMPs without modifying server/lumps/,
existing user designs, bitstreams, or physical hardware.
"""
import argparse
import base64
import copy
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from hardware.direct_receive_protocol import frame as direct_frame
from hardware.fixed_install_trial import arguments as rx_arguments
from hardware.fixed_install_trial import command as rx_command
from hardware.fixed_install_trial import constant, name_words, poll as rx_poll
from hardware.genesis_uart import UART_STATUS, UART_TX
from hardware.hw_types import GT_TYPE_INFORM, PERM_MASK_E, PERM_MASK_R, PERM_MASK_W, make_gt
from hardware.thread_design import THREAD_HEAP_OFFSET, thread_layout
from scripts.export_genesis_image_bundle import export_bundle
from scripts.prepare_minimal_lazy_image import (
    NS_WORDS, SLOTS, THREAD_WORDS, compile_words, descriptor, gt,
    receiver_source, replace_exact, sha,
)
from scripts.prepare_minimal_lazy_uart import uart_source
from server.design_simulation import api_only, runtime_derivative_provenance, runtime_only
from server.genesis_image_install import _approved_lazy_packet
from server.lump_approvals import (
    compiler_record_verification_key, is_trusted_compiler_record, read_approvals,
)
from server.lump_integrity import compute_number, parse_canonical_filename
from server.symbolic_binding import bind as bind_symbolic, embedded as embedded_symbolic, embedded_api
from shared.genesis_image import IMAGE_BYTES, PROTOCOL, image_metadata
from shared.namespace_header import encode_namespace_header

LUMPS_DIR = ROOT / "server/lumps"
DEFAULT_RUN_TAG = "20261209c001cafe"

# Exact approved saved library artifacts (immutable inputs).
APPROVED_ARTIFACTS = {
    "example.PocketV1": {
        "filename": "example.PocketV1.1.dca1d286.lump",
        "binary_hash": "89d179d9c2b56809a579ae80a95d9e6d54d7d2f37535c27ad20457227f758b36",
        "token": "ce71ef8d",
        "revision": 1,
        "slot": 3,
        "version": 3,
        "heap_base": 0,
        "heap_words": 24,
        "policy": "Resident",
    },
    "calculator.Pocket": {
        "filename": "calculator.Pocket.1.cb5251ef.lump",
        "binary_hash": "a575c4067088a80691730080f0ca933c6e3bb3f1ae086a89bd52dc207d08b544",
        "token": "cddf744b",
        "revision": 1,
        "slot": 5,
        "version": 7,
        "heap_base": 24,
        "heap_words": 78,
        "policy": "Lazy",
    },
}

# Primary Namespace V2 slot assignments (64 KiB primary + 64 KiB idle peer).
CALLER_SLOT = 3
SR_SLOT = 4
POCKET_SLOT = 5
SYSTEM_SLOT = 7
RAM_RANGE_SLOT = 12
M_BIT_SLOT = 13
MMIO_SLOT = 14
PEER_REF_SLOT = 15

# Lazy destination reservation for calculator.Pocket:
# - api-only: 8,192 words = 32,768 bytes (32 KiB)
# - compact-runtime: 4,096 words = 16,384 bytes (16 KiB)
POCKET_TARGET_BASE = 0x7400  # Word 7424 (1 KiB aligned, < table word 16128)
POCKET_TARGET_WORDS = 8192
POCKET_COMPACT_TARGET_WORDS = 4096
CALLER_COMPACT_WORDS = 512
PACKAGING_MODES = ("api-only", "compact-runtime")
TRIAL_MODES = ("success", "intermediates-and-div0", "integrity-hard-fault")
POCKET_INLINE_NAME = "calc.Pocket"
DRX_SESSION, DRX_REQUEST, DRX_TICKET = 9, 4, 1
VERSIONS = dict(root=7, thread=11, caller=3, sr=7, pocket=7, system=3)

LAYOUT_PROFILES = {
    "primary": {
        "profile_id": "primary",
        "namespace_base": 0,
        "caller_slot": CALLER_SLOT,
        "sr_slot": SR_SLOT,
        "pocket_slot": POCKET_SLOT,
        "system_slot": SYSTEM_SLOT,
        "ram_range_slot": RAM_RANGE_SLOT,
        "m_bit_slot": M_BIT_SLOT,
        "mmio_slot": MMIO_SLOT,
        "peer_ref_slot": PEER_REF_SLOT,
        "pocket_target_base": POCKET_TARGET_BASE,
        "caller_heap_base": APPROVED_ARTIFACTS["example.PocketV1"]["heap_base"],
        "pocket_heap_base": APPROVED_ARTIFACTS["calculator.Pocket"]["heap_base"],
        "drx_session": DRX_SESSION,
        "drx_request": DRX_REQUEST,
        "drx_ticket": DRX_TICKET,
        "versions": dict(VERSIONS),
        "ram_range_version": 46,
        "record_prefix": "PKT1",
    },
    "relocated-upper": {
        "profile_id": "relocated-upper",
        "namespace_base": 0x10000,  # Upper 64 KiB (word 16384..32767); idle peer at 0x00000
        "caller_slot": 9,
        "sr_slot": 6,
        "pocket_slot": 11,
        "system_slot": 10,
        "ram_range_slot": 20,
        "m_bit_slot": 21,
        "mmio_slot": 22,
        "peer_ref_slot": 23,
        "pocket_target_base": 0x17800,  # Word 24064..32255 (1 KiB aligned, < table word 32512)
        "caller_heap_base": 128,
        "pocket_heap_base": 160,
        "drx_session": 11,
        "drx_request": 7,
        "drx_ticket": 3,
        "versions": dict(root=13, thread=19, caller=13, sr=17, pocket=19, system=9),
        "ram_range_version": 53,
        "record_prefix": "PKTP",
    },
}


def resolve_layout(layout="primary"):
    """Resolve a named or dict layout profile without mutating global defaults."""
    if isinstance(layout, str):
        if layout not in LAYOUT_PROFILES:
            raise ValueError(f"Unknown Pocket FPGA layout profile: {layout}")
        return copy.deepcopy(LAYOUT_PROFILES[layout])
    if isinstance(layout, dict):
        merged = copy.deepcopy(LAYOUT_PROFILES["primary"])
        merged.update(copy.deepcopy(layout))
        return merged
    raise TypeError("layout must be a profile name or mapping")


def _load_approved_artifact(name):
    """Read and authenticate one exact saved LUMP from server/lumps/ without mutation."""
    spec = APPROVED_ARTIFACTS[name]
    path = LUMPS_DIR / spec["filename"]
    if not path.is_file() or path.is_symlink():
        raise ValueError(f"Approved saved artifact missing: {spec['filename']}")
    raw = path.read_bytes()
    actual_hash = sha(raw)
    if actual_hash != spec["binary_hash"]:
        raise ValueError(f"{name}: saved binary hash differs from approved revision")
    identity = parse_canonical_filename(spec["filename"])
    if not identity or identity[0] != name or compute_number(identity[0], raw) != identity[2]:
        raise ValueError(f"{name}: canonical filename/token verification failed")
    approvals = read_approvals(str(LUMPS_DIR / "approvals.json"))
    approval = approvals.get(actual_hash)
    if not approval:
        raise ValueError(f"{name}: missing approval record in server/lumps/approvals.json")
    key = compiler_record_verification_key(approval.get("compiler_record"))
    if not is_trusted_compiler_record(approval, binary=raw, signing_key=key):
        raise ValueError(f"{name}: authenticated compiler approval check failed")
    words = list(struct.unpack(f">{len(raw) // 4}I", raw))
    api = embedded_api(words)
    contract = embedded_symbolic(words)
    if api.get("name") != name:
        raise ValueError(f"{name}: embedded API name mismatch")
    # Assert zero device/MMIO capability in both calculator artifacts.
    for dep in (contract or {}).get("dependencies", []):
        if dep.get("name") in ("UART_TX", "UART_DEV", "ARTIX7_MMIO_V1", "LED_DEV", "M_BIT_DEV"):
            raise ValueError(f"{name}: unexpected device capability {dep.get('name')}")
    return raw, words, api, contract


def _localize_calculator_artifacts(layout=None, packaging="api-only"):
    """Produce destination-local derivatives for example.PocketV1 and calculator.Pocket.

    Immutable library bytes in server/lumps/ are never modified.
    packaging="api-only" preserves build-time API JSON (8 KiB + 32 KiB).
    packaging="compact-runtime" strips build-time API/relocation JSON to the
    minimum power-of-two code-plus-C-list runtime envelope (2 KiB + 16 KiB)
    while recording explicit cryptographic provenance back to the immutable
    portable original and exact binding plan.
    """
    if packaging not in PACKAGING_MODES:
        raise ValueError(f"Unknown packaging mode: {packaging!r} (expected one of {PACKAGING_MODES})")
    cfg = resolve_layout("primary" if layout is None else layout)
    caller_slot = cfg["caller_slot"]
    pocket_slot = cfg["pocket_slot"]
    versions = cfg["versions"]
    caller_heap_base = cfg["caller_heap_base"]
    pocket_heap_base = cfg["pocket_heap_base"]

    caller_raw, caller_words, caller_api, caller_contract = _load_approved_artifact("example.PocketV1")
    pocket_raw, pocket_words, pocket_api, pocket_contract = _load_approved_artifact("calculator.Pocket")

    targets = [
        {
            "slot": caller_slot, "name": "example.PocketV1", "seq": versions["caller"],
            "type": "Inform", "rights": ["E"], "methods": caller_api.get("methods", []),
            "filename": APPROVED_ARTIFACTS["example.PocketV1"]["filename"],
            "binary_hash": APPROVED_ARTIFACTS["example.PocketV1"]["binary_hash"],
        },
        {
            "slot": pocket_slot, "name": "calculator.Pocket", "seq": versions["pocket"],
            "type": "Inform", "rights": ["E"], "methods": pocket_api.get("methods", []),
            "filename": APPROVED_ARTIFACTS["calculator.Pocket"]["filename"],
            "binary_hash": APPROVED_ARTIFACTS["calculator.Pocket"]["binary_hash"],
        },
    ]

    caller_heap_res = {
        "threadSlot": 1, "threadName": "Boot.Thread", "slot": caller_slot,
        "name": "example.PocketV1",
        "filename": APPROVED_ARTIFACTS["example.PocketV1"]["filename"],
        "binaryHash": APPROVED_ARTIFACTS["example.PocketV1"]["binary_hash"],
        "baseOffset": caller_heap_base,
        "words": APPROVED_ARTIFACTS["example.PocketV1"]["heap_words"],
        "heapWords": 962,
        "policy": "initialize",
    }
    pocket_heap_res = {
        "threadSlot": 1, "threadName": "Boot.Thread", "slot": pocket_slot,
        "name": "calculator.Pocket",
        "filename": APPROVED_ARTIFACTS["calculator.Pocket"]["filename"],
        "binaryHash": APPROVED_ARTIFACTS["calculator.Pocket"]["binary_hash"],
        "baseOffset": pocket_heap_base,
        "words": APPROVED_ARTIFACTS["calculator.Pocket"]["heap_words"],
        "heapWords": 962,
        "policy": "initialize",
    }

    caller_bound_words, caller_report = bind_symbolic(
        caller_words, caller_contract,
        owner={"slot": caller_slot, "seq": versions["caller"], "name": "example.PocketV1"},
        targets=targets, heap_reservation=caller_heap_res,
    )
    pocket_bound_words, pocket_report = bind_symbolic(
        pocket_words, pocket_contract,
        owner={"slot": pocket_slot, "seq": versions["pocket"], "name": "calculator.Pocket"},
        targets=targets, heap_reservation=pocket_heap_res,
    )

    if caller_report["status"] != "bound" or caller_report["tuples"]["status"] != "bound":
        raise ValueError(f"example.PocketV1 localization incomplete: {caller_report}")
    if pocket_report["status"] != "bound" or pocket_report["tuples"]["status"] != "bound":
        raise ValueError(f"calculator.Pocket localization incomplete: {pocket_report}")
    if len(caller_report["calls"]) != 6 or any(c["status"] != "bound" for c in caller_report["calls"]):
        raise ValueError("example.PocketV1 named calls did not all bind cleanly")

    # Apply API-only packaging first (preserves code + API + C-list, strips embedded source).
    caller_api_raw_be = api_only(struct.pack(f">{len(caller_bound_words)}I", *caller_bound_words))
    pocket_api_raw_be = api_only(struct.pack(f">{len(pocket_bound_words)}I", *pocket_bound_words))

    if packaging == "compact-runtime":
        caller_final_be = runtime_only(caller_api_raw_be)
        pocket_final_be = runtime_only(pocket_api_raw_be)
        expected_pocket_words = POCKET_COMPACT_TARGET_WORDS
    else:
        caller_final_be = caller_api_raw_be
        pocket_final_be = pocket_api_raw_be
        expected_pocket_words = POCKET_TARGET_WORDS

    caller_local_words = list(struct.unpack(f">{len(caller_final_be) // 4}I", caller_final_be))
    pocket_local_words = list(struct.unpack(f">{len(pocket_final_be) // 4}I", pocket_final_be))

    if len(pocket_local_words) != expected_pocket_words:
        raise ValueError(
            f"Unexpected calculator.Pocket {packaging} word count: "
            f"{len(pocket_local_words)} (expected {expected_pocket_words})"
        )
    if packaging == "compact-runtime" and len(caller_local_words) != CALLER_COMPACT_WORDS:
        raise ValueError(
            f"Unexpected example.PocketV1 compact-runtime word count: "
            f"{len(caller_local_words)} (expected {CALLER_COMPACT_WORDS})"
        )

    # Keep calculator.Pocket's single SELF C-list word zero in the DRX1 Lazy payload;
    # ide.SecurityRegulator localizes it to gt(pocket_slot, E, versions["pocket"]) during inspection
    # before seal-last descriptor publication.
    pocket_lazy_words = list(pocket_local_words)
    if (pocket_lazy_words[0] & 255) != 1:
        raise ValueError("calculator.Pocket must have exactly one C-list entry (SELF E)")
    pocket_lazy_words[-1] = 0

    caller_provenance = None
    pocket_provenance = None
    if packaging == "compact-runtime":
        caller_binding_plan = {
            "slot": caller_slot,
            "version": versions["caller"],
            "policy": "Resident",
            "namespaceBase": cfg["namespace_base"],
            "heapReservation": caller_heap_res,
            "boundCalls": len(caller_report["calls"]),
            "localizedTupleAccesses": len(caller_contract["tuples"]["accesses"]),
        }
        pocket_binding_plan = {
            "slot": pocket_slot,
            "version": versions["pocket"],
            "policy": "Lazy",
            "namespaceBase": cfg["namespace_base"],
            "lazyByteAddress": cfg["pocket_target_base"],
            "heapReservation": pocket_heap_res,
            "boundCalls": 0,
            "localizedTupleAccesses": len(pocket_contract["tuples"]["accesses"]),
        }
        pocket_lazy_le = struct.pack(f"<{len(pocket_lazy_words)}I", *pocket_lazy_words)
        caller_provenance = runtime_derivative_provenance(
            caller_raw, caller_api_raw_be, caller_final_be,
            name="example.PocketV1",
            saved_filename=APPROVED_ARTIFACTS["example.PocketV1"]["filename"],
            binding_plan=caller_binding_plan,
        )
        pocket_provenance = runtime_derivative_provenance(
            pocket_raw, pocket_api_raw_be, pocket_final_be,
            name="calculator.Pocket",
            saved_filename=APPROVED_ARTIFACTS["calculator.Pocket"]["filename"],
            binding_plan=pocket_binding_plan,
            lazy_payload_le=pocket_lazy_le,
        )

    # Collect fresh-context CR5 heap initial writes from both contracts.
    heap_writes = []
    for contract, base_offset in ((caller_contract, caller_heap_base), (pocket_contract, pocket_heap_base)):
        cursor = base_offset
        for req in contract["tuples"]["requirements"]:
            for field in req["fields"]:
                heap_writes.append((cursor, field["initial"] & 0xFFFFFFFF))
                cursor += field["size"]

    return {
        "packaging": packaging,
        "caller": {
            "portable_raw": caller_raw,
            "api_only_bytes": len(caller_api_raw_be),
            "local_words": caller_local_words,
            "report": caller_report,
            "heap_reservation": caller_heap_res,
            "api": caller_api,
            "contract": caller_contract,
            "provenance": caller_provenance,
        },
        "pocket": {
            "portable_raw": pocket_raw,
            "api_only_bytes": len(pocket_api_raw_be),
            "local_words": pocket_local_words,
            "lazy_words": pocket_lazy_words,
            "report": pocket_report,
            "heap_reservation": pocket_heap_res,
            "api": pocket_api,
            "contract": pocket_contract,
            "provenance": pocket_provenance,
        },
        "heap_writes": heap_writes,
    }


def _sr_source_for_pocket(namespace, payload_bytes, layout=None):
    """Build SecurityRegulator source verified against the exact calculator.Pocket payload."""
    cfg = resolve_layout("primary" if layout is None else layout)
    pocket_slot = cfg["pocket_slot"]
    pocket_target_base = cfg["pocket_target_base"]
    pocket_version = cfg["versions"]["pocket"]
    drx_session = cfg["drx_session"]
    drx_request = cfg["drx_request"]
    drx_ticket = cfg["drx_ticket"]

    count = len(payload_bytes) // 4
    if count not in (POCKET_TARGET_WORDS, POCKET_COMPACT_TARGET_WORDS):
        raise ValueError(
            f"calculator.Pocket payload must be 4,096 words (16 KiB) or 8,192 words (32 KiB); got {count}"
        )
    digest = hashlib.sha256(payload_bytes).digest()
    hashes = [int.from_bytes(digest[i:i + 4], "big") for i in range(0, 32, 4)]
    own_gt = make_gt(GT_TYPE_INFORM, PERM_MASK_E, pocket_slot, pocket_version)
    slot_offset = NS_WORDS - (pocket_slot + 1) * 4

    checks = {
        **{i + 1: (namespace >> (32 * i)) & 0xFFFFFFFF for i in range(4)},
        5: pocket_slot, 7: pocket_target_base, 8: count, 9: count, 10: count,
        11: drx_session, 12: 0, 13: drx_request, 14: drx_ticket, 15: 0,
        **{16 + i: word for i, word in enumerate(hashes)},
        **{24 + i: word for i, word in enumerate(hashes)},
    }
    def rx_args():
        return "\n".join(
            constant("DR2", value) + f"DWRITE DR2, CR2, #{i}"
            for i, value in enumerate([drx_session, 0, drx_request, drx_ticket, 0], 1)
        )

    body = "LOAD CR3, CR6, #3\n LOAD CR2, CR6, #4\n LOAD CR11, CR6, #2\n"
    body += "DREAD DR2, CR3, #0\n BFEXT DR2, DR2, #3, #1\n MCMP DR2, #1\n BRANCHNE trial_bad\n"
    for index, value in checks.items():
        body += f"DREAD DR2, CR3, #{index}\n" + constant("DR3", value)
        body += "MCMP DR2, DR3\n BRANCHNE trial_bad\n"
    # Verify target slot holds the exact inline-name absent descriptor before residency.
    for i, value in enumerate(name_words(POCKET_INLINE_NAME)):
        body += constant("DR15", slot_offset + i) + "DREAD DR2, CR11, #0, DR15\n"
        body += constant("DR3", value) + "MCMP DR2, DR3\n BRANCHNE trial_bad\n"
    body += rx_args() + "\n" + rx_command(1, "begin_result")
    # Localize calculator.Pocket's single C-list row (SELF E at word count-1).
    body += rx_args() + "\n" + constant("DR2", count - 1)
    body += "DWRITE DR2, CR2, #7\n" + constant("DR2", own_gt) + "DWRITE DR2, CR2, #8\n"
    body += rx_command(3, "write_result_0")
    body += constant("DR4", pocket_target_base // 4)
    body += constant("DR8", (count - 1) | (pocket_version << 21))
    body += constant("DR9", slot_offset)
    body += "_PublishBinding()\ntrial_bad:\n IADD DR1, DR0, #1\n RETURNAL #2\n"

    sr = (ROOT / "simulator/cloomc/security_regulator.cloomc").read_text()
    if sr.count("private method _Select()") != 1:
        raise ValueError("tracked SR helper layout changed; requalify the candidate")
    sr = sr.replace(
        "SELF E, ide.MControl W, ide.Namespace RW",
        "SELF E, ide.MControl W, ide.Namespace RW, test.Evidence R, test.Inspection RW",
    )
    sr = sr.replace(
        "private method _Select()",
        f"method InstallFixedProfile() {{\n{body}}}\n\nprivate method _Select()", 1,
    )
    old = "DWRITE DR6, CR11, #2, DR9\n    LOAD CR11, NULL\n    IADD DR1, DR0, #0\n    RETURNAL #1951"
    if sr.count(old) != 1:
        raise ValueError("tracked SR publish tail changed; requalify the candidate")
    sr = sr.replace(old, "DWRITE DR6, CR11, #2, DR9\n    _EndFixedInspection()")
    end = rx_args() + "\n" + constant("DR2", 2) + "DWRITE DR2, CR2, #0\n" + rx_poll("CR2", "end_result")
    end += 'MCMP DR1, #0\n BRANCHEQ end_good\n HARDFAULT "published but inspection not ended"\nend_good:\n RETURNAL #2\n'
    sr = sr.rsplit("}", 1)[0] + f"\nprivate method _EndFixedInspection() {{\n{end}}}\n}}\n"
    return receiver_source(sr, {"CR2": 1, "CR3": 0})


def _emit_text_from_registers_source(tag=""):
    """Emit DR8 ASCII bytes unpacked from returned R1 String chunks DR2..DR7 via GenesisUART.

    Uses only CR10 (ARTIX7_MMIO_V1), DR13 (UART_STATUS), DR14 (byte), DR15 (MCMP scratch).
    Preserves DR2..DR8 untouched.
    """
    # R1 String chunk layout (7 bytes per pair):
    #   word0[23:16]=c0, word0[15:8]=c1, word0[7:0]=c2
    #   word1[31:24]=c3, word1[23:16]=c4, word1[15:8]=c5, word1[7:0]=c6
    suffix = f"_{tag}" if tag else ""
    char_positions = [
        ("DR2", 16), ("DR2", 8), ("DR2", 0),
        ("DR3", 24), ("DR3", 16), ("DR3", 8), ("DR3", 0),
        ("DR4", 16), ("DR4", 8), ("DR4", 0),
        ("DR5", 24), ("DR5", 16), ("DR5", 8), ("DR5", 0),
        ("DR6", 16), ("DR6", 8),
    ]
    code = " LOAD CR10, CR6, #4\n"
    for idx, (reg, shift) in enumerate(char_positions):
        code += (
            f" MCMP DR8, #{idx}\n"
            f" BRANCHLE emit_text_newline{suffix}\n"
            f" BFEXT DR14, {reg}, #{shift}, #8\n"
            f"uart_text_wait{suffix}_{idx}:\n"
            " DREAD DR13, CR10, #17\n"
            " MCMP DR13, DR0\n"
            f" BRANCHNE uart_text_wait{suffix}_{idx}\n"
            " DWRITE DR14, CR10, #16\n"
        )
    code += (
        f"emit_text_newline{suffix}:\n"
        f"uart_text_wait_nl{suffix}:\n"
        " DREAD DR13, CR10, #17\n"
        " MCMP DR13, DR0\n"
        f" BRANCHNE uart_text_wait_nl{suffix}\n"
        " IADD DR14, DR0, #10\n"
        " DWRITE DR14, CR10, #16\n"
    )
    return code


def _trial_prefix(cfg, trial_mode="success"):
    prefix = cfg["record_prefix"]
    if trial_mode == "success":
        return prefix
    if trial_mode == "intermediates-and-div0":
        return "PKT2" if cfg["profile_id"] == "primary" else f"{prefix}2"
    if trial_mode == "integrity-hard-fault":
        return "PKT3" if cfg["profile_id"] == "primary" else f"{prefix}3"
    raise ValueError(f"Unknown trial mode: {trial_mode!r}")


def _expected_records(cfg, run_tag, trial_mode="success"):
    prefix = _trial_prefix(cfg, trial_mode)
    if trial_mode == "success":
        return [
            f"{prefix}|{run_tag}|ARMED",
            f"{prefix}|{run_tag}|RECEIPT",
            f"{prefix}|{run_tag}|RELEASED",
            f"{prefix}|{run_tag}|RESULT|status=0|text=386.5",
        ]
    if trial_mode == "intermediates-and-div0":
        return [
            f"{prefix}|{run_tag}|ARMED",
            f"{prefix}|{run_tag}|RECEIPT",
            f"{prefix}|{run_tag}|RELEASED",
            f"{prefix}|R=386.5",
            f"{prefix}|GO=376.5",
            f"{prefix}|HT=193.25",
            f"{prefix}|DC=-10",
            f"{prefix}|DIV0=0x3",
            f"{prefix}|AGO=376.5",
            f"{prefix}|AHT=193.25",
            f"{prefix}|DONE",
        ]
    if trial_mode == "integrity-hard-fault":
        return [
            f"{prefix}|{run_tag}|ARMED",
            f"{prefix}|{run_tag}|RECEIPT",
            f"{prefix}|{run_tag}|RELEASED",
            f"{prefix}|{run_tag}|FAULT_TEST_START",
        ]
    raise ValueError(f"Unknown trial mode: {trial_mode!r}")


def _system_source_for_pocket(run_tag, payload_bytes, layout=None, trial_mode="success"):
    """Build resident bootstrap + Lazy receiver setup + explicitly bound UART Text observer.

    Holds ARTIX7_MMIO_V1 (GenesisReceiver + GenesisUART), NO M_BIT_DEV authority.
    Neither example.PocketV1 nor calculator.Pocket receives any MMIO authority.
    """
    if trial_mode not in TRIAL_MODES:
        raise ValueError(f"Unknown trial mode: {trial_mode!r} (expected one of {TRIAL_MODES})")
    cfg = resolve_layout("primary" if layout is None else layout)
    pocket_slot = cfg["pocket_slot"]
    pocket_target_base = cfg["pocket_target_base"]
    caller_heap_base = cfg["caller_heap_base"]
    drx_session = cfg["drx_session"]
    drx_request = cfg["drx_request"]
    drx_ticket = cfg["drx_ticket"]
    prefix = _trial_prefix(cfg, trial_mode)

    count = len(payload_bytes) // 4
    digest = hashlib.sha256(payload_bytes).digest()
    hashes = [int.from_bytes(digest[i:i + 4], "big") for i in range(0, 32, 4)]
    setup_values = [
        pocket_slot, drx_session, 0, drx_request, drx_ticket, 0,
        pocket_target_base, count, count,
    ] + hashes

    slot2_cap = "test.Unused" if trial_mode == "success" else "calculator.Pocket E"
    src = f"""abstraction calculator.System {{
capabilities {{ SELF E, ide.SecurityRegulator E, {slot2_cap}, test.Evidence R, test.Setup RW, example.PocketV1 E }}
method Run() {{
"""
    src += uart_source(f"{prefix}|{run_tag}|ARMED\n", "armed")
    src += " LOAD CR3, CR6, #4\n"
    for idx, value in enumerate(setup_values, 1):
        src += constant("DR2", value) + f" DWRITE DR2, CR3, #{idx}\n"
    src += constant("DR2", 1) + " DWRITE DR2, CR3, #0\n"
    src += rx_poll("CR3", "setup_result")
    src += " MCMP DR1, #0\n BRANCHNE system_bad\n"
    src += " LOAD CR2, CR6, #3\nwait_receipt:\n"
    src += " DREAD DR2, CR2, #0\n"
    src += " BFEXT DR3, DR2, #4, #1\n MCMP DR3, #0\n BRANCHNE system_bad\n"
    src += " BFEXT DR2, DR2, #3, #1\n MCMP DR2, #1\n BRANCHNE wait_receipt\n"
    src += uart_source(f"{prefix}|{run_tag}|RECEIPT\n", "receipt")
    src += " LOAD CR11, CR6, #1\n CALL CR11, #10\n MCMP DR1, #0\n BRANCHNE system_bad\n"
    src += " LOAD CR3, CR6, #4\n"
    src += constant("DR2", 2) + " DWRITE DR2, CR3, #0\n"
    src += rx_poll("CR3", "release_result")
    src += " MCMP DR1, #0\n BRANCHNE system_bad\n"
    src += uart_source(f"{prefix}|{run_tag}|RELEASED\n", "released")

    if trial_mode == "success":
        # Invoke exact localized example.PocketV1.Calculate() via normal CALL.
        # Display returns Text in DR2..DR7 + DR8 without holding any device GT.
        src += " LOAD CR1, CR6, #5\n CALL CR1, #0\n"
        src += " MCMP DR1, #0\n BRANCHNE calc_error\n"
        src += " MCMP DR8, #0\n BRANCHEQ system_bad\n"
        src += " MCMP DR8, #16\n BRANCHHI system_bad\n"
        src += uart_source(f"{prefix}|{run_tag}|RESULT|status=0|text=", "result_hdr")
        src += _emit_text_from_registers_source()
        src += " IADD DR15, DR0, #99\ncalc_done:\n BRANCH calc_done\n"
        src += "calc_error:\n"
        src += uart_source(f"{prefix}|{run_tag}|ERR\n", "calc_err")
        src += " IADD DR15, DR0, #98\ncalc_err_done:\n BRANCH calc_err_done\n"
        src += 'system_bad:\n HARDFAULT "calculator FPGA candidate failed"\n'
    elif trial_mode == "intermediates-and-div0":
        # 1. Invoke exact localized example.PocketV1.Calculate() and emit R=386.5.
        src += " LOAD CR1, CR6, #5\n CALL CR1, #0\n"
        src += " MCMP DR1, #0\n BRANCHNE calc_error\n"
        src += " MCMP DR8, #0\n BRANCHEQ system_bad\n"
        src += " MCMP DR8, #16\n BRANCHHI system_bad\n"
        src += uart_source(f"{prefix}|R=", "hdr_r")
        src += " IADD DR12, DR0, #0\n BRANCH emit_text_shared\nafter_emit_0:\n"

        # 2. Read intermediate Decimal10 values from Boot.Thread CR5 heap and format via calculator.Pocket.Display.
        def _display_heap_decimal(label, heap_offset, tag, ret_id):
            blk = f" DREAD DR2, CR5, #{heap_offset}\n"
            blk += f" DREAD DR3, CR5, #{heap_offset + 1}\n"
            blk += " LOAD CR1, CR6, #2\n CALL CR1, #5\n"
            blk += " MCMP DR1, #0\n BRANCHNE calc_error\n"
            blk += " MCMP DR8, #0\n BRANCHEQ system_bad\n"
            blk += " MCMP DR8, #16\n BRANCHHI system_bad\n"
            blk += uart_source(f"{prefix}|{label}=", f"hdr_{tag}")
            blk += f" IADD DR12, DR0, #{ret_id}\n BRANCH emit_text_shared\nafter_emit_{ret_id}:\n"
            return blk

        src += _display_heap_decimal("GO", caller_heap_base + 8, "go", 1)
        src += _display_heap_decimal("HT", caller_heap_base + 10, "ht", 2)
        src += _display_heap_decimal("DC", caller_heap_base + 12, "dc", 3)

        # 3. Call calculator.Pocket.Divide(total, 0) -> ordinary numeric error DR1 = 0x3 (not Hard Fault).
        src += f" DREAD DR2, CR5, #{caller_heap_base + 6}\n"
        src += f" DREAD DR3, CR5, #{caller_heap_base + 7}\n"
        src += constant("DR4", 0x32000000)
        src += " IADD DR5, DR0, #0\n"
        src += " LOAD CR1, CR6, #2\n CALL CR1, #3\n"
        src += " MCMP DR1, #3\n BRANCHNE system_bad\n"
        src += uart_source(f"{prefix}|DIV0=0x3\n", "div0_ok")

        # 4. Re-read goodsOnly and halfTotal after division-by-zero error to prove both are unchanged.
        src += _display_heap_decimal("AGO", caller_heap_base + 8, "ago", 4)
        src += _display_heap_decimal("AHT", caller_heap_base + 10, "aht", 5)

        src += uart_source(f"{prefix}|DONE\n", "all_done")
        src += " IADD DR15, DR0, #99\ncalc_done:\n BRANCH calc_done\n"
        src += "emit_text_shared:\n"
        src += _emit_text_from_registers_source("shared")
        for ret_id in range(6):
            src += f" MCMP DR12, #{ret_id}\n BRANCHEQ after_emit_{ret_id}\n"
        src += " BRANCH system_bad\n"
        src += "calc_error:\n"
        src += uart_source(f"{prefix}|{run_tag}|ERR\n", "calc_err")
        src += " IADD DR15, DR0, #98\ncalc_err_done:\n BRANCH calc_err_done\n"
        src += 'system_bad:\n HARDFAULT "calculator FPGA candidate failed"\n'
    elif trial_mode == "integrity-hard-fault":
        # Call calculator.Pocket.Negate (method 4) with corrupted R1 Decimal10 check word (0x36000000, 0).
        src += uart_source(f"{prefix}|{run_tag}|FAULT_TEST_START\n", "fault_start")
        src += constant("DR2", 0x36000000)
        src += " IADD DR3, DR0, #0\n"
        src += " LOAD CR1, CR6, #2\n CALL CR1, #4\n"
        src += uart_source(f"{prefix}|{run_tag}|UNEXPECTED_RETURN\n", "unexpected_ret")
        src += " IADD DR15, DR0, #98\ncalc_err_done:\n BRANCH calc_err_done\n"
        src += 'system_bad:\n HARDFAULT "calculator FPGA candidate failed"\n'

    src += "}\n}\n"
    return receiver_source(src, {"CR2": 0, "CR3": 2})


IDLE_PEER_SOURCE = """abstraction test.System {
capabilities { SELF E }
method Run() {
idle:
 BRANCH idle
}
}"""


def build(run_tag=DEFAULT_RUN_TAG, layout="primary", packaging="api-only", trial_mode="success"):
    """Compose the disposable 128 KiB Genesis V2 calculator candidate and DRX1 packet."""
    if not re.fullmatch(r"[0-9a-f]{16}", run_tag):
        raise ValueError("Run tag must be exactly 16 lowercase hex digits")
    if packaging not in PACKAGING_MODES:
        raise ValueError(f"Unknown packaging mode: {packaging!r} (expected one of {PACKAGING_MODES})")
    if trial_mode not in TRIAL_MODES:
        raise ValueError(f"Unknown trial mode: {trial_mode!r} (expected one of {TRIAL_MODES})")

    cfg = resolve_layout(layout)
    ns_base_bytes = cfg["namespace_base"]
    if ns_base_bytes not in (0, NS_WORDS * 4):
        raise ValueError("namespace_base must select the lower (0) or upper (65536) 64 KiB Namespace")
    ns_base_word = ns_base_bytes // 4
    peer_base = NS_WORDS if ns_base_word == 0 else 0

    caller_slot = cfg["caller_slot"]
    sr_slot = cfg["sr_slot"]
    pocket_slot = cfg["pocket_slot"]
    system_slot = cfg["system_slot"]
    ram_range_slot = cfg["ram_range_slot"]
    m_bit_slot = cfg["m_bit_slot"]
    mmio_slot = cfg["mmio_slot"]
    peer_ref_slot = cfg["peer_ref_slot"]
    pocket_target_base = cfg["pocket_target_base"]
    caller_heap_base = cfg["caller_heap_base"]
    pocket_heap_base = cfg["pocket_heap_base"]
    drx_session = cfg["drx_session"]
    drx_request = cfg["drx_request"]
    drx_ticket = cfg["drx_ticket"]
    versions = cfg["versions"]
    ram_range_version = cfg["ram_range_version"]
    prefix = cfg["record_prefix"]

    localized = _localize_calculator_artifacts(cfg, packaging=packaging)
    pocket_target_words = len(localized["pocket"]["lazy_words"])
    pocket_payload_bytes = struct.pack(
        f"<{pocket_target_words}I", *localized["pocket"]["lazy_words"]
    )
    caller_local_bytes = struct.pack(
        f"<{len(localized['caller']['local_words'])}I", *localized["caller"]["local_words"]
    )
    pocket_full_local_bytes = struct.pack(
        f"<{len(localized['pocket']['local_words'])}I", *localized["pocket"]["local_words"]
    )

    root_descriptor = descriptor(ns_base_word, SLOTS * 4, versions["root"])
    namespace_id = (
        (0x02000000 | (versions["root"] << 16))
        | (ns_base_bytes << 32)
        | (root_descriptor[1] << 64)
    )

    system_source = _system_source_for_pocket(run_tag, pocket_payload_bytes, cfg, trial_mode=trial_mode)
    sr_source = _sr_source_for_pocket(namespace_id, pocket_payload_bytes, cfg)
    system_words = compile_words(system_source)
    sr_words = compile_words(sr_source)
    peer_words = compile_words(IDLE_PEER_SOURCE)

    words = [0] * (IMAGE_BYTES // 4)
    regions = []
    table_start = NS_WORDS - SLOTS * 4

    def put(start, body, name, namespace_name, *, allocated=None):
        allocated = len(body) if allocated is None else allocated
        end = start + allocated
        if len(body) > allocated or start < 0 or end > len(words):
            raise ValueError(f"{name}: allocation escapes physical RAM")
        if any(start < r["endWord"] and r["startWord"] < end for r in regions):
            raise ValueError(f"{name}: overlaps another image allocation")
        words[start:start + len(body)] = body
        regions.append(dict(
            name=name, namespace=namespace_name,
            startWord=start, endWord=end, bytes=allocated * 4,
        ))

    def entry(ns_base, slot, value):
        at = ns_base + NS_WORDS - (slot + 1) * 4
        words[at:at + 4] = value

    def build_thread(ns_base, location, size, entry_gt, version, heap_writes=()):
        body = [0] * size
        caps_at = size - 12
        body[0] = (31 << 27) | ((size.bit_length() - 7) << 23) | (32 << 10) | 0x20C
        body[17] = 0xA0001000 | (caps_at - 3)
        body[caps_at - 2:caps_at + 2] = [
            entry_gt, 0x1000 | (0x7FFF << 13) | (caps_at - 1),
            entry_gt, gt(1, rights=0, version=version),
        ]
        layout_info = thread_layout(size, 32)
        if not layout_info["valid"]:
            raise ValueError("Invalid Thread layout")
        for offset, value in heap_writes:
            if not 0 <= offset < layout_info["heap_words"]:
                raise ValueError(f"Heap offset {offset} outside Boot.Thread heap")
            body[THREAD_HEAP_OFFSET + offset] = value & 0xFFFFFFFF
        put(location, body, "Boot.Thread", "primary" if ns_base == ns_base_word else "peer")
        entry(ns_base, 1, descriptor(location, size, version))
        return layout_info

    system_gt = gt(system_slot, version=versions["system"])
    sr_gt = gt(sr_slot, version=versions["sr"])
    caller_gt = gt(caller_slot, version=versions["caller"])
    pocket_gt = gt(pocket_slot, version=versions["pocket"])

    system_at = ns_base_word + 16 + THREAD_WORDS
    sr_at = system_at + len(system_words)
    caller_at = sr_at + len(sr_words)
    pocket_target_word = pocket_target_base // 4
    if pocket_target_base % 1024 != 0:
        raise ValueError("Lazy pocket_target_base must be 1 KiB aligned")
    if pocket_target_word < ns_base_word + 16 or pocket_target_word + pocket_target_words > ns_base_word + table_start:
        raise ValueError("Lazy calculator.Pocket reservation escapes primary Namespace bounds")
    if caller_at + len(localized["caller"]["local_words"]) > pocket_target_word:
        raise ValueError("Resident allocations overlap the reserved Lazy calculator.Pocket region")

    peer_at = peer_base + 16 + 256

    primary_header = encode_namespace_header(ns_base_bytes, NS_WORDS, SLOTS, system_at * 4)
    peer_header = encode_namespace_header(peer_base * 4, NS_WORDS, SLOTS, peer_at * 4)
    for base, hdr, label in ((ns_base_word, primary_header, "primary"), (peer_base, peer_header, "peer")):
        put(base, hdr, "Namespace V2 header", label)
        put(base + table_start, [0] * (SLOTS * 4), "Namespace table", label)
        entry(base, 0, descriptor(base, SLOTS * 4, versions["root"]))

    boot_thread_layout = build_thread(
        ns_base_word, ns_base_word + 16, THREAD_WORDS, system_gt, versions["thread"],
        heap_writes=localized["heap_writes"],
    )
    build_thread(peer_base, peer_base + 16, 256, system_gt, versions["thread"])

    # Resident SYSTEM and SecurityRegulator.
    system_slot2_gt = 0 if trial_mode == "success" else pocket_gt
    system_caps = [system_gt, sr_gt, system_slot2_gt, gt(mmio_slot, PERM_MASK_R | PERM_MASK_W),
                   gt(mmio_slot, PERM_MASK_R | PERM_MASK_W), caller_gt]
    sr_caps = [sr_gt, gt(m_bit_slot, PERM_MASK_W),
               gt(ram_range_slot, PERM_MASK_R | PERM_MASK_W, ram_range_version),
               gt(mmio_slot, PERM_MASK_R | PERM_MASK_W),
               gt(mmio_slot, PERM_MASK_R | PERM_MASK_W)]
    for body_src, caps, at, slot, version, label in (
        (system_words, system_caps, system_at, system_slot, versions["system"], "calculator.System"),
        (sr_words, sr_caps, sr_at, sr_slot, versions["sr"], "ide.SecurityRegulator"),
    ):
        body = list(body_src)
        if (body[0] & 255) != len(caps):
            raise ValueError(f"{label}: C-list length {body[0] & 255} != {len(caps)}")
        body[-len(caps):] = caps
        put(at, body, label, "primary")
        entry(ns_base_word, slot, descriptor(at, len(body), version))

    # Resident localized example.PocketV1 — ZERO device/MMIO authority.
    caller_body = list(localized["caller"]["local_words"])
    put(caller_at, caller_body, "example.PocketV1", "primary")
    entry(ns_base_word, caller_slot, descriptor(caller_at, len(caller_body), versions["caller"]))

    # Lazy calculator.Pocket — initially absent in RAM; valid cw=0 absent header.
    absent_header = struct.unpack_from("<I", pocket_payload_bytes)[0] & ~(0x1FFF << 10)
    put(pocket_target_word, [absent_header], "calculator.Pocket (absent; Lazy reserved)",
        "primary", allocated=pocket_target_words)
    entry(ns_base_word, pocket_slot, name_words(POCKET_INLINE_NAME))

    # Hardware / RAM authority descriptors.
    entry(ns_base_word, ram_range_slot, descriptor(ns_base_word, NS_WORDS, ram_range_version))
    entry(ns_base_word, m_bit_slot, descriptor(0xFFFFFF1C, 1))
    entry(ns_base_word, mmio_slot, descriptor(0x40000000, 1024))
    entry(ns_base_word, peer_ref_slot, descriptor(peer_base, SLOTS * 4, versions["root"]))

    # Idle peer Namespace.
    peer_body = list(peer_words)
    peer_body[-1] = system_gt
    put(peer_at, peer_body, "test.System (idle)", "peer")
    entry(peer_base, system_slot, descriptor(peer_at, len(peer_body), versions["system"]))
    entry(peer_base, peer_ref_slot, descriptor(ns_base_word, SLOTS * 4, versions["root"]))

    raw = struct.pack(f"<{len(words)}I", *words)
    metadata = image_metadata(raw, namespace_base=ns_base_bytes, system_slot=system_slot, sr_slot=sr_slot)
    peer_metadata = image_metadata(raw, namespace_base=peer_base * 4)

    packet = direct_frame(
        namespace=int(metadata["boot_namespace"], 16),
        slot=pocket_slot, session=drx_session, request=drx_request,
        ticket=drx_ticket, payload=pocket_payload_bytes,
    )
    # Cross-check packet admission against the exact server validator.
    _approved_lazy_packet(
        base64.b64encode(packet).decode("ascii"), sha(packet), metadata,
    )

    runtime_provenance_records = [
        p for p in (localized["caller"]["provenance"], localized["pocket"]["provenance"])
        if p is not None
    ]
    bundle_request = {
        "source_image_base64": base64.b64encode(raw).decode("ascii"),
        "artifact_sha256": sha(raw),
        "lazy_packet_base64": base64.b64encode(packet).decode("ascii"),
        "lazy_packet_sha256": sha(packet),
        "namespace_base": ns_base_bytes,
        "system_slot": system_slot,
        "sr_slot": sr_slot,
    }
    if runtime_provenance_records:
        bundle_request["runtime_provenance"] = runtime_provenance_records
    bundle_label = (
        f"Pocket Calculator FPGA Compact Candidate — {run_tag}"
        if packaging == "compact-runtime"
        else f"Pocket Calculator FPGA Candidate — {run_tag}"
    )
    bundle = export_bundle(bundle_request, bundle_label)

    primary_live_bytes = sum(
        r["bytes"] for r in regions
        if r["namespace"] == "primary" and "(absent;" not in r["name"]
    )
    peer_live_bytes = sum(r["bytes"] for r in regions if r["namespace"] == "peer")
    lazy_reserved_bytes = len(pocket_payload_bytes)
    primary_allocated_bytes = primary_live_bytes + lazy_reserved_bytes
    total_allocated_bytes = primary_allocated_bytes + peer_live_bytes
    calculator_total_bytes = len(caller_local_bytes) + len(pocket_payload_bytes)
    api_only_calculator_bytes = (
        localized["caller"]["api_only_bytes"] + localized["pocket"]["api_only_bytes"]
    )
    bytes_saved_by_compaction = api_only_calculator_bytes - calculator_total_bytes

    caller_selection = {
        "name": "example.PocketV1",
        "slot": caller_slot,
        "version": versions["caller"],
        "policy": "Resident",
        "packaging": packaging,
        "savedFilename": APPROVED_ARTIFACTS["example.PocketV1"]["filename"],
        "savedRevision": APPROVED_ARTIFACTS["example.PocketV1"]["revision"],
        "canonicalToken": APPROVED_ARTIFACTS["example.PocketV1"]["token"],
        "portableBinarySha256": APPROVED_ARTIFACTS["example.PocketV1"]["binary_hash"],
        "localizedDerivativeSha256": sha(caller_local_bytes),
        "sizeBytes": len(caller_local_bytes),
        "codeWords": (caller_body[0] >> 10) & 8191,
        "clistCount": caller_body[0] & 255,
        "deviceAuthority": "none",
        "boundCalls": len(localized["caller"]["report"]["calls"]),
        "localizedTupleAccesses": len(localized["caller"]["contract"]["tuples"]["accesses"]),
    }
    if localized["caller"]["provenance"] is not None:
        caller_selection["runtimeProvenance"] = localized["caller"]["provenance"]

    pocket_selection = {
        "name": "calculator.Pocket",
        "slot": pocket_slot,
        "version": versions["pocket"],
        "policy": "Lazy",
        "packaging": packaging,
        "savedFilename": APPROVED_ARTIFACTS["calculator.Pocket"]["filename"],
        "savedRevision": APPROVED_ARTIFACTS["calculator.Pocket"]["revision"],
        "canonicalToken": APPROVED_ARTIFACTS["calculator.Pocket"]["token"],
        "portableBinarySha256": APPROVED_ARTIFACTS["calculator.Pocket"]["binary_hash"],
        "localizedDerivativeSha256": sha(pocket_full_local_bytes),
        "lazyPayloadSha256": sha(pocket_payload_bytes),
        "sizeBytes": len(pocket_payload_bytes),
        "codeWords": (localized["pocket"]["lazy_words"][0] >> 10) & 8191,
        "clistCount": localized["pocket"]["lazy_words"][0] & 255,
        "deviceAuthority": "none",
        "boundCalls": 0,
        "localizedTupleAccesses": len(localized["pocket"]["contract"]["tuples"]["accesses"]),
        "lazyDelivery": {
            "protocol": "DRX1",
            "targetSlot": pocket_slot,
            "byteAddress": pocket_target_base,
            "words": pocket_target_words,
            "session": drx_session,
            "request": drx_request,
            "ticket": drx_ticket,
            "packetSha256": sha(packet),
            "srLocalizesSelfRow": pocket_target_words - 1,
        },
    }
    if localized["pocket"]["provenance"] is not None:
        pocket_selection["runtimeProvenance"] = localized["pocket"]["provenance"]

    report = {
        "format": "church.pocket-fpga-candidate/v1",
        "status": "candidate-prepared-untested-on-hardware",
        "layoutProfile": cfg["profile_id"],
        "packaging": packaging,
        "trialMode": trial_mode,
        "runTag": run_tag,
        "boardProfile": {
            "board": "Artix-7 Wukong V3 (XC7A100T)",
            "buildProfile": "genesis-framed-v1 (hardware/genesis_runtime.py)",
            "clockHz": 25000000,
            "wireProtocol": PROTOCOL,
            "imageBytes": IMAGE_BYTES,
            "ramAllocationBytes": 131072,
            "stagingBytes": 16384,
            "directReceiveMaxWords": 32768,
            "bitstreamChangesRequired": False,
        },
        "outputInterface": {
            "peripheral": "GenesisUART (hardware/genesis_uart.py)",
            "mmioAperture": {"slot": mmio_slot, "name": "ARTIX7_MMIO_V1", "baseHex": "0x40000000", "limitHex": "0x000003FF"},
            "uartTxHex": hex(UART_TX),
            "uartStatusHex": hex(UART_STATUS),
            "wireFraming": "GenesisSerial Frame.application(byte) -> wukong_bridge.py --protocol genesis",
            "boundObserver": {"slot": system_slot, "name": "calculator.System"},
            "displayDeviceAuthority": "NONE — calculator.Pocket.Display and example.PocketV1 hold zero MMIO/device capabilities",
            "expectedRecords": _expected_records(cfg, run_tag, trial_mode),
        },
        "artifactSelections": [caller_selection, pocket_selection],
        "residentDependencies": [
            {"slot": 0, "name": "Boot.NS", "role": "Primary Namespace V2 header + 64-slot table", "bytes": 64 + 1024},
            {"slot": 1, "name": "Boot.Thread", "role": "Entry Thread (32-word stack + 962-word CR5 heap)", "bytes": THREAD_WORDS * 4},
            {"slot": system_slot, "name": "calculator.System", "role": "Genesis SYSTEM role: Lazy setup + example.PocketV1 caller + GenesisUART Text observer (no M authority)", "bytes": len(system_words) * 4},
            {"slot": sr_slot, "name": "ide.SecurityRegulator", "role": "Genesis SR role: exclusive M_BIT_DEV holder; verifies/localizes/publishes Lazy calculator.Pocket", "bytes": len(sr_words) * 4},
            {"slot": caller_slot, "name": "example.PocketV1", "role": "Resident localized v1 caller (invokes Lazy calculator.Pocket)", "bytes": len(caller_body) * 4},
            {"slot": peer_ref_slot, "name": "Peer Namespace (idle)", "role": "Structurally valid inactive peer Namespace (64 KiB region)", "bytes": peer_live_bytes},
        ],
        "heapAllocations": {
            "threadSlot": 1,
            "threadName": "Boot.Thread",
            "threadTotalWords": THREAD_WORDS,
            "stackWords": 32,
            "usableHeapWords": boot_thread_layout["heap_words"],
            "heapStartWordOffset": THREAD_HEAP_OFFSET,
            "reservedWords": 102,
            "freeHeapWords": boot_thread_layout["heap_words"] - 102,
            "reservations": [
                {
                    "slot": caller_slot, "name": "example.PocketV1",
                    "baseOffset": caller_heap_base, "endOffset": caller_heap_base + 23, "words": 24,
                    "policy": "initialize", "initializedWords": 24,
                    "summary": "7 R1 Decimal10 fields (pv0..pv6 = checked zero 0x32000000,0) + pvstate(1) + pvwork(9)",
                },
                {
                    "slot": pocket_slot, "name": "calculator.Pocket",
                    "baseOffset": pocket_heap_base, "endOffset": pocket_heap_base + 77, "words": 78,
                    "policy": "initialize", "initializedWords": 78,
                    "summary": "native0(64) + native1(14) arithmetic/formatting scratch",
                },
            ],
        },
        "footprint": {
            "envelopeBytes": IMAGE_BYTES,
            "primaryCapacityBytes": NS_WORDS * 4,
            "primaryLiveBytes": primary_live_bytes,
            "primaryLazyReservedBytes": lazy_reserved_bytes,
            "primaryAllocatedBytes": primary_allocated_bytes,
            "primaryFreeHeadroomBytes": NS_WORDS * 4 - primary_allocated_bytes,
            "peerLiveBytes": peer_live_bytes,
            "totalLiveBytes": primary_live_bytes + peer_live_bytes,
            "totalLazyReservedBytes": lazy_reserved_bytes,
            "totalAllocatedBytes": total_allocated_bytes,
            "totalUnallocatedBytes": IMAGE_BYTES - total_allocated_bytes,
            "calculatorTotalBytes": calculator_total_bytes,
            "apiOnlyCalculatorBytes": api_only_calculator_bytes,
            "bytesSavedByCompaction": bytes_saved_by_compaction,
            "capacityChecksPassed": (
                primary_allocated_bytes <= NS_WORDS * 4
                and total_allocated_bytes <= IMAGE_BYTES
                and 102 <= boot_thread_layout["heap_words"]
            ),
        },
        "genesisImage": {
            "artifactSha256": sha(raw),
            "artifactSize": len(raw),
            "artifactIdentity": metadata["artifact_identity"],
            "namespaceBase": ns_base_bytes,
            "systemSlot": system_slot,
            "srSlot": sr_slot,
            "namespaceIdentity": metadata["boot_namespace"],
            "peerNamespaceIdentity": peer_metadata["boot_namespace"],
            "metadataHex": metadata["metadata_bytes"].hex(),
            "lazyPacketSha256": sha(packet),
            "lazyPayloadSha256": sha(pocket_payload_bytes),
        },
        "regions": sorted(regions, key=lambda r: r["startWord"]),
        "physicalRunChecklist": [
            "1. Confirm target board is Artix-7 Wukong V3 running the existing genesis-framed-v1 bitstream with bridge v34 (--protocol genesis). Do not flash or rebuild the bitstream.",
            f"2. Select the reviewed church-genesis-image-bundle/v1 JSON in Builder > Testing > Install Image and confirm exact image SHA-256, namespace_base={ns_base_bytes}, system_slot={system_slot}, sr_slot={sr_slot}, and bundled DRX1 packet SHA-256.",
            "3. Wait for correlated READY acknowledgement with a fresh nonzero image epoch. Confirm execution remains stopped before START.",
            f"4. Issue separate START for that exact READY epoch. Expect application UART frame: {prefix}|{run_tag}|ARMED",
            f"5. Deliver the retained DRX1 Lazy packet for that exact RUNNING epoch. Expect RAM-verified receipt and UART frames: {prefix}|{run_tag}|RECEIPT then {prefix}|{run_tag}|RELEASED",
            f"6. Observe native calculator execution and UART Text output: {prefix}|{run_tag}|RESULT|status=0|text=386.5 (no fault LEDs, no unexpected protocol errors).",
            "7. Fault-observation rule: any HARDFAULT, LED catastrophic/install-error indication, missing stage record, wrong status, or text != 386.5 fails acceptance; stop immediately and retain raw UART/bridge logs without retrying.",
        ],
        "evidenceBoundary": "Offline software candidate & RTL/simulator replay only; no physical upload, START, reset, live activation, or bitstream rebuild performed.",
        "hardwareChanged": False,
        "physicalOperationsPerformed": False,
        "installationAllowed": False,
        "activationAllowed": False,
        "sources": {
            "system": system_source,
            "sr": sr_source,
            "peer": IDLE_PEER_SOURCE,
        },
    }
    return raw, pocket_payload_bytes, packet, bundle, report


def write_bundle(output, run_tag=DEFAULT_RUN_TAG, layout="primary", packaging="api-only", trial_mode="success"):
    output = Path(output)
    if output.exists() or output.is_symlink():
        raise ValueError("Choose a new output directory; existing candidates are immutable")
    raw, payload, packet, bundle, report = build(run_tag, layout=layout, packaging=packaging, trial_mode=trial_mode)
    output.mkdir(parents=True, exist_ok=False)
    (output / "image.bin").write_bytes(raw)
    (output / "calculator.Pocket.le.bin").write_bytes(payload)
    (output / "calculator.Pocket.drx1").write_bytes(packet)
    (output / "pocket-fpga-image-bundle.json").write_text(json.dumps(bundle, indent=2) + "\n")
    report_copy = copy.deepcopy(report)
    authored = report_copy.pop("sources")
    report_copy["sourceHashes"] = {k: sha(v.encode()) for k, v in authored.items()}
    for name, text in authored.items():
        (output / f"{name}.cloomc").write_text(text)
    (output / "candidate.json").write_text(json.dumps(report_copy, indent=2) + "\n")
    return report_copy


def build_inspection_capsule(run_tag=DEFAULT_RUN_TAG, layout="primary", packaging="api-only"):
    """Build the compressed, integrity-pinned read-only IDE inspection capsule."""
    cfg = resolve_layout(layout)
    raw, payload, packet, _bundle, report = build(run_tag, layout=cfg, packaging=packaging)
    report_copy = copy.deepcopy(report)
    authored = report_copy.pop("sources")
    report_copy["sourceHashes"] = {k: sha(v.encode()) for k, v in authored.items()}
    capsule_name = (
        "PocketFPGACompactCandidate"
        if packaging == "compact-runtime"
        else "PocketFPGACandidate"
    )
    return {
        "format": "church.pocket-fpga-inspection/v1",
        "name": capsule_name,
        "packaging": packaging,
        "imageSha256": sha(raw),
        "imageZlibBase64": base64.b64encode(zlib.compress(raw, 9)).decode("ascii"),
        "payloadSha256": sha(payload),
        "payloadZlibBase64": base64.b64encode(zlib.compress(payload, 9)).decode("ascii"),
        "lazyPacketSha256": sha(packet),
        "candidateReport": report_copy,
        "sources": {
            str(cfg["system_slot"]): {"name": "calculator.System", "source": authored["system"], "sha256": sha(authored["system"].encode())},
            str(cfg["sr_slot"]): {"name": "ide.SecurityRegulator", "source": authored["sr"], "sha256": sha(authored["sr"].encode())},
        },
    }


def write_inspection_capsule(capsule_path, run_tag=DEFAULT_RUN_TAG, layout="primary", packaging="api-only"):
    capsule = build_inspection_capsule(run_tag, layout=layout, packaging=packaging)
    path = Path(capsule_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(capsule, indent=2) + "\n")
    return capsule


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", help="Immutable output directory for the candidate bundle")
    parser.add_argument("--capsule", help="Path to write the IDE read-only inspection capsule JSON")
    parser.add_argument("--run-tag", default=DEFAULT_RUN_TAG)
    parser.add_argument("--layout", default="primary", choices=sorted(LAYOUT_PROFILES))
    parser.add_argument("--packaging", default="api-only", choices=list(PACKAGING_MODES))
    parser.add_argument("--trial-mode", default="success", choices=list(TRIAL_MODES))
    args = parser.parse_args()
    if args.output:
        print(json.dumps(write_bundle(args.output, args.run_tag, layout=args.layout, packaging=args.packaging, trial_mode=args.trial_mode), indent=2))
    elif args.capsule:
        cap = write_inspection_capsule(args.capsule, args.run_tag, layout=args.layout, packaging=args.packaging)
        print(json.dumps({
            "capsule": args.capsule,
            "layout": args.layout,
            "packaging": args.packaging,
            "imageSha256": cap["imageSha256"],
            "payloadSha256": cap["payloadSha256"],
            "lazyPacketSha256": cap["lazyPacketSha256"],
            "footprint": cap["candidateReport"]["footprint"],
        }, indent=2))
    else:
        _, _, _, _, rep = build(args.run_tag, layout=args.layout, packaging=args.packaging, trial_mode=args.trial_mode)
        rep.pop("sources", None)
        print(json.dumps(rep, indent=2))
