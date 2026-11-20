"""Exact composer output in maintained RTL, with compiler-admitted C-lists."""
import hashlib
import json
import struct

import pytest

from test_peer_namespace_composition import pair, bind, setup_design, isolated_lumps
from server.peer_namespace_composition import composition
from hardware.peer_composition_replay import replay


def cap(gt, base, limit):
    return gt | base << 32 | limit << 64


@pytest.mark.parametrize("reciprocal", [False, True])
def test_prepared_pair_native_switch_stops_at_encoding_contract(pair, setup_design, reciprocal):
    store, peer, _ = pair
    save = setup_design[-1]
    for i, path in enumerate((store.path, peer)):
        doc = json.loads(path.read_text())
        saved = save(f"""abstraction ide.Switch{i} {{
capabilities {{ SELF E, ide.Peer{i} }}
method Run {{
SWITCH CR15, CR6, #1
HALT
}}
}}""", name=f"ide.Switch{i}")
        # Both contexts deliberately use local slot 6, with unequal generations.
        row = doc["rows"][2]
        row.update(name=f"ide.Switch{i}", selection=dict(filename=saved["filename"],
            binaryHash=saved["binary_hash"], token=saved["token"], revision=saved["lump_version"]))
        if not reciprocal and i == 1:
            doc["rows"] = [r for r in doc["rows"] if r["kind"] != "namespace-reference"]
        path.write_text(json.dumps(doc))
    bind(store)
    raw, record, _ = composition(store, store.read_document())
    assert hashlib.sha256(raw).hexdigest() == record["imageHash"]
    words = struct.unpack("<32768I", raw)

    def context(base, generation):
        code = words[base + 24]
        thread = words[base + 8]
        header = words[code]
        size = 1 << (((header >> 23) & 15) + 6)
        count = header & 255
        clist = code + size - count
        crs = [0] * 16
        gt = 0x4a000006 | generation << 16
        crs[0] = gt
        crs[6] = cap(gt, clist * 4, count - 1)
        crs[12] = cap(0x02000002, thread * 4, 255)
        crs[15] = cap(0x02000001, base * 4, 255)
        return crs, (code + 1) * 4

    crs, code = context(0, 4)
    # Dispatch prefix precedes Run; use the actual compiled SWITCH word, not
    # a patched opcode or a host-selected target.
    switch_offsets = [i for i in range(1, ((words[words[24]] >> 10) & 8191) + 1)
                      if words[words[24] + i] >> 27 == 5]
    assert len(switch_offsets) == 1
    issuing_nia = words[24] * 4 + switch_offsets[0] * 4
    result = replay(raw, crs, nia=issuing_nia, code_base=code)
    # First unsupported contract: current assembly compiler emits the retired
    # isolated-destination layout. Do not patch it to 0x2f030010 and call that
    # exact-byte evidence. Both pair topologies stop before the first handoff.
    assert words[issuing_nia // 4] == 0x2f7b0001
    assert result["fault"] == 11 and result["stage"] == "switch"  # INVALID_OP
    assert not result["consumed"]
    assert result["reads"] == result["writes"] == result["nia"] == []
    assert result["crs"] == crs
    assert result["raw"] == raw
    # Keep the intended nonzero-base/generation and equal-slot coverage visible
    # even though the instruction gate prevents machine access to these tables.
    assert words[48] == 16384 and words[16385] == 65536
    assert words[49] >> 21 & 511 == 11
    assert words[25] >> 21 & 511 == 4
    assert words[16384 + 25] >> 21 & 511 == 9
    assert words[24] < 16384 <= words[16384 + 24]
    if reciprocal:
        assert words[16384 + 48] == 0
        assert words[16384 + 49] >> 21 & 511 == 12
    else:
        assert words[16384 + 48:16384 + 52] == (0, 0, 0, 0)
