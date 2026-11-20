"""Exact composer output in maintained RTL, with compiler-admitted C-lists."""
import hashlib
import json
import struct

import pytest
from hardware.hw_types import FaultType
from hardware.thread_design import THREAD_DR_OFFSET
from server.boot_image import thread_layout

from test_peer_namespace_composition import pair, bind, setup_design, isolated_lumps
from server.peer_namespace_composition import composition
from hardware.peer_composition_replay import replay, replay_core


def cap(gt, base, limit):
    return gt | base << 32 | limit << 64


@pytest.mark.parametrize("reciprocal", [False, True])
@pytest.mark.parametrize("execution", ["units", "core"])
def test_prepared_pair_native_switch_uses_maintained_encoding(pair, setup_design, reciprocal, execution):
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
    if execution == "core":
        # Explicit offline build configuration from the selected documents,
        # not a runtime guard inferred from the bytes under test.
        doc = store.read_document()
        versions = {r["slot"]: r["sequence"] for r in doc["rows"]}
        result = replay_core(raw, expected_boot_guard=(versions[1] << 9) | versions[2])
        # First unsupported contract: each Namespace occupies 16K words,
        # while reset admission requires the header to describe all 32K.
        # Do NOT enlarge the header, shrink the core, bypass admission, or
        # inject M/context to manufacture application fetch/dispatch success.
        assert (words[0] >> 23 & 15) == 1
        assert len(words) == 32768
        assert result["fault"] == FaultType.BOUNDS
        assert result["boot_fault_slot"] == 0
        assert not result["namespace_admitted"] and not result["boot_complete"]
        assert set(result["reads"]) == set(range(0, 32, 4))
        assert result["fetches"] == []  # admission fails before reset ROM dispatch
        # The core emits an early-fault trace event, not a retired application
        # instruction. Keep its fault marker rather than counting it as dispatch.
        assert result["retired"] == [(0, words[0], True)]
        assert result["writes"] == []
        assert result["crs"] == [0] * 16 and result["m"] == 0
        assert result["raw"] == raw
        return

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
        crs[12] = cap(0x02000002 | (words[base + 9] >> 21 & 511) << 16,
                      thread * 4, words[base + 9])
        crs[15] = cap(0x02000001 | (words[base + 5] >> 21 & 511) << 16,
                      base * 4, words[base + 5])
        return crs, (code + 1) * 4

    crs, code = context(0, 4)
    # Dispatch prefix precedes Run; use the actual compiled SWITCH word, not
    # a patched opcode or a host-selected target.
    switch_offsets = [i for i in range(1, ((words[words[24]] >> 10) & 8191) + 1)
                      if words[words[24] + i] >> 27 == 5]
    assert len(switch_offsets) == 1
    issuing_nia = words[24] * 4 + switch_offsets[0] * 4
    original_drs = [0] + list(range(101, 116))
    result = replay(raw, crs, nia=issuing_nia, code_base=code,
                    drs=original_drs, flags=9)
    # Unit evidence only: both M inputs are explicitly supplied by replay.
    assert words[issuing_nia // 4] == 0x2f030010
    assert result["fault"] == 0, {k: v for k, v in result.items() if k != "raw"}
    assert result["consumed"]
    assert result["reads"] and result["writes"] and len(result["nia"]) == 1
    assert (result["crs"][15] >> 32) & 0xffffffff == 16384 * 4
    def check_transition(outcome, source_base, destination_base, outgoing_crs, outgoing_drs):
        assert outcome["fault"] == 0 and outcome["consumed"]
        assert outcome["consume_target"] == 3  # CR15, not CR6 or another isolated CR
        events = outcome["events"]
        publication = [e for e in events if e[1:3] == ("cr", 15)]
        assert len(publication) == 1
        assert events[-1][1:] == ("consume", 3, 1)
        assert events[-1][0] > publication[0][0]
        source_thread = words[source_base + 8]
        outgoing = [e for e in events if e[1] == "mem" and
                    source_thread * 4 <= e[2] < (source_thread + 256) * 4]
        assert outgoing and max(e[0] for e in outgoing) < publication[0][0]
        saved_words = struct.unpack("<32768I", outcome["raw"])
        for base in (0, 16384):
            body = words[base + 24]
            cw = words[body] >> 10 & 8191
            assert saved_words[body:body + cw + 1] == words[body:body + cw + 1]
        homes = thread_layout(256, 32)["caps_start"]
        assert list(saved_words[source_thread + homes:source_thread + homes + 12]) == [
            cr & 0xffffffff for cr in outgoing_crs[:12]]
        assert list(saved_words[source_thread + THREAD_DR_OFFSET:
                                source_thread + THREAD_DR_OFFSET + 16]) == outgoing_drs
        target_code = words[destination_base + 24]
        target_thread = words[destination_base + 8]
        target_generation = words[destination_base + 25] >> 21 & 511
        restored = outcome["crs"]
        # Restored homes and structural views use destination-local descriptors.
        assert restored[0] & 0xffffffff == 0x4a000006 | target_generation << 16
        assert restored[6] & 0xffffffff == 0x1a000006 | target_generation << 16
        assert restored[14] & 0xffffffff == 0x52000006 | target_generation << 16
        assert restored[14] >> 32 & 0xffffffff == (target_code + 1) * 4
        assert restored[12] >> 32 & 0xffffffff == target_thread * 4
        assert restored[12] & 0xffffffff == (
            0x02000002 | (words[destination_base + 9] >> 21 & 511) << 16)
        assert restored[5] & 0x78000000 == 0x30000000  # Turing R+W, not X
        assert restored[6] >> 64 == (
            (words[target_code] & 255) - 1 | target_generation << 21)
        assert restored[14] >> 64 == (
            ((words[target_code] >> 10 & 8191) - 1) | target_generation << 21)
        assert restored[15] >> 32 & 0xffffffff == destination_base * 4
        assert restored[15] & 0x78000000 == 0  # no permission amplification

    check_transition(result, 0, 16384, crs, original_drs)
    assert result["nia"] == [(words[16384 + 24] + 1) * 4]
    assert words[48] == 16384 and words[16385] == 65536
    assert words[49] >> 21 & 511 == 11
    assert words[25] >> 21 & 511 == 4
    assert words[16384 + 25] >> 21 & 511 == 9
    assert words[24] < 16384 <= words[16384 + 24]
    if reciprocal:
        assert words[16384 + 48] == 0
        assert words[16384 + 49] >> 21 & 511 == 12
        peer_code = words[16384 + 24]
        peer_switch = next(peer_code + i for i in range(1, ((words[peer_code] >> 10) & 8191) + 1)
                           if words[peer_code + i] >> 27 == 5) * 4
        returned = replay(result["raw"], result["crs"], nia=peer_switch,
                          code_base=(peer_code + 1) * 4, drs=result["drs"],
                          flags=result["flags"])
        assert returned["fault"] == 0, {k: v for k, v in returned.items() if k != "raw"}
        check_transition(returned, 16384, 0, result["crs"], result["drs"])
        assert returned["nia"] == [issuing_nia + 4]
        assert returned["drs"] == original_drs
        assert returned["flags"] == 9
    else:
        assert words[16384 + 48:16384 + 52] == (0, 0, 0, 0)
