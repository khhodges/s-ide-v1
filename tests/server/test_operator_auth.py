"""Isolated tests for Replit OIDC sole-owner authentication and bridge pairing."""

import base64
import hashlib
import json
import subprocess
import tempfile
import time
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlparse

import pytest
from flask import Flask, jsonify, request

from server import bridge_pairing as pairing
from server import operator_auth


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


@pytest.fixture(scope="module")
def rsa_signer():
    """Generate a temporary 2048-bit RSA keypair via openssl CLI (ABI-independent)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        key_path = Path(tmpdir) / "test_key.pem"
        subprocess.run(
            ["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt", "rsa_keygen_bits:2048", "-out", str(key_path)],
            check=True,
            capture_output=True,
        )
        modulus_hex = subprocess.run(
            ["openssl", "rsa", "-in", str(key_path), "-modulus", "-noout"],
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip().split("=", 1)[1]
        n_bytes = bytes.fromhex(modulus_hex)
        e_bytes = (65537).to_bytes(3, "big")
        jwk = {
            "kty": "RSA",
            "kid": "test-kid-1",
            "use": "sig",
            "n": _b64url(n_bytes),
            "e": _b64url(e_bytes),
        }

        def sign(claims, alg="RS256", kid="test-kid-1"):
            header = {"alg": alg, "typ": "JWT", "kid": kid}
            head_b64 = _b64url(json.dumps(header, separators=(",", ":")).encode("utf-8"))
            body_b64 = _b64url(json.dumps(claims, separators=(",", ":")).encode("utf-8"))
            signing_input = f"{head_b64}.{body_b64}".encode("ascii")
            cmd = ["openssl", "dgst", "-sha256", "-sign", str(key_path)]
            if alg == "PS256":
                cmd += ["-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:32"]
            sig = subprocess.run(cmd, input=signing_input, check=True, capture_output=True).stdout
            return f"{head_b64}.{body_b64}.{_b64url(sig)}"

        yield jwk, sign


@pytest.fixture()
def auth_env(monkeypatch, tmp_path, rsa_signer):
    jwk, sign_id_token = rsa_signer
    monkeypatch.setenv("REPORT_TOKEN", "test-report-secret-4201")
    monkeypatch.setenv("REPL_ID", "test-repl-id-4201")
    monkeypatch.setenv("REPL_OWNER_ID", "49952897")
    monkeypatch.setenv("REPL_OWNER", "sipanticinc")
    monkeypatch.setenv("ISSUER_URL", "https://replit.test/oidc")

    operator_auth._discovery_cache.clear()
    operator_auth._jwks_cache.clear()
    operator_auth._jwk_clients.clear()

    discovery = {
        "issuer": "https://replit.test/oidc",
        "authorization_endpoint": "https://replit.test/oidc/auth",
        "token_endpoint": "https://replit.test/oidc/token",
        "jwks_uri": "https://replit.test/oidc/jwks",
        "id_token_signing_alg_values_supported": ["PS256", "RS256"],
    }
    monkeypatch.setattr(operator_auth, "_get_oidc_discovery", lambda issuer: discovery)
    monkeypatch.setattr(operator_auth, "_get_jwks", lambda uri, force_refresh=False: [jwk])

    app = Flask(__name__)
    app.secret_key = "test-session-secret-4201"
    app.config["BRIDGE_PAIRING_STORE"] = str(tmp_path / "pairing" / "grants.sqlite")

    def authenticate():
        if request.headers.get("Authorization") == "Bearer test-report-secret-4201":
            return True, None
        if operator_auth.is_authorized():
            return True, None
        return False, (jsonify(error="Unauthorized"), 401)

    operator_auth.register(app)
    pairing.register(app, authenticate)
    return app, sign_id_token


def _complete_oidc_login(
    client,
    monkeypatch,
    sign_id_token,
    *,
    alg="RS256",
    sub="49952897",
    username="sipanticinc",
    next_url="/",
    nonce_override=None,
    tamper_sig=False,
):
    login_resp = client.get(f"/auth/replit/login?next={next_url}")
    assert login_resp.status_code == 302
    parsed = urlparse(login_resp.headers["Location"])
    params = parse_qs(parsed.query)
    assert params["client_id"] == ["test-repl-id-4201"]
    assert params["code_challenge_method"] == ["S256"]
    state = params["state"][0]
    challenge = params["code_challenge"][0]
    nonce = params["nonce"][0]

    def fake_post(url, data=None, timeout=None):
        verifier = (data or {})["code_verifier"]
        expected_challenge = _b64url(hashlib.sha256(verifier.encode("ascii")).digest())
        assert expected_challenge == challenge
        id_token = sign_id_token(
            {
                "iss": "https://replit.test/oidc",
                "aud": "test-repl-id-4201",
                "sub": sub,
                "username": username,
                "nonce": nonce_override if nonce_override is not None else nonce,
                "exp": int(time.time()) + 300,
            },
            alg=alg,
        )
        if tamper_sig:
            parts = id_token.split(".")
            flipped = ("A" if parts[2][0] != "A" else "B") + parts[2][1:]
            id_token = f"{parts[0]}.{parts[1]}.{flipped}"
        return SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"id_token": id_token},
        )

    monkeypatch.setattr(operator_auth.http_requests, "post", fake_post)
    return client.get(f"/auth/replit/callback?code=auth-code-1&state={state}")


@pytest.mark.parametrize("alg", ["RS256", "PS256"])
def test_owner_oidc_login_enables_automatic_bridge_pairing(auth_env, monkeypatch, alg):
    app, sign_id_token = auth_env
    client = app.test_client()

    status_before = client.get("/api/operator-auth/status").get_json()
    assert status_before["authenticated"] is False
    assert status_before["replit_auth_available"] is True
    assert client.post(
        "/api/bridge-pairing",
        json={"device_uid": "20250619ac5c01"},
        headers={"Origin": "http://localhost"},
    ).status_code == 401

    cb = _complete_oidc_login(client, monkeypatch, sign_id_token, alg=alg, next_url="/?view=builder")
    assert cb.status_code == 302
    assert cb.headers["Location"] == "/?view=builder"

    status_after = client.get("/api/operator-auth/status").get_json()
    assert status_after["authenticated"] is True
    assert status_after["owner"] is True
    assert status_after["username"] == "sipanticinc"
    assert status_after["mode"] == "session"

    pair_ok = client.post(
        "/api/bridge-pairing",
        json={"device_uid": "20250619ac5c01"},
        headers={"Origin": "http://localhost"},
    )
    assert pair_ok.status_code == 200
    assert pair_ok.get_json()["device_uid"] == "20250619ac5c01"
    assert "test-report-secret-4201" not in pair_ok.text

    # Cross-origin and missing-origin cookie POSTs are rejected.
    assert client.post(
        "/api/bridge-pairing",
        json={"device_uid": "20250619ac5c01"},
        headers={"Origin": "https://evil.example"},
    ).status_code == 401
    assert client.post(
        "/api/bridge-pairing",
        json={"device_uid": "20250619ac5c01"},
    ).status_code == 401


def test_non_owner_replit_user_is_rejected(auth_env, monkeypatch):
    app, sign_id_token = auth_env
    client = app.test_client()

    cb = _complete_oidc_login(client, monkeypatch, sign_id_token, sub="99999999", username="otheruser")
    assert cb.status_code == 403
    assert client.get("/api/operator-auth/status").get_json()["authenticated"] is False
    assert client.post(
        "/api/bridge-pairing",
        json={"device_uid": "20250619ac5c01"},
        headers={"Origin": "http://localhost"},
    ).status_code == 401


def test_tampered_signature_bad_nonce_and_open_redirect_are_blocked(auth_env, monkeypatch):
    app, sign_id_token = auth_env
    client = app.test_client()

    assert _complete_oidc_login(client, monkeypatch, sign_id_token, tamper_sig=True).status_code == 401
    assert _complete_oidc_login(client, monkeypatch, sign_id_token, alg="PS256", tamper_sig=True).status_code == 401
    assert _complete_oidc_login(client, monkeypatch, sign_id_token, nonce_override="wrong-nonce").status_code == 401

    safe_redir = _complete_oidc_login(
        client, monkeypatch, sign_id_token, next_url="https://evil.example/phish"
    )
    assert safe_redir.status_code == 302
    assert safe_redir.headers["Location"] == "/"


def test_report_token_rotation_and_logout_invalidate_owner_session(auth_env, monkeypatch):
    app, sign_id_token = auth_env
    client = app.test_client()

    cb = _complete_oidc_login(client, monkeypatch, sign_id_token)
    assert cb.status_code == 302
    assert client.get("/api/operator-auth/status").get_json()["authenticated"] is True

    monkeypatch.setenv("REPORT_TOKEN", "rotated-secret-9999")
    assert client.get("/api/operator-auth/status").get_json()["authenticated"] is False

    cb2 = _complete_oidc_login(client, monkeypatch, sign_id_token)
    assert cb2.status_code == 302
    assert client.post("/auth/replit/logout", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.post("/auth/replit/logout", headers={"Origin": "http://localhost"}).status_code == 200
    assert client.get("/api/operator-auth/status").get_json()["authenticated"] is False
