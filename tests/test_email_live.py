import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import httpx
import pytest
from pydantic import SecretStr
from conftest import CITIZEN, PASSWORD, link_token, login, provision, register
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from disasterops.models import CitizenEmail, EmailLink, LiveShare, now
from disasterops.services import links, mailer

API = "/api/v1"
POINT = {"latitude": 28.6123, "longitude": 77.2123, "accuracy_meters": 8}
real_send_email = mailer.send_email  # bound before the autouse stub replaces it


def signup(client, outbox, email=CITIZEN, password=PASSWORD):
    response = client.post(
        API + "/auth/register", json={"email": email, "password": password}
    )
    assert response.status_code == 202, response.text
    return link_token(outbox[-1])


def accept(client, token, share=True, password=PASSWORD):
    body = {"token": token, "share": share}
    if password:
        body["password"] = password
    return client.post(API + "/live/accept", json=body)


def test_no_account_until_link_is_used_and_scanners_cannot_consume_it(
    client, outbox, engine
):
    token = signup(client, outbox)
    assert outbox[0]["to"] == CITIZEN and PASSWORD not in outbox[0]["text"]
    credentials = {"email": CITIZEN, "password": PASSWORD}
    assert client.post(API + "/auth/login", json=credentials).status_code == 401
    for _ in range(3):
        assert client.get("/live").status_code == 200
        inspected = client.post(API + "/live/inspect", json={"token": token})
        assert inspected.json() == {"purpose": "signup"}
    with Session(engine) as db:
        assert db.scalar(select(CitizenEmail)) is None
        assert db.scalar(select(EmailLink)).token_hash != token
    assert accept(client, token, share=False).json() == {"status": "verified"}
    login(client, CITIZEN)
    me = client.get(API + "/auth/me").json()
    assert me["email"] == CITIZEN and me["username"] is None
    assert client.get(API + "/citizen/live").json() == {"status": "OFF"}
    assert accept(client, token).status_code == 404


def test_signup_with_someone_elses_email_cannot_capture_their_location(
    client, outbox, engine
):
    attacker = signup(client, outbox, password="attacker chosen password")
    owner = signup(client, outbox)
    assert accept(client, attacker).status_code == 403
    assert accept(client, attacker, password=None).status_code == 403
    with Session(engine) as db:
        assert db.scalar(select(LiveShare)) is None
    assert accept(client, owner).status_code == 200
    late = accept(client, attacker, password="attacker chosen password")
    assert late.status_code == 404


def test_signup_rejects_usernames_bad_emails_and_hides_existing_accounts(
    client, outbox
):
    url = API + "/auth/register"
    for bad in (
        {"username": "someone"},
        {"email": "no-at-sign"},
        {"email": "a@b"},
        {"email": "a@example.com\nBcc: b@example.com"},
        {"email": "a@example.com,b@example.com"},
    ):
        assert client.post(url, json=bad | {"password": PASSWORD}).status_code == 422
    body = {"email": CITIZEN, "password": PASSWORD}
    fresh = client.post(url, json=body).json()
    assert accept(client, link_token(outbox[-1]), share=False).status_code == 200
    assert client.post(url, json=body).json() == fresh
    assert "/live#t=" not in outbox[-1]["text"]


def test_expired_links_are_refused(client, outbox, engine):
    token = signup(client, outbox)
    with Session(engine) as db:
        db.execute(update(EmailLink).values(expires_at=now() - timedelta(seconds=1)))
        db.commit()
    assert accept(client, token).status_code == 404


