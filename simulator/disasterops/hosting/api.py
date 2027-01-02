import csv
import io
import os
import re
from hmac import compare_digest
from typing import Annotated, Literal, Self, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import Field, ValidationError, model_validator
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from starlette.concurrency import run_in_threadpool

from disasterops.simulator.api import PREFIX, catalogue_router, read_json_body
from disasterops.simulator.browser_runs import (
    MAX_RUN_BYTES,
    BrowserRunRequest,
    browser_observations,
    execute_browser_run,
)
from disasterops.simulator.engine import AGENT_STRATEGY, RunTimeLimit, Strategy
from disasterops.simulator.scenarios import check_json_keys, validation_issues
from disasterops.simulator.schema import Scenario, ScenarioInput

from .comparison_pdf import comparison_pdf
from .database import neon_engine
from .storage import MAX_RESULT_BYTES, HostedStore, StorageError, canonical

NO_STORE = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43,128}")
OWNER_PATTERN = re.compile(r"[A-Za-z0-9_-]{1,128}")
Payload = TypeVar("Payload", bound=ScenarioInput)


class VersionRequest(ScenarioInput):
    scenario: Scenario
    source: Literal["variant", "import"]
    observations_json: str | None = None


class ComparisonRequest(ScenarioInput):
    version_id: UUID
    seed: Annotated[int, Field(ge=0, le=2_147_483_647)] | None = None
    strategies: Annotated[list[Strategy], Field(min_length=1, max_length=3)]

    @model_validator(mode="after")
    def distinct(self) -> Self:
        if len(set(self.strategies)) != len(self.strategies):
            raise ValueError("Select each strategy at most once")
        return self


async def _input(request: Request, model: type[Payload]) -> Payload:
    raw = await read_json_body(
        request, MAX_RUN_BYTES, "Hosted request exceeds the 321 KiB limit"
    )
    check_json_keys(raw, frozenset(model.model_fields))
    return model.model_validate_json(raw)


def _key(request: Request) -> str:
    try:
        return str(UUID(request.headers.get("idempotency-key", "")))
    except ValueError:
        raise HTTPException(422, "Idempotency-Key must be a UUID") from None


def _execute(
    store: HostedStore, version: dict, run: BrowserRunRequest, key: str
) -> dict:
    identifier, claimed = store.claim(
        version["key"], run.scenario.seed, run.strategies, key
    )
    if claimed:
        try:
            bundle = execute_browser_run(run)
            if len(canonical(bundle)) > MAX_RESULT_BYTES:
                store.finish(identifier, failure="result_limit")
            else:
                store.finish(identifier, bundle["runs"])
        except RunTimeLimit:
            store.finish(identifier, failure="time_limit")
        except SQLAlchemyError:
            raise
        except Exception:  # noqa: BLE001 - Finalize the lease without revealing internal details.
            store.finish(identifier, failure="execution_failed")
    return store.comparison(identifier)


def _status(comparison: dict) -> int:
    return 202 if comparison["status"] == "running" else 200


def _account_store(request: Request) -> HostedStore:
    return request.state.store


AccountStore = Annotated[HostedStore, Depends(_account_store)]


