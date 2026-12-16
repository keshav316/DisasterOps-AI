import json
from uuid import uuid4

import httpx
import pytest
from conftest import CITIZEN, login, provision, register
from pydantic import SecretStr

from disasterops.services import ai_agent

API = "/api/v1"
POINT = {"latitude": 28.6329, "longitude": 77.2196}

OVERPASS = {
    "elements": [
        {"type": "area", "tags": {"admin_level": "4", "name": "दिल्ली", "name:en": "Delhi"}},
        {"type": "area", "tags": {"admin_level": "8", "name": "New Delhi"}},
        {"type": "node", "lat": 28.6400, "lon": 77.2200, "tags": {"amenity": "hospital", "name": "Far Hospital"}},
        {"type": "way", "center": {"lat": 28.6335, "lon": 77.2190},
         "tags": {"amenity": "hospital", "name": "Near Hospital", "emergency": "yes"}},
        {"type": "node", "tags": {"amenity": "hospital"}},  # no coordinates: skipped
    ]
}
TAVILY = {
    "results": [
        {"title": "Flooding hits central Delhi", "url": "https://news.example.org/a",
         "content": "Heavy rain flooded Connaught Place.", "published_date": "2026-12-15"},
        {"title": "Unrelated", "url": "javascript:alert(1)", "content": "x"},
        {"title": "Weather update", "url": "https://news.example.org/b", "content": "Rain."},
    ]
}


def model_answer(**overrides):
    answer = {
        "verdict": "LIKELY_REAL",
        "confidence": 82,
        "event_type": "flood",
        "summary": "News reports flooding in central Delhi today.",
        "evidence": [1],
        "suggested_priority": 1,
    } | overrides
    return {"choices": [{"message": {"content": json.dumps(answer)}}]}


@pytest.fixture
def ai_on(settings):
    settings.groq_api_key = SecretStr("synthetic-groq-key")
    settings.tavily_api_key = SecretStr("synthetic-tavily-key")
    settings.overpass_url = "https://overpass.invalid/api/interpreter"
    return settings


@pytest.fixture
def fake_apis(monkeypatch):
    calls = []
    replies = {"groq": (200, model_answer()), "tavily": (200, TAVILY), "overpass": (200, OVERPASS)}

    def handler(request):
        host = request.url.host
        name = "groq" if "groq" in host else "tavily" if "tavily" in host else "overpass"
        calls.append((name, request))
        reply = replies[name]
        status, body = reply.pop(0) if isinstance(reply, list) else reply
        return httpx.Response(status, json=body)

    monkeypatch.setattr(ai_agent, "OVERPASS_RETRY_WAITS_S", (0, 0))  # no real waiting in tests
    client_class = httpx.Client
    monkeypatch.setattr(
        ai_agent.httpx, "Client", lambda **kw: client_class(transport=httpx.MockTransport(handler), **kw)
    )
    return calls, replies


def sos(client, message="Water rising fast, 3 people on the roof", **point):
    body = {"request_id": str(uuid4()), "message": message, **(point or POINT)}
    response = client.post(API + "/citizen/sos", json=body)
    assert response.status_code == 201, response.text
    return response.json()["report_id"]


def dispatcher_view(client, engine, report_id):
    provision(engine, "triage_dispatcher", "dispatcher") if not getattr(engine, "_d", False) else None
    engine._d = True
    login(client, "triage_dispatcher")
    return next(r for r in client.get(API + "/rescue/reports").json() if r["id"] == report_id)


def test_sos_is_acknowledged_then_triaged(client, outbox, engine, ai_on, fake_apis):
    calls, _ = fake_apis
    register(client, outbox)
    login(client, CITIZEN)
    report_id = sos(client)
    own = client.get(API + "/citizen/sos/" + report_id).json()
    assert "insight" not in own  # citizens never see the AI verdict

    insight = dispatcher_view(client, engine, report_id)["insight"]
    assert insight["status"] == "DONE" and insight["verdict"] == "LIKELY_REAL"
    assert insight["confidence"] == 82 and insight["suggested_priority"] == 1
    assert insight["place"] == "New Delhi, Delhi"
    assert [h["name"] for h in insight["hospitals"]] == ["Near Hospital", "Far Hospital"]
    assert insight["hospitals"][0]["emergency"] is True
    assert [s["url"] for s in insight["sources"]] == ["https://news.example.org/a", "https://news.example.org/b"]
    assert [s["cited"] for s in insight["sources"]] == [True, False]

    tavily = json.loads(next(r for n, r in calls if n == "tavily").content)
    assert tavily["query"] == "flood New Delhi, Delhi" and tavily["topic"] == "news"
    assert "roof" not in tavily["query"]  # the SOS text is not sent to the search engine
    groq = json.loads(next(r for n, r in calls if n == "groq").content)
    assert groq["response_format"]["json_schema"]["strict"] is True
    facts = json.loads(groq["messages"][1]["content"])
    assert facts["report"]["sos_text_untrusted"].startswith("Water rising")
    assert facts["report"]["approximate_location"] == [28.63, 77.22]
    assert "untrusted" in groq["messages"][0]["content"]


def test_model_output_is_validated(client, outbox, engine, ai_on, fake_apis):
    _, replies = fake_apis
    register(client, outbox)
    login(client, CITIZEN)
    replies["groq"] = (200, model_answer(evidence=[7, -1], confidence=250, suggested_priority=0))
    report_id = sos(client)
    insight = dispatcher_view(client, engine, report_id)["insight"]
    # A "real" verdict without a valid citation is downgraded.
    assert insight["verdict"] == "UNCERTAIN"
    assert insight["confidence"] == 100 and insight["suggested_priority"] == 1
    assert not any(s["cited"] for s in insight["sources"])


