import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.engine import Connection, Engine

from .schema_v2 import comparisons, gate, scenarios, strategy_runs, versions

MAX_VERSIONS = 128
MAX_COMPARISONS = 64
MAX_USER_VERSIONS = 16
MAX_USER_COMPARISONS = 8
MAX_RESULT_BYTES = 2 * 1024 * 1024
MAX_LIBRARY_BYTES = 2 * 1024 * 1024
MAX_VERSION_BYTES = 321 * 1024
LEASE = timedelta(seconds=45)


def canonical(value: object) -> bytes:
    return json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()


class StorageError(Exception):
    def __init__(self, status: int, detail: str):
        self.status = status
        super().__init__(detail)


def _lock(connection: Connection) -> None:
    # Transaction-scoped row lock works with the Neon transaction pooler.
    connection.execute(select(gate.c.id).with_for_update()).scalar_one()


def _expire(connection: Connection, now: datetime) -> None:
    connection.execute(
        update(comparisons)
        .where(
            comparisons.c.status == "running",
            comparisons.c.started <= now - LEASE,
        )
        .values(status="failed", finished=now, failure_code="interrupted")
    )


def _timestamp(value: datetime) -> str:
    return (value if value.tzinfo else value.replace(tzinfo=UTC)).isoformat()


def _version(row) -> dict:
    return {
        "key": row.id,
        "revision": row.revision,
        "created": _timestamp(row.created),
        "source": row.source,
        **row.payload,
    }


