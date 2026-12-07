"""Decode exact compact bytes through the normal server binding reader."""
import copy
import json
import subprocess

import pytest

from server.lump_api import binding_view
from server.symbolic_binding import embedded, embedded_api, validate


@pytest.fixture(scope="module")
def artifact():
    return json.loads(subprocess.check_output(
        ["node", "simulator/test_binding_metadata_codec.js", "--fixture"], text=True))


def test_old_and_new_bytes_expand_to_exact_same_contract(artifact):
    expected = artifact["api"]
    assert embedded_api(artifact["words"]) == expected
    assert embedded_api(artifact["legacy"]) == expected
    raw = embedded_api(artifact["words"], expand=False)
    assert raw["symbolic_binding"]["tuples"]["encoding"] == "church.tuple-rows/v1"
    assert embedded(artifact["words"]) == embedded(artifact["legacy"])
    assert validate(raw["symbolic_binding"], 1, artifact["words"]) == expected["symbolic_binding"]


def test_decoder_rejects_bad_rows_and_never_mutates_raw_evidence(artifact):
    raw = embedded_api(artifact["words"], expand=False)
    original = copy.deepcopy(raw)
    for change in (
        lambda t: t.update(encoding="unknown"),
        lambda t: t["accesses"][0].__setitem__(0, -1),
        lambda t: t["accesses"][0].__setitem__(2, 16),
        lambda t: t["accesses"][0].__setitem__(5, 1.5),
        lambda t: t["accesses"].append(copy.deepcopy(t["accesses"][0])),
    ):
        bad = copy.deepcopy(raw)
        change(bad["symbolic_binding"]["tuples"])
        with pytest.raises(ValueError):
            binding_view(bad, artifact["words"])
    assert raw == original


def test_decoded_contract_still_checks_exact_instruction_words(artifact):
    words = artifact["words"][:]
    access = artifact["api"]["symbolic_binding"]["tuples"]["accesses"][0]
    words[access["word_offset"]] = 0
    with pytest.raises(ValueError, match="localized|tuple access"):
        embedded(words)


def test_all_native_pocket_sites_localize_without_changing_canonical_bytes():
    import hashlib
    import struct
    from test_named_tuples import design
    from server.named_tuples import reserve, localize
    from server.thread_initial_design import validate_design
    script = """
const C=require('./simulator/cloomc_compiler'),B=require('./simulator/lump_builder');
const result=new C().compile(require('./scripts/pocket_native_source').buildSource(),[]);
if(result.errors.length)throw Error(JSON.stringify(result.errors));
const base=B.buildLump(result),api=B.buildApiDefinition(result,base.words);
process.stdout.write(JSON.stringify({api,words:B.embedSelfDefinition(base.words,api,'',0)}));
"""
    candidate = json.loads(subprocess.check_output(["node", "-e", script], text=True))
    words = candidate["words"]
    raw = struct.pack(f">{len(words)}I", *words)
    digest = hashlib.sha256(raw).hexdigest()
    assert embedded_api(words) == candidate["api"]
    metadata = embedded(words)["tuples"]
    assert len(metadata["accesses"]) == 656
    draft = reserve(validate_design(design()), None, "pocket.lump", words, digest)
    local, plan = localize(words, draft, "calculator.Pocket")
    assert len(plan["writes"]) == 78
    offsets = {}
    for span in plan["ranges"]:
        tuple_name = span["name"].removeprefix("calculator.Pocket.")
        for index, field in enumerate(span["fields"]):
            offsets[tuple_name + "." + field["name"]] = span["offset"] + index
    sites = {site["word_offset"] for site in metadata["accesses"]}
    assert {i for i, (a, b) in enumerate(zip(words, local)) if a != b} == sites
    for site in metadata["accesses"]:
        opcode = 16 if site["operation"] == "DREAD" else 17
        assert local[site["word_offset"]] == (
            (opcode << 27) | (site["condition"] << 23) |
            (site["register"] << 19) | (5 << 15) | (offsets[site["name"]] << 4))
    assert struct.pack(f">{len(words)}I", *words) == raw
