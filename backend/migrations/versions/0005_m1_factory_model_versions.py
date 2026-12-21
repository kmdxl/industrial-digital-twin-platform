"""Create append-only published factory-model snapshots.

Revision ID: 0005_m1_factory_model_versions
Revises: 0004_m1_packaging_template
Create Date: 2026-12-21
"""
from __future__ import annotations

from uuid import uuid4

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0005_m1_factory_model_versions"
down_revision = "0004_m1_packaging_template"
branch_labels = None
depends_on = None

metadata = sa.MetaData()
sa.Table(
    "factories",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
)
sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
)
_snapshot_json = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
model_versions = sa.Table(
    "factory_model_versions",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("factory_id", sa.String(36), nullable=False),
    sa.Column("version_number", sa.Integer(), nullable=False),
    sa.Column("source_draft_revision", sa.Integer(), nullable=False),
    sa.Column("snapshot_schema_version", sa.Integer(), nullable=False),
    sa.Column("snapshot_digest", sa.String(64), nullable=False),
    sa.Column("snapshot", _snapshot_json, nullable=False),
    sa.Column("capability_report", _snapshot_json, nullable=False),
    sa.Column("published_by_user_id", sa.String(36), nullable=False),
    sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "factory_id",
        "organization_id",
        "version_number",
        name="uq_factory_model_version_number",
    ),
    sa.ForeignKeyConstraint(
        ["factory_id", "organization_id"],
        ["factories.id", "factories.organization_id"],
        ondelete="RESTRICT",
        name="fk_factory_model_version_factory_org",
    ),
    sa.ForeignKeyConstraint(
        ["published_by_user_id", "organization_id"],
        ["users.id", "users.organization_id"],
        ondelete="RESTRICT",
        name="fk_factory_model_version_publisher_org",
    ),
    sa.CheckConstraint("version_number >= 1", name="ck_factory_model_version_number"),
    sa.CheckConstraint("source_draft_revision >= 1", name="ck_factory_model_version_source_revision"),
    sa.CheckConstraint("snapshot_schema_version >= 1", name="ck_factory_model_version_schema_version"),
    sa.CheckConstraint("length(trim(snapshot_digest)) = 64", name="ck_factory_model_version_digest_length"),
)


def _normalize(value: str | None) -> str:
    return "".join(str(value or "").lower().split()).strip("()")


