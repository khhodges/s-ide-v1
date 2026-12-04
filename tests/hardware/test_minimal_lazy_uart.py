"""Replacement diagnostic tests: offline evidence only, no physical board I/O."""
from dataclasses import replace
import hashlib
import struct

import pytest

from hardware.direct_receive_protocol import frame
from scripts.prepare_minimal_lazy_image import TARGET_BASE, build as original_build
from scripts.prepare_minimal_lazy_uart import build, uart_source, write_bundle
from shared.minimal_lazy_uart import (
    MAX_FRAGMENT, MilestoneParser, PAYLOAD_SHA256, STAGES, StreamContext, record,
)
from tests.hardware.test_minimal_lazy_image import run_native_lazy_trial


RUN = "04119a7b2c3d4e5f"
NAMESPACE = "00e000ff0000000002070000"
IMAGE_SHA = "4ffdd2cf3c111ae3ae99e77c35342cf7ae1f0532d1f3a8bd5a54728805a9266e"
ORIGINAL_SHA = "89caa155d5a8826229761aa5cf8e1d3de819ce23c19f1ce44942dcd0cfd0f8d0"
PACKET_SHA = "56c1758e65e6321bb9dce5a366adbfa08f45ef02d7c8adcc64f3a35743e9389c"
CONTEXT = StreamContext("fixture-board", "fixture-session", IMAGE_SHA, 1)


@pytest.fixture(scope="module")
def candidate():
    return build(RUN)


def test_exact_replacement_preserves_original_image_payload_packet_and_authority(candidate):
    raw, payload, report = candidate
    original, old_payload, old_report = original_build()
    assert hashlib.sha256(original).hexdigest() == ORIGINAL_SHA
    assert len(raw) == 131072 and hashlib.sha256(raw).hexdigest() == IMAGE_SHA
    assert raw != original
    assert payload == old_payload and len(payload) == 256
    assert hashlib.sha256(payload).hexdigest() == PAYLOAD_SHA256
    packet = frame(namespace=int(report["namespaceIdentity"], 16), slot=5,
                   session=9, request=4, ticket=1, payload=payload)
    assert len(packet) == 304 and hashlib.sha256(packet).hexdigest() == PACKET_SHA
    assert not any(raw[TARGET_BASE:TARGET_BASE + len(payload)])
    assert report["authority"] == old_report["authority"]
    assert report["metadataHex"] == old_report["metadataHex"]
    assert report["namespaceIdentity"] == NAMESPACE
    assert not report["hardwareChanged"] and not report["physicalOperationsPerformed"]
    assert not report["installationAllowed"] and not report["activationAllowed"]
    words, old_words = struct.unpack("<32768I", raw), struct.unpack("<32768I", original)
    # Exact controller C-list and all Namespace rows except moved/expanded
    # resident executable descriptors retain their original bytes.
    for slot in range(64):
        if slot not in (4, 7):
            start = 16384 - (slot + 1) * 4
            assert words[start:start + 4] == old_words[start:start + 4]
    system = next(r for r in report["regions"] if r["name"] == "test.System")
    old_system = next(r for r in old_report["regions"] if r["name"] == "test.System")
    assert words[system["endWord"] - 6:system["endWord"]] == (
        old_words[old_system["endWord"] - 6:old_system["endWord"]])
    assert report["uartRecords"] == [record(RUN, NAMESPACE, stage) for stage in STAGES]


def test_output_bundle_is_immutable_and_contains_exact_sources(tmp_path, candidate):
    output = tmp_path / "replacement"
    report = write_bundle(output, RUN)
    assert (output / "image.bin").read_bytes() == candidate[0]
    assert report["artifactSha256"] == IMAGE_SHA
    assert report["deliveryPacketSha256"] == PACKET_SHA
    for name, digest in report["sourceHashes"].items():
        assert hashlib.sha256((output / f"{name}.cloomc").read_bytes()).hexdigest() == digest
    with pytest.raises(ValueError, match="immutable"):
        write_bundle(output, RUN)


@pytest.mark.parametrize("bad_tag", ["", "0" * 15, "0" * 17, "G" * 16, 123, None])
def test_invalid_run_tag_is_rejected_before_build(bad_tag):
    with pytest.raises(ValueError, match="Run tag"):
        build(bad_tag)


