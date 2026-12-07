"""Record the next genuine boundary without bypassing the IDE's size limit."""
import subprocess

from bootstrap_test_support import isolate_application

isolate_application()
from test_idx1_save_endpoint import client, isolated_lumps


def test_native_source_is_explicitly_rejected_before_save(client, isolated_lumps):
    source = subprocess.check_output([
        "node", "-e",
        "process.stdout.write(require('./scripts/pocket_native_source').buildSource())",
    ], text=True)
    assert len(source.encode()) == 102238
    response = client.post("/api/compile", json={
        "source": source, "language": "javascript", "tier": 0,
    })
    assert response.status_code == 400
    assert response.get_json() == {
        "error": "`source` exceeds the maximum allowed size of 64 KB",
    }
