"""Heap readiness is distinct from successful C-list/method relocation."""
import hashlib
import json
import struct
import subprocess

from server.namespace_binding_report import binding_report
from server.symbolic_binding import embedded, validate


def test_heap_evidence_survives_binding_and_read_only_reopen(tmp_path, monkeypatch):
    source = """abstraction ide.TupleReview {
capabilities { SELF E }
tuples { Count: U32 = 7; }
method Run() {
DREAD DR3, Count
DWRITE DR3, Count
RETURNAL #0
}
}"""
    generated = subprocess.run(["node", "-e", """
const C=require('./simulator/cloomc_compiler'),B=require('./simulator/lump_builder');
const source=JSON.parse(process.argv[1]),compiled=new C().compile(source);
if(compiled.errors.length)throw Error(JSON.stringify(compiled.errors));
const body=B.buildLump(compiled);
console.log(JSON.stringify(B.embedSelfDefinition(body.words,
    B.buildApiDefinition(compiled,body.words),source,0)));
""", json.dumps(source)], capture_output=True, text=True, check=True)
    words = json.loads(generated.stdout)
    raw = struct.pack(f">{len(words)}I", *words)
    filename = "ide.TupleReview.1.12345678.lump"
    (tmp_path / filename).write_bytes(raw)
    source_hash = hashlib.sha256(raw).hexdigest()
    contract = validate(embedded(words), words=words)
    binding = dict(slot=3, filename=filename, binaryHash=source_hash,
                   portableBinding=contract)
    # Only the attestation adapter is isolated. The real binder, immutable
    # snapshot writer/reader and heap diagnostics execute below.
    import server.namespace_binding_report as module
    monkeypatch.setattr(module, "artifact_bindings", lambda *_: [dict(binding)])
    document = dict(rows=[dict(slot=3, name="ide.TupleReview", kind="lump",
        sequence=0, selection=dict(filename=filename, binaryHash=source_hash))])
    for bind_now in (True, False):
        report = binding_report(document, tmp_path, "review", bind_now=bind_now)
        item = report["lists"][0]
        assert item["rows"][0]["status"] == "bound"
        assert report["status"] == item["status"] == "unresolved"
        assert item["tuples"]["status"] == "unresolved"
        assert item["tuples"]["requiredWords"] == 1
        assert item["tuples"]["accessCount"] == 2
        assert item["tuples"]["requirements"][0]["name"] == "Count"
        assert "not heap preparation" in item["reason"]
        assert all(item["boundWords"][site["word_offset"]] == 0xF7000000
                   for site in contract["tuples"]["accesses"])
        assert (tmp_path / filename).read_bytes() == raw