def test_logger_never_uses_completion_or_target_result_as_scratch():
    for stage in STAGES:
        source = uart_source(record(RUN, NAMESPACE, stage), stage)
        for protected in ("DR15", "DR1,", "DR2,"):
            assert protected not in source
        assert "DREAD DR13, CR10, #17" in source
        assert "DWRITE DR14, CR10, #16" in source
        assert "MCMP DR13, DR0" in source
        assert "MCMP DR13, #0" not in source


def test_split_lines_grant_no_early_milestone_and_complete_in_order():
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    sequence = 0
    for index, stage in enumerate(STAGES):
        text = record(RUN, NAMESPACE, stage)
        for char in text[:-1]:
            sequence += 1
            assert parser.feed(char, context=CONTEXT, sequence=sequence) == ()
            assert parser.stages == STAGES[:index]
            assert not parser.done
        sequence += 1
        assert parser.feed("\n", context=CONTEXT, sequence=sequence) == (stage,)
    assert parser.armed and parser.done
    parser.finish()


@pytest.mark.parametrize("text", [
    record("0" * 16, NAMESPACE, "ARMED"),
    record(RUN, "0" * 24, "ARMED"),
    record(RUN, NAMESPACE, "RECEIPT"),
    record(RUN, NAMESPACE, "ARMED").replace("5:9:4:1", "6:9:4:1"),
    record(RUN, NAMESPACE, "ARMED").replace(PAYLOAD_SHA256, "f" * 64),
    record(RUN, NAMESPACE, "ARMED").replace("\n", "\r\n"),
    " \n", "x" * (MAX_FRAGMENT + 1),
])
def test_stale_malformed_or_out_of_order_record_fails_closed(text):
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    with pytest.raises(ValueError):
        parser.feed(text, context=CONTEXT, sequence=1)
    assert not parser.armed and not parser.done and parser.stages == ()
    with pytest.raises(ValueError, match="already failed"):
        parser.feed(record(RUN, NAMESPACE, "ARMED"), context=CONTEXT, sequence=2)


@pytest.mark.parametrize("field,value", [
    ("device_uid", "other-board"), ("bridge_session", "other-session"),
    ("image_sha256", "f" * 64), ("epoch", 2),
])
def test_external_context_change_invalidates_even_prior_evidence(field, value):
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    parser.feed(record(RUN, NAMESPACE, "ARMED"), context=CONTEXT, sequence=1)
    with pytest.raises(ValueError, match="changed"):
        parser.feed(record(RUN, NAMESPACE, "RECEIPT"),
                    context=replace(CONTEXT, **{field: value}), sequence=2)
    assert not parser.armed and not parser.done


@pytest.mark.parametrize("sequence", [1, 0, -1, True])
def test_duplicate_or_out_of_order_event_fails_closed(sequence):
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    parser.feed(record(RUN, NAMESPACE, "ARMED"), context=CONTEXT, sequence=1)
    with pytest.raises(ValueError, match="console event"):
        parser.feed(record(RUN, NAMESPACE, "RECEIPT"),
                    context=CONTEXT, sequence=sequence)
    assert not parser.armed


def test_duplicate_record_and_extra_post_done_data_fail_closed():
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    parser.feed(record(RUN, NAMESPACE, "ARMED"), context=CONTEXT, sequence=1)
    with pytest.raises(ValueError):
        parser.feed(record(RUN, NAMESPACE, "ARMED"), context=CONTEXT, sequence=2)
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    for sequence, stage in enumerate(STAGES, 1):
        parser.feed(record(RUN, NAMESPACE, stage), context=CONTEXT, sequence=sequence)
    assert parser.done
    with pytest.raises(ValueError, match="after DONE"):
        parser.feed("\n", context=CONTEXT, sequence=5)
    assert not parser.done


@pytest.mark.parametrize("prefix", ["", record(RUN, NAMESPACE, "ARMED")[:-1],
                                    record(RUN, NAMESPACE, "ARMED")])
def test_stream_cannot_finish_with_incomplete_evidence(prefix):
    parser = MilestoneParser(RUN, NAMESPACE, CONTEXT)
    parser.feed(prefix, context=CONTEXT, sequence=1)
    with pytest.raises(ValueError, match="before complete DONE"):
        parser.finish()
    assert not parser.armed and not parser.done


@pytest.mark.parametrize("admission", ["preloaded", "wire"])
def test_replacement_native_uart_lazy_target_and_preserved_done(candidate, admission):
    run_native_lazy_trial(candidate, admission, uart_records=candidate[2]["uartRecords"])
