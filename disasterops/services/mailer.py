import logging
import re

import httpx
from fastapi import HTTPException

from ..config import Settings

BREVO_URL = "https://api.brevo.com/v3/smtp/email"
RESEND_URL = "https://api.resend.com/emails"
SENDER_NAME = "DisasterOps"
logger = logging.getLogger("uvicorn.error")


def _secret(value) -> str:
    return value.get_secret_value() if value else ""


def provider(settings: Settings) -> str | None:
    """Brevo when configured, otherwise Resend, otherwise none."""
    if _secret(settings.brevo_api_key) and settings.brevo_email_from:
        return "brevo"
    if _secret(settings.resend_api_key):
        return "resend"
    return None


def _post(url: str, headers: dict, body: dict) -> httpx.Response:
    try:
        with httpx.Client(timeout=10, trust_env=False) as client:
            # Both providers reject requests without a User-Agent.
            return client.post(url, headers=headers | {"User-Agent": "email-client/1.0"}, json=body)
    except httpx.HTTPError as error:
        logger.error("email_unreachable %s", type(error).__name__)
        raise HTTPException(502, "The email service could not be reached") from None


def _error_code(response: httpx.Response) -> str:
    # Provider messages can echo addresses, so log only Brevo's short error code.
    try:
        code = response.json().get("code", "")
    except ValueError:
        return ""
    return code if isinstance(code, str) and code.replace("_", "").isalnum() else ""


def _reason(response: httpx.Response) -> str:
    """Brevo's explanation with any email address masked, for the server log only."""
    try:
        message = response.json().get("message", "")
    except ValueError:
        return ""
    if not isinstance(message, str):
        return ""
    return re.sub(r"[^\s@<>\"']+@[^\s@<>\"']+", "<email>", message)[:300]


def send_email(settings: Settings, to: str, subject: str, text: str) -> None:
    name = provider(settings)
    if name == "brevo":
        response = _post(
            BREVO_URL,
            {"api-key": _secret(settings.brevo_api_key), "accept": "application/json"},
            {
                "sender": {"name": SENDER_NAME, "email": settings.brevo_email_from},
                "to": [{"email": to}],
                "subject": subject,
                "textContent": text,
            },
        )
    elif name == "resend":
        response = _post(
            RESEND_URL,
            {"Authorization": f"Bearer {_secret(settings.resend_api_key)}"},
            {"from": settings.resend_from, "to": [to], "subject": subject, "text": text},
        )
    else:
        raise HTTPException(503, "Email is not configured")
    if response.is_success:
        return

    logger.error(
        "email_rejected provider=%s status=%s code=%s reason=%r",
        name,
        response.status_code,
        _error_code(response) if name == "brevo" else "",
        _reason(response) if name == "brevo" else "",
    )
    if name == "brevo" and response.status_code == 401:
        raise HTTPException(
            502,
            "Brevo rejected the API key. Check BREVO_API_KEY, and in Brevo under "
            "Security > Authorised IPs allow this computer's IP address.",
        )
    if name == "brevo" and response.status_code == 403:
        raise HTTPException(
            502,
            "Brevo refused to send. New Brevo accounts must be activated for "
            "transactional email first; the server log shows Brevo's reason.",
        )
    if name == "brevo" and response.status_code == 400:
        raise HTTPException(
            502,
            "Brevo refused this message. Check that BREVO_EMAIL_FROM is a verified "
            "sender in Brevo under Senders, Domains & Dedicated IPs.",
        )
    if name == "resend" and response.status_code == 403:
        raise HTTPException(
            502,
            "The email service refused this message. Until a sender domain is verified, "
            "Resend only delivers to the Resend account owner's email.",
        )
    if response.status_code == 429:
        raise HTTPException(502, "The email service's daily limit was reached. Try later.")
    raise HTTPException(502, "The email service could not send the message")
