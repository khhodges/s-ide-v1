import copy
from concurrent.futures import ThreadPoolExecutor
import json
from types import SimpleNamespace

import pytest

from server import lump_api


@pytest.fixture(autouse=True)
def empty_cache():
    lump_api._expanded_json.cache_clear()
    yield
    lump_api._expanded_json.cache_clear()


def test_exact_input_reused_but_results_are_private(monkeypatch):
    calls = []

    def decode(command, **kwargs):
        calls.append(json.loads(kwargs["input"]))
        return SimpleNamespace(returncode=0, stdout='{"methods":[{"name":"Run"}]}')

    monkeypatch.setattr(lump_api.subprocess, "run", decode)
    api = {"name": "Example", "methods": {"Run": {"selector": 0}}}
    words = [(1 << 10) | 1, 0, 123]
    first = lump_api.binding_view(api, words)
    first["methods"][0]["name"] = "localized"
    assert lump_api.binding_view(copy.deepcopy(api), list(words))["methods"][0]["name"] == "Run"
    assert len(calls) == 1
    assert calls[0]["words"] == words[:2]
    # No input-dependent admission state, paths or timestamps form the key.
    assert set(calls[0]) == {"api", "words"}


def test_api_header_and_instruction_changes_decode_again(monkeypatch):
    calls = []

    def decode(command, **kwargs):
        calls.append(kwargs["input"])
        return SimpleNamespace(returncode=0, stdout='{"methods":[]}')

    monkeypatch.setattr(lump_api.subprocess, "run", decode)
    api = {"name": "Example", "methods": {}}
    lump_api.binding_view(api, [1025, 0])
    lump_api.binding_view({**api, "name": "Other"}, [1025, 0])
    lump_api.binding_view(api, [1026, 0])
    lump_api.binding_view(api, [1025, 1])
    assert len(calls) == 4


@pytest.mark.parametrize("failure", ["invalid", "malformed"])
def test_failures_never_become_reusable_success(monkeypatch, failure):
    calls = []

    def decode(command, **kwargs):
        calls.append(1)
        return SimpleNamespace(
            returncode=1 if failure == "invalid" else 0,
            stderr="invalid contract", stdout="not json")

    monkeypatch.setattr(lump_api.subprocess, "run", decode)
    for _ in range(2):
        with pytest.raises(ValueError):
            lump_api.binding_view({"methods": {}}, [1025, 0])
    assert len(calls) == 2
    assert lump_api._expanded_json.cache_info().currsize == 0


def test_concurrent_identical_inspection_starts_one_decoder(monkeypatch):
    import time
    calls = []

    def decode(command, **kwargs):
        calls.append(1)
        time.sleep(0.02)
        return SimpleNamespace(returncode=0, stdout='{"methods":[]}')

    monkeypatch.setattr(lump_api.subprocess, "run", decode)
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(
            lambda _: lump_api.binding_view({"methods": {}}, [1025, 0]), range(16)))
    assert len(calls) == 1
    assert len({id(result) for result in results}) == 16
    assert lump_api._expanded_json.cache_info().maxsize == 128


def test_real_decoder_keeps_validation_and_changed_bytes():
    api = {"name": "Example", "methods": {}}
    words = [1025, 0]
    expected = lump_api.binding_view(api, words)
    assert lump_api.binding_view(api, words) == expected
    assert lump_api._expanded_json.cache_info().hits == 1
    with pytest.raises(ValueError):
        lump_api.binding_view({"name": "Example", "methods": {"Run": {"selector": -1}}}, words)


def test_legacy_view_does_not_launch_decoder(monkeypatch):
    def fail(*args, **kwargs):
        pytest.fail("Legacy API should not launch Node")
    monkeypatch.setattr(lump_api.subprocess, "run", fail)
    api = {"methods": []}
    assert lump_api.binding_view(api, []) is api
