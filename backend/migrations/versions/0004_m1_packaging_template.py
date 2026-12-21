"""Add demo provenance and immutable template-application markers.

Revision ID: 0004_m1_packaging_template
Revises: 0003_m1_factory_model_drafts
Create Date: 2026-12-21
"""
from __future__ import annotations

from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0004_m1_packaging_template"
down_revision = "0003_m1_factory_model_drafts"
branch_labels = None
depends_on = None

metadata = sa.MetaData()
sa.Table(
    "factories",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
)
sa.Table(
    "users",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
)
template_applications = sa.Table(
    "factory_model_template_applications",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("factory_id", sa.String(36), nullable=False),
    sa.Column("template_key", sa.String(100), nullable=False),
    sa.Column("template_version", sa.String(40), nullable=False),
    sa.Column("applied_revision", sa.Integer(), nullable=False),
    sa.Column("applied_by_user_id", sa.String(36), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "factory_id",
        "organization_id",
        "template_key",
        "template_version",
        name="uq_factory_template_application_version",
    ),
    sa.ForeignKeyConstraint(
        ["factory_id", "organization_id"],
        ["factories.id", "factories.organization_id"],
        ondelete="RESTRICT",
        name="fk_factory_template_application_factory_org",
    ),
    sa.ForeignKeyConstraint(
        ["applied_by_user_id", "organization_id"],
        ["users.id", "users.organization_id"],
        ondelete="RESTRICT",
        name="fk_factory_template_application_actor_org",
    ),
    sa.CheckConstraint("length(trim(template_key)) > 0", name="ck_factory_template_application_key"),
    sa.CheckConstraint("length(trim(template_version)) > 0", name="ck_factory_template_application_version"),
    sa.CheckConstraint("applied_revision >= 1", name="ck_factory_template_application_revision"),
)


def _normalize(value: str | None) -> str:
    return "".join(str(value or "").lower().split()).strip("()")


def _verify_demo_column(bind: sa.engine.Connection) -> None:
    columns = {item["name"]: item for item in sa.inspect(bind).get_columns("factories")}
    actual = columns.get("is_demo")
    if actual is None:
        raise RuntimeError("The factories.is_demo column is missing after migration setup.")
    expected_sql = " ".join(str(sa.Boolean().compile(dialect=bind.dialect)).upper().split())
    actual_sql = " ".join(str(actual["type"].compile(dialect=bind.dialect)).upper().split())
    if expected_sql != actual_sql or bool(actual["nullable"]):
        raise RuntimeError(
            "The factories.is_demo column does not match a non-null Boolean. Refusing to continue."
        )


