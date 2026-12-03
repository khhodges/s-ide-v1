"""Exercise exact backend functions without importing live server services."""
import ast
import copy
import hashlib
import json
import os
from pathlib import Path
import struct
from types import SimpleNamespace

import pytest


SOURCE = Path(__file__).resolve().parents[2] / "server" / "app.py"
TREE = ast.parse(SOURCE.read_text())


def functions(names, **values):
    selected = [node for node in TREE.body
                if isinstance(node, ast.FunctionDef) and node.name in names]
    assert {node.name for node in selected} == set(names)
    scope = dict(os=os, json=json, copy=copy, _struct=struct, **values)
    exec(compile(ast.Module(body=selected, type_ignores=[]), str(SOURCE), "exec"), scope)
    return scope


def forbidden(*_args, **_kwargs):
    pytest.fail("Metadata-only extraction must not validate a catalog or launch a decoder")


@pytest.fixture
def metadata(tmp_path):
    current = tmp_path / "boot-config.json"
    legacy = tmp_path / "boot_config.json"
    image = tmp_path / "boot-image.bin"
    validated = []

    def step1(board, values):
        validated.append((board, copy.deepcopy(values)))
        slots = values.get("nsSlotsMax")
        if board != "test-board" or (slots is not None and
                (type(slots) is not int or not 14 <= slots <= 256)):
            return "Invalid Step 1"

    scope = functions(
        {"_boot_metadata_ns_slots", "_load_boot_ns_lump", "_load_boot_abstr_lump"},
        BOOT_CONFIG_PATH=str(current), BOOT_CONFIG_LEGACY_PATH=str(legacy),
        BOOT_IMAGE_PATH=str(image), _BOOT_NS_META={},
        _boot_image_gen=SimpleNamespace(
            DEFAULT_NS_SLOTS_MAX=64, NS_ENTRY_WORDS=4,
            DEFAULT_ABSTRACTION_CATALOG=[None] * 14,
            ns_table_reserve_words=lambda slots: slots * 4),
        _validate_step1=step1, _migrate_legacy_board=lambda cfg: cfg,
        _read_saved_boot_config=forbidden, _load_lump_catalog=forbidden,
        _ensure_ns_state=lambda: None, _BOOT_ABSTR_META={}, LAZY_LUMPS={},
        LUMPS_MANIFEST_PATH=str(tmp_path / "missing-manifest.json"),
        _active_selftest_locator=lambda: dict(
            slot=3, token="01234567", filename="Selected.SelfTest.lump"))
    return scope, current, legacy, image, validated


def test_metadata_uses_valid_geometry_without_admitting_step2(metadata):
    scope, path, _, image, validated = metadata
    path.write_text(json.dumps(dict(targetBoard="test-board",
        step1=dict(nsSlotsMax=128), step2={"invalid": "must not be admitted"})))
    words = [0] * 2048
    words[0] = (31 << 27) | (1 << 23) | (64 << 10) | (1 << 8)
    base = len(words) - 128 * 4
    words[base + 3 * 4] = 128
    image.write_bytes(struct.pack("<2048I", *words))
    before = path.read_bytes(), image.read_bytes()
    scope["_load_boot_ns_lump"]()
    result = scope["_BOOT_NS_META"]["namespace_meta"]
    assert result["ns_table_start"] == base
    assert result["entries"][3]["state"] == "bundled"
    assert validated == [("test-board", {"nsSlotsMax": 128})]
    assert (path.read_bytes(), image.read_bytes()) == before


def test_boot_abstraction_loader_also_avoids_full_catalog(metadata):
    scope, path, _, image, _ = metadata
    path.write_text(json.dumps(dict(targetBoard="test-board",
        step1=dict(nsSlotsMax=128), step2={"invalid": True})))
    words = [0] * 2048
    base = len(words) - 128 * 4
    words[base + 3 * 4] = 512
    words[512] = (31 << 27) | (1 << 10)
    image.write_bytes(struct.pack("<2048I", *words))
    scope["_load_boot_abstr_lump"]()
    assert scope["_BOOT_ABSTR_META"]["ns_slot"] == 3
    assert scope["LAZY_LUMPS"]["01234567"] == struct.pack(">64I", *words[512:576])