class HostedStore:
    def __init__(self, engine: Engine, owner: str):
        self.engine = engine
        self.owner = owner

    def save_version(
        self, scenario: dict, observations: dict | None, source: str
    ) -> dict:
        payload = {"scenario": scenario, "observations": observations}
        encoded = canonical(payload)
        if len(encoded) > MAX_VERSION_BYTES:
            raise StorageError(
                413, "Saved scenario and evidence exceed the hosted size limit"
            )
        digest = sha256(encoded).hexdigest()
        now = datetime.now(UTC)
        with self.engine.begin() as connection:
            _lock(connection)
            scenario_id = connection.scalar(
                select(scenarios.c.id).where(
                    scenarios.c.owner_id == self.owner,
                    scenarios.c.slug == scenario["id"],
                )
            )
            if scenario_id is None:
                scenario_id = str(uuid4())
                connection.execute(
                    scenarios.insert().values(
                        id=scenario_id,
                        owner_id=self.owner,
                        slug=scenario["id"],
                        created=now,
                    )
                )
            existing = connection.execute(
                select(versions).where(
                    versions.c.owner_id == self.owner,
                    versions.c.scenario_id == scenario_id,
                    versions.c.content_hash == digest,
                )
            ).one_or_none()
            if existing:
                result = _version(existing)
                if not existing.listed and source != "run":
                    self._check_library_size(connection, len(encoded))
                    connection.execute(
                        update(versions)
                        .where(
                            versions.c.id == existing.id,
                            versions.c.owner_id == self.owner,
                        )
                        .values(listed=True, source=source)
                    )
                    result["source"] = source
                return result
            if (
                connection.scalar(select(func.count()).select_from(versions))
                >= MAX_VERSIONS
                or connection.scalar(
                    select(func.count())
                    .select_from(versions)
                    .where(versions.c.owner_id == self.owner)
                )
                >= MAX_USER_VERSIONS
            ):
                raise StorageError(
                    409,
                    "Hosted scenario storage limit reached. Export results or use the local workbench.",
                )
            if source != "run":
                self._check_library_size(connection, len(encoded))
            previous = connection.scalar(
                select(func.max(versions.c.revision)).where(
                    versions.c.owner_id == self.owner,
                    versions.c.scenario_id == scenario_id,
                )
            )
            identifier = str(uuid4())
            revision = (previous or 0) + 1
            connection.execute(
                versions.insert().values(
                    id=identifier,
                    owner_id=self.owner,
                    scenario_id=scenario_id,
                    revision=revision,
                    schema_version=scenario["schema_version"],
                    content_hash=digest,
                    payload=payload,
                    payload_bytes=len(encoded),
                    source=source,
                    listed=source != "run",
                    created=now,
                )
            )
            return {
                "key": identifier,
                "revision": revision,
                "created": now.isoformat(),
                "source": source,
                **payload,
            }

    @staticmethod
    def _check_library_size(connection: Connection, extra: int) -> None:
        size = connection.scalar(
            select(func.coalesce(func.sum(versions.c.payload_bytes), 0)).where(
                versions.c.listed
            )
        )
        if size + extra > MAX_LIBRARY_BYTES:
            raise StorageError(
                409,
                "Hosted scenario library is full. Use the local workbench for larger collections.",
            )

    def version(self, identifier: str) -> dict:
        with self.engine.connect() as connection:
            row = connection.execute(
                select(versions).where(
                    versions.c.id == identifier, versions.c.owner_id == self.owner
                )
            ).one_or_none()
            if row is None:
                raise StorageError(404, "Unknown saved scenario version")
            return _version(row)

    def list_versions(self) -> list[dict]:
        with self.engine.connect() as connection:
            return [
                _version(row)
                for row in connection.execute(
                    select(versions)
                    .where(versions.c.listed, versions.c.owner_id == self.owner)
                    .order_by(versions.c.created.desc())
                )
            ]

    def claim(
        self, version_id: str, seed: int, strategies: list[str], key: str
    ) -> tuple[str, bool]:
        digest = sha256(canonical([version_id, seed, sorted(strategies)])).hexdigest()
        with self.engine.begin() as connection:
            _lock(connection)
            if (
                connection.scalar(
                    select(versions.c.id).where(
                        versions.c.id == version_id, versions.c.owner_id == self.owner
                    )
                )
                is None
            ):
                raise StorageError(404, "Unknown saved scenario version")
            now = datetime.now(UTC)
            _expire(connection, now)
            existing = connection.execute(
                select(comparisons).where(
                    comparisons.c.owner_id == self.owner,
                    comparisons.c.idempotency_key == key,
                )
            ).one_or_none()
            if existing:
                if existing.request_hash != digest:
                    raise StorageError(
                        409, "Idempotency key is already bound to different inputs"
                    )
                return existing.id, False
            if (
                connection.scalar(
                    select(comparisons.c.id)
                    .where(comparisons.c.status == "running")
                    .limit(1)
                )
                is not None
            ):
                raise StorageError(
                    429,
                    "Another hosted simulation is running. Try again when it finishes.",
                )
            if (
                connection.scalar(select(func.count()).select_from(comparisons))
                >= MAX_COMPARISONS
                or connection.scalar(
                    select(func.count())
                    .select_from(comparisons)
                    .where(comparisons.c.owner_id == self.owner)
                )
                >= MAX_USER_COMPARISONS
            ):
                raise StorageError(
                    409,
                    "Hosted comparison storage limit reached. Export results or use the local workbench.",
                )
            identifier = str(uuid4())
            connection.execute(
                comparisons.insert().values(
                    id=identifier,
                    owner_id=self.owner,
                    version_id=version_id,
                    idempotency_key=key,
                    request_hash=digest,
                    seed=seed,
                    strategies=sorted(strategies),
                    status="running",
                    started=now,
                )
            )
            return identifier, True

    def finish(
        self, identifier: str, runs: dict | None = None, *, failure: str | None = None
    ) -> None:
        with self.engine.begin() as connection:
            _lock(connection)
            now = datetime.now(UTC)
            _expire(connection, now)
            changed = connection.execute(
                update(comparisons)
                .where(
                    comparisons.c.id == identifier,
                    comparisons.c.owner_id == self.owner,
                    comparisons.c.status == "running",
                )
                .values(
                    status="failed" if failure else "completed",
                    finished=now,
                    failure_code=failure,
                )
            )
            if changed.rowcount and runs:
                connection.execute(
                    strategy_runs.insert(),
                    [
                        {
                            "comparison_id": identifier,
                            "strategy": strategy,
                            "result": result,
                        }
                        for strategy, result in runs.items()
                    ],
                )

    def _comparison_rows(self, connection: Connection, identifier: str | None):
        query = (
            select(comparisons, versions.c.payload)
            .select_from(comparisons.join(versions))
            .where(comparisons.c.owner_id == self.owner)
        )
        if identifier is None:
            return connection.execute(query.order_by(comparisons.c.started.desc()))
        return connection.execute(query.where(comparisons.c.id == identifier))

    @staticmethod
    def _history_item(row) -> dict:
        return {
            "key": row.id,
            "version_id": row.version_id,
            "status": row.status,
            "created": _timestamp(row.started),
            "seed": row.seed,
            "title": row.payload["scenario"]["title"],
            "error": row.failure_code,
        }

    def list_comparisons(self) -> list[dict]:
        with self.engine.begin() as connection:
            _expire(connection, datetime.now(UTC))
            return [
                self._history_item(row)
                for row in self._comparison_rows(connection, None)
            ]

    def comparison(self, identifier: str) -> dict:
        with self.engine.begin() as connection:
            _expire(connection, datetime.now(UTC))
            row = self._comparison_rows(connection, identifier).one_or_none()
            if row is None:
                raise StorageError(404, "Unknown comparison")
            item = self._history_item(row)
            if row.status == "completed":
                results = connection.execute(
                    select(strategy_runs.c.strategy, strategy_runs.c.result).where(
                        strategy_runs.c.comparison_id == identifier,
                    )
                ).all()
                item["bundle"] = {
                    "scenario": row.payload["scenario"] | {"seed": row.seed},
                    "observations": (
                        row.payload["observations"]
                        or {
                            "schema_version": 1,
                            "scenario_id": row.payload["scenario"]["id"],
                            "observations": [],
                        }
                    )
                    if "agent-assisted" in row.strategies
                    else None,
                    "runs": dict(results),
                    "comparison_id": identifier,
                }
            return item
