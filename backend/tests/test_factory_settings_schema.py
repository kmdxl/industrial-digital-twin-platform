"""Factory locale/unit-profile migration and database constraint tests."""
from __future__ import annotations

from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import build_engine
from app.models import Factory, Organization

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _config(monkeypatch: pytest.MonkeyPatch, url: str) -> Config:
    monkeypatch.setenv("IDTP_MIGRATION_DATABASE_URL", url)
    monkeypatch.delenv("IDTP_DATABASE_URL", raising=False)
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def test_fresh_install_has_factory_language_and_unit_constraints(tmp_path, monkeypatch):
    url = f"sqlite:///{(tmp_path / 'factory-settings-fresh.db').as_posix()}"
    config = _config(monkeypatch, url)
    command.upgrade(config, "head")
    engine = build_engine(url)
    try:
        columns = {item["name"]: item for item in inspect(engine).get_columns("factories")}
        assert columns["language"]["nullable"] is False
        assert columns["unit_system"]["nullable"] is False
        checks = {
            item.get("name")
            for item in inspect(engine).get_check_constraints("factories")
        }
        assert {"ck_factories_language", "ck_factories_unit_system"} <= checks
        with Session(engine) as db:
            organization = Organization(
                name="Factory Settings Fresh",
                slug=f"factory-settings-{uuid4().hex[:10]}",
            )
            db.add(organization)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Default Profile Factory",
                timezone="Europe/Istanbul",
            )
            db.add(factory)
            db.commit()
            assert factory.language == "ar"
            assert factory.unit_system == "metric"
    finally:
        engine.dispose()


def test_upgrade_from_0007_backfills_existing_factories_and_rejects_invalid_values(
    tmp_path,
    monkeypatch,
):
    url = f"sqlite:///{(tmp_path / 'factory-settings-upgrade.db').as_posix()}"
    config = _config(monkeypatch, url)
    engine = create_engine(url)
    try:
        # Recreate the physical factories table as it existed at revision 0007.
        # This directly exercises 0008's add-columns path without current ORM
        # metadata pre-creating the new columns through historical revision 0001.
        with engine.begin() as connection:
            connection.exec_driver_sql(
                """
                CREATE TABLE factories (
                    id VARCHAR(36) PRIMARY KEY NOT NULL,
                    organization_id VARCHAR(36) NOT NULL,
                    name VARCHAR(160) NOT NULL,
                    timezone VARCHAR(80) NOT NULL,
                    is_demo BOOLEAN NOT NULL DEFAULT false,
                    status VARCHAR(16) NOT NULL,
                    created_at DATETIME NOT NULL
                )
                """
            )
            connection.execute(
                text(
                    "INSERT INTO factories "
                    "(id, organization_id, name, timezone, is_demo, status, created_at) "
                    "VALUES ('legacy-settings-factory', 'legacy-org', "
                    "'Legacy Settings Factory', 'Europe/Istanbul', 0, 'active', CURRENT_TIMESTAMP)"
                )
            )

            migration = ScriptDirectory.from_config(config).get_revision(
                "0008_m1_factory_locale_units"
            ).module
            with Operations.context(MigrationContext.configure(connection)):
                migration.upgrade()

        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT language, unit_system FROM factories "
                    "WHERE id='legacy-settings-factory'"
                )
            ).one()
            assert row == ("ar", "metric")

        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE factories SET language='fr' WHERE id='legacy-settings-factory'")
                )
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE factories SET unit_system='si' WHERE id='legacy-settings-factory'")
                )
    finally:
        engine.dispose()

