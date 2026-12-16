"""Rescue teams, team membership, and assignment priority."""

import sqlalchemy as sa
from alembic import op

revision = "0003_rescue_teams"
down_revision = "0002_email_live"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rescue_teams",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("unit_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_by", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "unit_type IN ('GENERAL','AMBULANCE','BOAT','MEDICAL','SEARCH')",
            name="rescue_team_unit_type",
        ),
        sa.CheckConstraint(
            "status IN ('AVAILABLE','DEPLOYED','OFF_DUTY')",
            name="rescue_team_status",
        ),
        sa.ForeignKeyConstraint(["created_by"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_table(
        "rescue_team_members",
        sa.Column("team_id", sa.String(length=36), nullable=False),
        sa.Column("account_id", sa.String(length=36), nullable=False),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["account_id"], ["accounts.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["team_id"], ["rescue_teams.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("team_id", "account_id"),
    )
    op.create_index(
        op.f("ix_rescue_team_members_account_id"),
        "rescue_team_members",
        ["account_id"],
        unique=False,
    )
    with op.batch_alter_table("rescue_assignments") as batch:
        batch.alter_column(
            "responder_id", existing_type=sa.String(length=36), nullable=True
        )
        batch.add_column(sa.Column("team_id", sa.String(length=36), nullable=True))
        batch.add_column(
            sa.Column(
                "priority_rank",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )
        batch.create_index(
            op.f("ix_rescue_assignments_team_id"), ["team_id"], unique=False
        )
        batch.create_foreign_key(
            "fk_rescue_assignments_team_id", "rescue_teams", ["team_id"], ["id"]
        )
        batch.create_check_constraint(
            "assignment_priority_rank", "priority_rank >= 1 AND priority_rank <= 5"
        )
        batch.create_check_constraint(
            "assignment_target_required",
            "responder_id IS NOT NULL OR team_id IS NOT NULL",
        )


def downgrade():
    with op.batch_alter_table("rescue_assignments") as batch:
        batch.drop_constraint("assignment_target_required", type_="check")
        batch.drop_constraint("assignment_priority_rank", type_="check")
        batch.drop_constraint("fk_rescue_assignments_team_id", type_="foreignkey")
        batch.drop_index(op.f("ix_rescue_assignments_team_id"))
        batch.drop_column("priority_rank")
        batch.drop_column("team_id")
        batch.alter_column(
            "responder_id", existing_type=sa.String(length=36), nullable=False
        )
    op.drop_index(
        op.f("ix_rescue_team_members_account_id"), table_name="rescue_team_members"
    )
    op.drop_table("rescue_team_members")
    op.drop_table("rescue_teams")
