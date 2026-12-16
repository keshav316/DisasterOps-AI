import base64
import json
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from conftest import CITIZEN, PASSWORD, link_token, login, provision
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from disasterops.models import Account, CitizenEmail
from disasterops.routers.google import FLOW_COOKIE
from disasterops.services import google

API = "/api/v1"
CLIENT_ID = "synthetic-client.apps.googleusercontent.com"


@pytest.fixture
def google_on(settings):
    settings.google_client_id = CLIENT_ID
    settings.google_client_secret = SecretStr("synthetic-google-secret")
    return settings


def id_token(**claims):
    def part(value):
        return base64.urlsafe_b64encode(json.dumps(value).encode()).rstrip(b"=").decode()

    return f"{part({'alg': 'RS256'})}.{part(claims)}.signature"


def fake_google(monkeypatch, make_claims, status=200):
    """Stub Google's token endpoint. make_claims receives the expected nonce."""
    calls = []

    def handler(request):
        form = parse_qs(request.content.decode())
        calls.append(form)
        if status != 200:
            return httpx.Response(status, json={"error": "invalid_grant"})
        return httpx.Response(200, json={"id_token": id_token(**make_claims(calls))})

    client_class = httpx.Client
    monkeypatch.setattr(
        google.httpx,
        "Client",
        lambda **kw: client_class(transport=httpx.MockTransport(handler), **kw),
    )
    return calls


def begin(client):
    response = client.get(API + "/auth/google/start", follow_redirects=False)
    assert response.status_code == 303
    location = urlsplit(response.headers["location"])
    params = {k: v[0] for k, v in parse_qs(location.query).items()}
    cookie = response.headers["set-cookie"].lower()
    for attribute in ("httponly", "secure", "samesite=lax", "path=/api/v1/auth/google"):
        assert attribute in cookie
    return location, params


def good_claims(nonce, email=CITIZEN, **extra):
    return {
        "iss": "https://accounts.google.com",
        "aud": CLIENT_ID,
        "exp": time.time() + 300,
        "nonce": nonce,
        "email": email,
        "email_verified": True,
    } | extra


def nonce_of(client):
    return client.cookies.get(FLOW_COOKIE).split(".")[1]


def test_new_user_signs_up_with_google_in_one_step(client, google_on, monkeypatch, engine):
    location, params = begin(client)
    assert f"{location.scheme}://{location.netloc}{location.path}" == google.AUTH_URL
    assert params["client_id"] == CLIENT_ID
    assert params["redirect_uri"] == "https://testserver/api/v1/auth/google/callback"
    assert params["code_challenge_method"] == "S256" and params["scope"] == "openid email"
    nonce = nonce_of(client)
    calls = fake_google(monkeypatch, lambda _: good_claims(nonce, email="New.User@Example.com"))

    done = client.get(
        API + "/auth/google/callback",
        params={"code": "synthetic-code", "state": params["state"]},
        follow_redirects=False,
    )
    assert done.status_code == 303 and done.headers["location"] == "/"
    sent = calls[0]
    assert sent["code_verifier"][0] and sent["client_secret"] == ["synthetic-google-secret"]
    me = client.get(API + "/auth/me").json()
    assert me["email"] == "new.user@example.com" and me["role"] == "citizen"
    with Session(engine) as db:
        account = db.scalar(select(Account).join(CitizenEmail))
        assert account.password_hash.startswith("$argon2id$")


def test_google_signs_into_the_existing_email_account(
    client, outbox, google_on, monkeypatch, engine
):
    from conftest import register

    register(client, outbox)
    client.post(API + "/auth/logout")
    _, params = begin(client)
    nonce = nonce_of(client)
    fake_google(monkeypatch, lambda _: good_claims(nonce))
    client.get(
        API + "/auth/google/callback",
        params={"code": "c", "state": params["state"]},
        follow_redirects=False,
    )
    assert client.get(API + "/auth/me").json()["email"] == CITIZEN
    with Session(engine) as db:
        assert len(db.scalars(select(CitizenEmail)).all()) == 1
    client.post(API + "/auth/logout")
    login(client, CITIZEN)  # the password still works


