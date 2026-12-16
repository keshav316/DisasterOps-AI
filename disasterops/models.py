from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return str(uuid4())


class Base(DeclarativeBase):
    pass


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint(
            "role IN ('citizen','dispatcher','responder')", name="account_role"
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    username: Mapped[str] = mapped_column(String(40), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(String(16), default="citizen")
    phone: Mapped[str | None] = mapped_column(String(16))


class CitizenEmail(Base):
    __tablename__ = "citizen_emails"
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    email: Mapped[str] = mapped_column(String(254), unique=True)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class EmailLink(Base):
    """An emailed single-use link. Pending signups live here, never in accounts."""

    __tablename__ = "email_links"
    __table_args__ = (
        CheckConstraint(
            "purpose IN ('signup','share','notice','org_signup')",
            name="email_link_purpose",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    purpose: Mapped[str] = mapped_column(String(12))
    email: Mapped[str] = mapped_column(String(254), index=True)
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE")
    )
    password_hash: Mapped[str | None] = mapped_column(String(255))
    phone: Mapped[str | None] = mapped_column(String(16))
    pending_username: Mapped[str | None] = mapped_column(String(40))
    pending_org_name: Mapped[str | None] = mapped_column(String(120))
    pending_org_type: Mapped[str | None] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LiveShare(Base):
    """Only the latest position of an active share. No location history is kept."""

    __tablename__ = "live_shares"
    __table_args__ = (
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL AND "
            "latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="live_coordinate_pair",
        ),
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    accuracy_meters: Mapped[float | None] = mapped_column(Float)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LoginSession(Base):
    __tablename__ = "login_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class CitizenSafety(Base):
    __tablename__ = "citizen_safety"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SAFE','NEEDS_HELP')", name="citizen_safety_status"
        ),
    )
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    status: Mapped[str] = mapped_column(String(16))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class SOSReport(Base):
    __tablename__ = "sos_reports"
    __table_args__ = (
        UniqueConstraint("account_id", "client_request_id", name="sos_client_request"),
        UniqueConstraint("gateway_event_id", name="sos_gateway_event"),
        CheckConstraint(
            "(latitude IS NULL AND longitude IS NULL) OR "
            "(latitude IS NOT NULL AND longitude IS NOT NULL AND "
            "latitude BETWEEN -90 AND 90 AND longitude BETWEEN -180 AND 180)",
            name="sos_coordinate_pair",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    account_id: Mapped[str | None] = mapped_column(
        ForeignKey("accounts.id"), index=True
    )
    client_request_id: Mapped[str | None] = mapped_column(String(36))
    gateway_event_id: Mapped[str | None] = mapped_column(String(128))
    phone: Mapped[str | None] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(20))
    message: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    accuracy_meters: Mapped[float | None] = mapped_column(Float)
    battery_percentage: Mapped[int | None]
    received_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, index=True
    )


class ReportInsight(Base):
    """Advisory AI triage and nearby hospitals for one SOS report."""

    __tablename__ = "report_insights"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING','DONE','FAILED','SKIPPED')", name="insight_status"
        ),
        CheckConstraint(
            "verdict IS NULL OR verdict IN ('LIKELY_REAL','NO_EVIDENCE','UNCERTAIN')",
            name="insight_verdict",
        ),
    )
    report_id: Mapped[str] = mapped_column(
        ForeignKey("sos_reports.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[str] = mapped_column(String(12))
    place: Mapped[str | None] = mapped_column(String(250))
    verdict: Mapped[str | None] = mapped_column(String(16))
    confidence: Mapped[int | None] = mapped_column(Integer)
    event_type: Mapped[str | None] = mapped_column(String(60))
    summary: Mapped[str | None] = mapped_column(Text)
    suggested_priority: Mapped[int | None] = mapped_column(Integer)
    sources: Mapped[str | None] = mapped_column(Text)
    hospitals: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(String(80))
    model: Mapped[str | None] = mapped_column(String(80))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Incident(Base):
    __tablename__ = "incidents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(ForeignKey("sos_reports.id"), unique=True)
    opened_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    opened_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RescueOrganization(Base):
    __tablename__ = "rescue_organizations"
    __table_args__ = (
        CheckConstraint(
            "org_type IN ('GOVERNMENT','NGO','PRIVATE_MEDICAL','VOLUNTEER')",
            name="rescue_org_type",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    org_type: Mapped[str] = mapped_column(String(24), default="NGO")
    owner_account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RescueTeam(Base):
    __tablename__ = "rescue_teams"
    __table_args__ = (
        CheckConstraint(
            "unit_type IN ('GENERAL','AMBULANCE','BOAT','MEDICAL','SEARCH')",
            name="rescue_team_unit_type",
        ),
        CheckConstraint(
            "status IN ('AVAILABLE','DEPLOYED','OFF_DUTY')",
            name="rescue_team_status",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    unit_type: Mapped[str] = mapped_column(String(20), default="GENERAL")
    status: Mapped[str] = mapped_column(String(20), default="AVAILABLE")
    email: Mapped[str | None] = mapped_column(String(254))
    location_link_sent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    organization_id: Mapped[str | None] = mapped_column(
        ForeignKey("rescue_organizations.id"), index=True
    )
    created_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RescueTeamMember(Base):
    __tablename__ = "rescue_team_members"
    team_id: Mapped[str] = mapped_column(
        ForeignKey("rescue_teams.id", ondelete="CASCADE"), primary_key=True
    )
    account_id: Mapped[str] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    added_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class RescueAssignment(Base):
    __tablename__ = "rescue_assignments"
    __table_args__ = (
        CheckConstraint(
            "priority_rank >= 1 AND priority_rank <= 5",
            name="assignment_priority_rank",
        ),
        CheckConstraint(
            "responder_id IS NOT NULL OR team_id IS NOT NULL",
            name="assignment_target_required",
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.id"), unique=True)
    responder_id: Mapped[str | None] = mapped_column(
        ForeignKey("accounts.id"), index=True
    )
    team_id: Mapped[str | None] = mapped_column(
        ForeignKey("rescue_teams.id"), index=True
    )
    priority_rank: Mapped[int] = mapped_column(Integer, default=1)
    assigned_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    assigned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LocationRequest(Base):
    __tablename__ = "location_requests"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    report_id: Mapped[str] = mapped_column(ForeignKey("sos_reports.id"), index=True)
    requested_by: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    accuracy_meters: Mapped[float | None] = mapped_column(Float)
