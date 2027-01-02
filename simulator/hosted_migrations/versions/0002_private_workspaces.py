"""Archive shared runs and create account-owned workspaces."""

from alembic import op

from disasterops.hosting.schema_v2 import metadata, owned_tables

revision = "0002_private_workspaces"
down_revision = "0001_hosted_simulator"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("CREATE SCHEMA simulator_archive")
    op.execute("REVOKE ALL ON SCHEMA simulator_archive FROM PUBLIC")
    for table in owned_tables:
        op.execute(f"ALTER TABLE simulator.{table.name} SET SCHEMA simulator_archive")
    op.execute("REVOKE ALL ON ALL TABLES IN SCHEMA simulator_archive FROM PUBLIC")
    op.execute("""
        DO $$ BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'sim_runtime') THEN
                REVOKE ALL ON SCHEMA simulator_archive FROM sim_runtime;
                REVOKE ALL ON ALL TABLES IN SCHEMA simulator_archive FROM sim_runtime;
            END IF;
        END $$
    """)
    metadata.create_all(op.get_bind(), tables=owned_tables, checkfirst=False)


def downgrade():
    raise RuntimeError(
        "Restore the pre-release snapshot to a separate branch to inspect the previous application state"
    )
