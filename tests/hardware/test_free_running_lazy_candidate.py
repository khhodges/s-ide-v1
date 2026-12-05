"""Software fixture checks; these tests never contact a server or board."""
import hashlib
import base64
import json
import struct

import pytest

from scripts.prepare_free_running_lazy import (
    NS_WORDS, TARGET_BASE, build, descriptor, write_bundle,
)
from shared.genesis_image import image_metadata


@pytest.fixture(scope="module")
def candidate():
    return build()


def entry(raw, slot):
    return struct.unpack_from("<4I", raw, 4 * (NS_WORDS - (slot + 1) * 4))


def test_image_keeps_target_absent_with_valid_descriptor(candidate):
    raw, payload, report = candidate
    assert len(raw) == 131072
    assert report["initiallyAbsent"]
    header = struct.unpack_from("<I", raw, TARGET_BASE)[0]
    assert header >> 27 == 31 and (header >> 10) & 0x1fff == 0
    assert not any(raw[TARGET_BASE + 4:TARGET_BASE + len(payload)])
    assert entry(raw, 5) == tuple(descriptor(TARGET_BASE // 4, len(payload) // 4, 7))
    assert hashlib.sha256(raw).hexdigest() == report["artifactSha256"]
    assert hashlib.sha256(payload).hexdigest() == report["payloadSha256"]
    image_metadata(raw, system_slot=7, sr_slot=4)


def test_two_distinct_users_and_system_have_ordinary_private_homes(candidate):
    raw, _, report = candidate
    homes = [entry(raw, slot) for slot in (2, 8, 9)]
    assert len({home[0] for home in homes}) == 3
    assert all((home[1] & 0x1fffff) == 1023 for home in homes)
    for home in homes:
        body = struct.unpack_from("<1024I", raw, home[0] * 4)
        assert (body[0] >> 8) & 3 == 2  # Thread LUMP
        assert (body[1011] >> 13) & 0x7fff == 0  # Not Boot's PC sentinel.
        assert body[1013] == 0
    assert entry(raw, 10)[0] * 4 == report["userCodeBase"]
    assert entry(raw, 11)[0] * 4 == report["workerCodeBase"]
    assert not report["hardwareChanged"]
    assert not report["installationAllowed"] and not report["activationAllowed"]


def test_request_and_wait_are_native_and_do_not_poll_the_suspended_user(candidate):
    _, _, report = candidate
    system, user, worker = (report["sources"][key] for key in ("system", "user", "worker"))
    assert system.index("CHANGE CR1") < system.index("uart_request_0:")
    assert "MCMP DR5, #5" in system and "MCMP DR6, DR9" in system
    wait = system.split("yield_wait_worker:\n")[1].split("system_bad:")[0]
    assert "#7" in wait and "#6" not in wait
    assert "BRANCH wait_receipt" in wait
    assert "CALL CR1, #0" in user and "MCMP DR2, #78" in user
    assert "DWRITE DR8, CR2, #0" in worker
    assert "DWRITE DR8, CR2, #1" in user
    assert system.index("uart_released_0:") < system.index("steady:")
    # This diagnostic deliberately stays a fixed reviewed payload, not a
    # claim of generalized lookup, allocation or retirement.
    assert "fixed-target" in report["scope"]


def test_observer_arguments_and_tag_are_bounded():
    with pytest.raises(ValueError, match="Run tag"):
        build("not-a-valid-tag")


def test_bundle_is_immutable_and_has_no_live_authority(tmp_path):
    output = tmp_path / "candidate"
    report = write_bundle(output, "1111111111111111")
    assert (output / "image.bin").is_file()
    assert (output / "system.cloomc").is_file()
    bundle = json.loads((output / "free-running-lazy-image.json").read_text())
    assert hashlib.sha256(base64.b64decode(bundle["lazy_packet_base64"])).hexdigest() == report["lazyPacketSha256"]
    assert "target_session_id" not in bundle and "genesis_approved" not in bundle
    assert report["physicalCommandsSent"] == 0
    with pytest.raises(ValueError, match="immutable"):
        write_bundle(output, "2222222222222222")
