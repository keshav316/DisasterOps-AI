import csv
import importlib
import io
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import insert, text, update

from disasterops.hosting import api, schema_v1
from disasterops.hosting.database import neon_engine
from disasterops.hosting.schema_v2 import comparisons
from disasterops.hosting.storage import HostedStore
from disasterops.simulator.agent_providers import Endpoint
from disasterops.simulator.scenarios import BUNDLED_SCENARIOS, load_scenario

PREFIX = "/api/v1/sim"
OWNER = "account_a"


def test_vercel_routes_only_to_frontend_with_a_private_api_binding():
    config_file = Path(__file__).resolve().parents[1] / "vercel.json"
    config = json.loads(config_file.read_text(encoding="utf-8"))
    assert config["rewrites"] == [
        {"source": "/(.*)", "destination": {"service": "frontend"}}
    ]
    assert config["services"]["frontend"]["bindings"] == [
        {
            "type": "service",
            "service": "app",
            "format": "url",
            "env": "SIM_API_INTERNAL_URL",
        }
    ]
    assert config["services"]["app"]["entrypoint"] == "app:app"
    assert "functions" not in config


@pytest.fixture
def hosted(database):
    token = token_urlsafe(32)
    store = HostedStore(database, OWNER)
    app = api.create_hosted_app(database, token)
    with TestClient(app, base_url="https://private-api.example") as client:
        yield (
            client,
            store,
            {
                "Authorization": f"Bearer {token}",
                "X-Simulator-Owner": OWNER,
            },
        )


def flood():
    return load_scenario(BUNDLED_SCENARIOS["flood-v1"]).model_dump(mode="json")


