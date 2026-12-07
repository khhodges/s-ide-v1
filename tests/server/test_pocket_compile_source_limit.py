"""The approved 128 KiB UTF-8 source boundary stays explicit."""
import subprocess
import pytest

from bootstrap_test_support import isolate_application

isolate_application()
from test_idx1_save_endpoint import client, isolated_lumps


@pytest.mark.parametrize("tier,flags", [(0, 0), (1, 5), (2, 7)])
def test_native_source_compiles_inside_bounded_input(client, isolated_lumps, tier, flags):
    source = subprocess.check_output([
        "node", "-e",
        "process.stdout.write(require('./scripts/pocket_native_source').buildSource())",
    ], text=True)
    assert len(source.encode()) == 102238
    response = client.post("/api/compile", json={
        "source": source, "language": "javascript", "tier": tier,
    })
    assert response.status_code == 200, response.get_json()
    assert response.get_json().get("ok"), response.get_json()
    assert response.get_json().get("compiler_record")
    words = response.get_json()["words"]
    cw = (words[0] >> 10) & 8191
    assert (words[cw + 1] >> 16) & 255 == flags


def test_over_limit_source_is_rejected_before_compilation(client):
    for source in ["a" * (128 * 1024 + 1), "\u00e9" * (64 * 1024 + 1)]:
        response = client.post("/api/compile", json={
            "source": source, "language": "javascript", "tier": 0,
        })
        assert response.status_code == 400
        assert response.get_json() == {
            "error": "`source` exceeds the maximum allowed size of 128 KB",
        }


def test_exact_utf8_byte_limit_is_accepted(client):
    prefix = "abstraction test.SourceBoundary {\nmethod Run() {\nRETURN\n}\n}\n//"
    for character in ("a", "\u00e9"):
        count, remainder = divmod(128 * 1024 - len(prefix.encode()), len(character.encode()))
        source = prefix + character * count + "a" * remainder
        assert len(source.encode()) == 128 * 1024
        response = client.post("/api/compile", json={
            "source": source, "language": "javascript", "tier": 0,
        })
        assert response.status_code == 200
        assert response.get_json().get("ok"), response.get_json()
