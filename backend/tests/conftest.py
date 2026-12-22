from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database import Base, build_engine, build_session_factory
from app.main import create_app
from app.models import AssetType, AssetTypeTemplateSchema, User, utc_now
from app.security import hash_password
from app.services.auth import issue_initial_setup_token
from app.templates.packaging_schema_v1_1_0 import (
    SCHEMAS_BY_KIND,
    TEMPLATE_KEY,
    TEMPLATE_VERSION,
    schema_record_id,
)


@dataclass
class TestSystem:
    client: TestClient
    engine: Engine
    session_factory: sessionmaker[Session]
    settings: Settings
    setup_token: str
    admin_id: str | None = None
    organization_id: str | None = None


@pytest.fixture

def system() -> TestSystem:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    # Test-only seed data for the migration-owned, read-only system asset-type catalogue.
    with build_session_factory(engine)() as seed_db:
        seed_db.add_all(
            [
                AssetType(
                    id="831450d2-a648-5366-a578-2935321d8b78",
                    kind="department",
                    attribute_schema={"type": "object", "properties": {}, "additionalProperties": False},
                    created_at=utc_now(),
                ),
                AssetType(
                    id="df227e97-3b04-5c3b-b023-72b70e84d9f9",
                    kind="production_line",
                    attribute_schema={"type": "object", "properties": {}, "additionalProperties": False},
                    created_at=utc_now(),
                ),
                AssetType(
                    id="cbc8517f-87e5-540e-ab65-4c8399ae2261",
                    kind="station",
                    attribute_schema={"type": "object", "properties": {}, "additionalProperties": False},
                    created_at=utc_now(),
                ),
                AssetType(
                    id="dbb1bb5d-c0a9-5a87-86a8-b9d21a33de0c",
                    kind="machine",
                    attribute_schema={"type": "object", "properties": {}, "additionalProperties": False},
                    created_at=utc_now(),
                ),
                AssetType(
                    id="8415fbf1-21b9-51ab-b588-aa8aa5ce0ada",
                    kind="buffer",
                    attribute_schema={"type": "object", "properties": {}, "additionalProperties": False},
                    created_at=utc_now(),
                ),
            ]
        )
        seed_db.flush()
        asset_type_ids = {
            "department": "831450d2-a648-5366-a578-2935321d8b78",
            "production_line": "df227e97-3b04-5c3b-b023-72b70e84d9f9",
            "station": "cbc8517f-87e5-540e-ab65-4c8399ae2261",
            "machine": "dbb1bb5d-c0a9-5a87-86a8-b9d21a33de0c",
            "buffer": "8415fbf1-21b9-51ab-b588-aa8aa5ce0ada",
        }
        seed_db.add_all(
            [
                AssetTypeTemplateSchema(
                    id=schema_record_id(kind),
                    asset_type_id=asset_type_ids[kind],
                    kind=kind,
                    template_key=TEMPLATE_KEY,
                    template_version=TEMPLATE_VERSION,
                    attribute_schema=SCHEMAS_BY_KIND[kind],
                    created_at=utc_now(),
                )
                for kind in asset_type_ids
            ]
        )
        seed_db.commit()
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TRIGGER audit_log_no_update "
            "BEFORE UPDATE ON audit_log BEGIN "
            "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER audit_log_no_delete "
            "BEFORE DELETE ON audit_log BEGIN "
            "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER factory_model_versions_no_update "
            "BEFORE UPDATE ON factory_model_versions BEGIN "
            "SELECT RAISE(ABORT, 'published factory model versions are immutable'); END"
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER factory_model_versions_no_delete "
            "BEFORE DELETE ON factory_model_versions BEGIN "
            "SELECT RAISE(ABORT, 'published factory model versions are immutable'); END"
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER asset_type_template_schemas_no_update "
            "BEFORE UPDATE ON asset_type_template_schemas BEGIN "
            "SELECT RAISE(ABORT, 'asset type template schemas are immutable'); END"
        )
        connection.exec_driver_sql(
            """
            CREATE TRIGGER machine_product_parameters_guard_insert
            BEFORE INSERT ON machine_product_parameters
            BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM assets
                    WHERE id = NEW.machine_asset_id
                      AND factory_id = NEW.factory_id
                      AND organization_id = NEW.organization_id
                      AND kind = 'machine'
                      AND status = 'active'
                ) THEN RAISE(ABORT, 'MACHINE_NOT_FOUND') END;
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM products
                    WHERE id = NEW.product_id
                      AND factory_id = NEW.factory_id
                      AND organization_id = NEW.organization_id
                ) THEN RAISE(ABORT, 'PRODUCT_NOT_FOUND') END;
                SELECT CASE WHEN EXISTS (
                    SELECT 1 FROM machine_product_parameters existing
                    WHERE existing.machine_asset_id = NEW.machine_asset_id
                      AND existing.product_id = NEW.product_id
                      AND existing.effective_from < COALESCE(NEW.effective_to, '9999-12-31 23:59:59.999999')
                      AND (existing.effective_to IS NULL OR existing.effective_to > NEW.effective_from)
                ) THEN RAISE(ABORT, 'PARAMETER_PERIOD_OVERLAP') END;
            END
            """
        )
        connection.exec_driver_sql(
            """
            CREATE TRIGGER machine_product_parameters_guard_update
            BEFORE UPDATE ON machine_product_parameters
            BEGIN
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM assets
                    WHERE id = NEW.machine_asset_id
                      AND factory_id = NEW.factory_id
                      AND organization_id = NEW.organization_id
                      AND kind = 'machine'
                      AND status = 'active'
                ) THEN RAISE(ABORT, 'MACHINE_NOT_FOUND') END;
                SELECT CASE WHEN NOT EXISTS (
                    SELECT 1 FROM products
                    WHERE id = NEW.product_id
                      AND factory_id = NEW.factory_id
                      AND organization_id = NEW.organization_id
                ) THEN RAISE(ABORT, 'PRODUCT_NOT_FOUND') END;
                SELECT CASE WHEN EXISTS (
                    SELECT 1 FROM machine_product_parameters existing
                    WHERE existing.id <> NEW.id
                      AND existing.machine_asset_id = NEW.machine_asset_id
                      AND existing.product_id = NEW.product_id
                      AND existing.effective_from < COALESCE(NEW.effective_to, '9999-12-31 23:59:59.999999')
                      AND (existing.effective_to IS NULL OR existing.effective_to > NEW.effective_from)
                ) THEN RAISE(ABORT, 'PARAMETER_PERIOD_OVERLAP') END;
            END
            """
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER asset_type_template_schemas_no_delete "
            "BEFORE DELETE ON asset_type_template_schemas BEGIN "
            "SELECT RAISE(ABORT, 'asset type template schemas are immutable'); END"
        )
        connection.exec_driver_sql(
            """
            CREATE TRIGGER data_sources_validate_insert
            BEFORE INSERT ON data_sources
            WHEN NEW.storage_key GLOB '*[^0-9a-f]*'
              OR NEW.sha256 GLOB '*[^0-9a-f]*'
            BEGIN
                SELECT RAISE(ABORT, 'DATA_SOURCE_KEY_OR_DIGEST_INVALID');
            END
            """
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER data_sources_no_update "
            "BEFORE UPDATE ON data_sources BEGIN "
            "SELECT RAISE(ABORT, 'data_sources are immutable'); END"
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER data_sources_no_delete "
            "BEFORE DELETE ON data_sources BEGIN "
            "SELECT RAISE(ABORT, 'data_sources are immutable'); END"
        )
    factory = build_session_factory(engine)
    settings = Settings(
        environment="test",
        database_url="sqlite://",
        security_pepper="test-pepper-material-that-is-at-least-32-bytes",
        cookie_secure=False,
        login_failure_limit=3,
        login_failure_window_minutes=15,
        login_lock_minutes=15,
    )
    app = create_app(settings, engine_override=engine)
    client = TestClient(app)
    with factory() as db:
        setup_token = issue_initial_setup_token(db)
    test_system = TestSystem(client, engine, factory, settings, setup_token)
    try:
        yield test_system
    finally:
        client.close()
        engine.dispose()


