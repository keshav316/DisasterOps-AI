"""Sign in with Google: OpenID Connect authorization code flow with PKCE."""

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time
from urllib.parse import urlencode

import httpx
from pydantic import TypeAdapter, ValidationError

from ..config import Settings
from ..schemas import Email

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
ISSUERS = {"https://accounts.google.com", "accounts.google.com"}
CALLBACK_PATH = "/api/v1/auth/google/callback"
logger = logging.getLogger("uvicorn.error")
email_adapter = TypeAdapter(Email)


class GoogleSignInError(Exception):
    """Sign-in failed. The message is a short reason for the server log only."""


def configured(settings: Settings) -> bool:
    secret = settings.google_client_secret
    return bool(settings.google_client_id and secret and secret.get_secret_value())


def redirect_uri(settings: Settings) -> str:
    return settings.server_public_url + CALLBACK_PATH


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def start(settings: Settings) -> tuple[str, str]:
    """Return Google's sign-in URL and the value to keep in the flow cookie."""
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = _b64url(hashlib.sha256(verifier.encode()).digest())
    query = urlencode(
        {
            "client_id": settings.google_client_id,
            "redirect_uri": redirect_uri(settings),
            "response_type": "code",
            "scope": "openid email",
            "state": state,
            "nonce": nonce,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return f"{AUTH_URL}?{query}", f"{state}.{nonce}.{verifier}"


def _claims(id_token: str) -> dict:
    try:
        payload = id_token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (IndexError, ValueError):
        raise GoogleSignInError("malformed_id_token") from None


def finish(settings: Settings, code: str, state: str, flow_cookie: str) -> str:
    """Check the callback and return the Google-verified email address."""
    parts = flow_cookie.split(".")
    if len(parts) != 3 or not hmac.compare_digest(parts[0], state):
        raise GoogleSignInError("state_mismatch")
    _, nonce, verifier = parts
    try:
        with httpx.Client(timeout=10, trust_env=False) as client:
            response = client.post(
                TOKEN_URL,
                headers={"User-Agent": "oauth-client/1.0"},
                data={
                    "code": code,
                    "client_id": settings.google_client_id,
                    "client_secret": settings.google_client_secret.get_secret_value(),
                    "redirect_uri": redirect_uri(settings),
                    "grant_type": "authorization_code",
                    "code_verifier": verifier,
                },
            )
    except httpx.HTTPError as error:
        raise GoogleSignInError("token_unreachable_" + type(error).__name__) from None
    if not response.is_success:
        try:
            reason = str(response.json().get("error", ""))[:40]
        except ValueError:
            reason = ""
        raise GoogleSignInError(f"token_rejected_{response.status_code}_{reason}")
    try:
        id_token = response.json()["id_token"]
    except (ValueError, KeyError, TypeError):
        raise GoogleSignInError("no_id_token") from None

    # The token came straight from Google over TLS, so its claims can be trusted
    # without checking the signature (OpenID Connect Core 1.0, section 3.1.3.7).
    claims = _claims(id_token)
    audience = claims.get("aud")
    audiences = audience if isinstance(audience, list) else [audience]
    if claims.get("iss") not in ISSUERS:
        raise GoogleSignInError("wrong_issuer")
    if settings.google_client_id not in audiences:
        raise GoogleSignInError("wrong_audience")
    if not isinstance(claims.get("exp"), (int, float)) or claims["exp"] < time.time():
        raise GoogleSignInError("expired")
    if not isinstance(claims.get("nonce"), str) or not hmac.compare_digest(
        claims["nonce"], nonce
    ):
        raise GoogleSignInError("nonce_mismatch")
    if claims.get("email_verified") is not True:
        raise GoogleSignInError("email_not_verified")
    try:
        return email_adapter.validate_python(claims.get("email"))
    except ValidationError:
        raise GoogleSignInError("unusable_email") from None