def _expected_postgresql_checks(bind: sa.engine.Connection) -> dict[str, str]:
    probe_name = f"_idtp_template_check_probe_{uuid4().hex[:12]}"
    probe = sa.Table(
        probe_name,
        sa.MetaData(),
        sa.Column("template_key", sa.String(100), nullable=False),
        sa.Column("template_version", sa.String(40), nullable=False),
        sa.Column("applied_revision", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "length(trim(template_key)) > 0",
            name="ck_factory_template_application_key",
        ),
        sa.CheckConstraint(
            "length(trim(template_version)) > 0",
            name="ck_factory_template_application_version",
        ),
        sa.CheckConstraint(
            "applied_revision >= 1",
            name="ck_factory_template_application_revision",
        ),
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
        "id": (sa.String(36), False),
        "organization_id": (sa.String(36), False),
        "factory_id": (sa.String(36), False),
        "template_key": (sa.String(100), False),
        "template_version": (sa.String(40), False),
        "applied_revision": (sa.Integer(), False),
        "applied_by_user_id": (sa.String(36), False),
        "created_at": (sa.DateTime(timezone=True), False),
    }
    actual_columns = {item["name"]: item for item in inspector.get_columns(template_applications.name)}
    unexpected_columns = sorted(set(actual_columns) - set(expected_columns))
    if unexpected_columns:
        issues.append(f"unexpected columns {unexpected_columns}")
    for name, (expected_type, nullable) in expected_columns.items():
        actual = actual_columns.get(name)
        if actual is None:
            issues.append(f"missing column {name}")
            continue
        expected_sql = " ".join(str(expected_type.compile(dialect=bind.dialect)).upper().split())
        actual_sql = " ".join(str(actual["type"].compile(dialect=bind.dialect)).upper().split())
        if expected_sql != actual_sql:
            issues.append(f"column {name} has incompatible physical type {actual['type']}")
        if bool(actual["nullable"]) != nullable:
            issues.append(f"column {name} nullability differs")

    actual_pk = tuple(inspector.get_pk_constraint(template_applications.name).get("constrained_columns") or ())
    if actual_pk != ("id",):
        issues.append(f"primary key differs: {actual_pk}")

    expected_unique = ("factory_id", "organization_id", "template_key", "template_version")
    actual_uniques = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints(template_applications.name)
    }
    if actual_uniques.get("uq_factory_template_application_version") != expected_unique:
        issues.append("template application uniqueness differs")
    unexpected_uniques = sorted(
        set(actual_uniques) - {"uq_factory_template_application_version"}
    )
    if unexpected_uniques:
        issues.append(f"unexpected unique constraints {unexpected_uniques}")

    expected_fks = {
        "fk_factory_template_application_factory_org": (
            ("factory_id", "organization_id"),
            "factories",
            ("id", "organization_id"),
            "RESTRICT",
        ),
        "fk_factory_template_application_actor_org": (
            ("applied_by_user_id", "organization_id"),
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
        for item in inspector.get_foreign_keys(template_applications.name)
    }
    for name, expected in expected_fks.items():
        if actual_fks.get(name) != expected:
            issues.append(f"foreign key {name} differs")
    unexpected_fks = sorted(set(actual_fks) - set(expected_fks))
    if unexpected_fks:
        issues.append(f"unexpected foreign keys {unexpected_fks}")

    expected_checks = {
        "ck_factory_template_application_key": "length(trim(template_key))>0",
        "ck_factory_template_application_version": "length(trim(template_version))>0",
        "ck_factory_template_application_revision": "applied_revision>=1",
    }
    actual_checks = {
        item.get("name"): _normalize(item.get("sqltext"))
        for item in inspector.get_check_constraints(template_applications.name)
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
    unexpected_checks = sorted(set(actual_checks) - set(expected_checks))
    if unexpected_checks:
        issues.append(f"unexpected check constraints {unexpected_checks}")

    if issues:
        raise RuntimeError(
            "Existing factory_model_template_applications table does not match migration 0004: "
            + "; ".join(issues)
            + ". Refusing to continue."
        )


def _install_sqlite_guards() -> None:
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS trg_factory_template_applications_no_update
        BEFORE UPDATE ON factory_model_template_applications
        BEGIN
            SELECT RAISE(ABORT, 'factory model template applications are immutable');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS trg_factory_template_applications_no_delete
        BEFORE DELETE ON factory_model_template_applications
        BEGIN
            SELECT RAISE(ABORT, 'factory model template applications are immutable');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS trg_factories_demo_flag_monotonic
        BEFORE UPDATE OF is_demo ON factories
        WHEN OLD.is_demo = 1 AND NEW.is_demo = 0
        BEGIN
            SELECT RAISE(ABORT, 'a demo factory cannot be reclassified as production');
        END
    """))


def _install_postgresql_guards() -> None:
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION reject_factory_template_application_mutation()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'factory model template applications are immutable';
        END;
        $$
    """))
    op.execute(sa.text("""
        DROP TRIGGER IF EXISTS trg_factory_template_applications_immutable
        ON factory_model_template_applications
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_factory_template_applications_immutable
        BEFORE UPDATE OR DELETE ON factory_model_template_applications
        FOR EACH ROW EXECUTE FUNCTION reject_factory_template_application_mutation()
    """))
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION reject_factory_demo_demotion()
        RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.is_demo AND NOT NEW.is_demo THEN
                RAISE EXCEPTION 'a demo factory cannot be reclassified as production';
            END IF;
            RETURN NEW;
        END;
        $$
    """))
    op.execute(sa.text("DROP TRIGGER IF EXISTS trg_factories_demo_flag_monotonic ON factories"))
    op.execute(sa.text("""
        CREATE TRIGGER trg_factories_demo_flag_monotonic
        BEFORE UPDATE OF is_demo ON factories
        FOR EACH ROW EXECUTE FUNCTION reject_factory_demo_demotion()
    """))

    op.execute(sa.text("REVOKE ALL ON TABLE factory_model_template_applications FROM PUBLIC"))
    op.execute(sa.text("REVOKE ALL ON TABLE factory_model_template_applications FROM app_runtime"))
    op.execute(sa.text(
        "GRANT SELECT, INSERT ON TABLE factory_model_template_applications TO app_runtime"
    ))
    op.execute(sa.text(
        "GRANT SELECT ON TABLE factory_model_template_applications TO app_backup"
    ))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0004 inspects the live database and cannot generate offline SQL.")
    bind = op.get_bind()
    factory_columns = {item["name"] for item in sa.inspect(bind).get_columns("factories")}
    if "is_demo" not in factory_columns:
        op.add_column(
            "factories",
            sa.Column("is_demo", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
    _verify_demo_column(bind)

    if sa.inspect(bind).has_table(template_applications.name):
        _verify_existing_table(bind)
    else:
        template_applications.create(bind, checkfirst=False)

    if bind.dialect.name == "postgresql":
        _install_postgresql_guards()
    elif bind.dialect.name == "sqlite":
        _install_sqlite_guards()


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0004 is intentionally non-reversible: dropping template application provenance "
        "or clearing demo-factory identity would corrupt the audit trail."
    )
