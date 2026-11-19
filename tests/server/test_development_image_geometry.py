import struct
from server.development_image_view import add_lump_geometry, lump_geometry


def test_exact_geometry(tmp_path):
    words = [(31 << 27) | (5 << 10) | 3] + [0] * 63
    raw = struct.pack(">64I", *words)
    (tmp_path / "saved.lump").write_bytes(raw)
    expected = dict(sizeWords=64, sizeBytes=256, codeWords=5, codeBytes=20, clistRows=3)
    row = dict(kind="lump", filename="saved.lump")
    assert add_lump_geometry([row], tmp_path)[0]["geometry"] == expected
    assert lump_geometry(struct.pack("<64I", *words), "<") == expected
    assert lump_geometry(raw[:-4]) is None
    row["binaryHash"] = "0" * 64
    assert add_lump_geometry([row], tmp_path)[0]["geometry"] is None
    (tmp_path / "saved.lump").unlink()
    assert add_lump_geometry([row], tmp_path)[0]["geometry"] is None


def test_namespace_and_thread_exact_files_not_runtime_allocation(tmp_path):
    import hashlib
    for kind, typ in (("namespace", 1), ("thread", 2)):
        raw = struct.pack(">64I", (31 << 27) | (typ << 8), *([0] * 63))
        filename = kind + ".lump"
        (tmp_path / filename).write_bytes(raw)
        row = dict(kind=kind, allocationWords=1024,
                   selection=dict(filename=filename, binaryHash=hashlib.sha256(raw).hexdigest()))
        add_lump_geometry([row], tmp_path)
        assert row["geometry"]["sizeWords"] == 64
        assert row["allocationWords"] == 1024
        assert row["binaryStatus"] == "resolved"
        row["selection"]["binaryHash"] = "0" * 64
        add_lump_geometry([row], tmp_path)
        assert row["geometry"] is None
        assert row["binaryStatus"] == "unresolved"
        assert "digest" in row["binaryReason"]


def test_no_binary_is_distinct_from_missing_binary(tmp_path):
    rows = [dict(kind=kind, allocationWords=256)
            for kind in ("namespace", "thread", "mmio", "namespace-reference")]
    rows.append(dict(kind="thread", filename="missing.lump", allocationWords=256))
    rows.append(dict(kind="lump", allocationWords=64))
    add_lump_geometry(rows, tmp_path)
    assert all(r["geometry"] is None for r in rows)
    assert [r["binaryStatus"] for r in rows] == ["not-applicable"] * 4 + ["unresolved"] * 2
    assert "missing" in rows[4]["binaryReason"]
