"""M1-A3 template-provenance migration and SQLite guard tests."""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import build_engine
from app.models import (
    AssetTypeTemplateSchema,
    Factory,
    FactoryModelTemplateApplication,
    Organization,
    User,
)
from app.templates.packaging_schema_v1_1_0 import (
    SCHEMAS_BY_KIND,
    TEMPLATE_KEY,
    TEMPLATE_VERSION,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _config(monkeypatch: pytest.MonkeyPatch, url: str) -> Config:
    monkeypatch.setenv("IDTP_MIGRATION_DATABASE_URL", url)
    monkeypatch.delenv("IDTP_DATABASE_URL", raising=False)
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


@pytest.fixture
def migrated(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'migrated-template.db').as_posix()}"
    config = _config(monkeypatch, url)
    command.upgrade(config, "0001_m0a_identity")
    command.upgrade(config, "head")
    engine = build_engine(url)
    try:
        yield engine, url
    finally:
        engine.dispose()


def test_fresh_install_has_demo_flag_template_marker_and_sqlite_guards(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'fresh-template.db').as_posix()}"
    config = _config(monkeypatch, url)
    command.upgrade(config, "0001_m0a_identity")
    command.upgrade(config, "head")
    engine = build_engine(url)
    try:
        columns = {item["name"]: item for item in inspect(engine).get_columns("factories")}
        assert "is_demo" in columns
        assert columns["is_demo"]["nullable"] is False
        assert inspect(engine).has_table("factory_model_template_applications")
        check_names = {
            item.get("name")
            for item in inspect(engine).get_check_constraints("factory_model_template_applications")
        }
        assert {
            "ck_factory_template_application_key",
            "ck_factory_template_application_version",
            "ck_factory_template_application_revision",
        } <= check_names
        with engine.connect() as connection:
            triggers = {
                row[0]
                for row in connection.execute(
                    text("SELECT name FROM sqlite_master WHERE type = 'trigger'")
                )
            }
        assert {
            "trg_factory_template_applications_no_update",
            "trg_factory_template_applications_no_delete",
            "trg_factories_demo_flag_monotonic",
        } <= triggers
    finally:
        engine.dispose()


def test_upgrade_from_existing_0003_adds_demo_flag_and_template_marker(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'upgrade-template.db').as_posix()}"
    config = _config(monkeypatch, url)
    command.upgrade(config, "0001_m0a_identity")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO organizations (id, name, slug, is_active, created_at) "
                "VALUES ('org-template-upgrade', 'Existing Org', 'org-template-upgrade', 1, CURRENT_TIMESTAMP)"
            )
            connection.exec_driver_sql(
                "INSERT INTO factories (id, organization_id, name, timezone, is_demo, status, created_at) "
                "VALUES ('factory-template-upgrade', 'org-template-upgrade', 'Existing Factory', "
                "'Europe/Istanbul', 0, 'active', CURRENT_TIMESTAMP)"
            )
        engine.dispose()
        command.upgrade(config, "0003_m1_factory_model_drafts")
        engine = create_engine(url)
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE factory_model_template_applications")
            connection.exec_driver_sql("ALTER TABLE factories DROP COLUMN is_demo")
    finally:
        engine.dispose()

    command.upgrade(config, "head")
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            assert connection.scalar(
                text("SELECT is_demo FROM factories WHERE id = 'factory-template-upgrade'")
            ) == 0
            assert connection.scalar(
                text("SELECT count(*) FROM factory_model_drafts WHERE factory_id = 'factory-template-upgrade'")
            ) == 1
        assert inspect(engine).has_table("factory_model_template_applications")
    finally:
        engine.dispose()


