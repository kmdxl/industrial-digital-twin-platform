"""Create M0a identity, organization scope, sessions, throttling and audit tables.

Revision ID: 0001_m0a_identity
Revises:
Create Date: 2026-11-23
"""
from alembic import op
from sqlalchemy import text

from app import models  # noqa: F401
from app.database import Base

revision = "0001_m0a_identity"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        op.execute(text("""
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'audit_log is append-only';
            END;
            $$;
        """))
        op.execute(text("""
            CREATE TRIGGER trg_audit_log_no_update_delete
            BEFORE UPDATE OR DELETE ON audit_log
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
        """))
        op.execute(text("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM PUBLIC"))
        op.execute(text("GRANT SELECT, INSERT ON TABLE audit_log TO app_runtime"))
        op.execute(text("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM app_runtime"))
        op.execute(text("GRANT SELECT ON TABLE audit_log TO app_backup"))
        op.execute(text("REVOKE ALL ON TABLE alembic_version FROM app_runtime"))
        op.execute(text("REVOKE ALL ON TABLE alembic_version FROM app_backup"))
    elif bind.dialect.name == "sqlite":
        op.execute(
            text(
                "CREATE TRIGGER IF NOT EXISTS audit_log_no_update "
                "BEFORE UPDATE ON audit_log BEGIN "
                "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
            )
        )
        op.execute(
            text(
                "CREATE TRIGGER IF NOT EXISTS audit_log_no_delete "
                "BEFORE DELETE ON audit_log BEGIN "
                "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(text("DROP TRIGGER IF EXISTS trg_audit_log_no_update_delete ON audit_log"))
        op.execute(text("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()"))
    elif bind.dialect.name == "sqlite":
        op.execute(text("DROP TRIGGER IF EXISTS audit_log_no_update"))
        op.execute(text("DROP TRIGGER IF EXISTS audit_log_no_delete"))
    Base.metadata.drop_all(bind=bind)