def test_live_position_is_visible_only_to_owner_and_real_dispatchers(
    app, client, outbox, engine
):
    assert client.get(API + "/citizen/live").status_code == 401
    assert client.get(API + "/rescue/live").status_code == 401
    with TestClient(app, base_url="https://testserver") as phone:
        assert phone.post(API + "/live/position", json=POINT).status_code == 410
        response = accept(phone, signup(client, outbox))
        cookie = response.headers["set-cookie"].lower()
        for attribute in ("httponly", "secure", "samesite=strict", "path=/api/v1/live"):
            assert attribute in cookie
        login(client, CITIZEN)
        assert client.get(API + "/citizen/live").json() == {"status": "WAITING"}
        assert phone.get(API + "/live/device").json() == {"active": True}
        assert phone.post(API + "/live/position", json=POINT).status_code == 204
        assert client.get(API + "/citizen/live").json().items() >= POINT.items()
        moved = POINT | {"latitude": 28.7}
        assert phone.post(API + "/live/position", json=moved).status_code == 204
        seen = client.get(API + "/citizen/live").json()
        assert seen["status"] == "LIVE" and seen["latitude"] == 28.7
        # The phone's cookie can write a position but cannot read account data.
        assert phone.get(API + "/citizen/live").status_code == 401
        bad = POINT | {"latitude": 91}
        assert phone.post(API + "/live/position", json=bad).status_code == 422
        assert client.get(API + "/rescue/live").status_code == 403

        register(client, outbox, "other@example.com")
        login(client, "other@example.com")
        assert client.get(API + "/citizen/live").json() == {"status": "OFF"}
        assert client.delete(API + "/citizen/live").status_code == 204

        provision(engine, "operator_a", "dispatcher")
        provision(engine, "responder_a", "responder")
        login(client, "responder_a")
        assert client.get(API + "/rescue/live").status_code == 403
        login(client, "operator_a")
        [row] = client.get(API + "/rescue/live").json()
        assert row["email"] == CITIZEN and row["latitude"] == 28.7


def test_seeded_demo_dispatcher_cannot_read_live_locations(client):
    body = {"username": "rescue123", "password": "RSC123"}
    # The fixture database is empty at startup, so the app seeds this account.
    assert client.post(API + "/auth/login", json=body).status_code == 204
    assert client.get(API + "/rescue/live").status_code == 403


def test_stale_expired_and_stopped_shares(app, client, outbox, engine):
    with TestClient(app, base_url="https://testserver") as phone:
        assert accept(phone, signup(client, outbox)).status_code == 200
        phone.post(API + "/live/position", json=POINT)
        login(client, CITIZEN)
        with Session(engine) as db:
            db.execute(update(LiveShare).values(updated_at=now() - timedelta(minutes=2)))
            db.commit()
        stale = client.get(API + "/citizen/live").json()
        assert stale["status"] == "STALE" and stale["age_seconds"] >= 120

        assert phone.delete(API + "/live/device").status_code == 204
        with Session(engine) as db:
            assert db.scalar(select(LiveShare)) is None
        assert phone.post(API + "/live/position", json=POINT).status_code == 410

        assert client.post(API + "/citizen/live-link").status_code == 202
        token = link_token(outbox[-1])
        assert accept(phone, token, share=False, password=None).status_code == 409
        assert accept(phone, token, password=None).status_code == 200
        with Session(engine) as db:
            db.execute(update(LiveShare).values(expires_at=now() - timedelta(seconds=1)))
            db.commit()
        assert phone.post(API + "/live/position", json=POINT).status_code == 410
        assert client.get(API + "/citizen/live").json() == {"status": "OFF"}

        assert client.post(API + "/citizen/live-link").status_code == 202
        assert accept(phone, link_token(outbox[-1]), password=None).status_code == 200
        assert client.delete(API + "/citizen/live").status_code == 204
        assert phone.post(API + "/live/position", json=POINT).status_code == 410


def test_newer_phone_replaces_the_older_one(app, client, outbox):
    with (
        TestClient(app, base_url="https://testserver") as first,
        TestClient(app, base_url="https://testserver") as second,
    ):
        assert accept(first, signup(client, outbox)).status_code == 200
        login(client, CITIZEN)
        client.post(API + "/citizen/live-link")
        assert accept(second, link_token(outbox[-1]), password=None).status_code == 200
        assert first.post(API + "/live/position", json=POINT).status_code == 410
        assert second.post(API + "/live/position", json=POINT).status_code == 204


def test_accounts_without_email_still_sign_in_but_cannot_email_a_link(client, engine):
    provision(engine, "older_user", "citizen")
    login(client, "older_user")
    assert client.get(API + "/auth/me").json()["username"] == "older_user"
    assert client.post(API + "/citizen/live-link").status_code == 409


def test_email_limits(client, outbox, monkeypatch):
    for _ in range(links.PER_EMAIL_LIMIT):
        signup(client, outbox)
    body = {"email": CITIZEN, "password": PASSWORD}
    assert client.post(API + "/auth/register", json=body).status_code == 429
    monkeypatch.setattr(links, "GLOBAL_LIMIT", links.PER_EMAIL_LIMIT)
    body["email"] = "new@example.com"
    assert client.post(API + "/auth/register", json=body).status_code == 429