@pytest.mark.parametrize(
    "groq_reply, error",
    [
        ((429, {"error": "rate"}), "groq_429"),
        ((200, model_answer(verdict="DEFINITELY_FAKE")), "groq_bad_verdict"),
        ((200, {"choices": [{"message": {"content": "not json"}}]}), "groq_bad_json"),
    ],
)
def test_ai_failures_never_block_or_hide_the_report(
    client, outbox, engine, ai_on, fake_apis, groq_reply, error
):
    _, replies = fake_apis
    replies["groq"] = groq_reply
    register(client, outbox)
    login(client, CITIZEN)
    report_id = sos(client)
    row = dispatcher_view(client, engine, report_id)
    assert row["message"].startswith("Water rising")  # still in the queue
    assert row["insight"]["status"] == "FAILED" and row["insight"]["error"] == error
    assert row["insight"]["verdict"] is None
    assert row["insight"]["hospitals"]  # hospitals still found


def test_map_failure_still_runs_the_news_check(client, outbox, engine, ai_on, fake_apis):
    _, replies = fake_apis
    replies["overpass"] = (504, {})
    register(client, outbox)
    login(client, CITIZEN)
    insight = dispatcher_view(client, engine, sos(client))["insight"]
    assert insight["status"] == "DONE" and insight["error"] == "overpass_HTTPStatusError"
    assert insight["place"] is None and insight["hospitals"] == []


def test_busy_map_server_is_retried(client, outbox, engine, ai_on, fake_apis):
    calls, replies = fake_apis
    replies["overpass"] = [(502, {}), (429, {}), (200, OVERPASS)]
    register(client, outbox)
    login(client, CITIZEN)
    insight = dispatcher_view(client, engine, sos(client))["insight"]
    assert insight["place"] == "New Delhi, Delhi" and insight["error"] is None
    assert sum(name == "overpass" for name, _ in calls) == 3


def test_without_keys_only_hospitals_are_found(client, outbox, engine, settings, fake_apis):
    calls, _ = fake_apis
    settings.overpass_url = "https://overpass.invalid/api/interpreter"
    register(client, outbox)
    login(client, CITIZEN)
    insight = dispatcher_view(client, engine, sos(client))["insight"]
    assert insight["status"] == "SKIPPED" and insight["error"] == "ai_not_configured"
    assert len(insight["hospitals"]) == 2
    assert {name for name, _ in calls} == {"overpass"}


def test_disabled_entirely_creates_no_insight(client, outbox, engine, fake_apis):
    calls, _ = fake_apis
    register(client, outbox)
    login(client, CITIZEN)
    assert dispatcher_view(client, engine, sos(client))["insight"] is None
    assert calls == []


def test_rerun_is_for_dispatchers_and_not_while_running(client, outbox, engine, ai_on, fake_apis):
    _, replies = fake_apis
    replies["groq"] = (500, {})
    register(client, outbox)
    login(client, CITIZEN)
    report_id = sos(client)
    url = API + f"/rescue/reports/{report_id}/analyse"
    assert client.post(url).status_code == 403
    assert dispatcher_view(client, engine, report_id)["insight"]["status"] == "FAILED"
    replies["groq"] = (200, model_answer())
    assert client.post(url).status_code == 202
    assert dispatcher_view(client, engine, report_id)["insight"]["status"] == "DONE"
    assert client.post(API + f"/rescue/reports/{uuid4()}/analyse").status_code == 404
    from sqlalchemy import update
    from sqlalchemy.orm import Session

    from disasterops.models import ReportInsight, now

    with Session(engine) as db:
        db.execute(update(ReportInsight).values(status="PENDING", updated_at=now()))
        db.commit()
    assert client.post(url).status_code == 409


def test_responders_get_hospitals_with_their_assignments(client, outbox, engine, ai_on, fake_apis):
    register(client, outbox)
    login(client, CITIZEN)
    report_id = sos(client)
    dispatcher_view(client, engine, report_id)
    incident = client.post(API + "/rescue/incidents", json={"report_id": report_id}).json()["id"]
    provision(engine, "triage_responder", "responder")
    client.post(API + f"/rescue/incidents/{incident}/assignments", json={"responder_username": "triage_responder"})
    login(client, "triage_responder")
    [assignment] = client.get(API + "/rescue/assignments").json()
    assert assignment["report"]["insight"]["hospitals"][0]["name"] == "Near Hospital"


def test_event_hint_reads_common_words():
    assert ai_agent.event_hint("Paani bhar gaya, flood in street") == "flood"
    assert ai_agent.event_hint("आग लगी है") == "fire"
    assert ai_agent.event_hint("please help") == "disaster OR emergency"
    assert ai_agent.event_hint(None) == "disaster OR emergency"


def test_sms_reports_are_triaged_once(client, engine, ai_on, fake_apis):
    from test_workflows import sign, sms_event

    calls, _ = fake_apis
    raw = sms_event("DISASTEROPS SOS Lat: 28.632900 Lon: 77.219600 flood", "triage-sms-1")
    url = API + "/sms/gateway/webhook"
    assert client.post(url, content=raw, headers=sign(raw)).json() == {"status": "acknowledged"}
    assert client.post(url, content=raw, headers=sign(raw)).json() == {"status": "duplicate_ignored"}
    provision(engine, "sms_dispatcher", "dispatcher")
    login(client, "sms_dispatcher")
    [row] = client.get(API + "/rescue/reports").json()
    assert row["insight"]["status"] == "DONE" and row["insight"]["place"] == "New Delhi, Delhi"
    assert sum(name == "groq" for name, _ in calls) == 1  # the retry did not run it again
