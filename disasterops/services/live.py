import math
import secrets
from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from ..models import (
    CitizenEmail,
    LiveShare,
    RescueAssignment,
    RescueTeam,
    RescueTeamMember,
    SOSReport,
    now,
)
from ..schemas import Position
from .auth import token_digest

SHARE_LIFETIME = timedelta(hours=8)
STALE_SECONDS = 45


def purge_expired(db: Session) -> None:
    db.execute(
        delete(LiveShare)
        .where(LiveShare.expires_at <= now())
        .execution_options(synchronize_session=False)
    )


def start_share(db: Session, account_id: str) -> str:
    """Replace any earlier share for the account. The caller commits."""
    purge_expired(db)
    db.execute(
        delete(LiveShare)
        .where(LiveShare.account_id == account_id)
        .execution_options(synchronize_session=False)
    )
    token = secrets.token_urlsafe(32)
    db.add(
        LiveShare(
            account_id=account_id,
            token_hash=token_digest(token),
            expires_at=now() + SHARE_LIFETIME,
        )
    )
    return token


def share_active(db: Session, token: str) -> bool:
    return bool(
        db.scalar(
            select(LiveShare.account_id).where(
                LiveShare.token_hash == token_digest(token),
                LiveShare.expires_at > now(),
            )
        )
    )


def save_position(db: Session, token: str, position: Position) -> bool:
    result = db.execute(
        update(LiveShare)
        .where(
            LiveShare.token_hash == token_digest(token),
            LiveShare.expires_at > now(),
        )
        .values(updated_at=now(), **position.model_dump())
        .execution_options(synchronize_session=False)
    )
    db.commit()
    return bool(result.rowcount)


def live_view(share: LiveShare | None) -> dict:
    if share is None:
        return {"status": "OFF"}
    if share.updated_at is None:
        return {"status": "WAITING"}
    current = now()
    updated = share.updated_at
    if updated.tzinfo is None:  # SQLite drops the timezone
        updated = updated.replace(tzinfo=current.tzinfo)
    age = max(0, int((current - updated).total_seconds()))
    return {
        "status": "STALE" if age > STALE_SECONDS else "LIVE",
        "latitude": share.latitude,
        "longitude": share.longitude,
        "accuracy_meters": share.accuracy_meters,
        "age_seconds": age,
    }


def citizen_live(db: Session, account_id: str) -> dict:
    return live_view(
        db.scalar(
            select(LiveShare).where(
                LiveShare.account_id == account_id, LiveShare.expires_at > now()
            )
        )
    )


def all_live(db: Session) -> list[dict]:
    purge_expired(db)
    db.commit()
    rows = db.execute(
        select(LiveShare, CitizenEmail.email)
        .join(CitizenEmail, CitizenEmail.account_id == LiveShare.account_id)
        .order_by(CitizenEmail.email)
    )
    return [
        {"id": share.account_id, "email": email} | live_view(share)
        for share, email in rows
    ]


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Haversine great-circle distance in kilometers, rounded to 2 decimal places."""
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return round(2 * r * math.asin(math.sqrt(a)), 2)


def _latest_share_for_accounts(db: Session, account_ids: list[str]) -> LiveShare | None:
    if not account_ids:
        return None
    return db.scalar(
        select(LiveShare)
        .where(
            LiveShare.account_id.in_(account_ids),
            LiveShare.expires_at > now(),
        )
        .order_by(LiveShare.updated_at.desc().nullslast())
        .limit(1)
    )


def team_live_locations(db: Session, *, account_id: str | None = None) -> list[dict]:
    purge_expired(db)
    db.commit()
    query = select(RescueTeam).order_by(RescueTeam.name)
    if account_id is not None:
        query = query.join(
            RescueTeamMember, RescueTeamMember.team_id == RescueTeam.id
        ).where(RescueTeamMember.account_id == account_id)
    teams = db.scalars(query).all()
    if not teams:
        return []

    team_ids = [t.id for t in teams]
    member_rows = db.execute(
        select(RescueTeamMember.team_id, RescueTeamMember.account_id).where(
            RescueTeamMember.team_id.in_(team_ids)
        )
    ).all()
    members_by_team: dict[str, list[str]] = {tid: [] for tid in team_ids}
    all_member_ids: set[str] = set()
    for tid, aid in member_rows:
        members_by_team[tid].append(aid)
        all_member_ids.add(aid)

    shares_by_acc: dict[str, LiveShare] = {}
    if all_member_ids:
        shares = db.scalars(
            select(LiveShare).where(
                LiveShare.account_id.in_(all_member_ids),
                LiveShare.expires_at > now(),
            )
        ).all()
        shares_by_acc = {s.account_id: s for s in shares}

    results = []
    for team in teams:
        team_shares = [
            shares_by_acc[aid]
            for aid in members_by_team.get(team.id, [])
            if aid in shares_by_acc
        ]
        share = max(
            team_shares,
            key=lambda s: (s.updated_at is not None, s.updated_at or s.expires_at),
            default=None,
        )
        results.append(
            {
                "team_id": team.id,
                "team_name": team.name,
                "unit_type": team.unit_type,
                "team_status": team.status,
                "has_email": bool(team.email),
                "location_link_sent": team.location_link_sent_at is not None,
            }
            | live_view(share)
        )
    return results


def assignment_distance(
    db: Session, assignment: RescueAssignment, report: SOSReport
) -> dict:
    account_ids: list[str] = []
    if assignment.team_id:
        account_ids.extend(
            db.scalars(
                select(RescueTeamMember.account_id).where(
                    RescueTeamMember.team_id == assignment.team_id
                )
            ).all()
        )
    if assignment.responder_id and assignment.responder_id not in account_ids:
        account_ids.append(assignment.responder_id)
    share = _latest_share_for_accounts(db, account_ids)
    if (
        share is not None
        and share.latitude is not None
        and share.longitude is not None
        and report.latitude is not None
        and report.longitude is not None
    ):
        return {
            "distance_km": distance_km(
                share.latitude, share.longitude, report.latitude, report.longitude
            ),
            "team_latitude": share.latitude,
            "team_longitude": share.longitude,
        }
    return {"distance_km": None, "team_latitude": None, "team_longitude": None}