def save(client, headers, scenario):
    response = client.post(
        PREFIX + "/scenarios",
        headers=headers,
        json={"scenario": scenario, "source": "variant"},
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_direct_api_access_requires_proxy_credential(hosted):
    client, _, authorized = hosted
    for method, path in (
        ("GET", "/"),
        ("GET", PREFIX + "/schema"),
        ("GET", PREFIX + "/scenarios/flood-v1"),
        ("GET", PREFIX + "/comparisons"),
        ("POST", PREFIX + "/scenarios/validate"),
        ("POST", PREFIX + "/scenarios"),
        ("POST", PREFIX + "/runs"),
        ("GET", PREFIX + f"/comparisons/{uuid4()}/exports/csv"),
    ):
        assert client.request(method, path).status_code == 403
    assert client.get("/healthz").json() == {"status": "ok"}
    response = client.get(
        PREFIX + "/scenarios", headers={"Authorization": f"Bearer {token_urlsafe(32)}"}
    )
    assert response.status_code == 403
    response = client.get(PREFIX + "/scenarios", headers=authorized)
    assert (
        response.status_code == 200
        and response.headers["cache-control"] == "private, no-store"
    )
    assert client.get("/openapi.json", headers=authorized).status_code == 404
    token_only = {"Authorization": authorized["Authorization"]}
    for owners in (
        [],
        [("X-Simulator-Owner", "bad owner")],
        [("X-Simulator-Owner", OWNER)] * 2,
    ):
        assert (
            client.get(
                PREFIX + "/versions", headers=list(token_only.items()) + owners
            ).status_code
            == 403
        )


def test_vercel_entry_point_keeps_catalogue_behind_server_credential(monkeypatch):
    token = token_urlsafe(32)
    database_password = token_urlsafe(24)
    monkeypatch.setenv("SIM_INTERNAL_TOKEN", token)
    monkeypatch.setenv(
        "DATABASE_URL",
        f"postgresql://test_role:{database_password}@ep-example-pooler.us-east-1.aws.neon.tech/test_db",
    )
    entry_point = importlib.import_module("app")
    with TestClient(entry_point.app) as client:
        assert client.get(PREFIX + "/scenarios").status_code == 403
        response = client.get(
            PREFIX + "/scenarios",
            headers={"Authorization": f"Bearer {token}", "X-Simulator-Owner": OWNER},
        )
        assert response.status_code == 200
        assert response.json()[0]["id"] == "flood-v1"


def test_hosted_versions_comparison_idempotency_exports_and_fixture_mode(
    hosted, monkeypatch
):
    client, store, authorized = hosted
    monkeypatch.setenv("LLM_MODE", "hosted")

    def no_model(*_args):
        pytest.fail("Hosted fixture workflow attempted a model-provider call")

    monkeypatch.setattr(Endpoint, "generate", no_model)
    first = save(client, authorized, flood())
    assert save(client, authorized, flood())["key"] == first["key"]
    second = save(client, authorized, flood() | {"title": "Flood updated"})
    assert (first["revision"], second["revision"]) == (1, 2)
    assert store.version(first["key"])["scenario"]["title"] != "Flood updated"
    headers = authorized | {"Idempotency-Key": str(uuid4())}
    request = {
        "scenario": flood(),
        "strategies": ["nearest-reachable", "ortools", "agent-assisted"],
        "use_fixture_observations": True,
    }
    response = client.post(PREFIX + "/runs", headers=headers, json=request)
    assert response.status_code == 200, response.text
    bundle = response.json()
    identifier = bundle["comparison_id"]
    assert (
        bundle["runs"]["agent-assisted"]["manifest"]["agent"]["requested_mode"]
        == "fixture"
    )
    assert client.post(PREFIX + "/runs", headers=headers, json=request).json() == bundle
    changed = request | {"scenario": flood() | {"seed": 51}}
    assert (
        client.post(PREFIX + "/runs", headers=headers, json=changed).status_code == 409
    )
    with TestClient(
        api.create_hosted_app(store.engine, authorized["Authorization"].split()[1])
    ) as restarted:
        detail = restarted.get(
            PREFIX + f"/comparisons/{identifier}", headers=authorized
        )
        assert detail.json()["bundle"] == bundle
        assert (
            restarted.get(PREFIX + "/comparisons", headers=authorized).json()[0][
                "status"
            ]
            == "completed"
        )
        exported = restarted.get(
            PREFIX + f"/comparisons/{identifier}/exports/json", headers=authorized
        )
        assert exported.json() == bundle
        response = restarted.get(
            PREFIX + f"/comparisons/{identifier}/exports/csv", headers=authorized
        )
        assert len(list(csv.DictReader(io.StringIO(response.text)))) == 60


def test_private_workspaces_and_pdf(hosted, monkeypatch):
    client, _, first = hosted
    second = first | {"X-Simulator-Owner": "account_b"}
    version = save(client, first, flood())
    assert client.get(PREFIX + "/versions", headers=second).json() == []
    assert (
        client.get(PREFIX + f"/versions/{version['key']}", headers=second).status_code
        == 404
    )
    payload = {"version_id": version["key"], "strategies": ["nearest-reachable"]}
    key = str(uuid4())
    first |= {"Idempotency-Key": key}
    second |= {"Idempotency-Key": key}
    assert (
        client.post(PREFIX + "/comparisons", headers=second, json=payload).status_code
        == 404
    )
    own_version = save(client, second, flood())
    assert own_version["revision"] == 1 and own_version["key"] != version["key"]
    monkeypatch.setattr(
        Endpoint, "generate", lambda *_args: pytest.fail("Unexpected model request")
    )
    response = client.post(PREFIX + "/comparisons", headers=first, json=payload)
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "completed", response.text
    path = PREFIX + f"/comparisons/{response.json()['key']}"
    assert client.get(PREFIX + "/comparisons", headers=second).json() == []
    assert client.get(path, headers=second).status_code == 404
    for kind in ("csv", "json", "pdf"):
        assert client.get(f"{path}/exports/{kind}", headers=second).status_code == 404
    pdf = client.get(f"{path}/exports/pdf", headers=first)
    assert pdf.status_code == 200, pdf.text[:200]
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["cache-control"] == "private, no-store"
    assert ".pdf" in pdf.headers["content-disposition"]
    assert pdf.content.startswith(b"%PDF-") and b"/Count 3" in pdf.content
    assert client.get(f"{path}/exports/pdf", headers=first).content == pdf.content
    other = client.post(
        PREFIX + "/comparisons",
        headers=second,
        json=payload | {"version_id": own_version["key"]},
    )
    assert other.status_code == 200, other.text
    assert other.json()["status"] == "completed", other.text
    assert other.json()["key"] != response.json()["key"]


@pytest.mark.parametrize("database", ["0001_hosted_simulator"], indirect=True)
def test_workspace_migration_preserves_shared_records_and_revokes_archive_access(
    database,
):
    scenario_id, version_id, comparison_id = (str(uuid4()) for _ in range(3))
    created = datetime.now(UTC)
    grants = Path("hosted_migrations/grant_runtime.sql").read_text(encoding="utf-8")
    with database.begin() as connection:
        connection.execute(
            text("""
            DO $$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sim_runtime') THEN
                    CREATE ROLE sim_runtime;
                END IF;
            END $$;
        """)
        )
        connection.exec_driver_sql(grants)
        connection.execute(
            insert(schema_v1.scenarios),
            {
                "id": scenario_id,
                "slug": "flood-v1",
                "created": created,
            },
        )
        connection.execute(
            insert(schema_v1.versions),
            {
                "id": version_id,
                "scenario_id": scenario_id,
                "revision": 1,
                "schema_version": 1,
                "content_hash": "f" * 64,
                "payload": flood(),
                "payload_bytes": 1024,
                "source": "variant",
                "listed": True,
                "created": created,
            },
        )
        connection.execute(
            insert(schema_v1.comparisons),
            {
                "id": comparison_id,
                "version_id": version_id,
                "idempotency_key": str(uuid4()),
                "request_hash": "a" * 64,
                "seed": 1,
                "strategies": ["nearest-reachable"],
                "status": "completed",
                "started": created,
                "finished": created,
            },
        )
        connection.execute(
            insert(schema_v1.strategy_runs),
            {
                "comparison_id": comparison_id,
                "strategy": "nearest-reachable",
                "result": {"fixture": "legacy"},
            },
        )
    config = Config("alembic-hosted.ini")
    with database.connect() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "head")
    with database.begin() as connection:
        connection.exec_driver_sql(grants)
        for table in ("scenarios", "scenario_versions", "comparisons", "strategy_runs"):
            assert (
                connection.scalar(
                    text(f"SELECT count(*) FROM simulator_archive.{table}")
                )
                == 1
            )
            assert (
                connection.scalar(text(f"SELECT count(*) FROM simulator.{table}")) == 0
            )
            assert not connection.scalar(
                text(
                    "SELECT has_table_privilege('sim_runtime', :table_name, 'SELECT')"
                ),
                {"table_name": f"simulator_archive.{table}"},
            )
        assert not connection.scalar(
            text(
                "SELECT has_schema_privilege('sim_runtime', 'simulator_archive', 'USAGE')"
            )
        )
        assert connection.scalar(
            text(
                "SELECT result FROM simulator_archive.strategy_runs WHERE comparison_id = :comparison"
            ),
            {"comparison": comparison_id},
        ) == {"fixture": "legacy"}
        connection.execute(text("SET LOCAL ROLE sim_runtime"))
        assert connection.scalar(text("SELECT count(*) FROM simulator.scenarios")) == 0


