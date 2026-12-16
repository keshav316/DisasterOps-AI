import logging
import secrets
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import APIRouter, Cookie, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..db import DB
from ..models import Account, CitizenEmail, EmailLink, now
from ..services import google
from ..services.auth import COOKIE, password_hasher, start_session

router = APIRouter(prefix="/auth/google", tags=["authentication"])
logger = logging.getLogger("uvicorn.error")

FLOW_COOKIE = "disasterops_google_flow"
FLOW_PATH = "/api/v1/auth/google"


def _back(reason: str) -> RedirectResponse:
    response = RedirectResponse(f"/#google={reason}", status_code=303)
    response.delete_cookie(FLOW_COOKIE, path=FLOW_PATH)
    return response


@router.get("/start", include_in_schema=False)
def start(request: Request):
    settings = request.app.state.settings
    if not google.configured(settings):
        return _back("disabled")
    # The flow cookie and Google's redirect must use the configured address,
    # for example localhost rather than 127.0.0.1.
    configured = urlsplit(settings.server_public_url)
    if (request.url.scheme, request.url.netloc) != (configured.scheme, configured.netloc):
        return RedirectResponse(settings.server_public_url + FLOW_PATH + "/start", 303)
    url, flow = google.start(settings)
    response = RedirectResponse(url, status_code=303)
    response.set_cookie(
        FLOW_COOKIE,
        flow,
        max_age=600,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",  # sent on Google's top-level redirect back to us
        path=FLOW_PATH,
    )
    return response


@router.get("/callback", include_in_schema=False)
def callback(
    request: Request,
    db: DB,
    code: Annotated[str, Query(max_length=2048)] = "",
    state: Annotated[str, Query(max_length=128)] = "",
    error: Annotated[str, Query(max_length=64)] = "",
    flow: Annotated[str, Cookie(alias=FLOW_COOKIE, max_length=256)] = "",
):
    settings = request.app.state.settings
    if error:
        return _back("cancelled")
    if not google.configured(settings) or not (code and state and flow):
        return _back("failed")
    try:
        email = google.finish(settings, code, state, flow)
    except google.GoogleSignInError as failure:
        logger.error("google_signin_failed reason=%s", failure)
        return _back("failed")

    account = db.scalar(
        select(Account).join(CitizenEmail).where(CitizenEmail.email == email)
    )
    if account is None:
        account = Account(
            username="c_" + secrets.token_hex(16),  # internal key, never displayed
            # No password: this account signs in with Google until one is set.
            password_hash=password_hasher.hash(secrets.token_urlsafe(32)),
            role="citizen",
        )
        try:
            db.add(account)
            db.flush()
            db.add(CitizenEmail(account_id=account.id, email=email))
            db.execute(
                update(EmailLink)
                .where(
                    EmailLink.email == email,
                    EmailLink.purpose == "signup",
                    EmailLink.used_at.is_(None),
                )
                .values(used_at=now(), password_hash=None, phone=None)
                .execution_options(synchronize_session=False)
            )
            db.commit()
        except IntegrityError:
            db.rollback()  # the same email was registered at the same moment
            account = db.scalar(
                select(Account).join(CitizenEmail).where(CitizenEmail.email == email)
            )
    if account is None:
        return _back("failed")
    if account.role != "citizen":
        # Staff and organization accounts keep their password sign-in.
        return _back("staff")

    token = start_session(db, account, settings.session_seconds)
    response = RedirectResponse("/", status_code=303)
    response.delete_cookie(FLOW_COOKIE, path=FLOW_PATH)
    response.set_cookie(
        COOKIE,
        token,
        max_age=settings.session_seconds,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="strict",
        path="/",
    )
    return response
