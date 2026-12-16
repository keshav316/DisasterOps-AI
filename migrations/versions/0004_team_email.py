"""Add team email and first-login location link tracking to rescue_teams."""

import sqlalchemy as sa
from alembic import op

revision = "0004_team_email"
down_revision = "0003_rescue_teams"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("rescue_teams") as batch:
        batch.add_column(sa.Column("email", sa.String(length=254), nullable=True))
        batch.add_column(
            sa.Column(
                "location_link_sent_at", sa.DateTime(timezone=True), nullable=True
            )
        )


def downgrade():
    with op.batch_alter_table("rescue_teams") as batch:
        batch.drop_column("location_link_sent_at")
        batch.drop_column("email")
