from typing import Annotated

from fastapi import APIRouter, Cookie, HTTPException, Request, Response
from sqlalchemy import delete

from ..db import DB
from ..models import LiveShare
from ..schemas import LinkAccept, LinkToken, Position
from ..services import links, live
from ..services.auth import Citizen, Dispatcher, token_digest

router = APIRouter(tags=["live location"])

COOKIE = "disasterops_live_share"
COOKIE_PATH = "/api/v1/live"
# Seeded at startup with a password that is published in the repository.
DEMO_DISPATCHER = "rescue123"
DeviceToken = Annotated[str, Cookie(alias=COOKIE, max_length=64)]


@router.post("/live/inspect")
def inspect_link(data: LinkToken, db: DB):
    # Read-only, because mail scanners open links before people do.
    return {"purpose": links.find_link(db, data.token).purpose}


@router.post("/live/accept")
def accept(data: LinkAccept, request: Request, db: DB, response: Response):
    link = links.find_link(db, data.token)
    if link.purpose == "share" and not data.share:
        raise HTTPException(409, "This link can only start location sharing")
    account_id = links.accept_link(db, link, data.password)
    token = live.start_share(db, account_id) if data.share else None
    db.commit()
    if token:
        response.set_cookie(
            COOKIE,
            token,
            max_age=int(live.SHARE_LIFETIME.total_seconds()),
            httponly=True,
            secure=request.app.state.settings.secure_cookies,
            samesite="strict",
            path=COOKIE_PATH,
        )
    return {"status": "sharing" if token else "verified"}


@router.get("/live/device")
def device_status(db: DB, device: DeviceToken = ""):
    return {"active": bool(device) and live.share_active(db, device)}


@router.post("/live/position", status_code=204)
def update_position(data: Position, db: DB, device: DeviceToken = ""):
    if not device or not live.save_position(db, device, data):
        raise HTTPException(410, "Location sharing has ended")


@router.delete("/live/device", status_code=204)
def stop_from_device(
    request: Request, db: DB, response: Response, device: DeviceToken = ""
):
    if device:
        db.execute(
            delete(LiveShare).where(LiveShare.token_hash == token_digest(device))
        )
        db.commit()
    response.delete_cookie(
        COOKIE,
        httponly=True,
        secure=request.app.state.settings.secure_cookies,
        samesite="strict",
        path=COOKIE_PATH,
    )


@router.post("/citizen/live-link", status_code=202)
def email_share_link(request: Request, db: DB, citizen: Citizen):
    links.send_share(db, request.app.state.settings, citizen)
    return {"status": "check_email"}


@router.get("/citizen/live")
def own_location(db: DB, citizen: Citizen):
    return live.citizen_live(db, citizen.id)


@router.delete("/citizen/live", status_code=204)
def stop_own_share(db: DB, citizen: Citizen):
    db.execute(delete(LiveShare).where(LiveShare.account_id == citizen.id))
    db.commit()


@router.get("/rescue/live")
def all_locations(db: DB, dispatcher: Dispatcher):
    if dispatcher.username == DEMO_DISPATCHER:
        raise HTTPException(
            403,
            "The shared demo login cannot view live locations. Create your own: "
            "python -m disasterops.provision dispatcher <name>",
        )
    return live.all_live(db)