def test_explicit_heap_reservation_binds_and_validates(tmp_path, monkeypatch):
    import pytest
    from server.namespace_design_v1 import validate as validate_design, FORMAT
    source = """abstraction ide.TupleBound {
capabilities { SELF E }
tuples { Count: U32 = 42; Pair { a: U32 = 1; b: I32 = -2; } }
method Run() {
DREAD DR3, Count
DWRITE DR3, Pair.b
RETURNAL #0
}
}"""
    generated = subprocess.run(["node", "-e", """
const C=require('./simulator/cloomc_compiler'),B=require('./simulator/lump_builder');
const source=JSON.parse(process.argv[1]),compiled=new C().compile(source);
if(compiled.errors.length)throw Error(JSON.stringify(compiled.errors));
const body=B.buildLump(compiled);
console.log(JSON.stringify(B.embedSelfDefinition(body.words,
    B.buildApiDefinition(compiled,body.words),source,0)));
""", json.dumps(source)], capture_output=True, text=True, check=True)
    words = json.loads(generated.stdout)
    raw = struct.pack(f">{len(words)}I", *words)
    filename = "ide.TupleBound.1.12345678.lump"
    (tmp_path / filename).write_bytes(raw)
    source_hash = hashlib.sha256(raw).hexdigest()
    contract = validate(embedded(words), words=words)
    binding = dict(slot=3, filename=filename, binaryHash=source_hash,
                   portableBinding=contract)
    import server.namespace_binding_report as module
    monkeypatch.setattr(module, "artifact_bindings", lambda *_: [dict(binding)])

    def make_doc(reservations):
        return dict(
            format=FORMAT, capacityWords=16384, slotCount=64, outputProfile="api",
            rows=[
                dict(slot=1, name="Boot.NS", kind="namespace", policy="Resident", sequence=0),
                dict(slot=2, name="Boot.Thread", kind="thread", policy="Resident", sequence=0,
                     words=1024, heapReservations=reservations),
                dict(slot=3, name="ide.TupleBound", kind="lump", policy="Resident", sequence=0,
                     boot=True, selection=dict(filename=filename, binaryHash=source_hash)),
            ],
        )

    valid_res = [dict(slot=3, name="ide.TupleBound", filename=filename,
                      binaryHash=source_hash, baseOffset=10, words=3, policy="initialize")]
    document = validate_design(make_doc(valid_res))

    # Reject bad policy, overflow, and hash mismatch.
    with pytest.raises(ValueError, match="initialize"):
        validate_design(make_doc([{**valid_res[0], "policy": "preserve"}]))
    with pytest.raises(ValueError, match="exceeds Thread heap"):
        validate_design(make_doc([{**valid_res[0], "baseOffset": 960, "words": 3}]))
    with pytest.raises(ValueError, match="does not match"):
        validate_design(make_doc([{**valid_res[0], "binaryHash": "0" * 64}]))

    for bind_now in (True, False):
        report = binding_report(document, tmp_path, "bound-review", bind_now=bind_now)
        item = report["lists"][0]
        assert report["status"] == "complete"
        assert item["status"] == "bound"
        assert item["tuples"]["status"] == "bound"
        assert item["tuples"]["baseOffset"] == 10
        assert item["tuples"]["endOffset"] == 12
        assert item["tuples"]["initializedWords"] == 3
        assert len(item["tuples"]["ranges"]) == 2
        # DREAD Count -> CR5 offset 10; DWRITE Pair.b -> CR5 offset 12
        accesses = contract["tuples"]["accesses"]
        dread_word = item["boundWords"][accesses[0]["word_offset"]]
        dwrite_word = item["boundWords"][accesses[1]["word_offset"]]
        assert (dread_word >> 27) == 16 and ((dread_word >> 15) & 15) == 5 and ((dread_word >> 4) & 1023) == 10
        assert (dwrite_word >> 27) == 17 and ((dwrite_word >> 15) & 15) == 5 and ((dwrite_word >> 4) & 1023) == 12
        assert (tmp_path / filename).read_bytes() == raw


def test_ascending_image_initializes_boot_thread_heap_words(tmp_path):
    from server.namespace_ascending_image import generate_image, FORMAT
    from hardware.thread_design import thread_layout
    # Minimal 64-word executable LUMP with a single HALT instruction.
    body = [0] * 64
    body[0] = (31 << 27) | (0 << 23) | (1 << 10) | (0 << 8) | 1
    body[1] = 0xBF000000
    raw = struct.pack(">64I", *body)
    digest = hashlib.sha256(raw).hexdigest()
    cfg = dict(step1=dict(totalNamespaceWords=16384, nsSlotsMax=64, threadLumpWords=256, threadStackWords=32))
    writes = [{"offset": 0, "value": 0x12345678}, {"offset": 5, "value": 0xFFFFFFFE}]
    state = dict(namespaceFormat=FORMAT, abstractions=[
        dict(slot=1, name="Boot.NS", type="Inform", location=0, seq=0),
        dict(slot=2, name="Boot.Thread", type="Thread", allocationWords=1024, stackWords=32,
             limit=1023, seq=0, heapInitialWrites=writes),
        dict(slot=3, name="test.Boot", type="Inform", seq=0, boot=True,
             filename="test.Boot.1.00000000.lump", binary_hash=digest, limit=63),
    ])
    image, _ = generate_image(state, cfg, tmp_path, image_format=FORMAT,
                              artifacts={"test.Boot.1.00000000.lump": raw})
    words = struct.unpack(f"<{len(image) // 4}I", image)
    thread_base = words[2 * 4]
    layout = thread_layout(1024, 32)
    assert words[thread_base + layout["heap_start"] + 0] == 0x12345678
    assert words[thread_base + layout["heap_start"] + 5] == 0xFFFFFFFE
    assert words[thread_base + layout["heap_start"] + 1] == 0
