"""Create the revisioned factory-model draft aggregate.

Revision ID: 0003_m1_factory_model_drafts
Revises: 0002_m1_factory_model_core
Create Date: 2026-12-21
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import sqlalchemy as sa
from alembic import op

revision = "0003_m1_factory_model_drafts"
down_revision = "0002_m1_factory_model_core"
branch_labels = None
depends_on = None

metadata = sa.MetaData()
sa.Table(
    "factories",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
)

factory_model_drafts = sa.Table(
    "factory_model_drafts",
    metadata,
    sa.Column("id", sa.String(36), primary_key=True),
    sa.Column("organization_id", sa.String(36), nullable=False),
    sa.Column("factory_id", sa.String(36), nullable=False),
    sa.Column("revision", sa.Integer, nullable=False, server_default="0"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    sa.UniqueConstraint(
        "factory_id",
        "organization_id",
        name="uq_factory_model_drafts_factory_org",
    ),
    sa.ForeignKeyConstraint(
        ["factory_id", "organization_id"],
        ["factories.id", "factories.organization_id"],
        ondelete="RESTRICT",
        name="fk_factory_model_drafts_factory_org",
    ),
    sa.CheckConstraint("revision >= 0", name="ck_factory_model_drafts_revision"),
)


def _verify_existing_table(bind: sa.engine.Connection) -> None:
    inspector = sa.inspect(bind)
    issues: list[str] = []
    actual_columns = {item["name"]: item for item in inspector.get_columns("factory_model_drafts")}
    expected = {
        "id": (sa.String, 36, False),
        "organization_id": (sa.String, 36, False),
        "factory_id": (sa.String, 36, False),
        "revision": (sa.Integer, None, False),
        "created_at": (sa.DateTime, None, False),
        "updated_at": (sa.DateTime, None, False),
    }
    for name, (type_class, length, nullable) in expected.items():
        actual = actual_columns.get(name)
        if actual is None:
            issues.append(f"missing column {name}")
            continue
        if not isinstance(actual["type"], type_class):
            issues.append(f"column {name} has an incompatible type")
        elif length is not None and getattr(actual["type"], "length", None) != length:
            issues.append(f"column {name} has an incompatible length")
        if bool(actual["nullable"]) != nullable:
            issues.append(f"column {name} nullability differs")

    actual_pk = tuple(inspector.get_pk_constraint("factory_model_drafts").get("constrained_columns") or ())
    if actual_pk != ("id",):
        issues.append(f"primary key differs: {actual_pk}")

    actual_uniques = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints("factory_model_drafts")
    }
    if actual_uniques.get("uq_factory_model_drafts_factory_org") != ("factory_id", "organization_id"):
        issues.append("factory/org unique constraint has an unexpected definition")

    actual_fks = {
        item.get("name"): (
            tuple(item.get("constrained_columns") or ()),
            item.get("referred_table"),
            tuple(item.get("referred_columns") or ()),
            ((item.get("options") or {}).get("ondelete") or "").upper(),
        )
        for item in inspector.get_foreign_keys("factory_model_drafts")
    }
    expected_fk = (
        ("factory_id", "organization_id"),
        "factories",
        ("id", "organization_id"),
        "RESTRICT",
    )
    if actual_fks.get("fk_factory_model_drafts_factory_org") != expected_fk:
        issues.append("factory/org foreign key has an unexpected definition")

    actual_checks = {
        item.get("name"): "".join(str(item.get("sqltext") or "").lower().split())
        for item in inspector.get_check_constraints("factory_model_drafts")
    }
    if actual_checks.get("ck_factory_model_drafts_revision") not in {
        "revision>=0",
        "(revision>=0)",
    }:
        issues.append("revision check constraint has an unexpected definition")

    if issues:
        raise RuntimeError(
            "Existing factory_model_drafts table does not match migration 0003: "
            + "; ".join(issues)
            + ". Refusing to continue."
        )


def _seed_existing_factories(bind: sa.engine.Connection) -> None:
    factories = bind.execute(
        sa.select(metadata.tables["factories"].c.id, metadata.tables["factories"].c.organization_id)
    ).all()
    existing = set(
        bind.execute(
            sa.select(factory_model_drafts.c.factory_id, factory_model_drafts.c.organization_id)
        ).all()
    )
    now = datetime.now(timezone.utc)
    missing = [
        {
            "id": str(uuid4()),
            "organization_id": organization_id,
            "factory_id": factory_id,
            "revision": 0,
            "created_at": now,
            "updated_at": now,
        }
        for factory_id, organization_id in factories
        if (factory_id, organization_id) not in existing
    ]
    if missing:
        bind.execute(sa.insert(factory_model_drafts), missing)


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0003 inspects the live database and cannot generate offline SQL.")
    bind = op.get_bind()
    if sa.inspect(bind).has_table("factory_model_drafts"):
        _verify_existing_table(bind)
    else:
        factory_model_drafts.create(bind, checkfirst=False)
    _seed_existing_factories(bind)


def downgrade() -> None:
    op.drop_table("factory_model_drafts")
