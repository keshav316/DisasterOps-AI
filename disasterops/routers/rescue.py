from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Request
from sqlalchemy import or_, select

from ..db import DB
from ..models import (
    Account,
    CitizenEmail,
    Incident,
    LocationRequest,
    RescueAssignment,
    RescueOrganization,
    RescueTeam,
    RescueTeamMember,
    SOSReport,
    now,
)
from ..schemas import (
    Assign,
    EmailUpdate,
    OpenIncident,
    PriorityUpdate,
    TeamCreate,
    TeamMemberAdd,
    TeamUpdate,
)
from ..services import ai_agent
from ..services.auth import CurrentAccount, Dispatcher, Responder, password_hasher
from ..services.links import send_team_share
from ..services.live import assignment_distance, team_live_locations
from ..services.reports import (
    assignment_view,
    commit_unique,
    get_workflow,
    get_workflows_batch,
    report_view,
)

router = APIRouter(prefix="/rescue", tags=["rescue"])


def _team_view(db, team: RescueTeam) -> dict:
    members = db.scalars(
        select(Account.username)
        .join(RescueTeamMember, RescueTeamMember.account_id == Account.id)
        .where(RescueTeamMember.team_id == team.id)
        .order_by(Account.username)
    ).all()
    active_assignments = db.scalars(
        select(RescueAssignment.id).where(RescueAssignment.team_id == team.id)
    ).all()
    return {
        "id": team.id,
        "name": team.name,
        "unit_type": team.unit_type,
        "status": team.status,
        "email": team.email,
        "location_link_sent": team.location_link_sent_at is not None,
        "members": list(members),
        "assignment_count": len(active_assignments),
        "created_at": team.created_at,
    }


@router.put("/account/email")
def set_dispatcher_email(data: EmailUpdate, db: DB, dispatcher: Dispatcher):
    existing_owner = db.scalar(
        select(CitizenEmail.account_id).where(
            CitizenEmail.email == data.email,
            CitizenEmail.account_id != dispatcher.id,
        )
    )
    if existing_owner is not None:
        raise HTTPException(409, "Email is already registered to another account")
    entry = db.get(CitizenEmail, dispatcher.id)
    if entry is None:
        db.add(
            CitizenEmail(account_id=dispatcher.id, email=data.email, verified_at=now())
        )
    else:
        entry.email = data.email
        entry.verified_at = now()
    commit_unique(db, "Email is already registered to another account")
    return {"email": data.email}


@router.get("/responders")
def list_responders(db: DB, dispatcher: Dispatcher):
    rows = db.scalars(
        select(Account)
        .where(Account.role == "responder")
        .order_by(Account.username)
    ).all()
    return [{"id": acc.id, "username": acc.username} for acc in rows]


def _dispatcher_org_id(db, dispatcher: Account) -> str | None:
    return db.scalar(
        select(RescueOrganization.id).where(
            RescueOrganization.owner_account_id == dispatcher.id
        )
    )


def _get_scoped_team(db, team_id: UUID, dispatcher: Account) -> RescueTeam:
    team = db.get(RescueTeam, str(team_id))
    if team is None:
        raise HTTPException(404, "Rescue team not found")
    org_id = _dispatcher_org_id(db, dispatcher)
    if org_id is not None and team.organization_id != org_id:
        raise HTTPException(404, "Rescue team not found")
    return team


@router.get("/teams")
def list_teams(db: DB, dispatcher: Dispatcher):
    org_id = _dispatcher_org_id(db, dispatcher)
    query = select(RescueTeam).order_by(RescueTeam.name)
    if org_id is not None:
        query = query.where(RescueTeam.organization_id == org_id)
    teams = db.scalars(query).all()
    return [_team_view(db, team) for team in teams]


