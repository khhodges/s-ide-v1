"""Observable software-only candidate for the existing FPGA."""
import hashlib
import struct

import pytest

from scripts.prepare_dual_namespace_handoff import build
from scripts.dual_namespace_handoff_probe import probe

RUN = "a41204d00a000001"


@pytest.fixture(scope="module")
def candidate():
    return build(run_tag=RUN)


def test_logger_preserves_authority_and_absent_payload(candidate):
    raw, payload, report = candidate
    original, original_payload, prior = build()
    assert payload == original_payload
    assert report["authority"] == prior["authority"]
    assert report["handoffRecord"] == prior["handoffRecord"]
    assert not any(raw[report["targetBase"]:report["targetBase"] + len(payload)])
    assert report["sources"]["peer"] == prior["sources"]["peer"]
    assert report["sources"]["peer_sr"] == prior["sources"]["peer_sr"]
    assert report["sources"]["primary_sr"] == prior["sources"]["primary_sr"]
    assert report["uartRecords"] == [
        f"DN1|{RUN}|{stage}\n" for stage in
        ("ARMED", "RELEASED", "PEER78_RETURNED")]
    assert raw != original
    words, old = struct.unpack("<32768I", raw), struct.unpack("<32768I", original)
    for key in ("primary", "peer", "primary_sr", "peer_sr"):
        a = next(r for r in report["regions"] if r["name"] == key)
        b = next(r for r in prior["regions"] if r["name"] == key)
        count = words[a["startWord"]] & 255
        assert words[a["endWord"]-count:a["endWord"]] == old[b["endWord"]-count:b["endWord"]]


def test_full_framed_admission_then_native_uart_handoff(candidate, tmp_path):
    import json
    import os
    from pathlib import Path
    from scripts.dual_namespace_handoff_probe import delivery_bytes
    raw, payload, report = candidate
    result = probe(raw, payload, report, admission="wire")
    # Retain the exact checked software and observations, including a failure.
    output = Path(os.environ.get("DUAL_NAMESPACE_TRIAL_EVIDENCE", str(tmp_path / "trial")))
    output.mkdir(parents=True, exist_ok=True)
    assert not (output / "candidate.json").exists(), "Preserve previous trial evidence"
    packet, wire = delivery_bytes(payload, report)
    report = dict(report, deliveryPacketSha256=hashlib.sha256(packet).hexdigest())
    for name, data in (("image.bin", raw), ("payload.le.bin", payload),
                       ("delivery.drx1", packet), ("framed-input.bin", wire)):
        (output / name).write_bytes(data)
    (output / "candidate.json").write_text(json.dumps(report, indent=2))
    (output / "native-result.json").write_text(json.dumps(result, indent=2))
    for name, source in report["sources"].items():
        (output / (name + ".cloomc")).write_text(source)
    assert result["passed"], result
    assert result["readyObserved"]
    assert result["nativePeerResult"] == dict(dr1=0, dr2=78, namespaceBase=65536)
    assert result["uartText"] == "".join(report["uartRecords"])
    assert result["primaryTargetChanges"] == []
    assert result["receiverRequestsFromPeer"] == 0
    assert result["configuredReceiverContexts"] == 1
