"""Owner browser authentication via Replit OIDC (PKCE) for server/app.py.

Lets the sole Repl owner authenticate once in the browser so IDE hardware
controls, Build Approval, and bridge pairing run automatically without pasting
REPORT_TOKEN, while keeping public deployments fail-closed for all other
visitors and preserving Bearer REPORT_TOKEN auth for scripts and tools.
"""

import base64
import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
from urllib.parse import urlencode, urlparse

import jwt
import requests as http_requests
from flask import current_app, jsonify, redirect, request, session, url_for

OPERATOR_SESSION_SECONDS = 30 * 24 * 60 * 60
OIDC_STATE_TTL_SECONDS = 600
_DISCOVERY_TTL_SECONDS = 3600

_OIDC_SESSION_KEY = "_operator_oidc"
_AUTH_SESSION_KEY = "_operator_auth"

_discovery_lock = threading.Lock()
_discovery_cache = {}
_jwk_clients = {}

logger = logging.getLogger(__name__)


def _issuer_url():
    return os.environ.get("ISSUER_URL", "https://replit.com/oidc").strip().rstrip("/")


def _client_id():
    return os.environ.get("REPL_ID", "").strip()


def _report_token():
    return os.environ.get("REPORT_TOKEN", "").strip()


def _authority_digest():
    token = _report_token()
    return hashlib.sha256(token.encode("utf-8")).hexdigest() if token else ""


def _allowed_owner_ids():
    raw = os.environ.get("IDE_OWNER_USER_IDS", "").strip()
    ids = {part.strip() for part in raw.split(",") if part.strip()}
    repl_owner_id = os.environ.get("REPL_OWNER_ID", "").strip()
    if repl_owner_id:
        ids.add(repl_owner_id)
    return ids


def _allowed_owner_usernames():
    raw = os.environ.get("IDE_OWNER_USERNAMES", "").strip()
    names = {part.strip().lower() for part in raw.split(",") if part.strip()}
    repl_owner = os.environ.get("REPL_OWNER", "").strip()
    if repl_owner:
        names.add(repl_owner.lower())
    return names


def _is_authorized_owner(claims):
    """Fail-closed owner match: prefer numeric sub/REPL_OWNER_ID, then username."""
    if not isinstance(claims, dict):
        return False
    allowed_ids = _allowed_owner_ids()
    allowed_names = _allowed_owner_usernames()
    if not allowed_ids and not allowed_names:
        return False

    sub = str(claims.get("sub") or "").strip()
    if allowed_ids:
        return bool(sub) and sub in allowed_ids

    username = str(
        claims.get("username") or claims.get("preferred_username") or ""
    ).strip().lower()
    return bool(username) and username in allowed_names


def _replit_auth_available():
    return bool(_client_id()) and bool(_allowed_owner_ids() or _allowed_owner_usernames())


def _safe_next_url(raw_next):
    if not isinstance(raw_next, str):
        return "/"
    candidate = raw_next.strip()
    if not candidate.startswith("/") or candidate.startswith("//"):
        return "/"
    parsed = urlparse(candidate)
    if parsed.scheme or parsed.netloc:
        return "/"
    return candidate