@router.post("/teams", status_code=201)
def create_team(data: TeamCreate, db: DB, dispatcher: Dispatcher):
    unique_names = list(dict.fromkeys(data.member_usernames))
    members = []
    if unique_names:
        members = db.scalars(
            select(Account).where(
                Account.username.in_(unique_names), Account.role == "responder"
            )
        ).all()
        found = {acc.username for acc in members}
        missing = [name for name in unique_names if name not in found]
        if missing:
            raise HTTPException(
                404, f"Responder account(s) not found: {', '.join(missing)}"
            )
    if data.team_username is not None:
        existing_account = db.scalar(
            select(Account.id).where(Account.username == data.team_username)
        )
        if existing_account is not None:
            raise HTTPException(409, "Team login username already exists")
    if data.team_email is not None and data.team_username is not None:
        existing_email = db.scalar(
            select(CitizenEmail.account_id).where(CitizenEmail.email == data.team_email)
        )
        if existing_email is not None:
            raise HTTPException(409, "Team email is already registered to another account")

    org_id = _dispatcher_org_id(db, dispatcher)
    team = RescueTeam(
        name=data.name,
        unit_type=data.unit_type,
        email=data.team_email,
        organization_id=org_id,
        created_by=dispatcher.id,
    )
    db.add(team)
    try:
        db.flush()
    except Exception:
        db.rollback()
        raise HTTPException(409, "A rescue team with this name already exists") from None

    if data.team_username is not None and data.team_password is not None:
        team_account = Account(
            username=data.team_username,
            role="responder",
            password_hash=password_hasher.hash(data.team_password),
        )
        db.add(team_account)
        try:
            db.flush()
            if data.team_email is not None:
                db.add(
                    CitizenEmail(
                        account_id=team_account.id,
                        email=data.team_email,
                        verified_at=now(),
                    )
                )
                db.flush()
        except Exception:
            db.rollback()
            raise HTTPException(409, "Team login username or email already exists") from None
        if team_account.id not in {m.id for m in members}:
            members.append(team_account)

    for member in members:
        db.add(RescueTeamMember(team_id=team.id, account_id=member.id))
    commit_unique(db, "A rescue team with this name already exists")
    return _team_view(db, team)


@router.patch("/teams/{team_id}")
def update_team(team_id: UUID, data: TeamUpdate, db: DB, dispatcher: Dispatcher):
    team = _get_scoped_team(db, team_id, dispatcher)
    if data.status is not None:
        team.status = data.status
    if data.unit_type is not None:
        team.unit_type = data.unit_type
    db.commit()
    return _team_view(db, team)


@router.post("/teams/{team_id}/members", status_code=201)
def add_team_member(
    team_id: UUID, data: TeamMemberAdd, db: DB, dispatcher: Dispatcher
):
    team = _get_scoped_team(db, team_id, dispatcher)
    responder = db.scalar(
        select(Account).where(
            Account.username == data.username, Account.role == "responder"
        )
    )
    if responder is None:
        raise HTTPException(404, "Responder not found")
    db.add(RescueTeamMember(team_id=team.id, account_id=responder.id))
    commit_unique(db, "Responder is already in this team")
    return _team_view(db, team)


@router.delete("/teams/{team_id}/members/{username}")
def remove_team_member(
    team_id: UUID, username: str, db: DB, dispatcher: Dispatcher
):
    team = _get_scoped_team(db, team_id, dispatcher)
    responder = db.scalar(
        select(Account).where(Account.username == username, Account.role == "responder")
    )
    if responder is None:
        raise HTTPException(404, "Responder not found")
    membership = db.get(RescueTeamMember, (team.id, responder.id))
    if membership is None:
        raise HTTPException(404, "Responder is not a member of this team")
    db.delete(membership)
    db.commit()
    return _team_view(db, team)


