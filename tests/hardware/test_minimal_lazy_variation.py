"""Second fixed software revision through unchanged production-top mechanisms."""
import hashlib
import json
import struct

import pytest

from hardware.fixed_install_trial import payload_profile, sources
from scripts.prepare_minimal_lazy_image import (
    TARGET_BASE, build as base_build, compile_words, write_review,
)
from scripts.prepare_minimal_lazy_uart import build, write_bundle
from shared.minimal_lazy_uart import (
    PAYLOAD_SHA256, STAGES, MilestoneParser, StreamContext, record,
)
from tests.hardware.test_minimal_lazy_image import run_native_lazy_trial


RUN = "04119a7b2c3d4e5f"
CHANGED_SHA = "f897332f275cb022d4bf0d4b01976709889687eb8cc0b13e67a148bd1feb13ca"
CHANGED_IMAGE_SHA = "bf71313e7ae69a38c28a427d1d683c727b91b504e396c6d2ca5ed644d57a0e17"


@pytest.fixture(scope="module")
def variation():
    return build(RUN, payload_revision="changed")


def test_changed_revision_is_exact_separate_software_with_result_78(variation):
    raw, payload, report = variation
    original, first, original_report = base_build()
    assert hashlib.sha256(original).hexdigest() == (
        "89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0")
    assert hashlib.sha256(first).hexdigest() == PAYLOAD_SHA256
    assert raw != original and payload != first
    assert len(raw) == len(original) == 131072
    assert len(payload) == len(first) == 256
    assert hashlib.sha256(payload).hexdigest() == report["payloadSha256"] == CHANGED_SHA
    assert hashlib.sha256(raw).hexdigest() == report["artifactSha256"] == CHANGED_IMAGE_SHA
    assert report["success"]["payloadResult"] == 78
    assert original_report["success"]["payloadResult"] == 77
    assert report["success"]["returnStatus"] == 0
    assert report["payloadRevision"] == "changed"
    assert not any(raw[TARGET_BASE:TARGET_BASE + len(payload)])
    assert report["authority"] == original_report["authority"]
    assert report["hardwareChanged"] is False
    assert report["physicalOperationsPerformed"] is False
    assert report["installationAllowed"] is report["activationAllowed"] is False
    assert report["uartRecords"] == [
        record(RUN, report["namespaceIdentity"], stage, payload_sha256=CHANGED_SHA)
        for stage in STAGES]


def test_successful_first_physical_image_still_rebuilds_exactly():
    raw, payload, report = build("35cf1cc80c6f4126")
    assert hashlib.sha256(raw).hexdigest() == (
        "ebc29fc1ea2e5464bc029b9964a9f13f854424c8d160821ade7047259aa350f2")
    assert hashlib.sha256(payload).hexdigest() == PAYLOAD_SHA256
    assert report["success"]["payloadResult"] == 77


def test_fixed_profiles_do_not_admit_each_others_compilations(variation):
    namespace = int(variation[2]["namespaceIdentity"], 16)
    first_words = compile_words(payload_profile("original")[0])
    second_words = compile_words(payload_profile("changed")[0])
    with pytest.raises(ValueError, match="exact trial compilation"):
        sources(second_words, namespace)
    with pytest.raises(ValueError, match="exact trial compilation"):
        sources(first_words, namespace, payload_revision="changed")
    _, _, actual, _ = sources(second_words, namespace, payload_revision="changed")
    assert actual == variation[1]
    assert actual == struct.pack(f"<{len(second_words)}I", *second_words)


@pytest.mark.parametrize("bad", ["", "latest", "arbitrary", None, 2])
def test_unreviewed_profile_is_rejected(bad):
    with pytest.raises(ValueError, match="Unknown fixed payload revision"):
        build(RUN, payload_revision=bad)


def test_selected_digest_never_accepts_original_or_other_payload(variation):
    raw, _, report = variation
    context = StreamContext("offline-board", "offline-session",
                            hashlib.sha256(raw).hexdigest(), 1)
    for wrong in (PAYLOAD_SHA256, "0" * 64):
        parser = MilestoneParser(RUN, report["namespaceIdentity"], context,
                                 payload_sha256=CHANGED_SHA)
        with pytest.raises(ValueError, match="Stale, malformed"):
            parser.feed(record(RUN, report["namespaceIdentity"], "ARMED",
                               payload_sha256=wrong), context=context, sequence=1)
        assert parser.failed and not parser.armed
    parser = MilestoneParser(RUN, report["namespaceIdentity"], context,
                             payload_sha256=CHANGED_SHA)
    for seq, line in enumerate(report["uartRecords"]):
        parser.feed(line, context=context, sequence=seq)
    parser.finish()


@pytest.mark.parametrize("bad", ["", "x" * 64, "A" * 64, None])
def test_invalid_payload_digest_is_rejected(bad):
    with pytest.raises(ValueError, match="Payload digest"):
        record(RUN, "0" * 24, "ARMED", payload_sha256=bad)


def test_changed_bundle_is_separate_and_review_states_result_78(tmp_path, variation):
    out = tmp_path / "changed"
    report = write_bundle(out, RUN, payload_revision="changed")
    assert (out / "image.bin").read_bytes() == variation[0]
    assert (out / "test.Installed.le.bin").read_bytes() == variation[1]
    assert "IADD DR2, DR0, #70" in (out / "payload.cloomc").read_text()
    assert "IADD DR2, DR2, #8" in (out / "payload.cloomc").read_text()
    assert " MCMP DR2, #78\n" in (out / "system.cloomc").read_text()
    packet = (out / "test.Installed.drx1").read_bytes()
    assert hashlib.sha256(packet).hexdigest() == report["deliveryPacketSha256"]
    assert packet[48:] == variation[1]
    for name, digest in report["sourceHashes"].items():
        assert hashlib.sha256((out / f"{name}.cloomc").read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="immutable"):
        write_bundle(out, RUN, payload_revision="changed")
    write_review(out, {"artifactSha256": report["artifactSha256"]})
    assert "returns result 78" in (out / "review.html").read_text()
    assert "<title>Changed software Lazy Load image</title>" in (
        out / "review.html").read_text()
    assert json.loads((out / "candidate.json").read_text())["payloadRevision"] == "changed"


@pytest.mark.parametrize("admission", ["preloaded", "wire"])
def test_changed_payload_native_return_through_unchanged_top(variation, admission):
    run_native_lazy_trial(variation, admission, uart_records=variation[2]["uartRecords"])
