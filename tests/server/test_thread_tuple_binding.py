import copy
import json
import pathlib

import pytest

from server.thread_tuple_binding import resolve_layout


def fixture():
    target = dict(slot=11, sequence=3, namespaceSequence=2,
                  name="Thread.2", namespaceName="Boot.NS")
    design = dict(sizeWords=512, stackWords=64, target=target, tuples=[
        dict(name="Turn", offset=7, policy="initialize", fields=[
            dict(name="value", type="uint32", size=1, initial=1)])])
    rows = [dict(slot=0, name="Boot.NS", seq=2),
            dict(slot=11, name="Thread.2", seq=3)]
    return target, {"threadTupleDesign": [design]}, rows


def test_selected_approved_layout_resolves_without_mutating_saved_inputs():
    target, config, rows = fixture()
    original = copy.deepcopy((target, config, rows))
    layout = resolve_layout(target, config, rows)
    assert layout["reservations"] == [
        dict(name="Turn", offset=7, words=1, type="U32", initial=1)]
    assert layout["target"] == target
    assert layout["heapWords"] == 418
    assert (target, config, rows) == original


def test_matching_initialization_and_annotation_are_one_layout_not_two():
    target, config, rows = fixture()
    config["threadInitialDesigns"] = copy.deepcopy(config["threadTupleDesign"])
    config["threadInitialDesigns"][0]["initialization"] = {
        "dataRegisters": [None] * 16, "capabilityRegisters": [None] * 12}
    assert resolve_layout(target, config, rows)["reservations"][0]["offset"] == 7


@pytest.mark.parametrize("change", ["thread", "namespace", "name", "selection", "missing", "conflict", "overlap"])
def test_stale_missing_or_conflicting_layouts_fail_explicitly(change):
    target, config, rows = fixture()
    if change == "thread":
        rows[1]["seq"] += 1
    elif change == "namespace":
        rows[0]["seq"] += 1
    elif change == "name":
        rows[1]["name"] = "Other.Thread"
    elif change == "selection":
        target = dict(target, sequence=4)
    elif change == "missing":
        config = {}
    elif change == "conflict":
        config["threadInitialDesigns"] = copy.deepcopy(config["threadTupleDesign"])
        config["threadInitialDesigns"][0]["tuples"][0]["offset"] = 8
    else:
        config["threadTupleDesign"][0]["tuples"].append(
            dict(config["threadTupleDesign"][0]["tuples"][0], name="Other"))
    with pytest.raises(ValueError):
        resolve_layout(target, config, rows)


def test_server_compiler_uses_resolved_layout_and_preserves_qualified_scope():
    from server.compile_api import _run_compile_uncached
    target, config, rows = fixture()
    root = pathlib.Path(__file__).resolve().parents[2]
    for path in ("simulator/cloomc/threads_run_next.cloomc",
                 "simulator/cloomc/amoeba_thread_root.cloomc"):
        source = (root / path).read_text().replace(
            "DREAD DR3, Turn", "DREAD DR3, thread.self.Turn").replace(
            "DWRITE DR4, Turn", "DWRITE DR4, thread.self.Turn")
        result = _run_compile_uncached({
            "source": source, "language": "assembly",
            "_resolved_thread_tuple_layout": resolve_layout(target, config, rows),
        })
        assert result["ok"], result
        words = result["words"]
        cw = (words[0] >> 10) & 8191
        length = words[cw + 1] & 65535
        raw = b"".join(w.to_bytes(4, "big") for w in words[cw + 2:])[:length]
        contract = json.loads(raw)["tuple_contract"]
        assert contract["status"] == "bound"
        assert contract["destination"]["target"] == target
        assert all(a["scope"] == "thread.self" for a in contract["accesses"])
        assert not any(w.get("code") == "TUPLE_BINDING_DEFERRED"
                       for w in result.get("warnings", []))


def test_compiler_cache_and_compact_rebuild_freeze_the_selected_layout():
    from server.compile_api import _make_cache_key
    from server.compact_rebuild import freeze_context
    target, config, rows = fixture()
    body = {"source": "example", "language": "assembly",
            "_resolved_thread_tuple_layout": resolve_layout(target, config, rows)}
    frozen = freeze_context(body)
    old_key = _make_cache_key(body)
    body["_resolved_thread_tuple_layout"]["reservations"][0]["offset"] = 8
    assert _make_cache_key(body) != old_key
    assert frozen["inputs"]["_resolved_thread_tuple_layout"]["reservations"][0]["offset"] == 7