@router.put("/team/email")
def update_team_email(data: EmailUpdate, db: DB, responder: Responder):
    existing_owner = db.scalar(
        select(CitizenEmail.account_id).where(
            CitizenEmail.email == data.email,
            CitizenEmail.account_id != responder.id,
        )
    )
    if existing_owner is not None:
        raise HTTPException(409, "Email is already registered to another account")
    entry = db.get(CitizenEmail, responder.id)
    if entry is None:
        db.add(
            CitizenEmail(account_id=responder.id, email=data.email, verified_at=now())
        )
    else:
        entry.email = data.email
        entry.verified_at = now()
    team = db.scalar(
        select(RescueTeam)
        .join(RescueTeamMember, RescueTeamMember.team_id == RescueTeam.id)
        .where(RescueTeamMember.account_id == responder.id)
        .order_by(RescueTeam.created_at.asc())
    )
    if team is not None:
        team.email = data.email
        team.location_link_sent_at = None
    commit_unique(db, "Email is already registered to another account")
    return {"email": data.email}


@router.get("/teams/locations")
def get_team_locations(db: DB, account: CurrentAccount):
    if account.role == "dispatcher":
        return team_live_locations(db)
    if account.role == "responder":
        return team_live_locations(db, account_id=account.id)
    raise HTTPException(403, "Insufficient permissions")


@router.post("/team/live-link", status_code=202)
def request_team_live_link(request: Request, db: DB, responder: Responder):
    send_team_share(db, request.app.state.settings, responder, first_login_only=False)
    return {"status": "check_email"}


@router.get("/reports")
def review_reports(
    db: DB, dispatcher: Dispatcher, offset: Annotated[int, Query(ge=0)] = 0
):
    reports = db.scalars(
        select(SOSReport)
        .order_by(SOSReport.received_at.desc(), SOSReport.id)
        .offset(offset)
        .limit(50)
    ).all()
    current_request = {}
    rows = db.execute(
        select(LocationRequest.report_id, LocationRequest.id)
        .where(
            LocationRequest.requested_by == dispatcher.id,
            LocationRequest.report_id.in_([report.id for report in reports]),
        )
        .order_by(LocationRequest.expires_at.desc())
    )
    for report_id, request_id in rows:
        current_request.setdefault(report_id, request_id)
    workflows = get_workflows_batch(db, [report.id for report in reports])
    insights = ai_agent.insights_for(db, [report.id for report in reports])
    return [
        report_view(report, include_contact=True)
        | workflows[report.id]
        | {
            "location_request_id": current_request.get(report.id),
            "insight": insights[report.id],
        }
        for report in reports
    ]


@router.post("/reports/{report_id}/analyse", status_code=202)
def reanalyse_report(
    report_id: UUID,
    request: Request,
    db: DB,
    dispatcher: Dispatcher,
    background: BackgroundTasks,
):
    if db.get(SOSReport, str(report_id)) is None:
        raise HTTPException(404, "Report not found")
    if not ai_agent.enabled(request.app.state.settings):
        raise HTTPException(503, "AI triage is not configured")
    if not ai_agent.schedule(background, request.app, str(report_id), rerun=True):
        raise HTTPException(409, "Analysis is already running")
    return {"status": "PENDING"}


@router.post("/incidents", status_code=201)
def open_incident(data: OpenIncident, db: DB, dispatcher: Dispatcher):
    report = db.get(SOSReport, str(data.report_id))
    if report is None:
        raise HTTPException(404, "Report not found")
    incident = Incident(report_id=report.id, opened_by=dispatcher.id)
    db.add(incident)
    commit_unique(db, "An incident already exists for this report")
    return {"id": incident.id, "report_id": incident.report_id}


@router.post("/incidents/{incident_id}/assignments", status_code=201)
def assign(incident_id: UUID, data: Assign, db: DB, dispatcher: Dispatcher):
    incident = db.get(Incident, str(incident_id))
    if incident is None:
        raise HTTPException(404, "Incident not found")
    responder_id = None
    responder_username = None
    team_id = None
    team_name = None

    if data.responder_username is not None:
        responder = db.scalar(
            select(Account).where(
                Account.username == data.responder_username, Account.role == "responder"
            )
        )
        if responder is None:
            raise HTTPException(404, "Responder not found")
        responder_id = responder.id
        responder_username = responder.username
    elif data.team_id is not None:
        team = db.get(RescueTeam, str(data.team_id))
        if team is None:
            raise HTTPException(404, "Rescue team not found")
        team_id = team.id
        team_name = team.name

    assignment = RescueAssignment(
        incident_id=incident.id,
        responder_id=responder_id,
        team_id=team_id,
        priority_rank=data.priority_rank,
        assigned_by=dispatcher.id,
    )
    db.add(assignment)
    commit_unique(db, "An assignment already exists for this incident")
    return assignment_view(
        assignment, team_name=team_name, responder_username=responder_username
    )


