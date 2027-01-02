from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    MetaData,
    String,
    Table,
    UniqueConstraint,
)

from .schema_v1 import document, uuid
from .schema_v1 import gate as original_gate

metadata = MetaData(schema="simulator")
gate = original_gate.to_metadata(metadata)

scenarios = Table(
    "scenarios",
    metadata,
    Column("id", uuid, primary_key=True),
    Column("owner_id", String(128), nullable=False),
    Column("slug", String(64), nullable=False),
    Column("created", DateTime(timezone=True), nullable=False),
    UniqueConstraint("owner_id", "slug"),
    UniqueConstraint("id", "owner_id"),
)
versions = Table(
    "scenario_versions",
    metadata,
    Column("id", uuid, primary_key=True),
    Column("owner_id", String(128), nullable=False),
    Column("scenario_id", uuid, nullable=False),
    Column("revision", Integer, nullable=False),
    Column("schema_version", Integer, nullable=False),
    Column("content_hash", String(64), nullable=False),
    Column("payload", document, nullable=False),
    Column("payload_bytes", Integer, nullable=False),
    Column("source", String(10), nullable=False),
    Column("listed", Boolean, nullable=False),
    Column("created", DateTime(timezone=True), nullable=False),
    ForeignKeyConstraint(
        ["scenario_id", "owner_id"], [scenarios.c.id, scenarios.c.owner_id]
    ),
    UniqueConstraint("id", "owner_id"),
    UniqueConstraint("scenario_id", "revision"),
    UniqueConstraint("scenario_id", "content_hash"),
    CheckConstraint("revision > 0 AND schema_version = 1", name="valid_revision"),
    CheckConstraint(
        "payload_bytes > 0 AND payload_bytes <= 328704", name="valid_version_size"
    ),
    CheckConstraint("source IN ('import', 'variant', 'run')", name="valid_source"),
    Index("ix_scenario_versions_owner_history", "owner_id", "listed", "created"),
)
comparisons = Table(
    "comparisons",
    metadata,
    Column("id", uuid, primary_key=True),
    Column("owner_id", String(128), nullable=False),
    Column("version_id", uuid, nullable=False),
    Column("idempotency_key", uuid, nullable=False),
    Column("request_hash", String(64), nullable=False),
    Column("seed", Integer, nullable=False),
    Column("strategies", document, nullable=False),
    Column("status", String(10), nullable=False),
    Column("started", DateTime(timezone=True), nullable=False),
    Column("finished", DateTime(timezone=True)),
    Column("failure_code", String(40)),
    ForeignKeyConstraint(
        ["version_id", "owner_id"], [versions.c.id, versions.c.owner_id]
    ),
    UniqueConstraint("owner_id", "idempotency_key"),
    Index("ix_comparisons_owner_history", "owner_id", "started"),
    CheckConstraint("seed >= 0", name="valid_seed"),
    CheckConstraint(
        "(status = 'running' AND finished IS NULL AND failure_code IS NULL) OR "
        "(status = 'completed' AND finished IS NOT NULL AND failure_code IS NULL) OR "
        "(status = 'failed' AND finished IS NOT NULL AND failure_code IS NOT NULL)",
        name="valid_comparison_state",
    ),
)
strategy_runs = Table(
    "strategy_runs",
    metadata,
    Column(
        "comparison_id",
        ForeignKey(comparisons.c.id, ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("strategy", String(24), primary_key=True),
    Column("result", document, nullable=False),
    CheckConstraint(
        "strategy IN ('nearest-reachable', 'ortools', 'agent-assisted')",
        name="valid_strategy",
    ),
)

owned_tables = (scenarios, versions, comparisons, strategy_runs)
