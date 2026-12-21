"""Create revisioned production-line calendars.

Revision ID: 0007_m1_factory_line_calendars
Revises: 0006_m1_line_entry_nodes
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.models import ProductionLineCalendar, ProductionLineCalendarRow

revision = "0007_m1_factory_line_calendars"
down_revision = "0006_m1_line_entry_nodes"
branch_labels = None
depends_on = None


def _verify_table(bind: sa.engine.Connection, table: sa.Table) -> None:
    inspector = sa.inspect(bind)
    actual = {column["name"]: column for column in inspector.get_columns(table.name)}
    expected_names = {column.name for column in table.columns}
    if set(actual) != expected_names:
        raise RuntimeError(
            f"{table.name} has an incomplete or incompatible pre-existing schema; "
            "refusing to continue."
        )
    for column in table.columns:
        current = actual[column.name]
        if bool(current["nullable"]) != bool(column.nullable):
            raise RuntimeError(
                f"{table.name}.{column.name} has incompatible nullability; refusing to continue."
            )

    expected_unique = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint) and constraint.name
    }
    actual_unique = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints(table.name)
    }
    for name, columns in expected_unique.items():
        if actual_unique.get(name) != columns:
            raise RuntimeError(
                f"{table.name} is missing or has an incompatible unique constraint {name}."
            )


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0007 requires a live database connection.")

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    has_calendar = inspector.has_table(ProductionLineCalendar.__tablename__)
    has_rows = inspector.has_table(ProductionLineCalendarRow.__tablename__)

    # Revision 0001 imports app.models and creates all currently registered
    # metadata on a fresh installation. A database upgraded from an older
    # application reached 0006 without these two tables. Handle both paths,
    # but reject a partial/intermediate state rather than guessing.
    if has_calendar != has_rows:
        raise RuntimeError(
            "Production-line calendar migration found only part of its schema; "
            "refusing to continue."
        )

    if not has_calendar:
        ProductionLineCalendar.__table__.create(bind=bind, checkfirst=False)
        ProductionLineCalendarRow.__table__.create(bind=bind, checkfirst=False)
    else:
        _verify_table(bind, ProductionLineCalendar.__table__)
        _verify_table(bind, ProductionLineCalendarRow.__table__)

    # app_owner's default privileges grant app_runtime CRUD and app_backup
    # read-only access. The migration deliberately does not widen those roles.


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0007 is intentionally forward-only: removing production-line "
        "calendars would destroy configured factory schedules."
    )