def bootstrap_admin(system: TestSystem, *, password: str = "A-Strong-Admin-Pass-2026") -> dict:
    response = system.client.post(
        "/api/v1/setup/initial-admin",
        headers={"X-Setup-Token": system.setup_token},
        json={
            "organization_name": "North Plant Group",
            "organization_slug": "north-plant",
            "admin_name": "Initial Admin",
            "admin_email": "admin@example.test",
            "password": password,
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    system.admin_id = payload["admin"]["id"]
    system.organization_id = payload["organization_id"]
    return payload


def sign_in(
    system: TestSystem,
    *,
    email: str = "admin@example.test",
    password: str = "A-Strong-Admin-Pass-2026",
) -> str:
    response = system.client.post(
        "/api/v1/auth/login",
        json={"organization_slug": "north-plant", "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    csrf = response.json()["csrf_token"]
    return csrf


def csrf_headers(token: str) -> dict[str, str]:
    return {"X-CSRF-Token": token}


def create_factory(
    system: TestSystem,
    token: str,
    *,
    name: str = "Packaging Factory",
    is_demo: bool = False,
) -> str:
    response = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(token),
        json={
            "name": name,
            "timezone": "Europe/Istanbul",
            "language": "ar",
            "unit_system": "metric",
            "is_demo": is_demo,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def insert_user(system: TestSystem, *, org_id: str, email: str, name: str) -> User:
    with system.session_factory() as db:
        user = User(
            organization_id=org_id,
            email=email,
            full_name=name,
            password_hash=hash_password("Temporary-Password-2026"),
            must_change_password=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
