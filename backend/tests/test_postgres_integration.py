from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models import AuditEvent, Membership, Organization, User
from app.security import hash_password
from app.services.auth import issue_initial_setup_token

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
MIGRATOR_URL = os.getenv("IDTP_MIGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL or not MIGRATOR_URL,
    reason="PostgreSQL integration requires IDTP_POSTGRES_TEST_URL and IDTP_MIGRATION_DATABASE_URL.",
)


def test_postgres_roles_migrations_and_concurrent_admin_governance():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    migrator_engine = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    settings = Settings(
        environment="production",
        database_url=RUNTIME_URL,
        security_pepper="postgres-integration-pepper-material-32-bytes-min",
        cookie_secure=True,
        trusted_proxy_header=False,
    )
    app = create_app(settings, engine_override=runtime_engine)

    try:
        # The login role is the only identity used by API-style DB sessions.
        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            role_rows = connection.execute(text("""
                SELECT
                    has_table_privilege('app_runtime', 'organizations', 'SELECT'),
                    has_table_privilege('app_runtime', 'organizations', 'INSERT'),
                    has_table_privilege('app_runtime', 'audit_log', 'SELECT'),
                    has_table_privilege('app_runtime', 'audit_log', 'INSERT'),
                    has_table_privilege('app_runtime', 'audit_log', 'UPDATE'),
                    has_table_privilege('app_runtime', 'audit_log', 'DELETE'),
                    has_table_privilege('app_runtime', 'audit_log', 'TRUNCATE'),
                    has_table_privilege('app_backup', 'audit_log', 'SELECT'),
                    has_table_privilege('app_backup', 'audit_log', 'INSERT'),
                    has_table_privilege('app_maintenance', 'audit_log', 'SELECT'),
                    has_table_privilege('app_maintenance', 'audit_log', 'DELETE'),
                    has_schema_privilege('app_runtime', 'public', 'CREATE'),
                    has_table_privilege('app_runtime', 'alembic_version', 'SELECT')
            """)).one()
            assert role_rows == (True, True, True, True, False, False, False, True, False, False, False, False, False)
            role_flags = connection.execute(
                text(
                    "SELECT rolcanlogin, rolsuper "
                    "FROM pg_roles WHERE rolname='app_owner'"
                )
            ).one()
            assert role_flags == (False, False)
            assert connection.scalar(text("SELECT pg_has_role('app_migrator', 'app_owner', 'SET')")) is True
            assert connection.scalar(text("""
                SELECT EXISTS (
                    SELECT 1 FROM pg_trigger
                    WHERE tgname = 'trg_audit_log_no_update_delete' AND NOT tgisinternal
                )
            """)) is True

        # First-admin setup is serialized by the singleton setup row.
        with Session(runtime_engine) as db:
            setup_token = issue_initial_setup_token(db)

        setup_payloads = [
            {
                "organization_name": f"First Install {index}",
                "organization_slug": f"first-install-{index}",
                "admin_name": f"First Admin {index}",
                "admin_email": f"first-admin-{index}@example.test",
                "password": "First-Admin-Password-2026",
            }
            for index in (1, 2)
        ]

        def perform_setup(payload: dict) -> int:
            with TestClient(app, base_url="https://localhost") as client:
                response = client.post(
                    "/api/v1/setup/initial-admin",
                    headers={"X-Setup-Token": setup_token},
                    json=payload,
                )
                return response.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            setup_statuses = list(pool.map(perform_setup, setup_payloads))
        assert sorted(setup_statuses) == [201, 410]

        with Session(runtime_engine) as db:
            organization = db.scalar(select(Organization))
            first_admin = db.scalar(select(User).where(User.organization_id == organization.id))
            second_admin = User(
                organization_id=organization.id,
                email="second-admin@example.test",
                full_name="Second Admin",
                password_hash=hash_password("Second-Admin-Password-2026"),
                must_change_password=False,
            )
            db.add(second_admin)
            db.flush()
            db.add(Membership(
                organization_id=organization.id,
                user_id=second_admin.id,
                factory_id=None,
                scope_key="__organization__",
                role="Admin",
            ))
            db.commit()
            first_admin_id = first_admin.id
            second_admin_id = second_admin.id
            organization_id = organization.id

        first_client = TestClient(app, base_url="https://localhost")
        second_client = TestClient(app, base_url="https://localhost")
        try:
            first_login = first_client.post(
                "/api/v1/auth/login",
                json={
                    "organization_slug": setup_payloads[0]["organization_slug"],
                    "email": "first-admin-1@example.test",
                    "password": "First-Admin-Password-2026",
                },
            )
            # Exactly one of the two first-setup payloads won. Discover the resulting slug.
            if first_login.status_code != 200:
                first_client.close()
                first_client = TestClient(app, base_url="https://localhost")
                first_login = first_client.post(
                    "/api/v1/auth/login",
                    json={
                        "organization_slug": setup_payloads[1]["organization_slug"],
                        "email": "first-admin-2@example.test",
                        "password": "First-Admin-Password-2026",
                    },
                )
            assert first_login.status_code == 200
            with Session(runtime_engine) as db:
                org_slug = db.get(Organization, organization_id).slug
            second_login = second_client.post(
                "/api/v1/auth/login",
                json={
                    "organization_slug": org_slug,
                    "email": "second-admin@example.test",
                    "password": "Second-Admin-Password-2026",
                },
            )
            assert second_login.status_code == 200
            first_csrf = first_login.json()["csrf_token"]
            second_csrf = second_login.json()["csrf_token"]

            def demote_other(client: TestClient, csrf_token: str, target_user_id: str) -> int:
                response = client.delete(
                    f"/api/v1/admin/users/{target_user_id}/admin-membership",
                    headers={"X-CSRF-Token": csrf_token},
                )
                return response.status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda args: demote_other(*args),
                    [
                        (first_client, first_csrf, second_admin_id),
                        (second_client, second_csrf, first_admin_id),
                    ],
                ))
            assert results.count(204) == 1
            assert sorted(results) in ([204, 403], [204, 409])
            with Session(runtime_engine) as db:
                remaining_admins = db.scalar(
                    select(User.id)
                    .join(Membership, Membership.user_id == User.id)
                    .where(
                        Membership.organization_id == organization_id,
                        Membership.factory_id.is_(None),
                        Membership.role == "Admin",
                        User.is_active.is_(True),
                    )
                )
                admin_count = db.scalar(
                    select(func.count(Membership.id))
                    .join(User, User.id == Membership.user_id)
                    .where(
                        Membership.organization_id == organization_id,
                        Membership.factory_id.is_(None),
                        Membership.role == "Admin",
                        User.is_active.is_(True),
                    )
                )
                assert remaining_admins is not None
                assert admin_count == 1
        finally:
            first_client.close()
            second_client.close()

        # Audit append-only is also protected by a database trigger, not only API permissions.
        audit_id = None
        with Session(runtime_engine) as db:
            org = db.get(Organization, organization_id)
            audit = AuditEvent(
                organization_id=org.id,
                actor_user_id=None,
                event_type="ci.append_only_probe",
                outcome="success",
                metadata_json={"probe": True},
            )
            db.add(audit)
            db.commit()
            audit_id = audit.id

        with migrator_engine.connect() as connection:
            connection.exec_driver_sql("SET ROLE app_owner")
            with pytest.raises(DBAPIError):
                connection.execute(text("UPDATE audit_log SET outcome='tampered' WHERE id=:id"), {"id": audit_id})
            connection.rollback()

    finally:
        app.state.engine.dispose()
        runtime_engine.dispose()
        migrator_engine.dispose()
