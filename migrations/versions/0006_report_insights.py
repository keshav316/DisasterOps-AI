"""Advisory AI triage results and nearby hospitals for SOS reports."""

import sqlalchemy as sa
from alembic import op

revision = "0006_report_insights"
down_revision = "0005_rescue_orgs"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "report_insights",
        sa.Column("report_id", sa.String(length=36), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("place", sa.String(length=250), nullable=True),
        sa.Column("verdict", sa.String(length=16), nullable=True),
        sa.Column("confidence", sa.Integer(), nullable=True),
        sa.Column("event_type", sa.String(length=60), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("suggested_priority", sa.Integer(), nullable=True),
        sa.Column("sources", sa.Text(), nullable=True),
        sa.Column("hospitals", sa.Text(), nullable=True),
        sa.Column("error", sa.String(length=80), nullable=True),
        sa.Column("model", sa.String(length=80), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING','DONE','FAILED','SKIPPED')", name="insight_status"
        ),
        sa.CheckConstraint(
            "verdict IS NULL OR verdict IN ('LIKELY_REAL','NO_EVIDENCE','UNCERTAIN')",
            name="insight_verdict",
        ),
        sa.ForeignKeyConstraint(["report_id"], ["sos_reports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("report_id"),
    )


def downgrade():
    op.drop_table("report_insights")
