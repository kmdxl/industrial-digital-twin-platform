"""Add factory language and presentation unit profile.

Revision ID: 0008_m1_factory_locale_units
Revises: 0007_m1_factory_line_calendars
Create Date: 2026-12-22
"""
from __future__ import annotations

import re

import sqlalchemy as sa
from alembic import op

revision = "0008_m1_factory_locale_units"
down_revision = "0007_m1_factory_line_calendars"
branch_labels = None
depends_on = None

_LANGUAGE_CHECK = "language IN ('ar', 'en')"
_UNIT_CHECK = "unit_system IN ('metric', 'imperial')"


def _normalize(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").lower()).replace('"', "")


def _expected_checks(bind: sa.engine.Connection) -> dict[str, str]:
    probe_name = "_idtp_factory_locale_units_probe"
    probe = sa.Table(
        probe_name,
        sa.MetaData(),
        sa.Column("language", sa.String(2), nullable=False),
        sa.Column("unit_system", sa.String(16), nullable=False),
        sa.CheckConstraint(_LANGUAGE_CHECK, name="ck_factories_language"),
        sa.CheckConstraint(_UNIT_CHECK, name="ck_factories_unit_system"),
    )
    probe.create(bind)
    try:
        return {
            item["name"]: _normalize(item.get("sqltext"))
            for item in sa.inspect(bind).get_check_constraints(probe_name)
            if item.get("name")
        }
    finally:
        probe.drop(bind)


def _verify_existing_columns(bind: sa.engine.Connection) -> None:
    inspector = sa.inspect(bind)
    columns = {item["name"]: item for item in inspector.get_columns("factories")}
    expected = {
        "language": (sa.String(2), "ck_factories_language"),
        "unit_system": (sa.String(16), "ck_factories_unit_system"),
    }
    checks = {
        item.get("name"): _normalize(item.get("sqltext"))
        for item in inspector.get_check_constraints("factories")
        if item.get("name")
    }
    expected_checks = _expected_checks(bind)

    for name, (expected_type, check_name) in expected.items():
        column = columns.get(name)
        if column is None:
            raise RuntimeError(f"factories.{name} is missing; refusing to continue.")
        expected_sql = " ".join(str(expected_type.compile(dialect=bind.dialect)).upper().split())
        actual_sql = " ".join(str(column["type"].compile(dialect=bind.dialect)).upper().split())
        if expected_sql != actual_sql or bool(column["nullable"]):
            raise RuntimeError(f"factories.{name} has an incompatible type or nullability.")
        if checks.get(check_name) != expected_checks.get(check_name):
            raise RuntimeError(f"factories.{name} has an incompatible CHECK constraint.")


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0008 requires a live database connection.")

    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {item["name"] for item in inspector.get_columns("factories")}
    has_language = "language" in columns
    has_units = "unit_system" in columns

    if has_language != has_units:
        raise RuntimeError(
            "The factories language/unit profile is partially present; refusing to continue."
        )

    if has_language:
        _verify_existing_columns(bind)
        return

    # Existing factories receive documented migration values. New API-created
    # factories must provide both settings explicitly.
    op.add_column(
        "factories",
        sa.Column(
            "language",
            sa.String(2),
            sa.CheckConstraint(_LANGUAGE_CHECK, name="ck_factories_language"),
            nullable=False,
            server_default=sa.text("'ar'"),
        ),
    )
    op.add_column(
        "factories",
        sa.Column(
            "unit_system",
            sa.String(16),
            sa.CheckConstraint(_UNIT_CHECK, name="ck_factories_unit_system"),
            nullable=False,
            server_default=sa.text("'metric'"),
        ),
    )
    _verify_existing_columns(bind)


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0008 is intentionally forward-only: removing factory language and "
        "unit profiles would discard configuration."
    )
