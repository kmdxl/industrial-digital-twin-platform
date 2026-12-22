"""Add factory-scoped products and time-effective machine-product parameters.

Revision ID: 0011_m2_products_parameters
Revises: 0010_m2_job_queue
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.models import MachineProductParameter, Product

revision = "0011_m2_products_parameters"
down_revision = "0010_m2_job_queue"
branch_labels = None
depends_on = None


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


def _install_postgresql_guard() -> None:
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION idtp_validate_machine_product_parameter()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            machine_found boolean;
            product_found boolean;
        BEGIN
            SELECT EXISTS (
                SELECT 1
                FROM assets
                WHERE id = NEW.machine_asset_id
                  AND factory_id = NEW.factory_id
                  AND organization_id = NEW.organization_id
                  AND kind = 'machine'
                  AND status = 'active'
                FOR UPDATE
            ) INTO machine_found;

            IF NOT machine_found THEN
                RAISE EXCEPTION 'machine product parameter requires an active machine in the same factory'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_machine_product_parameter_machine_kind';
            END IF;

            SELECT EXISTS (
                SELECT 1
                FROM products
                WHERE id = NEW.product_id
                  AND factory_id = NEW.factory_id
                  AND organization_id = NEW.organization_id
            ) INTO product_found;

            IF NOT product_found THEN
                RAISE EXCEPTION 'machine product parameter requires a product in the same factory'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_machine_product_parameter_product_scope';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM machine_product_parameters existing
                WHERE existing.machine_asset_id = NEW.machine_asset_id
                  AND existing.product_id = NEW.product_id
                  AND existing.id IS DISTINCT FROM NEW.id
                  AND existing.effective_from < COALESCE(NEW.effective_to, 'infinity'::timestamptz)
                  AND (existing.effective_to IS NULL OR existing.effective_to > NEW.effective_from)
            ) THEN
                RAISE EXCEPTION 'machine product parameter effective periods must not overlap'
                    USING ERRCODE = '23P01', CONSTRAINT = 'excl_machine_product_parameter_period';
            END IF;

            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        DROP TRIGGER IF EXISTS trg_machine_product_parameters_guard
        ON machine_product_parameters
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_machine_product_parameters_guard
        BEFORE INSERT OR UPDATE ON machine_product_parameters
        FOR EACH ROW EXECUTE FUNCTION idtp_validate_machine_product_parameter()
    """))


def _install_sqlite_guard() -> None:
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS machine_product_parameters_guard_insert
        BEFORE INSERT ON machine_product_parameters
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM assets
                WHERE id = NEW.machine_asset_id
                  AND factory_id = NEW.factory_id
                  AND organization_id = NEW.organization_id
                  AND kind = 'machine'
                  AND status = 'active'
            ) THEN RAISE(ABORT, 'MACHINE_NOT_FOUND') END;
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM products
                WHERE id = NEW.product_id
                  AND factory_id = NEW.factory_id
                  AND organization_id = NEW.organization_id
            ) THEN RAISE(ABORT, 'PRODUCT_NOT_FOUND') END;
            SELECT CASE WHEN EXISTS (
                SELECT 1 FROM machine_product_parameters existing
                WHERE existing.machine_asset_id = NEW.machine_asset_id
                  AND existing.product_id = NEW.product_id
                  AND existing.effective_from < COALESCE(NEW.effective_to, '9999-12-31 23:59:59.999999')
                  AND (existing.effective_to IS NULL OR existing.effective_to > NEW.effective_from)
            ) THEN RAISE(ABORT, 'PARAMETER_PERIOD_OVERLAP') END;
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS machine_product_parameters_guard_update
        BEFORE UPDATE ON machine_product_parameters
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM assets
                WHERE id = NEW.machine_asset_id
                  AND factory_id = NEW.factory_id
                  AND organization_id = NEW.organization_id
                  AND kind = 'machine'
                  AND status = 'active'
            ) THEN RAISE(ABORT, 'MACHINE_NOT_FOUND') END;
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM products
                WHERE id = NEW.product_id
                  AND factory_id = NEW.factory_id
                  AND organization_id = NEW.organization_id
            ) THEN RAISE(ABORT, 'PRODUCT_NOT_FOUND') END;
            SELECT CASE WHEN EXISTS (
                SELECT 1 FROM machine_product_parameters existing
                WHERE existing.id <> NEW.id
                  AND existing.machine_asset_id = NEW.machine_asset_id
                  AND existing.product_id = NEW.product_id
                  AND existing.effective_from < COALESCE(NEW.effective_to, '9999-12-31 23:59:59.999999')
                  AND (existing.effective_to IS NULL OR existing.effective_to > NEW.effective_from)
            ) THEN RAISE(ABORT, 'PARAMETER_PERIOD_OVERLAP') END;
        END
    """))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0011 requires a live database connection.")

    bind = op.get_bind()
    _create_or_verify(bind, Product.__table__)
    _create_or_verify(bind, MachineProductParameter.__table__)

    if bind.dialect.name == "postgresql":
        for table_name in ("products", "machine_product_parameters"):
            op.execute(sa.text(f"REVOKE ALL ON TABLE {table_name} FROM PUBLIC"))
            op.execute(sa.text(f"REVOKE ALL ON TABLE {table_name} FROM app_runtime"))
            op.execute(sa.text(f"REVOKE ALL ON TABLE {table_name} FROM app_backup"))
            op.execute(sa.text(f"REVOKE ALL ON TABLE {table_name} FROM app_maintenance"))
            op.execute(sa.text(f"GRANT SELECT, INSERT ON TABLE {table_name} TO app_runtime"))
            op.execute(sa.text(f"GRANT SELECT ON TABLE {table_name} TO app_backup"))
        _install_postgresql_guard()
    elif bind.dialect.name == "sqlite":
        _install_sqlite_guard()
    else:
        raise RuntimeError(f"Unsupported database dialect for product catalogue: {bind.dialect.name}")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0011 is intentionally forward-only: deleting product parameters would discard "
        "effective-dated production-engineering history."
    )
