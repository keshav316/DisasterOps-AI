import secrets
from datetime import timedelta

from argon2.exceptions import VerificationError
from fastapi import HTTPException
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import Settings
from ..models import (
    Account,
    CitizenEmail,
    EmailLink,
    RescueOrganization,
    RescueTeam,
    RescueTeamMember,
    new_id,
    now,
)
from . import mailer
from .auth import InvalidHashError, password_hasher, token_digest

LINK_LIFETIME = timedelta(minutes=30)
PER_EMAIL_LIMIT = 3  # in 15 minutes
GLOBAL_LIMIT = 40  # in an hour. Free email plans allow 100 to 300 a day.


def _send(db: Session, settings: Settings, email: str, purpose: str, **fields) -> None:
    if not mailer.provider(settings):
        raise HTTPException(503, "Email is not configured")
    current = now()
    db.execute(
        delete(EmailLink)
        .where(EmailLink.created_at < current - timedelta(days=1))
        .execution_options(synchronize_session=False)
    )
    count = select(func.count()).select_from(EmailLink)
    recent = db.scalar(
        count.where(
            EmailLink.email == email,
            EmailLink.created_at > current - timedelta(minutes=15),
        )
    )
    overall = db.scalar(
        count.where(EmailLink.created_at > current - timedelta(hours=1))
    )
    if recent >= PER_EMAIL_LIMIT or overall >= GLOBAL_LIMIT:
        raise HTTPException(429, "Too many emails requested. Try again later.")

    token = secrets.token_urlsafe(32)
    entry_id = new_id()
    db.add(
        EmailLink(
            id=entry_id,
            token_hash=token_digest(token),
            purpose=purpose,
            email=email,
            created_at=current,
            expires_at=current + LINK_LIFETIME,
            **fields,
        )
    )
    db.commit()

    # A fragment keeps the token out of request URLs and server logs.
    link = f"{settings.server_public_url}/live#t={token}"
    if purpose == "signup":
        subject = "Verify your email for DisasterOps"
        text = (
            f"Open this link on the phone whose location you want to share:\n\n{link}\n\n"
            "You will be asked for the password you chose at signup. You can then verify "
            "your email and choose whether to share live location.\n\n"
            "The link expires in 30 minutes. If you did not sign up, ignore this email."
        )
    elif purpose == "org_signup":
        subject = "Verify your Rescue Organization account for DisasterOps"
        text = (
            f"Open this link to verify your organization email and activate your HQ account:\n\n{link}\n\n"
            "You will be asked for the password you chose at signup.\n\n"
            "The link expires in 30 minutes. If you did not register, ignore this email."
        )
    elif purpose == "share":
        subject = "Your DisasterOps live location link"
        text = (
            f"Open this link on the phone whose location you want to share:\n\n{link}\n\n"
            "Nothing is shared until you tap Share and allow location access.\n\n"
            "The link expires in 30 minutes. If you did not request it, ignore this email."
        )
    else:
        subject = "You already have a DisasterOps account"
        text = (
            "Someone tried to sign up with this email, which already has an account. "
            f"Sign in at {settings.server_public_url}/ to use it.\n\n"
            "If this was not you, no action is needed."
        )
    try:
        mailer.send_email(settings, email, subject, text)
    except HTTPException:
        db.execute(delete(EmailLink).where(EmailLink.id == entry_id))
        db.commit()
        raise


def send_signup(
    db: Session, settings: Settings, email: str, hashed: str, phone: str | None
) -> None:
    if db.scalar(select(CitizenEmail.account_id).where(CitizenEmail.email == email)):
        # Same public response as a new signup, so accounts cannot be enumerated.
        _send(db, settings, email, "notice")
    else:
        _send(db, settings, email, "signup", password_hash=hashed, phone=phone)


