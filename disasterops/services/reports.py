from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import (
    Account,
    CitizenSafety,
    Incident,
    RescueAssignment,
    RescueTeam,
    SOSReport,
    now,
)
from ..schemas import SOS


def commit_unique(db: Session, detail: str) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, detail) from None


def save_safety(db: Session, citizen: Account, status: str) -> CitizenSafety:
    db.execute(select(Account.id).where(Account.id == citizen.id).with_for_update())
    checkin = db.get(CitizenSafety, citizen.id)
    if checkin is None:
        checkin = CitizenSafety(account_id=citizen.id)
        db.add(checkin)
    checkin.status = status
    checkin.updated_at = now()
    db.commit()
    return checkin


def record_sos(db: Session, citizen: Account, request: SOS) -> SOSReport:
    key = str(request.request_id)
    fields = request.model_dump(exclude={"request_id"})
    lookup = select(SOSReport).where(
        SOSReport.account_id == citizen.id, SOSReport.client_request_id == key
    )
    report = db.scalar(lookup)
    if not report:
        report = SOSReport(
            account_id=citizen.id, client_request_id=key, phone=citizen.phone, **fields
        )
        db.add(report)
        try:
            db.commit()
            return report
        except IntegrityError:
            db.rollback()
            report = db.scalar(lookup)
            if report is None:
                raise
    if any(getattr(report, key) != value for key, value in fields.items()):
        raise HTTPException(409, "Request ID already used with different report data")
    return report


def report_view(report: SOSReport, *, include_contact: bool = False) -> dict:
    data = {
        "id": report.id,
        "source": report.source,
        "received_at": report.received_at,
        "latitude": report.latitude,
        "longitude": report.longitude,
        "accuracy_meters": report.accuracy_meters,
        "battery_percentage": report.battery_percentage,
        "message": report.message,
    }
    if include_contact:
        data["phone"] = report.phone
    return data


def assignment_view(
    assignment: RescueAssignment,
    *,
    team_name: str | None = None,
    responder_username: str | None = None,
) -> dict:
    return {
        "id": assignment.id,
        "incident_id": assignment.incident_id,
        "team_id": assignment.team_id,
        "team_name": team_name,
        "responder_username": responder_username,
        "priority_rank": assignment.priority_rank,
        "status": "CONFIRMED" if assignment.confirmed_at else "PENDING",
        "confirmed_at": assignment.confirmed_at,
    }


def _assignment_labels(db: Session, assignment: RescueAssignment) -> tuple[str | None, str | None]:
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
    return team_name, responder_username


def get_workflow(db: Session, report_id: str) -> dict:
    return get_workflows_batch(db, [report_id])[report_id]


def get_workflows_batch(db: Session, report_ids: list[str]) -> dict[str, dict]:
    if not report_ids:
        return {}
    result = {rid: {"incident_id": None, "assignment": None} for rid in report_ids}
    incidents = db.scalars(
        select(Incident).where(Incident.report_id.in_(report_ids))
    ).all()
    if not incidents:
        return result
    inc_by_report = {inc.report_id: inc for inc in incidents}
    inc_ids = [inc.id for inc in incidents]
    assignments = db.scalars(
        select(RescueAssignment).where(RescueAssignment.incident_id.in_(inc_ids))
    ).all()
    assign_by_inc = {a.incident_id: a for a in assignments}

    team_ids = {a.team_id for a in assignments if a.team_id}
    resp_ids = {a.responder_id for a in assignments if a.responder_id}
    team_names = (
        dict(
            db.execute(
                select(RescueTeam.id, RescueTeam.name).where(RescueTeam.id.in_(team_ids))
            ).all()
        )
        if team_ids
        else {}
    )
    resp_names = (
        dict(
            db.execute(
                select(Account.id, Account.username).where(Account.id.in_(resp_ids))
            ).all()
        )
        if resp_ids
        else {}
    )

    for rid, inc in inc_by_report.items():
        assignment = assign_by_inc.get(inc.id)
        result[rid] = {
            "incident_id": inc.id,
            "assignment": (
                assignment_view(
                    assignment,
                    team_name=team_names.get(assignment.team_id)
                    if assignment.team_id
                    else None,
                    responder_username=resp_names.get(assignment.responder_id)
                    if assignment.responder_id
                    else None,
                )
                if assignment
                else None
            ),
        }
    return result
