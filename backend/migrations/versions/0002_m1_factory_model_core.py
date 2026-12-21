"""Create the M1 core factory-model schema.

Revision ID: 0002_m1_factory_model_core
Revises: 0001_m0a_identity
Create Date: 2026-12-20
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002_m1_factory_model_core"
down_revision = "0001_m0a_identity"
branch_labels = None
depends_on = None

_JSON_DOCUMENT = sa.JSON().with_variant(JSONB(), "postgresql")
_ACTIVE_MACHINE_PREDICATE = sa.text("kind = 'machine' AND status <> 'archived'")
_metadata = sa.MetaData()

sa.Table(
    "factories", _metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
)

asset_types = sa.Table(
    "asset_types", _metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("kind", sa.String(32), nullable=False),
    sa.Column("attribute_schema", _JSON_DOCUMENT, nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("kind", name="uq_asset_types_kind"),
    sa.UniqueConstraint("id", "kind", name="uq_asset_types_id_kind"),
)

assets = sa.Table(
    "assets", _metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("factory_id", sa.String(36), nullable=False),
    sa.Column("parent_id", sa.String(36), nullable=True),
    sa.Column("asset_type_id", sa.String(36), nullable=False),
    sa.Column("kind", sa.String(32), nullable=False),
    sa.Column("code", sa.String(64), nullable=False),
    sa.Column("name", sa.String(160), nullable=False),
    sa.Column("status", sa.String(16), nullable=False, server_default="active"),
    sa.Column("attributes", _JSON_DOCUMENT, nullable=False, server_default=sa.text("'{}'")),
    sa.Column("sequence", sa.Integer, nullable=True),
    sa.Column("parallel_policy", sa.String(40), nullable=True),
    sa.Column("buffer_capacity", sa.Integer, nullable=True),
    sa.Column("layout_x", sa.Float, nullable=True),
    sa.Column("layout_y", sa.Float, nullable=True),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("id", "factory_id", "organization_id", name="uq_assets_id_factory_org"),
    sa.UniqueConstraint("factory_id", "code", name="uq_assets_factory_code"),
    sa.ForeignKeyConstraint(
        ["factory_id", "organization_id"],
        ["factories.id", "factories.organization_id"],
        ondelete="RESTRICT", name="fk_assets_factory_org",
    ),
    sa.ForeignKeyConstraint(
        ["parent_id", "factory_id", "organization_id"],
        ["assets.id", "assets.factory_id", "assets.organization_id"],
        ondelete="RESTRICT", name="fk_assets_parent_scope",
    ),
    sa.ForeignKeyConstraint(
        ["asset_type_id", "kind"],
        ["asset_types.id", "asset_types.kind"],
        ondelete="RESTRICT", name="fk_assets_type_kind",
    ),
    sa.CheckConstraint(
        "kind IN ('department', 'production_line', 'station', 'machine', 'buffer')",
        name="ck_assets_kind",
    ),
    sa.CheckConstraint("status IN ('active', 'archived')", name="ck_assets_status"),
    sa.CheckConstraint("length(trim(code)) > 0", name="ck_assets_code_nonempty"),
    sa.CheckConstraint("length(trim(name)) > 0", name="ck_assets_name_nonempty"),
    sa.CheckConstraint(
        "(kind = 'department' AND parent_id IS NULL) OR "
        "(kind <> 'department' AND parent_id IS NOT NULL)",
        name="ck_assets_parent_by_kind",
    ),
    sa.CheckConstraint(
        "(kind = 'machine' AND sequence IS NOT NULL AND sequence >= 1 "
        "AND sequence = CAST(sequence AS INTEGER)) OR "
        "(kind <> 'machine' AND sequence IS NULL)",
        name="ck_assets_machine_sequence",
    ),
    sa.CheckConstraint(
        "parallel_policy IS NULL OR kind = 'station'",
        name="ck_assets_parallel_policy_station",
    ),
    sa.CheckConstraint(
        "buffer_capacity IS NULL OR (kind = 'buffer' AND buffer_capacity >= 1 "
        "AND buffer_capacity = CAST(buffer_capacity AS INTEGER))",
        name="ck_assets_buffer_capacity",
    ),
    sa.CheckConstraint(
        "(layout_x IS NULL AND layout_y IS NULL) OR "
        "(layout_x IS NOT NULL AND layout_y IS NOT NULL)",
        name="ck_assets_layout_pair",
    ),
    sa.Index("ix_assets_parent_id", "parent_id"),
    sa.Index(
        "uq_assets_active_machine_sequence", "parent_id", "sequence",
        unique=True,
        sqlite_where=_ACTIVE_MACHINE_PREDICATE,
        postgresql_where=_ACTIVE_MACHINE_PREDICATE,
    ),
)

flow_links = sa.Table(
    "flow_links", _metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("factory_id", sa.String(36), nullable=False),
    sa.Column("source_asset_id", sa.String(36), nullable=False),
    sa.Column("target_asset_id", sa.String(36), nullable=False),
    sa.Column("kind", sa.String(24), nullable=False, server_default="material_flow"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint("source_asset_id", "target_asset_id", "kind", name="uq_flow_links_edge"),
    sa.ForeignKeyConstraint(
        ["factory_id", "organization_id"],
        ["factories.id", "factories.organization_id"],
        ondelete="RESTRICT", name="fk_flow_links_factory_org",
    ),
    sa.ForeignKeyConstraint(
        ["source_asset_id", "factory_id", "organization_id"],
        ["assets.id", "assets.factory_id", "assets.organization_id"],
        ondelete="RESTRICT", name="fk_flow_links_source_scope",
    ),
    sa.ForeignKeyConstraint(
        ["target_asset_id", "factory_id", "organization_id"],
        ["assets.id", "assets.factory_id", "assets.organization_id"],
        ondelete="RESTRICT", name="fk_flow_links_target_scope",
    ),
    sa.CheckConstraint("kind IN ('material_flow')", name="ck_flow_links_kind"),
    sa.Index("ix_flow_links_factory_org", "factory_id", "organization_id"),
    sa.Index("ix_flow_links_target_asset_id", "target_asset_id"),
)

_M1_TABLES = (asset_types, assets, flow_links)
# Later additive M1 revisions may already be present when Base.metadata.create_all()
# pre-creates tables before Alembic runs. Keep the 0002 verifier strict while allowing
# only those explicitly versioned forward-compatible additions.
_FORWARD_COMPATIBLE_COLUMNS = {"assets": {"is_line_entry"}}
_FORWARD_COMPATIBLE_CHECKS = {"assets": {"ck_assets_line_entry_kind_active"}}
_CLOSED_ATTRIBUTE_SCHEMA = {"type": "object", "properties": {}, "additionalProperties": False}
_ASSET_TYPE_SEEDS = (
    ("831450d2-a648-5366-a578-2935321d8b78", "department"),
    ("df227e97-3b04-5c3b-b023-72b70e84d9f9", "production_line"),
    ("cbc8517f-87e5-540e-ab65-4c8399ae2261", "station"),
    ("dbb1bb5d-c0a9-5a87-86a8-b9d21a33de0c", "machine"),
    ("8415fbf1-21b9-51ab-b588-aa8aa5ce0ada", "buffer"),
)


def _normalize_sql(value: str | None) -> str:
    normalized = re.sub(r"\s+", "", (value or "").lower()).replace('"', "")
    while normalized.startswith("(") and normalized.endswith(")"):
        depth = 0
        wraps_all = True
        for index, character in enumerate(normalized):
            if character == "(":
                depth += 1
            elif character == ")":
                depth -= 1
                if depth == 0 and index != len(normalized) - 1:
                    wraps_all = False
                    break
        if not wraps_all:
            break
        normalized = normalized[1:-1]
    return normalized


def _postgres_expected_check_definitions(bind, table: sa.Table) -> dict[str, str]:
    """Compare PostgreSQL-deparsed definitions, not a permissive substring approximation."""
    checks = [
        constraint
        for constraint in table.constraints
        if isinstance(constraint, sa.CheckConstraint) and constraint.name
    ]
    if not checks:
        return {}

    probe_name = f"_idtp_check_probe_{uuid4().hex[:16]}"
    metadata = sa.MetaData()
    probe = sa.Table(
        probe_name,
        metadata,
        *[
            sa.Column(column.name, column.type, nullable=column.nullable)
            for column in table.columns
        ],
        *[
            sa.CheckConstraint(str(constraint.sqltext), name=constraint.name)
            for constraint in checks
        ],
    )
    probe.create(bind)
    try:
        reflected = sa.inspect(bind).get_check_constraints(probe_name)
        return {
            item["name"]: _normalize_sql(item.get("sqltext"))
            for item in reflected
            if item.get("name")
        }
    finally:
        probe.drop(bind)


def _postgres_expected_index_predicate(bind, table: sa.Table, index: sa.Index) -> str:
    """Ask PostgreSQL to parse/deparse the expected partial-index predicate."""
    predicate = index.dialect_options["postgresql"].get("where")
    if predicate is None:
        return ""

    probe_name = f"_idtp_index_probe_{uuid4().hex[:16]}"
    probe_index_name = f"_idtp_idx_{uuid4().hex[:12]}"
    metadata = sa.MetaData()
    probe = sa.Table(
        probe_name,
        metadata,
        *[
            sa.Column(column.name, column.type, nullable=True)
            for column in table.columns
        ],
    )
    probe.create(bind)
    try:
        probe_index = sa.Index(
            probe_index_name,
            *[probe.c[column.name] for column in index.columns],
            unique=bool(index.unique),
            postgresql_where=predicate,
        )
        probe_index.create(bind)
        reflected = sa.inspect(bind).get_indexes(probe_name)
        item = next(item for item in reflected if item["name"] == probe_index_name)
        actual_predicate = (item.get("dialect_options") or {}).get("postgresql_where")
        return _normalize_sql(str(actual_predicate) if actual_predicate is not None else None)
    finally:
        probe.drop(bind)




def _type_matches(
    expected: sa.types.TypeEngine,
    actual: sa.types.TypeEngine,
    dialect: sa.engine.Dialect,
) -> bool:
    """Compare physical SQL types, allowing only documented dialect-equivalent aliases."""
    expected_sql = " ".join(str(expected.compile(dialect=dialect)).upper().split())
    actual_sql = " ".join(str(actual.compile(dialect=dialect)).upper().split())
    if expected_sql == actual_sql:
        return True

    # PostgreSQL defines FLOAT without a precision as DOUBLE PRECISION. Its inspector
    # deparses the physical type as DOUBLE PRECISION, while SQLAlchemy's Float() compiler
    # emits FLOAT. Do not generalize this alias to REAL or other numeric affinities.
    return dialect.name == "postgresql" and expected_sql == "FLOAT" and actual_sql == "DOUBLE PRECISION"


def _verify_existing_table(bind: sa.engine.Connection, table: sa.Table) -> None:
    """Verify definitions, not only names, before reusing a table created by historical revision 0001."""
    inspector = sa.inspect(bind)
    issues: list[str] = []
    actual_columns = {column["name"]: column for column in inspector.get_columns(table.name)}
    expected_column_names = {column.name for column in table.columns}
    allowed_columns = _FORWARD_COMPATIBLE_COLUMNS.get(table.name, set())
    unexpected_columns = sorted(set(actual_columns) - expected_column_names - allowed_columns)
    if unexpected_columns:
        issues.append(f"unexpected columns {unexpected_columns}")

    for expected in table.columns:
        actual = actual_columns.get(expected.name)
        if actual is None:
            issues.append(f"missing column {expected.name}")
            continue
        expected_type = expected.type.dialect_impl(bind.dialect)
        if not _type_matches(expected_type, actual["type"], bind.dialect):
            issues.append(f"column {expected.name} has incompatible type {actual['type']}")
        if bool(actual["nullable"]) != bool(expected.nullable):
            issues.append(f"column {expected.name} nullability differs")

    expected_pk = tuple(column.name for column in table.primary_key.columns)
    actual_pk = tuple(inspector.get_pk_constraint(table.name).get("constrained_columns") or ())
    if actual_pk != expected_pk:
        issues.append(f"primary key differs: found {actual_pk}, expected {expected_pk}")

    expected_uniques = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint) and constraint.name
    }
    actual_uniques = {
        constraint["name"]: tuple(constraint["column_names"] or ())
        for constraint in inspector.get_unique_constraints(table.name)
        if constraint.get("name")
    }
    for name, columns in expected_uniques.items():
        if actual_uniques.get(name) != columns:
            issues.append(f"unique constraint {name} differs from expected columns {columns}")
    unexpected_uniques = sorted(set(actual_uniques) - set(expected_uniques))
    if unexpected_uniques:
        issues.append(f"unexpected unique constraints {unexpected_uniques}")

    expected_fks = {
        constraint.name: (
            tuple(element.parent.name for element in constraint.elements),
            constraint.elements[0].column.table.name,
            tuple(element.column.name for element in constraint.elements),
            (constraint.ondelete or "").upper(),
            (constraint.onupdate or "").upper(),
        )
        for constraint in table.foreign_key_constraints
        if constraint.name
    }
    actual_fks = {}
    for fk in inspector.get_foreign_keys(table.name):
        if fk.get("name"):
            options = fk.get("options") or {}
            actual_fks[fk["name"]] = (
                tuple(fk["constrained_columns"] or ()),
                fk["referred_table"],
                tuple(fk["referred_columns"] or ()),
                (options.get("ondelete") or "").upper(),
                (options.get("onupdate") or "").upper(),
            )
    for name, definition in expected_fks.items():
        if actual_fks.get(name) != definition:
            issues.append(f"foreign key {name} differs from its expected columns or target")
    unexpected_fks = sorted(set(actual_fks) - set(expected_fks))
    if unexpected_fks:
        issues.append(f"unexpected foreign keys {unexpected_fks}")

    expected_checks = {
        constraint.name: str(constraint.sqltext)
        for constraint in table.constraints
        if isinstance(constraint, sa.CheckConstraint) and constraint.name
    }
    actual_checks = {
        constraint["name"]: str(constraint.get("sqltext") or "")
        for constraint in inspector.get_check_constraints(table.name)
        if constraint.get("name")
    }
    if bind.dialect.name == "postgresql":
        postgres_expected_checks = _postgres_expected_check_definitions(bind, table)
    else:
        postgres_expected_checks = {}
    for name, expected in expected_checks.items():
        actual = actual_checks.get(name)
        if actual is None:
            issues.append(f"missing check constraint {name}")
        elif bind.dialect.name == "sqlite" and _normalize_sql(actual) != _normalize_sql(expected):
            issues.append(f"check constraint {name} has a different definition")
        elif (
            bind.dialect.name == "postgresql"
            and _normalize_sql(actual) != postgres_expected_checks.get(name)
        ):
            issues.append(f"check constraint {name} has a different definition")
    allowed_checks = _FORWARD_COMPATIBLE_CHECKS.get(table.name, set())
    unexpected_checks = sorted(set(actual_checks) - set(expected_checks) - allowed_checks)
    if unexpected_checks:
        issues.append(f"unexpected check constraints {unexpected_checks}")

    expected_indexes = {index.name: index for index in table.indexes}
    actual_indexes = {index["name"]: index for index in inspector.get_indexes(table.name)}
    for name, expected in expected_indexes.items():
        actual = actual_indexes.get(name)
        if actual is None:
            continue
        expected_columns = tuple(column.name for column in expected.columns)
        actual_columns = tuple(actual.get("column_names") or ())
        options = actual.get("dialect_options") or {}
        actual_where = options.get(f"{bind.dialect.name}_where")
        expected_where = expected.dialect_options[bind.dialect.name].get("where")
        if bind.dialect.name == "postgresql":
            expected_predicate = _postgres_expected_index_predicate(bind, table, expected)
            actual_predicate = _normalize_sql(str(actual_where) if actual_where is not None else None)
            where_matches = actual_predicate == expected_predicate
        else:
            where_matches = (
                _normalize_sql(str(actual_where) if actual_where is not None else None)
                == _normalize_sql(str(expected_where) if expected_where is not None else None)
            )
        if (
            actual_columns != expected_columns
            or bool(actual.get("unique")) != bool(expected.unique)
            or not where_matches
        ):
            issues.append(f"index {name} has a different definition")

    if issues:
        raise RuntimeError(
            f"Table {table.name!r} does not match the M1 schema: {'; '.join(issues)}. "
            "Refusing to continue; repair or recreate the table manually."
        )


def _seed_asset_types(bind: sa.engine.Connection) -> None:
    existing = {
        row.kind: (row.id, row.attribute_schema)
        for row in bind.execute(
            sa.select(asset_types.c.kind, asset_types.c.id, asset_types.c.attribute_schema)
        )
    }
    expected_kinds = {kind for _type_id, kind in _ASSET_TYPE_SEEDS}
    unexpected_kinds = sorted(set(existing) - expected_kinds)
    if unexpected_kinds:
        raise RuntimeError(f"asset_types contains unexpected catalogue kinds {unexpected_kinds}; refusing migration.")

    created_at = datetime.now(timezone.utc)
    new_rows = []
    for type_id, kind in _ASSET_TYPE_SEEDS:
        current = existing.get(kind)
        if current is None:
            new_rows.append({
                "id": type_id,
                "kind": kind,
                "attribute_schema": _CLOSED_ATTRIBUTE_SCHEMA,
                "created_at": created_at,
            })
        elif current != (type_id, _CLOSED_ATTRIBUTE_SCHEMA):
            raise RuntimeError(
                f"asset_types kind {kind!r} has an unexpected id or attribute schema; "
                "refusing to continue because the catalogue is system-owned."
            )
    if new_rows:
        bind.execute(sa.insert(asset_types), new_rows)


def _apply_postgresql_grants() -> None:
    op.execute(sa.text("REVOKE ALL ON TABLE asset_types FROM PUBLIC"))
    op.execute(sa.text("REVOKE ALL ON TABLE asset_types FROM app_runtime"))
    op.execute(sa.text("GRANT SELECT ON TABLE asset_types TO app_runtime"))
    op.execute(sa.text("GRANT SELECT ON TABLE asset_types TO app_backup"))
    for table_name in ("assets", "flow_links"):
        op.execute(sa.text(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE {table_name} TO app_runtime"))
        op.execute(sa.text(f"GRANT SELECT ON TABLE {table_name} TO app_backup"))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0002 inspects the live database and cannot generate offline SQL.")
    bind = op.get_bind()
    for table in _M1_TABLES:
        if sa.inspect(bind).has_table(table.name):
            _verify_existing_table(bind, table)
        else:
            table.create(bind, checkfirst=False)
    for table in _M1_TABLES:
        for index in sorted(table.indexes, key=lambda item: item.name):
            index.create(bind, checkfirst=True)
    _seed_asset_types(bind)
    if bind.dialect.name == "postgresql":
        _apply_postgresql_grants()


def downgrade() -> None:
    bind = op.get_bind()
    for table in reversed(_M1_TABLES):
        table.drop(bind, checkfirst=True)
