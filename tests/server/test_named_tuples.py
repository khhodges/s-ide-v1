"""Offline exact-byte evidence; never imports the live application."""
import copy
import hashlib
import json
import struct
import subprocess

import pytest
from server.named_tuples import reserve, localize, verify_artifacts
from server.symbolic_binding import embedded, bind
from server.thread_initial_design import validate_design


@pytest.fixture
def artifact():
    r = subprocess.run(["node", "-e", """
const C=require('./simulator/cloomc_compiler'),B=require('./simulator/lump_builder');
const source=`abstraction ide.TupleCounter {
capabilities { SELF E }
tuples { Turn: U32 = 1; Progress { count: I32 = -2; } }
method Next() {
DREAD DR3, Turn
DWRITE DR4, Turn
DREAD DR5, Progress.count
RETURNAL #0
}
}`;
const r=new C().compile(source); if(r.errors.length)throw Error(JSON.stringify(r.errors));
const b=B.buildLump(r);console.log(JSON.stringify(B.embedSelfDefinition(b.words,B.buildApiDefinition(r,b.words),source,2)));
"""], capture_output=True, text=True, check=True)
    words = json.loads(r.stdout)
    return words, hashlib.sha256(struct.pack(f">{len(words)}I", *words)).hexdigest()


def design():
    return {"sizeWords": 512, "stackWords": 64,
            "target": {"slot": 50, "sequence": 2, "namespaceSequence": 3,
                       "name": "Thread.2", "namespaceName": "Test.Namespace"},
            "tuples": [{"name": "Reserved", "offset": 0, "policy": "initialize",
                        "fields": [{"name": "value", "type": "uint32", "size": 1, "initial": 99}]}],
            "initialization": {"dataRegisters": [None] * 16, "capabilityRegisters": [None] * 12}}


def test_exact_source_schema_and_private_local_binding(artifact):
    words, digest = artifact
    original = list(words)
    d = reserve(validate_design(design()), None, "counter.lump", words, digest)
    assert d["tupleInstances"][0]["name"] == "ide.TupleCounter"
    assert d["tuples"][1]["name"] == "ide.TupleCounter.Turn"
    assert d["tuples"][1]["offset"] == 1  # zero belongs to a different reservation
    verify_artifacts(d, lambda _: artifact)
    linked, plan = localize(words, d, "ide.TupleCounter")
    assert words == original
    assert plan["writes"] == [{"offset": 1, "value": 1}, {"offset": 2, "value": 0xFFFFFFFE}]
    sites = embedded(words)["tuples"]["accesses"]
    for s in sites:
        offset = 2 if s["name"] == "Progress.count" else 1
        opcode = 16 if s["operation"] == "DREAD" else 17
        assert linked[s["word_offset"]] == (opcode << 27) | (14 << 23) | (s["register"] << 19) | (5 << 15) | (offset << 4)
    owner = {"name": "ide.TupleCounter", "slot": 70, "seq": 0, "rights": ["E"]}
    unresolved, report = bind(words, embedded(words), owner, [])
    assert report["status"] == "unresolved"
    assert all(unresolved[s["word_offset"]] == 0xF7000000 for s in sites)


def test_two_instances_and_two_threads_are_disjoint(artifact):
    words, digest = artifact
    a = reserve(validate_design(design()), "ide.TupleCounter", "counter.lump", words, digest)
    b = reserve(a, "ide.TupleCounter.Second", "counter.lump", words, digest)
    _, first = localize(words, b, "ide.TupleCounter")
    _, second = localize(words, b, "ide.TupleCounter.Second")
    assert set(w["offset"] for w in first["writes"]).isdisjoint(w["offset"] for w in second["writes"])
    c = copy.deepcopy(a)
    c["target"]["slot"] = 51
    _, peer = localize(words, c, "ide.TupleCounter")
    assert peer["writes"] == first["writes"]
    assert peer["target"] != first["target"]
    with pytest.raises(ValueError, match="abstraction-qualified"):
        reserve(a, "first", "counter.lump", words, digest)
    with pytest.raises(ValueError, match="already exists"):
        reserve(a, "ide.TupleCounter", "counter.lump", words, digest)


def test_qualified_field_cannot_ambiguously_name_a_second_instance(artifact):
    words, digest = artifact
    d = reserve(validate_design(design()), None, "counter.lump", words, digest)
    field = {"name": "value", "type": "uint32", "size": 1, "initial": 0}
    d["tuples"].append({"name": "ide.TupleCounter.Progress.count", "offset": 20,
                        "policy": "initialize", "fields": [field]})
    extra = copy.deepcopy(d["tupleInstances"][0])
    extra.update(name="ide.TupleCounter.Progress",
                 requirements=[{"name": "count", "scalar": True, "fields": [field]}])
    d["tupleInstances"].append(extra)
    with pytest.raises(ValueError, match="ambiguous qualified scalar"):
        validate_design(d)


def test_boot_build_cannot_activate_unbound_tuple_program(artifact):
    from server.boot_image import localize_portable_lump_body
    words, _ = artifact
    before = list(words)
    with pytest.raises(ValueError, match="unresolved tuple program"):
        localize_portable_lump_body(words, embedded(words), {})
    assert words == before


@pytest.mark.parametrize("failure", ["initial", "type", "missing", "overlap", "native", "stale", "ambiguous"])
def test_conflicts_fail_without_changing_source_or_design(artifact, failure):
    words, digest = artifact
    d = reserve(validate_design(design()), "ide.TupleCounter", "counter.lump", words, digest)
    before_words = list(words)
    if failure == "initial":
        d["tuples"][1]["fields"][0]["initial"] = 17
    elif failure == "type":
        d["tuples"][1]["fields"][0]["type"] = "int32"
    elif failure == "missing":
        del d["tuples"][1]
    elif failure == "overlap":
        d["tuples"][1]["offset"] = 0
    elif failure == "native":
        d["tuples"][1]["offset"] = 1024
    elif failure == "stale":
        d["tupleInstances"][0]["binary_hash"] = "0" * 64
    elif failure == "ambiguous":
        d["tupleInstances"].append(copy.deepcopy(d["tupleInstances"][0]))
    before = copy.deepcopy(d)
    with pytest.raises(ValueError):
        d2 = validate_design(d)
        localize(words, d2, "ide.TupleCounter")
    assert d == before and words == before_words
