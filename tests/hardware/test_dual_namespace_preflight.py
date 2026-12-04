"""Qualify the actual boundary without claiming the saved application is ready."""
import hashlib
import struct
import tempfile

import pytest

from hardware.hw_types import FaultType
from scripts.prepare_dual_namespace_preflight import (
    NS_WORDS, SLOTS, THREAD_WORDS, build, fresh_thread, probe, write_bundle,
)
from scripts.prepare_minimal_lazy_image import gt
from shared.genesis_image import image_metadata


@pytest.fixture(scope="module")
def switching():
    return build()


@pytest.fixture(scope="module")
def receiver():
    return build(peer_receiver_probe=True)


def test_two_admissible_v2_namespaces_have_distinct_system_and_boot_threads(switching):
    raw, report = switching
    assert len(raw) == 131072
    assert hashlib.sha256(raw).hexdigest() == report["artifactSha256"]
    words = struct.unpack("<32768I", raw)
    for base in (0, NS_WORDS):
        md = image_metadata(raw, namespace_base=base * 4, system_slot=7, sr_slot=4)
        assert md["boot_namespace"] == report["namespaceMetadata"][base // NS_WORDS]["boot_namespace"]
        for slot, version in ((1, 11), (2, 0)):
            at = base + NS_WORDS - (slot + 1) * 4
            location, authority, _, _ = words[at:at + 4]
            assert authority == (THREAD_WORDS - 1) | version << 21
            assert (words[location] >> 8) & 3 == 2
        a, b = [words[base + NS_WORDS - (slot + 1) * 4] for slot in (1, 2)]
        assert a != b, "No alias may conceal the incoming SYSTEM-Thread requirement"
        peer = base + NS_WORDS - 16 * 4
        assert words[peer] == NS_WORDS - base
        assert words[base + 3] == NS_WORDS - SLOTS * 4
    regions = report["regions"]
    assert all(a["endWord"] <= b["startWord"] for a, b in zip(regions, regions[1:]))


def test_boot_sentinel_is_not_used_for_ordinary_fresh_system_activation():
    entry, home = gt(7, version=3), gt(2, rights=0)
    boot = fresh_thread(entry, home, boot=True)
    system = fresh_thread(entry, home)
    caps = THREAD_WORDS - 12
    assert (boot[caps - 1] >> 13) & 0x7fff == 0x7fff
    assert (system[caps - 1] >> 13) & 0x7fff == 0
    assert system[17] == 0x1000 | (caps - 3)
    assert system[caps] == entry and system[caps + 1] == 0


def test_controller_uses_mediated_switch_and_owns_no_m_control(switching):
    _, report = switching
    assert report["authority"]["controllerMControl"] is False
    assert report["authority"]["mControlHolder"] == "ide.SecurityRegulator"
    for name in ("primary", "peer"):
        source = report["sources"][name]
        assert "CALL CR11, #2" in source
        assert "SWITCH " not in source and "MControl" not in source
    assert report["applicationImagePrepared"] is False
    assert report["installationAllowed"] is report["activationAllowed"] is False
    assert report["savedDesignsChanged"] is report["hardwareChanged"] is False


def test_native_reciprocal_switch_restores_both_system_continuations(switching):
    result = probe(*switching)
    assert result["passed"] is True, result
    assert result["fault"] is None
    assert result["nativeProgress"] == [11, 21, 12, 22]
    assert result["physicalOperationsPerformed"] is False


def test_receiver_probe_selector_comes_from_compiled_api_not_public_method_count(receiver):
    _, report = receiver
    selector = report["securityRegulatorSelectors"]["ProbeReceiver"]
    assert selector > 10  # Private methods also occupy selectors.
    assert f" CALL CR11, #{selector}\n" in report["sources"]["peer"]


def test_actual_peer_sr_receiver_request_is_denied_with_single_root_binding(receiver):
    result = probe(*receiver)
    assert result["passed"] is False, "Review the profile if peer admission becomes supported"
    assert result["nativeProgress"] == [11, 21]
    assert result["fault"]["code"] == FaultType.PERM_W
    assert result["boundReceiverContextCount"] == 1
    request = result["receiverRequests"][0]
    assert request["byteAddress"] == 0x40000024
    assert request["data"] == 512
    assert request["namespaceWords"][1] == 65536
    assert request["codeGt"] == "42070004"  # CALL's exact peer SR execution view.
    assert request["originValid"] is request["originIsSr"] is False
    assert request["rejected"] is True
    assert result["hardwareChanged"] is result["physicalOperationsPerformed"] is False


def test_bundle_refuses_existing_or_non_generated_destinations(tmp_path):
    with pytest.raises(ValueError, match="under generated-artifacts"):
        write_bundle(tmp_path / "outside", run_probe=False)
    with tempfile.TemporaryDirectory(prefix="dual-preflight-", dir="generated-artifacts") as existing:
        with pytest.raises(ValueError, match="immutable"):
            write_bundle(existing, run_probe=False)