def create_hosted_app(engine: Engine, token: str) -> FastAPI:
    if not TOKEN_PATTERN.fullmatch(token):
        raise ValueError(
            "SIM_INTERNAL_TOKEN must be a generated URL-safe token, at least 43 characters"
        )
    app = FastAPI(
        title="DisasterOps AI private simulator",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )

    @app.middleware("http")
    async def authorize(request: Request, call_next):
        if request.method != "GET" or request.url.path != "/healthz":
            authorization = request.headers.getlist("authorization")
            candidate = (
                authorization[0][7:]
                if len(authorization) == 1 and authorization[0].startswith("Bearer ")
                else ""
            )
            if not TOKEN_PATTERN.fullmatch(candidate) or not compare_digest(
                candidate, token
            ):
                return JSONResponse(
                    {"detail": "Forbidden"}, status_code=403, headers=NO_STORE
                )
            owners = request.headers.getlist("x-simulator-owner")
            if len(owners) != 1 or not OWNER_PATTERN.fullmatch(owners[0]):
                return JSONResponse(
                    {"detail": "Verified account required"},
                    status_code=403,
                    headers=NO_STORE,
                )
            request.state.store = HostedStore(engine, owners[0])
        response = await call_next(request)
        response.headers.update(NO_STORE)
        return response

    @app.exception_handler(StorageError)
    async def storage_error(_request: Request, error: StorageError):
        return JSONResponse({"detail": str(error)}, status_code=error.status)

    @app.exception_handler(SQLAlchemyError)
    async def database_error(_request: Request, _error: SQLAlchemyError):
        return JSONResponse(
            {"detail": "Hosted storage is temporarily unavailable"}, status_code=503
        )

    @app.exception_handler(ValidationError)
    async def invalid_input(_request: Request, error: ValidationError):
        return JSONResponse({"detail": validation_issues(error)}, status_code=422)

    @app.get("/healthz")
    async def health() -> dict:
        return {"status": "ok"}

    app.include_router(catalogue_router())
    router = APIRouter(prefix=PREFIX)

    @router.post("/scenarios")
    async def save_scenario(request: Request, store: AccountStore):
        raw = await _input(request, VersionRequest)
        observations = None
        if raw.observations_json is not None:
            try:
                observations = browser_observations(
                    BrowserRunRequest(
                        scenario=raw.scenario,
                        strategies=[AGENT_STRATEGY],
                        observations_json=raw.observations_json,
                    )
                )
            except ValidationError:
                raise
            except ValueError as error:
                raise HTTPException(422, str(error)) from None
        return await run_in_threadpool(
            store.save_version,
            raw.scenario.model_dump(mode="json"),
            observations.model_dump(mode="json") if observations is not None else None,
            raw.source,
        )

    @router.get("/versions")
    def saved_versions(store: AccountStore):
        return store.list_versions()

    @router.get("/versions/{identifier}")
    def get_version(identifier: UUID, store: AccountStore):
        return store.version(str(identifier))

    @router.post("/comparisons")
    async def compare(request: Request, store: AccountStore):
        key = _key(request)
        raw = await _input(request, ComparisonRequest)
        version = await run_in_threadpool(store.version, str(raw.version_id))
        scenario = Scenario.model_validate(version["scenario"])
        if raw.seed is not None:
            scenario = scenario.model_copy(update={"seed": raw.seed})
        observations = (
            version["observations"] if AGENT_STRATEGY in raw.strategies else None
        )
        run = BrowserRunRequest(
            scenario=scenario,
            strategies=raw.strategies,
            observations_json=canonical(observations).decode()
            if observations is not None
            else None,
        )
        result = await run_in_threadpool(_execute, store, version, run, key)
        return JSONResponse(result, status_code=_status(result))

    @router.get("/comparisons")
    def history(store: AccountStore):
        return store.list_comparisons()

    @router.get("/comparisons/{identifier}")
    def get_comparison(identifier: UUID, store: AccountStore):
        return store.comparison(str(identifier))

    @router.get("/comparisons/{identifier}/exports/{format}")
    def export_comparison(
        identifier: UUID, format: Literal["csv", "json", "pdf"], store: AccountStore
    ):
        result = store.comparison(str(identifier))
        if result["status"] != "completed":
            raise HTTPException(409, "Only completed comparisons have exports")
        bundle = result["bundle"]
        headers = {
            "Content-Disposition": f'attachment; filename="comparison-{identifier}.{format}"'
        }
        if format == "json":
            return JSONResponse(bundle, headers=headers)
        if format == "pdf":
            return Response(
                comparison_pdf(bundle), media_type="application/pdf", headers=headers
            )
        output = io.StringIO(newline="")
        writer = csv.writer(output, lineterminator="\n")
        for index, (strategy, run) in enumerate(bundle["runs"].items()):
            rows = csv.reader(io.StringIO(run["csv"]))
            fields = next(rows)
            if index == 0:
                writer.writerow(["strategy", *fields])
            writer.writerows((strategy, *row) for row in rows)
        return Response(output.getvalue(), media_type="text/csv", headers=headers)

    @router.post("/runs")
    async def browser_run(request: Request, store: AccountStore):
        key = _key(request)
        run = await _input(request, BrowserRunRequest)
        try:
            observations = browser_observations(run)
        except ValidationError:
            raise
        except ValueError as error:
            raise HTTPException(422, str(error)) from None
        version = await run_in_threadpool(
            store.save_version,
            run.scenario.model_dump(mode="json"),
            observations.model_dump(mode="json") if observations is not None else None,
            "run",
        )
        result = await run_in_threadpool(_execute, store, version, run, key)
        if result["status"] == "completed":
            return result["bundle"]
        if result["status"] == "failed":
            return JSONResponse(
                {
                    "detail": "Hosted simulation failed",
                    "comparison_id": result["key"],
                    "failure": result["error"],
                },
                status_code=504
                if result["error"] in {"time_limit", "interrupted"}
                else 422,
            )
        return JSONResponse(
            {"detail": "Comparison is running", "comparison_id": result["key"]},
            status_code=202,
        )

    app.include_router(router)
    return app


def create_app() -> FastAPI:
    token = os.environ.get("SIM_INTERNAL_TOKEN", "")
    return create_hosted_app(neon_engine(os.environ.get("DATABASE_URL", "")), token)
