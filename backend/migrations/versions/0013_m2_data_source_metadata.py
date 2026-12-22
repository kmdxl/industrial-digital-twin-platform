"""Add immutable, factory-scoped metadata for private source objects.

Revision ID: 0013_m2_data_source_metadata
Revises: 0012_m2_measurement_provenance
Create Date: 2026-12-23
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.models import DataSource

revision = "0013_m2_data_source_metadata"
down_revision = "0012_m2_measurement_provenance"
branch_labels = None
depends_on = None

_TABLES = (DataSource.__table__,)


def _verify_table(bind: sa.engine.Connection, table: sa.Table) -> None:
    inspector = sa.inspect(bind)
    actual_columns = {item["name"]: item for item in inspector.get_columns(table.name)}
    if set(actual_columns) != {column.name for column in table.columns}:
        raise RuntimeError(f"{table.name} has an incomplete or unexpected column set.")

    for column in table.columns:
        actual = actual_columns[column.name]
        expected_type = column.type.compile(dialect=bind.dialect)
        actual_type = actual["type"].compile(dialect=bind.dialect)
        if " ".join(str(expected_type).upper().split()) != " ".join(str(actual_type).upper().split()):
            raise RuntimeError(f"{table.name}.{column.name} has an incompatible physical type.")
        if bool(actual["nullable"]) != bool(column.nullable):
            raise RuntimeError(f"{table.name}.{column.name} has incompatible nullability.")

    expected_pk = tuple(column.name for column in table.primary_key.columns)
    actual_pk = tuple(inspector.get_pk_constraint(table.name).get("constrained_columns") or ())
    if actual_pk != expected_pk:
        raise RuntimeError(f"{table.name} has an incompatible primary key.")

    expected_unique = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint) and constraint.name
    }
    actual_unique = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints(table.name)
        if item.get("name")
    }
    for name, columns in expected_unique.items():
        if actual_unique.get(name) != columns:
            raise RuntimeError(f"{table.name} is missing or has an incompatible unique constraint {name}.")

    expected_fks = {
        constraint.name: (
            tuple(element.parent.name for element in constraint.elements),
            constraint.elements[0].column.table.name,
            tuple(element.column.name for element in constraint.elements),
            (constraint.ondelete or "").upper(),
        )
        for constraint in table.foreign_key_constraints
        if constraint.name
    }
    actual_fks = {}
    for item in inspector.get_foreign_keys(table.name):
        if item.get("name"):
            options = item.get("options") or {}
            actual_fks[item["name"]] = (
                tuple(item.get("constrained_columns") or ()),
                item.get("referred_table"),
                tuple(item.get("referred_columns") or ()),
                (options.get("ondelete") or "").upper(),
            )
    for name, definition in expected_fks.items():
        if actual_fks.get(name) != definition:
            raise RuntimeError(f"{table.name} is missing or has an incompatible foreign key {name}.")

    expected_checks = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, sa.CheckConstraint) and constraint.name
    }
    actual_checks = {
        item.get("name")
        for item in inspector.get_check_constraints(table.name)
        if item.get("name")
    }
    if not expected_checks <= actual_checks:
        raise RuntimeError(f"{table.name} is missing one or more required CHECK constraints.")

    expected_indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
        if index.name
    }
    actual_indexes = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_indexes(table.name)
        if item.get("name")
    }
    for name, columns in expected_indexes.items():
        if actual_indexes.get(name) != columns:
            raise RuntimeError(f"{table.name} is missing or has an incompatible index {name}.")


def _create_or_verify(bind: sa.engine.Connection, table: sa.Table) -> None:
    if sa.inspect(bind).has_table(table.name):
        _verify_table(bind, table)
    else:
        table.create(bind=bind, checkfirst=False)


def _install_postgresql_guards() -> None:
    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                 WHERE conname = 'ck_data_sources_storage_key_hex'
                   AND conrelid = 'public.data_sources'::regclass
            ) THEN
                ALTER TABLE public.data_sources
                    ADD CONSTRAINT ck_data_sources_storage_key_hex
                    CHECK (storage_key ~ '^[0-9a-f]{32}$');
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                 WHERE conname = 'ck_data_sources_sha256_hex'
                   AND conrelid = 'public.data_sources'::regclass
            ) THEN
                ALTER TABLE public.data_sources
                    ADD CONSTRAINT ck_data_sources_sha256_hex
                    CHECK (sha256 ~ '^[0-9a-f]{64}$');
            END IF;
        END
        $$;
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_reject_data_source_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'DATA_SOURCE_METADATA_IMMUTABLE'
                USING ERRCODE = '55000';
        END;
        $$;
    """))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_data_sources_immutable ON public.data_sources"))
    op.execute(sa.text("""
        CREATE TRIGGER trg_data_sources_immutable
        BEFORE UPDATE OR DELETE ON public.data_sources
        FOR EACH ROW EXECUTE FUNCTION public.idtp_reject_data_source_mutation()
    """))

    op.execute(sa.text("REVOKE ALL ON TABLE public.data_sources FROM PUBLIC"))
    op.execute(sa.text("REVOKE ALL ON TABLE public.data_sources FROM app_runtime"))
    op.execute(sa.text("REVOKE ALL ON TABLE public.data_sources FROM app_backup"))
    op.execute(sa.text("REVOKE ALL ON TABLE public.data_sources FROM app_maintenance"))
    op.execute(sa.text("GRANT SELECT, INSERT ON TABLE public.data_sources TO app_runtime"))
    op.execute(sa.text("GRANT SELECT ON TABLE public.data_sources TO app_backup"))


def _install_sqlite_guards() -> None:
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS data_sources_validate_insert
        BEFORE INSERT ON data_sources
        WHEN NEW.storage_key GLOB '*[^0-9a-f]*'
          OR NEW.sha256 GLOB '*[^0-9a-f]*'
        BEGIN
            SELECT RAISE(ABORT, 'DATA_SOURCE_KEY_OR_DIGEST_INVALID');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS data_sources_no_update
        BEFORE UPDATE ON data_sources
        BEGIN
            SELECT RAISE(ABORT, 'data_sources are immutable');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS data_sources_no_delete
        BEFORE DELETE ON data_sources
        BEGIN
            SELECT RAISE(ABORT, 'data_sources are immutable');
        END
    """))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0013 requires a live database connection.")

    bind = op.get_bind()
    for table in _TABLES:
        _create_or_verify(bind, table)

    if bind.dialect.name == "postgresql":
        _install_postgresql_guards()
    elif bind.dialect.name == "sqlite":
        _install_sqlite_guards()
    else:
        raise RuntimeError(f"Unsupported database dialect for data-source metadata: {bind.dialect.name}")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0013 is intentionally forward-only: deleting source metadata "
        "would discard file identity, checksum, uploader, and factory lineage."
    )