def test_sqlite_template_application_marker_is_append_only_and_demo_flag_cannot_be_cleared(migrated):
    engine, _url = migrated
    organization_id = str(uuid4())
    factory_id = str(uuid4())
    user_id = str(uuid4())
    with Session(engine) as db:
        organization = Organization(
            id=organization_id,
            name="Template Org",
            slug=f"template-{uuid4().hex[:10]}",
        )
        db.add(organization)
        db.flush()
        user = User(
            id=user_id,
            organization_id=organization_id,
            email=f"template-{uuid4().hex[:10]}@example.invalid",
            full_name="Template Actor",
            password_hash="test-only-not-used",
        )
        factory = Factory(
            id=factory_id,
            organization_id=organization_id,
            name="Template Factory",
            timezone="Europe/Istanbul",
            is_demo=True,
        )
        db.add_all([user, factory])
        db.commit()
        marker = FactoryModelTemplateApplication(
            organization_id=organization_id,
            factory_id=factory_id,
            template_key="packaging.line.standard",
            template_version="1.0.0",
            applied_revision=1,
            applied_by_user_id=user_id,
        )
        db.add(marker)
        db.commit()
        marker_id = marker.id

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text(
                    "UPDATE factory_model_template_applications "
                    "SET template_version = '2.0.0' WHERE id = :id"
                ),
                {"id": marker_id},
            )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text("DELETE FROM factory_model_template_applications WHERE id = :id"),
                {"id": marker_id},
            )

    with pytest.raises(IntegrityError):
        with engine.begin() as connection:
            connection.execute(
                text("UPDATE factories SET is_demo = false WHERE id = :id"),
                {"id": factory_id},
            )

    for template_key, template_version in (("", "1.0.0"), ("packaging.line.standard", "")):
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text(
                        "INSERT INTO factory_model_template_applications "
                        "(id, organization_id, factory_id, template_key, template_version, "
                        "applied_revision, applied_by_user_id, created_at) "
                        "VALUES (:id, :organization_id, :factory_id, :template_key, "
                        ":template_version, 2, :actor_id, CURRENT_TIMESTAMP)"
                    ),
                    {
                        "id": str(uuid4()),
                        "organization_id": organization_id,
                        "factory_id": factory_id,
                        "template_key": template_key,
                        "template_version": template_version,
                        "actor_id": user_id,
                    },
                )



def _assert_packaging_attribute_schemas(engine):
    with Session(engine) as db:
        rows = db.query(AssetTypeTemplateSchema).filter_by(
            template_key=TEMPLATE_KEY,
            template_version=TEMPLATE_VERSION,
        ).all()
        assert {row.kind: row.attribute_schema for row in rows} == SCHEMAS_BY_KIND


def test_fresh_install_seeds_packaging_attribute_schemas_and_immutability(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'fresh-attribute-schemas.db').as_posix()}"
    config = _config(monkeypatch, url)
    command.upgrade(config, "0001_m0a_identity")
    engine = create_engine(url)
    try:
        assert inspect(engine).has_table("asset_type_template_schemas")
    finally:
        engine.dispose()

    command.upgrade(config, "head")
    engine = build_engine(url)
    try:
        _assert_packaging_attribute_schemas(engine)
        with engine.connect() as connection:
            names = {
                row[0]
                for row in connection.execute(
                    text("SELECT name FROM sqlite_master WHERE type='trigger'")
                )
            }
        assert "trg_asset_type_template_schemas_no_update" in names
        assert "trg_asset_type_template_schemas_no_delete" in names
    finally:
        engine.dispose()


def test_upgrade_from_0008_creates_missing_attribute_schema_registry(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'upgrade-attribute-schemas.db').as_posix()}"
    config = _config(monkeypatch, url)
    command.upgrade(config, "0008_m1_factory_locale_units")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE asset_type_template_schemas")
        assert not inspect(engine).has_table("asset_type_template_schemas")
    finally:
        engine.dispose()

    command.upgrade(config, "head")
    engine = build_engine(url)
    try:
        assert inspect(engine).has_table("asset_type_template_schemas")
        _assert_packaging_attribute_schemas(engine)
    finally:
        engine.dispose()