def test_google_completes_a_pending_email_signup(client, outbox, google_on, monkeypatch):
    client.post(API + "/auth/register", json={"email": CITIZEN, "password": PASSWORD})
    pending = link_token(outbox[-1])
    _, params = begin(client)
    nonce = nonce_of(client)
    fake_google(monkeypatch, lambda _: good_claims(nonce))
    client.get(
        API + "/auth/google/callback",
        params={"code": "c", "state": params["state"]},
        follow_redirects=False,
    )
    assert client.get(API + "/auth/me").json()["email"] == CITIZEN
    # The earlier emailed link can no longer create a second account.
    stale = client.post(
        API + "/live/accept", json={"token": pending, "password": PASSWORD, "share": False}
    )
    assert stale.status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"email_verified": False},
        {"aud": "someone-else.apps.googleusercontent.com"},
        {"iss": "https://evil.example"},
        {"exp": 1},
        {"nonce": "replayed"},
        {"email": "not-an-email"},
    ],
)
def test_untrustworthy_google_answers_are_refused(client, google_on, monkeypatch, bad):
    _, params = begin(client)
    nonce = nonce_of(client)
    fake_google(monkeypatch, lambda _: good_claims(nonce) | bad)
    done = client.get(
        API + "/auth/google/callback",
        params={"code": "c", "state": params["state"]},
        follow_redirects=False,
    )
    assert done.headers["location"] == "/#google=failed"
    assert client.get(API + "/auth/me").status_code == 401


def test_forged_or_cancelled_callbacks_do_not_sign_in(client, google_on, monkeypatch):
    calls = fake_google(monkeypatch, lambda _: {})
    url = API + "/auth/google/callback"
    no_flow = client.get(url, params={"code": "c", "state": "s"}, follow_redirects=False)
    assert no_flow.headers["location"] == "/#google=failed"
    begin(client)
    wrong_state = client.get(
        url, params={"code": "c", "state": "attacker"}, follow_redirects=False
    )
    assert wrong_state.headers["location"] == "/#google=failed"
    cancelled = client.get(url, params={"error": "access_denied"}, follow_redirects=False)
    assert cancelled.headers["location"] == "/#google=cancelled"
    assert calls == [] and client.get(API + "/auth/me").status_code == 401


def test_rejected_code_exchange(client, google_on, monkeypatch, caplog):
    _, params = begin(client)
    fake_google(monkeypatch, lambda _: {}, status=400)
    done = client.get(
        API + "/auth/google/callback",
        params={"code": "c", "state": params["state"]},
        follow_redirects=False,
    )
    assert done.headers["location"] == "/#google=failed"
    assert "token_rejected_400_invalid_grant" in caplog.text
    assert "synthetic-google-secret" not in caplog.text


def test_staff_email_cannot_use_google(client, google_on, monkeypatch, engine):
    provision(engine, "dispatcher_g", "dispatcher")
    with Session(engine) as db:
        staff = db.scalar(select(Account).where(Account.username == "dispatcher_g"))
        db.add(CitizenEmail(account_id=staff.id, email="hq@example.org"))
        db.commit()
    _, params = begin(client)
    nonce = nonce_of(client)
    fake_google(monkeypatch, lambda _: good_claims(nonce, email="hq@example.org"))
    done = client.get(
        API + "/auth/google/callback",
        params={"code": "c", "state": params["state"]},
        follow_redirects=False,
    )
    assert done.headers["location"] == "/#google=staff"
    assert client.get(API + "/auth/me").status_code == 401


def test_disabled_without_settings_and_config_flag(client, google_on):
    assert client.get(API + "/config").json()["google_sign_in"] is True
    google_on.google_client_secret = None
    assert client.get(API + "/config").json()["google_sign_in"] is False
    start = client.get(API + "/auth/google/start", follow_redirects=False)
    assert start.headers["location"] == "/#google=disabled"


def test_start_moves_to_the_configured_address(app, google_on):
    from fastapi.testclient import TestClient

    with TestClient(app, base_url="https://other-host") as other:
        moved = other.get(API + "/auth/google/start", follow_redirects=False)
    assert moved.headers["location"] == "https://testserver/api/v1/auth/google/start"
