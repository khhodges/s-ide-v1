"""Bridge downloads need no board, JTAG, or approved bitstream."""
import ast
from pathlib import Path
from html.parser import HTMLParser

from flask import Flask, jsonify, send_file
import os
import subprocess
import sys

from server.bridge_download import bridge_download

ROOT = Path(__file__).resolve().parents[2]


def test_public_bridge_download_is_canonical_attachment():
    # Execute the actual route without starting hardware/relay services.
    source = ROOT / "server/app.py"
    tree = ast.parse(source.read_text())
    route = next(n for n in tree.body
                 if isinstance(n, ast.FunctionDef)
                 and n.name == "download_wukong_bridge")
    app = Flask(__name__)
    scope = dict(app=app, os=os, send_file=send_file, jsonify=jsonify,
                 __file__=str(source))
    exec(compile(ast.Module(body=[route], type_ignores=[]), str(source), "exec"), scope)
    with app.test_client() as client:
        response = client.get("/dl/wukong-bridge")
        assert response.status_code == 200
        assert response.mimetype == "application/octet-stream"
        assert 'attachment; filename=wukong_bridge.py' == response.headers["Content-Disposition"]
        assert response.data.endswith((ROOT / "hardware/wukong_bridge.py").read_bytes())
        assert b"hardware.genesis_upload" in response.data
        response.close()


def test_download_runs_genesis_without_the_repository(tmp_path):
    downloaded = tmp_path / "wukong_bridge.py"
    downloaded.write_bytes(bridge_download(ROOT))
    # Isolated interpreter, unrelated working directory and no repository
    # imports. The pure embedded modules must suffice; no network or port open.
    program = """
import runpy, sys
bridge = runpy.run_path(sys.argv[1], run_name='downloaded_bridge')
from shared.genesis_framing import Decoder, Frame, encode
from hardware.genesis_link import get_link
class Port:
    in_waiting = 0
    def __init__(self):
        self.rx = bytearray()
        self.decoder = Decoder()
        self.writes = []
    def write(self, data):
        self.writes.append(data)
        for item in self.decoder.feed(data):
            request = int.from_bytes(item.body[:4], 'big')
            self.rx.extend(encode(Frame.application(126)))
            self.rx.extend(encode(Frame.reply(request, 0, 0, 0, 0)))
        return len(data)
    def flush(self): pass
    def read(self, size):
        data = bytes(self.rx[:size])
        del self.rx[:size]
        self.in_waiting = len(self.rx)
        return data
port = Port()
assert bridge['select_bridge_protocol'](port, 'genesis') == ('genesis', b'')
bridge['initialize_serial_protocol'](port, 'genesis')
assert not port.writes
from shared.genesis_image import frame
link = get_link(port)
assert link.exchange(frame(0, 0), epoch=None, timeout=1) == (0, 0)
assert link.drain_application() == b'~'
assert len(port.writes) > 0
assert 'genesis' in bridge['main'].__code__.co_consts[
    next(i for i, value in enumerate(bridge['main'].__code__.co_consts)
         if isinstance(value, tuple) and 'auto' in value)]
print('Standalone Genesis QUERY and APP framing passed')
from shared.genesis_framing import FrameError
assert bridge['BRIDGE_VERSION'] == 34
joined_port = Port()
bridge['initialize_serial_protocol'](joined_port, 'genesis', startup_alignment=True)
joined_link = get_link(joined_port)
try:
    joined_link.exchange(frame(0, 0), epoch=None, timeout=1)
    raise AssertionError('Startup command was not blocked')
except FrameError as exc:
    assert 'alignment pending' in str(exc)
assert joined_port.writes == []
joined_link.feed(bytes.fromhex('01 01 31 7e') + encode(Frame.application(48)))
assert joined_link.startup_aligned and joined_link.startup_discarded == 4
assert joined_link.drain_application() == b'0'
assert joined_link.exchange(frame(0, 0), epoch=None, timeout=1) == (0, 0)
assert joined_link.drain_application() == b'~'
print('Standalone explicit startup alignment and command guard passed')
"""
    result = subprocess.run(
        [sys.executable, "-I", "-c", program, str(downloaded)],
        cwd=tmp_path, capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "Standalone Genesis QUERY and APP framing passed" in result.stdout
    assert "Standalone explicit startup alignment and command guard passed" in result.stdout


def test_bridge_buttons_escape_preview_without_hardware_gates():
    class Links(HTMLParser):
        def __init__(self):
            super().__init__()
            self.links = []

        def handle_starttag(self, tag, attrs):
            attrs = dict(attrs)
            if tag == "a" and attrs.get("href") == "/dl/wukong-bridge":
                self.links.append(attrs)

    parser = Links()
    parser.feed((ROOT / "simulator/index.html").read_text())
    assert len(parser.links) >= 3
    for link in parser.links:
        assert link["target"] == "_blank"
        assert "noopener" in link["rel"]
        assert "onclick" not in link
        assert "download" not in link
        assert "disabled" not in link
