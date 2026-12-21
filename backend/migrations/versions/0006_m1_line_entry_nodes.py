"""Add explicit production-line entry-node markers.

Revision ID: 0006_m1_line_entry_nodes
Revises: 0005_m1_factory_model_versions
Create Date: 2026-12-21
"""
from __future__ import annotations

import re
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0006_m1_line_entry_nodes"
down_revision = "0005_m1_factory_model_versions"
branch_labels = None
depends_on = None

_CONSTRAINT_NAME = "ck_assets_line_entry_kind_active"
_CONSTRAINT_SQL = (
    "is_line_entry = false OR "
    "(kind IN ('station', 'buffer') AND status = 'active')"
)


def _normalize_sql(value: str | None) -> str:
    return re.sub(r"\s+", "", (value or "").lower()).replace('"', "")


def _verify_existing_entry_column(bind: sa.engine.Connection) -> None:
    inspector = sa.inspect(bind)
    column = next(
        (item for item in inspector.get_columns("assets") if item["name"] == "is_line_entry"),
        None,
    )
    constraints = {
        item["name"]: str(item.get("sqltext") or "")
        for item in inspector.get_check_constraints("assets")
        if item.get("name")
    }
    check = constraints.get(_CONSTRAINT_NAME)
    if column is None or check is None:
        raise RuntimeError(
            "assets has a partial is_line_entry migration state; refusing to continue."
        )
    if column["type"].python_type is not bool or column["nullable"]:
        raise RuntimeError("assets.is_line_entry has an incompatible type or nullability.")
    default = str(column.get("default") or "").strip().lower()
    if default not in {"false", "0"}:
        raise RuntimeError("assets.is_line_entry must have a false server default.")

    probe_name = f"_idtp_line_entry_probe_{uuid4().hex[:12]}"
    metadata = sa.MetaData()
    probe = sa.Table(
        probe_name,
        metadata,
        sa.Column("is_line_entry", sa.Boolean(), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.CheckConstraint(_CONSTRAINT_SQL, name=_CONSTRAINT_NAME),
    )
    probe.create(bind)
    try:
        expected_checks = sa.inspect(bind).get_check_constraints(probe_name)
        expected = next(
            str(item.get("sqltext") or "")
            for item in expected_checks
            if item.get("name") == _CONSTRAINT_NAME
        )
    finally:
        probe.drop(bind)
    if _normalize_sql(check) != _normalize_sql(expected):
        raise RuntimeError("assets.is_line_entry has an incompatible CHECK constraint.")


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0006 requires a live database connection.")

    bind = op.get_bind()
    column_exists = any(
        item["name"] == "is_line_entry"
        for item in sa.inspect(bind).get_columns("assets")
    )
    check_exists = any(
        item.get("name") == _CONSTRAINT_NAME
        for item in sa.inspect(bind).get_check_constraints("assets")
    )
    if column_exists or check_exists:
        _verify_existing_entry_column(bind)
        return

    op.add_column(
        "assets",
        sa.Column(
            "is_line_entry",
            sa.Boolean(),
            sa.CheckConstraint(_CONSTRAINT_SQL, name=_CONSTRAINT_NAME),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0006 is intentionally forward-only: dropping entry markers would "
        "discard the production-line topology contract."
    )