def test_comparison_claim_conflicts_and_interrupted_recovery(
    hosted, database, monkeypatch
):
    client, store, authorized = hosted
    version = save(client, authorized, flood())
    first_key = str(uuid4())
    started, release = threading.Event(), threading.Event()
    original = api.execute_browser_run

    def waiting(request):
        started.set()
        assert release.wait(timeout=10)
        return original(request)

    monkeypatch.setattr(api, "execute_browser_run", waiting)
    request = {"version_id": version["key"], "strategies": ["nearest-reachable"]}
    headers = authorized | {"Idempotency-Key": first_key}
    route = PREFIX + "/comparisons"
    with ThreadPoolExecutor() as workers:
        first = workers.submit(client.post, route, headers=headers, json=request)
        try:
            assert started.wait(timeout=5)
            repeat = client.post(route, headers=headers, json=request)
            assert repeat.status_code == 202 and repeat.json()["status"] == "running"
            busy = client.post(
                route,
                headers=authorized | {"Idempotency-Key": str(uuid4())},
                json=request,
            )
            assert busy.status_code == 429
        finally:
            release.set()
        assert first.result().json()["status"] == "completed"

    aborted, _ = store.claim(version["key"], 42, ["nearest-reachable"], str(uuid4()))
    with database.begin() as connection:
        connection.execute(
            update(comparisons)
            .where(comparisons.c.id == aborted)
            .values(started=datetime.now(UTC) - timedelta(minutes=2))
        )
    assert (
        client.get(PREFIX + f"/comparisons/{aborted}", headers=authorized).json()[
            "error"
        ]
        == "interrupted"
    )
    assert (
        client.post(
            route, headers=authorized | {"Idempotency-Key": str(uuid4())}, json=request
        ).json()["status"]
        == "completed"
    )


def test_neon_requires_distinct_pooled_runtime_and_direct_migration_hosts():
    auth = f"postgresql://simulator:{token_urlsafe(16)}@"
    pooled = auth + "ep-example-pooler.us-east-1.aws.neon.tech/demo?sslmode=disable"
    direct = auth + "ep-example.us-east-1.aws.neon.tech/demo"
    assert neon_engine(pooled).url.query == {}
    assert (
        neon_engine(direct, migration=True).url.host
        == "ep-example.us-east-1.aws.neon.tech"
    )
    with pytest.raises(ValueError, match="pooled runtime"):
        neon_engine(direct)
    with pytest.raises(ValueError, match="direct migration"):
        neon_engine(pooled, migration=True)