@router.patch("/assignments/{assignment_id}/priority")
def update_priority(
    assignment_id: UUID, data: PriorityUpdate, db: DB, dispatcher: Dispatcher
):
    assignment = db.get(RescueAssignment, str(assignment_id))
    if assignment is None:
        raise HTTPException(404, "Assignment not found")
    assignment.priority_rank = data.priority_rank
    db.commit()
    team_name = (
        db.scalar(select(RescueTeam.name).where(RescueTeam.id == assignment.team_id))
        if assignment.team_id
        else None
    )
    responder_username = (
        db.scalar(select(Account.username).where(Account.id == assignment.responder_id))
        if assignment.responder_id
        else None
    )
    return assignment_view(
        assignment, team_name=team_name, responder_username=responder_username
    )


@router.get("/assignments")
def my_assignments(
    db: DB, responder: Responder, offset: Annotated[int, Query(ge=0)] = 0
):
    team_ids = db.scalars(
        select(RescueTeamMember.team_id).where(
            RescueTeamMember.account_id == responder.id
        )
    ).all()
    target_filter = (
        or_(
            RescueAssignment.responder_id == responder.id,
            RescueAssignment.team_id.in_(team_ids),
        )
        if team_ids
        else (RescueAssignment.responder_id == responder.id)
    )
    rows = db.execute(
        select(RescueAssignment, SOSReport, RescueTeam.name)
        .join_from(
            RescueAssignment, Incident, RescueAssignment.incident_id == Incident.id
        )
        .join_from(Incident, SOSReport, Incident.report_id == SOSReport.id)
        .outerjoin(RescueTeam, RescueAssignment.team_id == RescueTeam.id)
        .where(target_filter)
        .order_by(
            RescueAssignment.priority_rank.asc(),
            RescueAssignment.assigned_at.asc(),
            RescueAssignment.id,
        )
        .offset(offset)
        .limit(50)
    )
    rows = rows.all()
    insights = ai_agent.insights_for(db, [report.id for _, report, _ in rows])
    return [
        assignment_view(
            assignment, team_name=team_name, responder_username=responder.username
        )
        | assignment_distance(db, assignment, report)
        | {"report": report_view(report, include_contact=True) | {"insight": insights[report.id]}}
        for assignment, report, team_name in rows
    ]


@router.post("/assignments/{assignment_id}/confirm")
def confirm(assignment_id: UUID, db: DB, responder: Responder):
    team_ids = db.scalars(
        select(RescueTeamMember.team_id).where(
            RescueTeamMember.account_id == responder.id
        )
    ).all()
    target_filter = (
        or_(
            RescueAssignment.responder_id == responder.id,
            RescueAssignment.team_id.in_(team_ids),
        )
        if team_ids
        else (RescueAssignment.responder_id == responder.id)
    )
    assignment = db.scalar(
        select(RescueAssignment)
        .where(RescueAssignment.id == str(assignment_id), target_filter)
        .with_for_update()
    )
    if assignment is None:
        raise HTTPException(404, "Assignment not found")
    if assignment.confirmed_at is None:
        assignment.confirmed_at = now()
        db.commit()
    team_name = (
        db.scalar(select(RescueTeam.name).where(RescueTeam.id == assignment.team_id))
        if assignment.team_id
        else None
    )
    return assignment_view(
        assignment, team_name=team_name, responder_username=responder.username
    )
