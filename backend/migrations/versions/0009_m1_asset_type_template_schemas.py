"""Create immutable, versioned system schemas for factory-model template attributes.

Revision ID: 0009_m1_asset_type_template_schemas
Revises: 0008_m1_factory_locale_units
Create Date: 2026-12-22
"""
from __future__ import annotations

from datetime import datetime, timezone

import sqlalchemy as sa
from alembic import op
from sqlalchemy import select

from app.models import ASSET_KINDS, AssetType, AssetTypeTemplateSchema
from app.templates.packaging_schema_v1_1_0 import (
    SCHEMAS_BY_KIND,
    TEMPLATE_KEY,
    TEMPLATE_VERSION,
    schema_record_id,
)

revision = "0009_m1_asset_type_template_schemas"
down_revision = "0008_m1_factory_locale_units"
branch_labels = None
depends_on = None

_table = AssetTypeTemplateSchema.__table__


def _verify_existing_table(bind: sa.engine.Connection) -> None:
    inspector = sa.inspect(bind)
    actual_columns = {item["name"]: item for item in inspector.get_columns(_table.name)}
    expected_names = {column.name for column in _table.columns}
    if set(actual_columns) != expected_names:
        raise RuntimeError(
            "asset_type_template_schemas has an incomplete or unexpected column set; refusing to continue."
        )

    for column in _table.columns:
        actual = actual_columns[column.name]
        expected_type = column.type.compile(dialect=bind.dialect)
        actual_type = actual["type"].compile(dialect=bind.dialect)
        if " ".join(str(expected_type).upper().split()) != " ".join(str(actual_type).upper().split()):
            raise RuntimeError(
                f"asset_type_template_schemas.{column.name} has an incompatible physical type."
            )
        if bool(actual["nullable"]) != bool(column.nullable):
            raise RuntimeError(
                f"asset_type_template_schemas.{column.name} has incompatible nullability."
            )

    expected_pk = tuple(column.name for column in _table.primary_key.columns)
    actual_pk = tuple(inspector.get_pk_constraint(_table.name).get("constrained_columns") or ())
    if actual_pk != expected_pk:
        raise RuntimeError("asset_type_template_schemas has an incompatible primary key.")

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
            raise RuntimeError(
                f"asset_type_template_schemas is missing or has an incompatible unique constraint {name}."
            )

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
            raise RuntimeError(
                f"asset_type_template_schemas is missing or has an incompatible foreign key {name}."
            )


def _seed_packaging_schemas(bind: sa.engine.Connection) -> None:
    type_ids = dict(bind.execute(select(AssetType.kind, AssetType.id)).all())
    if set(type_ids) != set(ASSET_KINDS):
        raise RuntimeError("The system asset-type catalogue is incomplete; refusing to seed template schemas.")

    existing_rows = bind.execute(
        select(
            _table.c.id,
            _table.c.asset_type_id,
            _table.c.kind,
            _table.c.attribute_schema,
        ).where(
            _table.c.template_key == TEMPLATE_KEY,
            _table.c.template_version == TEMPLATE_VERSION,
        )
    ).mappings().all()
    existing = {row["kind"]: row for row in existing_rows}
    unexpected = set(existing) - set(ASSET_KINDS)
    if unexpected:
        raise RuntimeError(
            f"Unexpected schema kinds exist for {TEMPLATE_KEY}@{TEMPLATE_VERSION}: {sorted(unexpected)}."
        )

    created_at = datetime.now(timezone.utc)
    rows = []
    for kind in ASSET_KINDS:
        expected = SCHEMAS_BY_KIND[kind]
        row_id = schema_record_id(kind)
        current = existing.get(kind)
        if current is not None:
            if (
                current["id"] != row_id
                or current["asset_type_id"] != type_ids[kind]
                or current["attribute_schema"] != expected
            ):
                raise RuntimeError(
                    f"The system schema for {kind} at {TEMPLATE_KEY}@{TEMPLATE_VERSION} differs from its seed."
                )
            continue
        rows.append({
            "id": row_id,
            "asset_type_id": type_ids[kind],
            "kind": kind,
            "template_key": TEMPLATE_KEY,
            "template_version": TEMPLATE_VERSION,
            "attribute_schema": expected,
            "created_at": created_at,
        })
    if rows:
        bind.execute(sa.insert(_table), rows)


def _install_sqlite_guard() -> None:
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS trg_asset_type_template_schemas_no_update
        BEFORE UPDATE ON asset_type_template_schemas
        BEGIN
            SELECT RAISE(ABORT, 'asset type template schemas are immutable');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS trg_asset_type_template_schemas_no_delete
        BEFORE DELETE ON asset_type_template_schemas
        BEGIN
            SELECT RAISE(ABORT, 'asset type template schemas are immutable');
        END
    """))


def _install_postgresql_guard() -> None:
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION reject_asset_type_template_schema_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'asset type template schemas are immutable';
        END;
        $$
    """))
    op.execute(sa.text(
        "DROP TRIGGER IF EXISTS trg_asset_type_template_schemas_no_update_delete "
        "ON asset_type_template_schemas"
    ))
    op.execute(sa.text("""
        CREATE TRIGGER trg_asset_type_template_schemas_no_update_delete
        BEFORE UPDATE OR DELETE ON asset_type_template_schemas
        FOR EACH ROW EXECUTE FUNCTION reject_asset_type_template_schema_mutation()
    """))
    op.execute(sa.text("REVOKE ALL ON TABLE asset_type_template_schemas FROM PUBLIC"))
    op.execute(sa.text("REVOKE ALL ON TABLE asset_type_template_schemas FROM app_runtime"))
    op.execute(sa.text("REVOKE ALL ON TABLE asset_type_template_schemas FROM app_backup"))
    op.execute(sa.text("GRANT SELECT ON TABLE asset_type_template_schemas TO app_runtime"))
    op.execute(sa.text("GRANT SELECT ON TABLE asset_type_template_schemas TO app_backup"))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0009 requires a live database connection.")

    bind = op.get_bind()
    if not sa.inspect(bind).has_table(_table.name):
        _table.create(bind=bind, checkfirst=False)
    else:
        _verify_existing_table(bind)

    _seed_packaging_schemas(bind)
    if bind.dialect.name == "sqlite":
        _install_sqlite_guard()
    elif bind.dialect.name == "postgresql":
        _install_postgresql_guard()
    else:
        raise RuntimeError(f"Unsupported database dialect for immutable template schemas: {bind.dialect.name}")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0009 is intentionally forward-only: removing system template schemas "
        "would invalidate existing factory-model metadata."
    )
