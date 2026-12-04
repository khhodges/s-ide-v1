"""Native bounded loading across Namespaces without peer receiver privilege."""
import struct
import tempfile

import pytest

from hardware.fixed_install_trial import name_words
from hardware.hw_types import FaultType
from scripts.dual_namespace_handoff_probe import probe
from scripts.dual_namespace_handoff_sources import CASES, MAILBOX_BASE
from scripts.prepare_dual_namespace_handoff import build, write_bundle
from scripts.prepare_minimal_lazy_image import gt


@pytest.fixture(scope="module")
def candidate():
    return build()


@pytest.fixture(scope="module")
def outcomes(candidate):
    results = {"valid": probe(*candidate)}
    assert results["valid"]["passed"], results["valid"]
    for case in CASES[1:]:
        results[case] = probe(*build(case))
    return results


def test_initial_bytes_are_absent_and_both_targets_remain_unprepared(candidate):
    raw, payload, report = candidate
    assert len(raw) == 131072 and len(payload) == 256
    assert not any(raw[report["targetBase"]:report["targetBase"] + len(payload)])
    assert not any(raw[MAILBOX_BASE:MAILBOX_BASE + 4 * len(report["handoffRecord"])])
    for key in ("peerEntryByteAddress", "primaryEntryByteAddress"):
        assert list(struct.unpack_from("<4I", raw, report[key])) == name_words("test.Installed")
    regions = report["regions"]
    assert all(a["endWord"] <= b["startWord"] for a, b in zip(regions, regions[1:]))


def test_mailbox_and_namespace_authority_are_narrow_and_explicit(candidate):
    raw, _, report = candidate
    words = struct.unpack("<32768I", raw)

    def caps(name):
        region = next(r for r in report["regions"] if r["name"] == name)
        body = words[region["startWord"]:region["endWord"]]
        return body[-(body[0] & 255):]

    primary, primary_sr, peer, peer_sr = map(caps, ("primary", "primary_sr", "peer", "peer_sr"))
    assert primary[6] == gt(19, 2)
    assert primary_sr[2] == gt(12, 1, 46)
    assert peer_sr[2:] == (gt(12, 3, 46), gt(19, 1), gt(18, 1))
    assert len(peer) == 5 and gt(19, 2) not in peer
    # Primary SR cannot write the primary data extent or reach the peer table
    # through the ordinary Namespace-data grant. Its M-control stays SR-private.
    assert primary[2] == primary[5] == 0
    assert "ide.Namespace R," in report["sources"]["primary_sr"]
    assert "test.Handoff R" in report["sources"]["peer_sr"]
    assert report["authority"]["peerReceiverGranted"] is False
    assert report["authority"]["primaryPeerTableWrite"] is False
    assert report["installationAllowed"] is report["activationAllowed"] is False


def test_native_handoff_orders_verification_release_mailbox_publication_and_execution(outcomes):
    result = outcomes["valid"]
    assert result["passed"], result
    assert result["fault"] is result["invariantFailure"] is None
    assert result["nativeProgress"] == [31, 41, 32]
    assert result["initiallyAbsent"]
    assert result["configuredReceiverContexts"] == 1
    assert result["receiverRequestsFromPeer"] == 0
    assert result["primaryTargetChanges"] == []
    assert (result["verifiedCycle"] < result["inspectionEndCycle"] <
            result["releaseCycle"] < result["mailboxCommits"][0]["cycle"] <
            result["mailboxCommits"][-1]["cycle"] <
            result["peerPublication"][0]["cycle"] <
            result["payloadRetirements"][0]["cycle"])
    assert result["mailboxCommits"][-1]["address"] == MAILBOX_BASE
    assert all(not e["custodyOwned"] for e in result["mailboxCommits"] + result["peerPublication"])
    assert all(e["namespaceBase"] == 65536 for e in result["peerPublication"])
    assert result["nativePeerResult"] == dict(dr1=0, dr2=78, namespaceBase=65536)
    assert result["physicalCommandsSent"] == 0 and result["hardwareChanged"] is False


def test_exact_received_payload_retires_only_in_the_peer(outcomes, candidate):
    _, _, report = candidate
    result = outcomes["valid"]
    assert result["payloadWrites"] == report["payloadWords"] + 2
    assert [e["pc"] for e in result["payloadRetirements"]] == [
        report["targetBase"] + n for n in (8, 12, 16, 20)]
    assert all(e["namespaceBase"] == 65536 for e in result["payloadRetirements"])
    assert result["finalPeerDescriptor"] == report["peerDescriptor"]
    assert result["bytesFed"] > 304


def test_corrupted_packet_cannot_create_a_handoff_or_publish_peer_code(outcomes):
    result = outcomes["corrupt_payload"]
    assert not result["passed"] and result["fault"] is not None
    assert result["fault"].get("namespaceBase") == 0, result
    assert result["fault"]["instructionAtObservedFetchAddress"] == "f7000000"
    assert result["verifiedCycle"] is result["releaseCycle"] is None
    assert result["mailboxCommits"] == result["peerPublication"] == result["payloadRetirements"] == []


def test_stale_receipt_is_rejected_by_peer_before_publication(outcomes):
    result = outcomes["stale_receipt"]
    assert not result["passed"] and result["fault"] is not None
    assert result["nativeProgress"] == [31]
    assert result["verifiedCycle"] is not None and result["releaseCycle"] is not None
    assert result["fault"].get("namespaceBase") == 65536, result
    assert result["fault"]["instructionAtObservedFetchAddress"] == "f7000000"
    assert result["peerPublication"] == result["payloadRetirements"] == []
    assert result["receiverRequestsFromPeer"] == 0


def test_peer_read_only_mailbox_cannot_be_written_even_by_its_sr(outcomes):
    result = outcomes["peer_mailbox_write"]
    assert not result["passed"] and result["fault"] is not None
    assert result["fault"].get("code") == FaultType.PERM_W, result
    assert result["fault"]["namespaceBase"] == 65536
    assert int(result["fault"]["executingGt"], 16) & 0xffff == 4
    assert result["peerPublication"] == result["payloadRetirements"] == []
    assert all(e["namespaceBase"] == 0 for e in result["mailboxCommits"])


def test_export_never_overwrites_evidence_or_writes_outside_generated_artifacts(tmp_path):
    with pytest.raises(ValueError, match="generated-artifacts"):
        write_bundle(tmp_path / "outside")
    with tempfile.TemporaryDirectory(prefix="handoff-test-", dir="generated-artifacts") as existing:
        with pytest.raises(ValueError, match="immutable"):
            write_bundle(existing)


def test_unknown_profile_is_rejected_before_building():
    with pytest.raises(ValueError, match="Unknown"):
        build("arbitrary_destination")