def test_email_failure_or_missing_key(client, settings, engine, monkeypatch):
    def refuse(*_args):
        raise HTTPException(502, "refused")

    monkeypatch.setattr(mailer, "send_email", refuse)
    body = {"email": CITIZEN, "password": PASSWORD}
    assert client.post(API + "/auth/register", json=body).status_code == 502
    with Session(engine) as db:
        assert db.scalar(select(EmailLink)) is None
    settings.resend_api_key = None
    assert client.post(API + "/auth/register", json=body).status_code == 503


def capture_provider(monkeypatch, status, body):
    requests = []

    def provider(request):
        requests.append(request)
        return httpx.Response(status, json=body)

    client_class = httpx.Client
    monkeypatch.setattr(
        mailer.httpx,
        "Client",
        lambda **kw: client_class(transport=httpx.MockTransport(provider), **kw),
    )
    return requests


@pytest.mark.parametrize("status", [201, 400, 401, 403, 429])
def test_brevo_request_preferred_and_redacted_errors(
    settings, monkeypatch, caplog, status
):
    settings.brevo_api_key = SecretStr("synthetic-brevo-key")
    settings.brevo_email_from = "sender@example.org"
    requests = capture_provider(
        monkeypatch, status, {"code": "unauthorized", "message": "echo " + CITIZEN}
    )
    caplog.set_level(logging.INFO)
    if status == 201:
        real_send_email(settings, CITIZEN, "Subject", "Body")
    else:
        with pytest.raises(HTTPException) as caught:
            real_send_email(settings, CITIZEN, "Subject", "Body")
        assert caught.value.status_code == 502
        assert CITIZEN not in caught.value.detail
    [request] = requests
    assert str(request.url) == mailer.BREVO_URL
    assert request.headers["api-key"] == "synthetic-brevo-key"
    assert "authorization" not in request.headers and request.headers["user-agent"]
    import json

    sent = json.loads(request.content)
    assert sent == {
        "sender": {"name": "DisasterOps", "email": "sender@example.org"},
        "to": [{"email": CITIZEN}],
        "subject": "Subject",
        "textContent": "Body",
    }
    for secret in (CITIZEN, "synthetic-brevo-key", "synthetic-resend-key"):
        assert secret not in caplog.text
    if status != 201:
        assert "provider=brevo" in caplog.text and "code=unauthorized" in caplog.text
        assert "echo <email>" in caplog.text


def test_brevo_needs_both_settings(settings):
    settings.resend_api_key = None
    settings.brevo_api_key = SecretStr("synthetic-brevo-key")
    assert mailer.provider(settings) is None
    settings.brevo_email_from = "sender@example.org"
    assert mailer.provider(settings) == "brevo"


@pytest.mark.parametrize("status", [200, 401, 403, 429])
def test_resend_request_and_redacted_errors(settings, monkeypatch, caplog, status):
    requests = []

    def provider(request):
        requests.append(request)
        return httpx.Response(status, json={"message": "echo " + CITIZEN})

    client_class = httpx.Client
    monkeypatch.setattr(
        mailer.httpx,
        "Client",
        lambda **kw: client_class(transport=httpx.MockTransport(provider), **kw),
    )
    caplog.set_level(logging.INFO)
    if status == 200:
        real_send_email(settings, CITIZEN, "Subject", "Body")
    else:
        with pytest.raises(HTTPException) as caught:
            real_send_email(settings, CITIZEN, "Subject", "Body")
        assert caught.value.status_code == 502
        assert CITIZEN not in caught.value.detail
    [request] = requests
    assert str(request.url) == mailer.RESEND_URL
    assert request.headers["authorization"] == "Bearer synthetic-resend-key"
    assert request.headers["user-agent"]
    assert CITIZEN not in caplog.text and "synthetic-resend-key" not in caplog.text


def test_postgres_concurrent_link_use(client, outbox, engine):
    if engine.dialect.name != "postgresql":
        pytest.skip("Requires TEST_DATABASE_URL")
    token = signup(client, outbox)
    with ThreadPoolExecutor(max_workers=4) as workers:
        statuses = list(workers.map(lambda _: accept(client, token).status_code, range(4)))
    assert statuses.count(200) == 1
    assert statuses.count(404) == 3
