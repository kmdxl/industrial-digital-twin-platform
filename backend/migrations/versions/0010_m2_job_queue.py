"""Add the PostgreSQL-backed background job queue.

Revision ID: 0010_m2_job_queue
Revises: 0009_m1_asset_attrs
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.models import Job

revision = "0010_m2_job_queue"
down_revision = "0009_m1_asset_attrs"
branch_labels = None
depends_on = None

_table = Job.__table__


def _verify_existing_table(bind: sa.engine.Connection) -> None:
    inspector = sa.inspect(bind)
    actual_columns = {item["name"]: item for item in inspector.get_columns(_table.name)}
    expected_names = {column.name for column in _table.columns}
    if set(actual_columns) != expected_names:
        raise RuntimeError("jobs has an incomplete or unexpected column set; refusing to continue.")

    for column in _table.columns:
        actual = actual_columns[column.name]
        expected_type = column.type.compile(dialect=bind.dialect)
        actual_type = actual["type"].compile(dialect=bind.dialect)
        if " ".join(str(expected_type).upper().split()) != " ".join(str(actual_type).upper().split()):
            raise RuntimeError(f"jobs.{column.name} has an incompatible physical type.")
        if bool(actual["nullable"]) != bool(column.nullable):
            raise RuntimeError(f"jobs.{column.name} has incompatible nullability.")

    expected_pk = tuple(column.name for column in _table.primary_key.columns)
    actual_pk = tuple(inspector.get_pk_constraint(_table.name).get("constrained_columns") or ())
    if actual_pk != expected_pk:
        raise RuntimeError("jobs has an incompatible primary key.")

    expected_unique = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in _table.constraints
        if isinstance(constraint, sa.UniqueConstraint) and constraint.name
    }
    actual_unique = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints(_table.name)
        if item.get("name")
    }
    for name, columns in expected_unique.items():
        if actual_unique.get(name) != columns:
            raise RuntimeError(f"jobs is missing or has an incompatible unique constraint {name}.")

    expected_fks = {
        constraint.name: (
            tuple(element.parent.name for element in constraint.elements),
            constraint.elements[0].column.table.name,
            tuple(element.column.name for element in constraint.elements),
            (constraint.ondelete or "").upper(),
        )
        for constraint in _table.foreign_key_constraints
        if constraint.name
    }
    actual_fks = {}
    for item in inspector.get_foreign_keys(_table.name):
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
            raise RuntimeError(f"jobs is missing or has an incompatible foreign key {name}.")

    expected_checks = {
        constraint.name
        for constraint in _table.constraints
        if isinstance(constraint, sa.CheckConstraint) and constraint.name
    }
    actual_checks = {
        item.get("name")
        for item in inspector.get_check_constraints(_table.name)
        if item.get("name")
    }
    if not expected_checks <= actual_checks:
        raise RuntimeError("jobs is missing one or more required CHECK constraints.")

    expected_indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in _table.indexes
        if index.name
    }
    actual_indexes = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_indexes(_table.name)
        if item.get("name")
    }
    for name, columns in expected_indexes.items():
        if actual_indexes.get(name) != columns:
            raise RuntimeError(f"jobs is missing or has an incompatible index {name}.")


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0010 requires a live database connection.")

    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_table.name):
        _table.create(bind=bind, checkfirst=False)
    else:
        # Fresh installs create all currently registered metadata in revision
        # 0001; upgraded installations reach this revision without the jobs table.
        _verify_existing_table(bind)

    if bind.dialect.name == "postgresql":
        op.execute(sa.text("REVOKE ALL ON TABLE jobs FROM PUBLIC"))
        op.execute(sa.text("REVOKE ALL ON TABLE jobs FROM app_runtime"))
        op.execute(sa.text("REVOKE ALL ON TABLE jobs FROM app_backup"))
        op.execute(sa.text("REVOKE ALL ON TABLE jobs FROM app_maintenance"))
        op.execute(sa.text("GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE jobs TO app_runtime"))
        op.execute(sa.text("GRANT SELECT ON TABLE jobs TO app_backup"))
    elif bind.dialect.name != "sqlite":
        raise RuntimeError(f"Unsupported database dialect for job queue: {bind.dialect.name}")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0010 is intentionally forward-only: deleting the job ledger "
        "would discard execution and retry history."
    )