def _same_origin_request():
    """Guard cookie-authenticated state-changing requests against CSRF."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    expected_host = (request.host or "").lower()
    origin = (request.headers.get("Origin") or "").strip()
    if origin:
        parsed = urlparse(origin)
        return bool(parsed.netloc) and parsed.netloc.lower() == expected_host
    referer = (request.headers.get("Referer") or "").strip()
    if referer:
        parsed = urlparse(referer)
        return bool(parsed.netloc) and parsed.netloc.lower() == expected_host
    sec_fetch_site = (request.headers.get("Sec-Fetch-Site") or "").strip().lower()
    if sec_fetch_site == "same-origin":
        return True
    return False


def _get_oidc_discovery(issuer):
    now = time.time()
    with _discovery_lock:
        cached = _discovery_cache.get(issuer)
        if cached and now - cached["fetched_at"] < _DISCOVERY_TTL_SECONDS:
            return cached["doc"]

    url = f"{issuer}/.well-known/openid-configuration"
    resp = http_requests.get(url, timeout=10)
    resp.raise_for_status()
    doc = resp.json()
    if not isinstance(doc, dict) or not doc.get("authorization_endpoint") or not doc.get("token_endpoint") or not doc.get("jwks_uri"):
        raise ValueError("Incomplete OIDC discovery document")

    with _discovery_lock:
        _discovery_cache[issuer] = {"fetched_at": now, "doc": doc}
    return doc


def _get_jwk_client(jwks_uri):
    with _discovery_lock:
        client = _jwk_clients.get(jwks_uri)
        if client is None:
            client = jwt.PyJWKClient(jwks_uri)
            _jwk_clients[jwks_uri] = client
        return client


_jwks_cache = {}
_RSA_SHA256_DER_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def _b64url_decode(segment):
    padded = segment + "=" * (-len(segment) % 4)
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def _mgf1_sha256(seed, mask_len):
    out = bytearray()
    counter = 0
    while len(out) < mask_len:
        out.extend(hashlib.sha256(seed + counter.to_bytes(4, "big")).digest())
        counter += 1
    return bytes(out[:mask_len])


def _verify_rsa_signature(alg, signing_input, signature, n_int, e_int):
    k = (n_int.bit_length() + 7) // 8
    if len(signature) != k:
        return False
    sig_int = int.from_bytes(signature, "big")
    if sig_int >= n_int:
        return False
    em = pow(sig_int, e_int, n_int).to_bytes(k, "big")
    digest = hashlib.sha256(signing_input).digest()

    if alg == "RS256":
        t_bytes = _RSA_SHA256_DER_PREFIX + digest
        ps_len = k - len(t_bytes) - 3
        if ps_len < 8:
            return False
        expected = b"\x00\x01" + (b"\xff" * ps_len) + b"\x00" + t_bytes
        return hmac.compare_digest(em, expected)

    if alg == "PS256":
        em_bits = n_int.bit_length() - 1
        em_len = (em_bits + 7) // 8
        h_len = 32
        s_len = 32
        if em_len < h_len + s_len + 2 or len(em) != em_len:
            return False
        if em[-1] != 0xBC:
            return False
        masked_db = em[: em_len - h_len - 1]
        h_val = em[em_len - h_len - 1 : -1]
        top_unused = 8 * em_len - em_bits
        if top_unused and (masked_db[0] & (0xFF << (8 - top_unused))):
            return False
        db_mask = _mgf1_sha256(h_val, len(masked_db))
        db = bytearray(a ^ b for a, b in zip(masked_db, db_mask))
        if top_unused:
            db[0] &= 0xFF >> top_unused
        zero_len = em_len - h_len - s_len - 2
        if any(b != 0 for b in db[:zero_len]) or db[zero_len] != 0x01:
            return False
        salt = bytes(db[-s_len:])
        m_prime = (b"\x00" * 8) + digest + salt
        return hmac.compare_digest(h_val, hashlib.sha256(m_prime).digest())

    return False


def _get_jwks(jwks_uri, force_refresh=False):
    now = time.time()
    with _discovery_lock:
        cached = _jwks_cache.get(jwks_uri)
        if not force_refresh and cached and now - cached["fetched_at"] < _DISCOVERY_TTL_SECONDS:
            return cached["keys"]
    resp = http_requests.get(jwks_uri, timeout=10)
    resp.raise_for_status()
    keys = resp.json().get("keys", [])
    if not isinstance(keys, list):
        raise ValueError("Invalid JWKS response")
    with _discovery_lock:
        _jwks_cache[jwks_uri] = {"fetched_at": now, "keys": keys}
    return keys


def _verify_id_token_pure_python(id_token, discovery, client_id, expected_nonce, allowed_algs):
    parts = id_token.split(".")
    if len(parts) != 3:
        raise jwt.InvalidTokenError("Malformed JWT")
    header = json.loads(_b64url_decode(parts[0]).decode("utf-8"))
    claims = json.loads(_b64url_decode(parts[1]).decode("utf-8"))
    signature = _b64url_decode(parts[2])
    alg = header.get("alg")
    if alg not in allowed_algs or alg not in ("RS256", "PS256"):
        raise jwt.InvalidTokenError(f"Unsupported OIDC signing algorithm: {alg}")

    kid = header.get("kid")
    jwks_uri = discovery["jwks_uri"]
    keys = _get_jwks(jwks_uri)
    matching = [k for k in keys if k.get("kty") == "RSA" and (not kid or k.get("kid") == kid)]
    if not matching:
        keys = _get_jwks(jwks_uri, force_refresh=True)
        matching = [k for k in keys if k.get("kty") == "RSA" and (not kid or k.get("kid") == kid)]
    if not matching:
        raise jwt.InvalidTokenError("No matching JWK found for ID token")

    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    verified = False
    for key in matching:
        n_b64, e_b64 = key.get("n"), key.get("e")
        if not isinstance(n_b64, str) or not isinstance(e_b64, str):
            continue
        n_int = int.from_bytes(_b64url_decode(n_b64), "big")
        e_int = int.from_bytes(_b64url_decode(e_b64), "big")
        if _verify_rsa_signature(alg, signing_input, signature, n_int, e_int):
            verified = True
            break
    if not verified:
        raise jwt.InvalidSignatureError("ID token signature verification failed")

    now = time.time()
    exp = claims.get("exp")
    if not isinstance(exp, (int, float)) or exp <= now - 30:
        raise jwt.ExpiredSignatureError("ID token expired")
    nbf = claims.get("nbf")
    if nbf is not None and (not isinstance(nbf, (int, float)) or nbf > now + 30):
        raise jwt.ImmatureSignatureError("ID token not yet valid")
    issuer = discovery.get("issuer") or _issuer_url()
    if claims.get("iss") != issuer:
        raise jwt.InvalidIssuerError("OIDC issuer mismatch")
    aud = claims.get("aud")
    aud_ok = (aud == client_id) if isinstance(aud, str) else (isinstance(aud, list) and client_id in aud)
    if not aud_ok:
        raise jwt.InvalidAudienceError("OIDC audience mismatch")
    if not claims.get("sub"):
        raise jwt.MissingRequiredClaimError("sub")
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(token_nonce, expected_nonce):
        raise jwt.InvalidTokenError("OIDC nonce mismatch")
    return claims


def _verify_id_token(id_token, discovery, client_id, expected_nonce):
    jwks_uri = discovery["jwks_uri"]
    issuer = discovery.get("issuer") or _issuer_url()
    supported = discovery.get("id_token_signing_alg_values_supported")
    algs = [
        a for a in (supported or ["RS256", "PS256", "ES256"])
        if a in ("RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512")
    ]
    if not algs:
        algs = ["RS256", "PS256"]

    if not getattr(jwt.algorithms, "has_crypto", False):
        return _verify_id_token_pure_python(id_token, discovery, client_id, expected_nonce, algs)

    signing_key = _get_jwk_client(jwks_uri).get_signing_key_from_jwt(id_token)
    claims = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=algs,
        audience=client_id,
        issuer=issuer,
        options={"require": ["exp", "iss", "aud", "sub"]},
    )
    token_nonce = claims.get("nonce")
    if not isinstance(token_nonce, str) or not hmac.compare_digest(token_nonce, expected_nonce):
        raise jwt.InvalidTokenError("OIDC nonce mismatch")
    return claims


def current_operator():
    """Return validated owner session record or None (fail-closed)."""
    record = session.get(_AUTH_SESSION_KEY)
    if not isinstance(record, dict):
        return None
    exp = record.get("exp")
    if not isinstance(exp, (int, float)) or exp <= time.time():
        session.pop(_AUTH_SESSION_KEY, None)
        return None
    expected_authority = _authority_digest()
    stored_authority = record.get("authority")
    if not isinstance(stored_authority, str) or not hmac.compare_digest(stored_authority, expected_authority):
        session.pop(_AUTH_SESSION_KEY, None)
        return None
    if not _is_authorized_owner(record):
        session.pop(_AUTH_SESSION_KEY, None)
        return None
    return record


def is_authorized():
    """Return True when the current request carries a valid same-origin owner session."""
    if not _same_origin_request():
        return False
    return current_operator() is not None


def _pkce_challenge(verifier):
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def register(app):
    """Register Replit OIDC owner sign-in and status endpoints on the Flask app."""

    @app.get("/api/operator-auth/status")
    def operator_auth_status():
        report_token = _report_token()
        operator = current_operator()
        bearer = request.headers.get("Authorization", "")
        bearer_ok = bool(report_token) and hmac.compare_digest(bearer, f"Bearer {report_token}")
        if operator:
            mode = "session"
            authenticated = True
        elif bearer_ok:
            mode = "token"
            authenticated = True
        elif not report_token:
            mode = "dev"
            authenticated = True
        else:
            mode = "unauthenticated"
            authenticated = False
        response = jsonify(
            authenticated=authenticated,
            owner=bool(operator),
            username=(operator.get("username") if operator else None),
            mode=mode,
            replit_auth_available=_replit_auth_available(),
            report_token_configured=bool(report_token),
        )
        response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/auth/replit/login")
    def operator_auth_replit_login():
        if not _replit_auth_available():
            return jsonify(
                ok=False,
                error="Replit sign-in is not available in this environment.",
            ), 503
        issuer = _issuer_url()
        client_id = _client_id()
        try:
            discovery = _get_oidc_discovery(issuer)
        except Exception as exc:
            logger.warning("OIDC discovery failed: %s", exc)
            return jsonify(
                ok=False,
                error="Could not reach Replit authentication service. Try again shortly.",
            ), 503

        state = secrets.token_urlsafe(32)
        nonce = secrets.token_urlsafe(32)
        verifier = secrets.token_urlsafe(48)
        safe_next = _safe_next_url(request.args.get("next", "/"))

        session[_OIDC_SESSION_KEY] = {
            "state": state,
            "nonce": nonce,
            "verifier": verifier,
            "next": safe_next,
            "ts": time.time(),
        }

        redirect_uri = url_for("operator_auth_replit_callback", _external=True)
        params = {
            "client_id": client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid profile email",
            "state": state,
            "nonce": nonce,
            "code_challenge": _pkce_challenge(verifier),
            "code_challenge_method": "S256",
        }
        if request.args.get("force") == "1":
            params["prompt"] = "login consent"
        return redirect(f"{discovery['authorization_endpoint']}?{urlencode(params)}")

    @app.get("/auth/replit/callback")
    def operator_auth_replit_callback():
        pending = session.pop(_OIDC_SESSION_KEY, None)
        if not isinstance(pending, dict):
            return jsonify(ok=False, error="Sign-in session expired. Start sign-in again."), 400
        if time.time() - float(pending.get("ts", 0)) > OIDC_STATE_TTL_SECONDS:
            return jsonify(ok=False, error="Sign-in request expired. Start sign-in again."), 400

        if request.args.get("error"):
            return jsonify(
                ok=False,
                error="Replit sign-in was cancelled or denied.",
            ), 403

        state = request.args.get("state", "")
        code = request.args.get("code", "")
        if not code or not state or not hmac.compare_digest(state, str(pending.get("state", ""))):
            return jsonify(ok=False, error="Invalid sign-in state. Start sign-in again."), 400

        issuer = _issuer_url()
        client_id = _client_id()
        if not client_id:
            return jsonify(ok=False, error="Replit sign-in is not configured."), 503

        try:
            discovery = _get_oidc_discovery(issuer)
            redirect_uri = url_for("operator_auth_replit_callback", _external=True)
            token_resp = http_requests.post(
                discovery["token_endpoint"],
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": redirect_uri,
                    "client_id": client_id,
                    "code_verifier": pending["verifier"],
                },
                timeout=15,
            )
            token_resp.raise_for_status()
            token_data = token_resp.json()
            id_token = token_data.get("id_token")
            if not isinstance(id_token, str) or not id_token:
                raise ValueError("Missing id_token in OIDC response")
            claims = _verify_id_token(id_token, discovery, client_id, pending["nonce"])
        except Exception as exc:
            logger.warning("Replit OIDC callback verification failed: %s", exc)
            return jsonify(ok=False, error="Could not verify Replit sign-in. Try again."), 401

        if not _is_authorized_owner(claims):
            session.pop(_AUTH_SESSION_KEY, None)
            return jsonify(
                ok=False,
                error="This Replit account is not authorized as the owner of this IDE.",
            ), 403

        username = str(
            claims.get("username")
            or claims.get("preferred_username")
            or claims.get("name")
            or claims.get("sub")
        )
        session.permanent = True
        session[_AUTH_SESSION_KEY] = {
            "sub": str(claims.get("sub", "")),
            "username": username,
            "authority": _authority_digest(),
            "exp": time.time() + OPERATOR_SESSION_SECONDS,
        }
        return redirect(_safe_next_url(pending.get("next", "/")))

    @app.post("/auth/replit/logout")
    def operator_auth_replit_logout():
        if not _same_origin_request():
            return jsonify(ok=False, error="Cross-origin logout rejected."), 403
        session.pop(_AUTH_SESSION_KEY, None)
        session.pop(_OIDC_SESSION_KEY, None)
        response = jsonify(ok=True)
        response.headers["Cache-Control"] = "no-store"
        return response
