"""Rescue organizations, org-scoped teams, and organization signup links."""

import sqlalchemy as sa
from alembic import op

revision = "0005_rescue_orgs"
down_revision = "0004_team_email"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "rescue_organizations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("org_type", sa.String(length=24), nullable=False),
        sa.Column("owner_account_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "org_type IN ('GOVERNMENT','NGO','PRIVATE_MEDICAL','VOLUNTEER')",
            name="rescue_org_type",
        ),
        sa.ForeignKeyConstraint(["owner_account_id"], ["accounts.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    with op.batch_alter_table("rescue_teams") as batch:
        batch.add_column(
            sa.Column("organization_id", sa.String(length=36), nullable=True)
        )
        batch.create_index(
            op.f("ix_rescue_teams_organization_id"),
            ["organization_id"],
            unique=False,
        )
        batch.create_foreign_key(
            "fk_rescue_teams_organization_id",
            "rescue_organizations",
            ["organization_id"],
            ["id"],
        )
    with op.batch_alter_table("email_links") as batch:
        batch.drop_constraint("email_link_purpose", type_="check")
        batch.alter_column(
            "purpose",
            existing_type=sa.String(length=8),
            type_=sa.String(length=12),
            nullable=False,
        )
        batch.add_column(
            sa.Column("pending_username", sa.String(length=40), nullable=True)
        )
        batch.add_column(
            sa.Column("pending_org_name", sa.String(length=120), nullable=True)
        )
        batch.add_column(
            sa.Column("pending_org_type", sa.String(length=24), nullable=True)
        )
        batch.create_check_constraint(
            "email_link_purpose",
            "purpose IN ('signup','share','notice','org_signup')",
        )


def downgrade():
    with op.batch_alter_table("email_links") as batch:
        batch.drop_constraint("email_link_purpose", type_="check")
        batch.drop_column("pending_org_type")
        batch.drop_column("pending_org_name")
        batch.drop_column("pending_username")
        batch.alter_column(
            "purpose",
            existing_type=sa.String(length=12),
            type_=sa.String(length=8),
            nullable=False,
        )
        batch.create_check_constraint(
            "email_link_purpose", "purpose IN ('signup','share','notice')"
        )
    with op.batch_alter_table("rescue_teams") as batch:
        batch.drop_constraint("fk_rescue_teams_organization_id", type_="foreignkey")
        batch.drop_index(op.f("ix_rescue_teams_organization_id"))
        batch.drop_column("organization_id")
    op.drop_table("rescue_organizations")
