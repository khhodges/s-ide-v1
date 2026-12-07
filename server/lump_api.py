"""Mechanical decoding of the one canonical JSON contract.

Use the same strict implementation as the compiler and browser. This does not
consult source, catalogs, sidecars or the host's leaf definitions.
"""
import json
from functools import lru_cache
from pathlib import Path
import subprocess
import threading


_expansion_lock = threading.Lock()
_EXPANSION_SCRIPT = """
const fs = require('fs');
const {expand} = require('./simulator/lump-api-codec');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
process.stdout.write(JSON.stringify(expand(input.api, input.words)));
"""


@lru_cache(maxsize=128)
def _expanded_json(payload):
    """Reuse only pure decoding, never file identity or admission decisions."""
    result = subprocess.run(
        ["node", "-e", _EXPANSION_SCRIPT], cwd=Path(__file__).resolve().parents[1],
        input=payload, capture_output=True, text=True, timeout=10)
    if result.returncode:
        raise ValueError("Invalid canonical API: " + result.stderr[-1000:])
    # Reject malformed decoder output before admitting it to the cache.
    json.loads(result.stdout)
    return result.stdout


def reject_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate API JSON key: " + key)
        result[key] = value
    return result


def binding_view(api, words):
    binding = api.get("symbolic_binding")
    tuples = binding.get("tuples") if isinstance(binding, dict) else None
    if not isinstance(api.get("methods"), dict) and not (
            isinstance(tuples, dict) and "encoding" in tuples):
        return api
    cw = (words[0] >> 10) & 8191
    payload = json.dumps({"api": api, "words": words[:cw + 1]}, sort_keys=True)
    # Coalesce concurrent inspection of identical bytes too; lru_cache alone
    # can run multiple subprocesses for simultaneous misses. File reads,
    # hashes, signatures and admission remain outside this mechanical cache.
    with _expansion_lock:
        decoded = _expanded_json(payload)
    # Every caller owns its result; binding/localization must not mutate a
    # cached object and leak a previous caller's local capabilities.
    return json.loads(decoded)
