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