def _expected_postgresql_checks(bind: sa.engine.Connection) -> dict[str, str]:
    probe_name = f"_idtp_model_version_check_probe_{uuid4().hex[:12]}"
    probe = sa.Table(
        probe_name,
        sa.MetaData(),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("source_draft_revision", sa.Integer(), nullable=False),
        sa.Column("snapshot_schema_version", sa.Integer(), nullable=False),
        sa.Column("snapshot_digest", sa.String(64), nullable=False),
        sa.CheckConstraint("version_number >= 1", name="ck_factory_model_version_number"),
        sa.CheckConstraint("source_draft_revision >= 1", name="ck_factory_model_version_source_revision"),
        sa.CheckConstraint("snapshot_schema_version >= 1", name="ck_factory_model_version_schema_version"),
        sa.CheckConstraint("length(trim(snapshot_digest)) = 64", name="ck_factory_model_version_digest_length"),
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


def _verify_existing_table(bind: sa.engine.Connection) -> None:
    inspector = sa.inspect(bind)
    issues: list[str] = []
    expected_columns = {
        "id": sa.String(36),
        "organization_id": sa.String(36),
        "factory_id": sa.String(36),
        "version_number": sa.Integer(),
        "source_draft_revision": sa.Integer(),
        "snapshot_schema_version": sa.Integer(),
        "snapshot_digest": sa.String(64),
        "snapshot": _snapshot_json,
        "capability_report": _snapshot_json,
        "published_by_user_id": sa.String(36),
        "published_at": sa.DateTime(timezone=True),
    }
    actual_columns = {item["name"]: item for item in inspector.get_columns(model_versions.name)}
    unexpected_columns = sorted(set(actual_columns) - set(expected_columns))
    if unexpected_columns:
        issues.append(f"unexpected columns {unexpected_columns}")
    for name, expected_type in expected_columns.items():
        actual = actual_columns.get(name)
        if actual is None:
            issues.append(f"missing column {name}")
            continue
        expected_sql = " ".join(str(expected_type.compile(dialect=bind.dialect)).upper().split())
        actual_sql = " ".join(str(actual["type"].compile(dialect=bind.dialect)).upper().split())
        if expected_sql != actual_sql:
            issues.append(f"column {name} has incompatible physical type {actual['type']}")
        if bool(actual["nullable"]):
            issues.append(f"column {name} must be non-null")

    actual_pk = tuple(inspector.get_pk_constraint(model_versions.name).get("constrained_columns") or ())
    if actual_pk != ("id",):
        issues.append(f"primary key differs: {actual_pk}")

    actual_uniques = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints(model_versions.name)
    }
    if actual_uniques.get("uq_factory_model_version_number") != (
        "factory_id",
        "organization_id",
        "version_number",
    ):
        issues.append("factory/version uniqueness differs")
    if sorted(set(actual_uniques) - {"uq_factory_model_version_number"}):
        issues.append("unexpected unique constraints are present")

    expected_fks = {
        "fk_factory_model_version_factory_org": (
            ("factory_id", "organization_id"),
            "factories",
            ("id", "organization_id"),
            "RESTRICT",
        ),
        "fk_factory_model_version_publisher_org": (
            ("published_by_user_id", "organization_id"),
            "users",
            ("id", "organization_id"),
            "RESTRICT",
        ),
    }
    actual_fks = {
        item.get("name"): (
            tuple(item.get("constrained_columns") or ()),
            item.get("referred_table"),
            tuple(item.get("referred_columns") or ()),
            ((item.get("options") or {}).get("ondelete") or "").upper(),
        )
        for item in inspector.get_foreign_keys(model_versions.name)
    }
    for name, expected in expected_fks.items():
        if actual_fks.get(name) != expected:
            issues.append(f"foreign key {name} differs")
    if sorted(set(actual_fks) - set(expected_fks)):
        issues.append("unexpected foreign keys are present")

    expected_checks = {
        "ck_factory_model_version_number": "version_number>=1",
        "ck_factory_model_version_source_revision": "source_draft_revision>=1",
        "ck_factory_model_version_schema_version": "snapshot_schema_version>=1",
        "ck_factory_model_version_digest_length": "length(trim(snapshot_digest))=64",
    }
    actual_checks = {
        item.get("name"): _normalize(item.get("sqltext"))
        for item in inspector.get_check_constraints(model_versions.name)
    }
    postgres_checks = (
        _expected_postgresql_checks(bind) if bind.dialect.name == "postgresql" else {}
    )
    for name, expected in expected_checks.items():
        actual = actual_checks.get(name)
        if actual is None:
            issues.append(f"missing check constraint {name}")
        elif bind.dialect.name == "postgresql":
            if actual != postgres_checks.get(name):
                issues.append(f"check constraint {name} differs")
        elif actual != expected:
            issues.append(f"check constraint {name} differs")
    if sorted(set(actual_checks) - set(expected_checks)):
        issues.append("unexpected check constraints are present")

    if issues:
        raise RuntimeError(
            "Existing factory_model_versions table does not match migration 0005: "
            + "; ".join(issues)
            + ". Refusing to continue."
        )


def _install_sqlite_guards() -> None:
    op.execute(sa.text(
        "DROP TRIGGER IF EXISTS trg_factory_model_versions_no_update"
    ))
    op.execute(sa.text(
        "DROP TRIGGER IF EXISTS trg_factory_model_versions_no_delete"
    ))
    op.execute(sa.text("""
        CREATE TRIGGER trg_factory_model_versions_no_update
        BEFORE UPDATE ON factory_model_versions
        BEGIN
            SELECT RAISE(ABORT, 'published factory model versions are immutable');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_factory_model_versions_no_delete
        BEFORE DELETE ON factory_model_versions
        BEGIN
            SELECT RAISE(ABORT, 'published factory model versions are immutable');
        END
    """))


def _install_postgresql_guards() -> None:
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION reject_factory_model_version_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'published factory model versions are immutable';
        END;
        $$
    """))
    op.execute(sa.text("""
        DROP TRIGGER IF EXISTS trg_factory_model_versions_immutable
        ON factory_model_versions
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_factory_model_versions_immutable
        BEFORE UPDATE OR DELETE ON factory_model_versions
        FOR EACH ROW EXECUTE FUNCTION reject_factory_model_version_mutation()
    """))
    op.execute(sa.text("REVOKE ALL ON TABLE factory_model_versions FROM PUBLIC, app_runtime, app_backup"))
    op.execute(sa.text(
        "GRANT SELECT, INSERT ON TABLE factory_model_versions TO app_runtime"
    ))
    op.execute(sa.text(
        "GRANT SELECT ON TABLE factory_model_versions TO app_backup"
    ))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0005 inspects the live database and cannot generate offline SQL.")
    bind = op.get_bind()
    if sa.inspect(bind).has_table(model_versions.name):
        _verify_existing_table(bind)
    else:
        model_versions.create(bind, checkfirst=False)

    if bind.dialect.name == "postgresql":
        _install_postgresql_guards()
    elif bind.dialect.name == "sqlite":
        _install_sqlite_guards()


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0005 is intentionally non-reversible: dropping published factory-model snapshots "
        "would destroy immutable model history."
    )
