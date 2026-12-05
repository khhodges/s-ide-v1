"""Exercise the real console handler without starting live server services.

All requests use Flask's in-process test client. No bridge, serial connection,
running server, or physical board is accessed.
"""
import ast
from pathlib import Path
from threading import Lock

from flask import Flask, jsonify, request
import pytest


SOURCE = Path(__file__).resolve().parents[2] / "server" / "app.py"


@pytest.fixture
def console_api():
    app = Flask(__name__)
    auth_calls = []
    scope = {
        "app": app,
        "jsonify": jsonify,
        "request": request,
        "_wukong_event_seq": 40,
        "_wukong_event_queue": [],
        "_wukong_trace_lock": Lock(),
        "_WUKONG_EVENT_QUEUE_MAXLEN": 5,
    }

    def auth():
        auth_calls.append(True)
        return True, None

    scope["_wukong_control_auth"] = auth
    tree = ast.parse(SOURCE.read_text())
    functions = [
        node for node in tree.body
        if isinstance(node, ast.FunctionDef)
        and node.name == "wukong_console_post"
    ]
    assert len(functions) == 1
    exec(compile(ast.Module(body=functions, type_ignores=[]),
                 str(SOURCE), "exec"), scope)
    return app.test_client(), scope, auth_calls


@pytest.mark.parametrize("text", [" ", "   ", "\n", "\r\n", "\t", " \n\t "])
def test_whitespace_fragment_survives_unchanged(console_api, text):
    client, scope, auth_calls = console_api
    response = client.post("/hardware/wukong/console",
                           json={"text": text, "ts": 12.5})
    assert response.status_code == 200
    assert response.get_json() == {"ok": True, "accepted_chars": len(text)}
    assert scope["_wukong_event_queue"] == [
        {"console": text, "ts": 12.5, "seq": 41}
    ]
    assert auth_calls == [True]


@pytest.mark.parametrize("data", [{"text": ""}, {}, {"text": "", "ts": 2}])
def test_empty_fragment_does_not_consume_sequence(console_api, data):
    client, scope, auth_calls = console_api
    assert client.post("/hardware/wukong/console", json=data).status_code == 200
    assert scope["_wukong_event_queue"] == []
    assert scope["_wukong_event_seq"] == 40
    assert auth_calls == [True]


def test_split_record_keeps_spaces_line_endings_and_trace_order(console_api):
    client, scope, _ = console_api
    scope["_wukong_event_queue"].append({"seq": 40, "trace": "fixture"})
    fragments = ["ARM", "ED", " ", "run=fixture", "\n"]
    for index, text in enumerate(fragments):
        assert client.post("/hardware/wukong/console", json={
            "text": text, "ts": index,
        }).status_code == 200
    events = scope["_wukong_event_queue"]
    # Existing retention limit still applies across trace and console events.
    assert len(events) == 5
    assert [event["seq"] for event in events] == [41, 42, 43, 44, 45]
    assert [event["ts"] for event in events] == list(range(5))
    assert [event["console"] for event in events] == fragments
    assert "".join(event["console"] for event in events) == "ARMED run=fixture\n"


def test_fragment_beyond_old_limit_is_preserved_in_order(console_api):
    client, scope, _ = console_api
    text = " " + "x" * 399 + "\n"
    assert client.post("/hardware/wukong/console",
                       json={"text": text}).status_code == 200
    assert scope["_wukong_event_queue"] == [
        {"console": text[:400], "ts": 0.0, "seq": 41},
        {"console": text[400:], "ts": 0.0, "seq": 42},
    ]


def test_console_preserves_the_exact_fragment_pattern_that_failed_live(console_api):
    client, scope, _ = console_api
    chunks = [
        "LL-HOST-PROBE regression BEGIN (host test, not FPGA output)\n",
        " ",
        "\n",
        "LL-HOST-PROBE regression END (host test, not FPGA output)\n",
    ]
    for index, text in enumerate(chunks, start=1):
        response = client.post("/hardware/wukong/console",
                               json={"text": text, "ts": float(index)})
        assert response.status_code == 200
        assert response.get_json() == {"ok": True, "accepted_chars": len(text)}
    assert scope["_wukong_event_queue"] == [
        {"console": text, "ts": float(index), "seq": 40 + index}
        for index, text in enumerate(chunks, start=1)
    ]


def test_denied_request_cannot_queue_even_whitespace(console_api):
    client, scope, _ = console_api
    calls = []

    def deny():
        calls.append(True)
        return False, (jsonify({"ok": False, "error": "fixture denial"}), 403)

    scope["_wukong_control_auth"] = deny
    for text in [" ", "\n", "", "ARMED"]:
        response = client.post("/hardware/wukong/console", json={"text": text})
        assert response.status_code == 403
        assert response.get_json()["error"] == "fixture denial"
    assert calls == [True] * 4
    assert scope["_wukong_event_queue"] == []
    assert scope["_wukong_event_seq"] == 40


def test_complete_batch_retains_release_returns_unicode_and_context(console_api):
    client, scope, _ = console_api
    scope["_WUKONG_EVENT_QUEUE_MAXLEN"] = 100
    text = "FR1|worker\n" * 60 + "FR1|RELEASED\n" + "FR1|CALL_RETURNED\n" * 3 + " λ🙂\r\n"
    response = client.post("/hardware/wukong/console", json={
        "text": text, "ts": 5, "source_end_ts": 8,
        "device_uid": "board-a", "session_id": "session-a",
    })
    assert response.get_json() == {"ok": True, "accepted_chars": len(text)}
    events = scope["_wukong_event_queue"]
    assert "".join(x["console"] for x in events) == text
    assert [x["seq"] for x in events] == list(range(41, 41 + len(events)))
    assert all(x["device_uid"] == "board-a" and x["session_id"] == "session-a"
               and x["source_end_ts"] == 8 and len(x["console"]) <= 400 for x in events)


def test_maximum_batch_has_no_silent_loss(console_api):
    client, scope, _ = console_api
    scope["_WUKONG_EVENT_QUEUE_MAXLEN"] = 100
    text = "x" * (16 * 1024)
    response = client.post("/hardware/wukong/console", json={"text": text})
    assert response.get_json() == {"ok": True, "accepted_chars": len(text)}
    assert "".join(x["console"] for x in scope["_wukong_event_queue"]) == text


@pytest.mark.parametrize("data,status", [
    ({"text": "x" * (16 * 1024 + 1)}, 413),
    ({"text": None}, 400),
    ({"text": ["bad"]}, 400),
    ({"text": "fine", "ts": "bad"}, 400),
    ({"text": "fine", "source_end_ts": "nan"}, 400),
    ({"text": "fine", "ts": "inf"}, 400),
    ({"text": "fine", "session_id": []}, 400),
    (["bad"], 400),
    ([], 400),
    (None, 400),
    (0, 400),
])
def test_invalid_batch_is_rejected_before_history_changes(console_api, data, status):
    client, scope, _ = console_api
    response = client.post("/hardware/wukong/console", json=data)
    assert response.status_code == status and response.get_json()["ok"] is False
    assert scope["_wukong_event_queue"] == [] and scope["_wukong_event_seq"] == 40