def send_org_signup(
    db: Session,
    settings: Settings,
    email: str,
    hashed: str,
    username: str,
    org_name: str,
    org_type: str,
) -> None:
    if db.scalar(select(CitizenEmail.account_id).where(CitizenEmail.email == email)):
        _send(db, settings, email, "notice")
        return
    if db.scalar(select(Account.id).where(Account.username == username)):
        raise HTTPException(409, "Username is already taken")
    if db.scalar(
        select(RescueOrganization.id).where(RescueOrganization.name == org_name)
    ):
        raise HTTPException(409, "An organization with this name is already registered")
    _send(
        db,
        settings,
        email,
        "org_signup",
        password_hash=hashed,
        pending_username=username,
        pending_org_name=org_name,
        pending_org_type=org_type,
    )


def send_share(db: Session, settings: Settings, citizen: Account) -> None:
    verified = db.get(CitizenEmail, citizen.id)
    if not verified:
        raise HTTPException(
            409, "This account has no verified email. Sign up with an email first."
        )
    _send(db, settings, verified.email, "share", account_id=citizen.id)


def send_team_share(
    db: Session, settings: Settings, responder: Account, *, first_login_only: bool = False
) -> bool:
    team = db.scalar(
        select(RescueTeam)
        .join(RescueTeamMember, RescueTeamMember.team_id == RescueTeam.id)
        .where(
            RescueTeamMember.account_id == responder.id,
            RescueTeam.email.is_not(None),
        )
        .order_by(RescueTeam.created_at.asc())
    )
    if team is None or not team.email:
        if first_login_only:
            return False
        raise HTTPException(
            409, "No team email is configured for this rescue account."
        )
    if first_login_only and team.location_link_sent_at is not None:
        return False
    _send(db, settings, team.email, "share", account_id=responder.id)
    team.location_link_sent_at = now()
    db.commit()
    return True


def find_link(db: Session, token: str) -> EmailLink:
    link = db.scalar(
        select(EmailLink).where(
            EmailLink.token_hash == token_digest(token),
            EmailLink.purpose.in_(("signup", "share", "org_signup")),
            EmailLink.expires_at > now(),
            EmailLink.used_at.is_(None),
        )
    )
    if not link:
        raise HTTPException(404, "This link is invalid, expired or already used")
    return link


def accept_link(db: Session, link: EmailLink, password: str | None) -> str:
    """Consume a link and return its account ID. The caller commits."""
    link_id, email, purpose = link.id, link.email, link.purpose
    account_id, hashed, phone = link.account_id, link.password_hash, link.phone
    pending_username = link.pending_username
    pending_org_name = link.pending_org_name
    pending_org_type = link.pending_org_type
    if purpose in ("signup", "org_signup"):
        # Without this, anyone could sign up with someone else's email and their own
        # password, then watch that person's location after a single click.
        try:
            password_hasher.verify(hashed or "", password or "")
        except (VerificationError, InvalidHashError):
            raise HTTPException(
                403,
                "Wrong password. If you did not sign up yourself, close this page.",
            ) from None

    consumed = db.execute(
        update(EmailLink)
        .where(EmailLink.id == link_id, EmailLink.used_at.is_(None))
        .values(
            used_at=now(),
            password_hash=None,
            phone=None,
            pending_username=None,
            pending_org_name=None,
            pending_org_type=None,
        )
        .execution_options(synchronize_session=False)
    )
    if not consumed.rowcount:
        db.rollback()
        raise HTTPException(404, "This link is invalid, expired or already used")
    if purpose == "share":
        return account_id

    if purpose == "org_signup":
        account = Account(
            username=pending_username,
            password_hash=hashed,
            role="dispatcher",
        )
        try:
            db.add(account)
            db.flush()
            db.add(CitizenEmail(account_id=account.id, email=email))
            db.add(
                RescueOrganization(
                    name=pending_org_name,
                    org_type=pending_org_type or "NGO",
                    owner_account_id=account.id,
                )
            )
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(
                409, "This email, username, or organization is already registered."
            ) from None
    else:
        account = Account(
            username="c_" + secrets.token_hex(16),  # internal key, never displayed
            password_hash=hashed,
            phone=phone,
            role="citizen",
        )
        try:
            db.add(account)
            db.flush()
            db.add(CitizenEmail(account_id=account.id, email=email))
            db.flush()
        except IntegrityError:
            db.rollback()
            raise HTTPException(409, "This email is already verified. Sign in.") from None
    # Other pending signups for this address can no longer be completed.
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
    return account.id