@pytest.mark.parametrize("payload", [
    "not json", "[]", '{"step1":[]}', '{"targetBoard":"wrong","step1":{}}',
    '{"targetBoard":"test-board","step1":{"nsSlotsMax":true}}',
    '{"targetBoard":"test-board","step1":{"nsSlotsMax":-1}}',
    '{"targetBoard":"test-board","step1":{"nsSlotsMax":"128"}}',
    '{"targetBoard":"test-board","step1":{"nsSlotsMax":999999}}',
])
def test_bad_metadata_geometry_keeps_diagnostic_default(metadata, payload):
    scope, current, legacy, _, _ = metadata
    current.write_text(payload)
    legacy.write_text('{"targetBoard":"test-board","step1":{"nsSlotsMax":128}}')
    # An invalid current file must not silently downgrade to the legacy file.
    assert scope["_boot_metadata_ns_slots"]() == 64


def test_metadata_missing_legacy_and_unspecified_geometry(metadata):
    scope, current, legacy, _, _ = metadata
    assert scope["_boot_metadata_ns_slots"]() == 64
    legacy.write_text('{"targetBoard":"test-board","step1":{"nsSlotsMax":128}}')
    assert scope["_boot_metadata_ns_slots"]() == 128
    current.write_text('{"targetBoard":"test-board","step1":{}}')
    assert scope["_boot_metadata_ns_slots"]() == 64


def test_full_saved_configuration_still_rejects_invalid_step2(metadata):
    scope, current, legacy, _, _ = metadata
    current.write_text(json.dumps(dict(targetBoard="test-board",
        step1={"nsSlotsMax":128}, step2={"invalid": True})))
    calls = []
    full = functions({"_read_saved_boot_config"},
        BOOT_CONFIG_PATH=str(current), BOOT_CONFIG_LEGACY_PATH=str(legacy),
        _migrate_legacy_board=scope["_migrate_legacy_board"],
        _validate_step1=scope["_validate_step1"],
        _validate_step2=lambda *args: calls.append(args) or "Rejected exact artifact",
        _validate_step3=forbidden, _authoritative_boot_slot=forbidden)
    cfg, error = full["_read_saved_boot_config"]()
    assert cfg is None and "Rejected exact artifact" in error
    assert len(calls) == 1
    assert scope["_boot_metadata_ns_slots"]() == 128


def test_catalog_uses_one_ledger_snapshot_and_refreshes_next_scan(tmp_path):
    from server.lump_approvals import read_approvals
    binary = struct.pack(">64I", 31 << 27, *([0] * 63))
    binary_path = tmp_path / "11223344.lump"
    binary_path.write_bytes(binary)
    digest = hashlib.sha256(binary).hexdigest()
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps([
        {"token": "11223344", "filename": binary_path.name},
        {"token": "55667788", "filename": binary_path.name},
    ]))
    ledger = tmp_path / "approvals.json"

    def approve(records):
        ledger.write_text(json.dumps(dict(
            version=1, algorithm="sha256", approvals=records)))

    approve({digest: {"binary_hash": digest, "display_name": "Approved.Name",
                      "grants": ["E"]}})
    reads = []

    def read(directory):
        reads.append(directory)
        return read_approvals(Path(directory) / "approvals.json")

    def inspect(path):
        raw = Path(path).read_bytes()
        return dict(binary_hash=hashlib.sha256(raw).hexdigest(),
            api_definition={}, lump_size=64, cw=0, cc=0, typ=0)

    scope = functions({"_load_lump_catalog"},
        LUMPS_MANIFEST_PATH=str(manifest), NS_STATE_PATH=str(tmp_path / "missing.json"),
        BASE_NAMED_NS_COUNT=14, RESERVED_NS_SLOTS=set(),
        _read_lump_approvals=read, _LumpApprovalStoreError=ValueError,
        _inspect_lump_binary=inspect, _matching_lump_approval=forbidden)
    rows = scope["_load_lump_catalog"]()
    assert len(reads) == 1 and len(rows) == 2
    assert all(row["abstraction"] == "Approved.Name" for row in rows)
    rows[0]["grants"].append("W")
    assert rows[1]["grants"] == ["E"]

    # Replacing the bytes cannot reuse the old hash's approval.
    binary_path.write_bytes(binary[:-4] + b"\0\0\0\1")
    changed = scope["_load_lump_catalog"]()
    assert len(reads) == 2
    assert all(row["abstraction"] != "Approved.Name" for row in changed)
    binary_path.write_bytes(binary)
    approve({})
    revoked = scope["_load_lump_catalog"]()
    assert len(reads) == 3
    assert all(row["abstraction"] != "Approved.Name" for row in revoked)
    ledger.write_text("corrupt")
    assert scope["_load_lump_catalog"]() == []
