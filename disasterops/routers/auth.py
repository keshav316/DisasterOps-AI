from fastapi import APIRouter, HTTPException, Request, Response
from sqlalchemy import delete, select

from ..db import DB
from ..models import (
    Account,
    CitizenEmail,
    CitizenSafety,
    LoginSession,
    RescueOrganization,
)
from ..schemas import Login, OrgRegister, Register
from ..services.auth import (
    COOKIE,
    CurrentAccount,
    authenticate,
    password_hasher,
    token_digest,
)
from ..services.links import send_org_signup, send_signup, send_team_share

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/register", status_code=202)
def register(data: Register, request: Request, db: DB):
    # Hash before any lookup so known and unknown emails take the same path.
    hashed = password_hasher.hash(data.password)
    send_signup(db, request.app.state.settings, data.email, hashed, data.phone)
    return {"status": "check_email"}


@router.post("/register-rescue", status_code=202)
def register_rescue_organization(data: OrgRegister, request: Request, db: DB):
    hashed = password_hasher.hash(data.password)
    send_org_signup(
        db,
        request.app.state.settings,
        data.email,
        hashed,
        data.username,
        data.organization_name,
        data.org_type,
    )
    return {"status": "check_email"}


@router.post("/login", status_code=204)
def login(data: Login, request: Request, db: DB, response: Response):
    config = request.app.state.settings
    query = select(Account)
    if data.email:
        query = query.join(CitizenEmail).where(CitizenEmail.email == data.email)
    else:
        query = query.where(Account.username == data.username)
    account = db.scalar(query)
    token = authenticate(db, account, data.password, config.session_seconds)
    if account and account.role == "responder":
        try:
            send_team_share(db, config, account, first_login_only=True)
        except HTTPException:
            # Never block emergency responder sign-in if email service is unavailable.
            pass
    response.set_cookie(
        COOKIE,
        token,
        max_age=config.session_seconds,
        httponly=True,
        secure=config.secure_cookies,
        samesite="strict",
        path="/",
    )


@router.get("/me")
def me(account: CurrentAccount, db: DB):
    checkin = db.get(CitizenSafety, account.id) if account.role == "citizen" else None
    verified = db.get(CitizenEmail, account.id)
    org = (
        db.scalar(
            select(RescueOrganization).where(
                RescueOrganization.owner_account_id == account.id
            )
        )
        if account.role == "dispatcher"
        else None
    )
    return {
        # The username of an email citizen account is an internal key.
        "username": None if (verified and account.role == "citizen") else account.username,
        "email": verified.email if verified else None,
        "role": account.role,
        "organization": (
            {"id": org.id, "name": org.name, "org_type": org.org_type} if org else None
        ),
        "safety_status": checkin.status if checkin else None,
        "safety_updated_at": checkin.updated_at if checkin else None,
    }


@router.post("/logout", status_code=204)
def logout(request: Request, db: DB, response: Response):
    token = request.cookies.get(COOKIE, "")
    if 0 < len(token) <= 64:
        db.execute(
            delete(LoginSession).where(LoginSession.token_hash == token_digest(token))
        )
        db.commit()
    response.delete_cookie(
        COOKIE,
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="strict",
        path="/",
    )
