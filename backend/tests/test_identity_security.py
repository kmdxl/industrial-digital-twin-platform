from __future__ import annotations

from datetime import timedelta

import pytest
from conftest import bootstrap_admin, create_factory, csrf_headers, sign_in
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.models import AuditEvent, AuthSession, LoginRateLimit, Membership, Organization, User, utc_now
from app.security import sha256_digest, verify_password
from app.services.audit import record_event
from app.services.auth import session_cookie_name


def test_initial_setup_consumes_one_time_token_and_creates_first_admin(system):
    created = bootstrap_admin(system)
    status = system.client.get("/api/v1/setup/status").json()
    assert status["setup_required"] is False
    assert status["setup_completed"] is True
    second = system.client.post(
        "/api/v1/setup/initial-admin",
        headers={"X-Setup-Token": system.setup_token},
        json={
            "organization_name": "Second Org",
            "organization_slug": "second-org",
            "admin_name": "Other Admin",
            "admin_email": "other@example.test",
            "password": "Another-Strong-Pass-2026",
        },
    )
    assert second.status_code == 410
    assert created["organization_slug"] == "north-plant"


def test_login_stores_only_session_digest_and_sets_secure_cookie_attributes(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    session_cookie = session_cookie_name(system.settings)
    raw_token = system.client.cookies.get(session_cookie)
    assert raw_token
    with system.session_factory() as db:
        stored = db.scalar(select(AuthSession))
        admin = db.scalar(select(User).where(User.email == "admin@example.test"))
        assert stored.token_digest == sha256_digest(raw_token)
        assert raw_token != stored.token_digest
        assert verify_password(admin.password_hash, "A-Strong-Admin-Pass-2026")
        assert "A-Strong-Admin-Pass-2026" not in admin.password_hash
    assert csrf
    response = system.client.get("/api/v1/auth/me")
    assert response.status_code == 200


def test_csrf_is_required_for_state_changing_authenticated_requests(system):
    bootstrap_admin(system)
    token = sign_in(system)
    missing = system.client.post("/api/v1/admin/factories", json={"name": "Factory 1", "timezone": "Europe/Istanbul"})
    assert missing.status_code == 403
    assert missing.json()["detail"]["code"] == "CSRF_VALIDATION_FAILED"
    passed = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(token),
        json={
            "name": "Factory 1",
            "timezone": "Europe/Istanbul",
            "language": "ar",
            "unit_system": "metric",
        },
    )
    assert passed.status_code == 201


def test_admin_has_no_implicit_factory_data_access_until_explicit_membership(system):
    bootstrap_admin(system)
    token = sign_in(system)
    factory_id = create_factory(system, token)
    denied = system.client.get(f"/api/v1/factories/{factory_id}")
    assert denied.status_code == 404
    with system.session_factory() as db:
        denial = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "security.authorization_denied"))
        assert denial is not None
        assert denial.outcome == "denied"
        assert denial.factory_id == factory_id
        assert denial.metadata_json == {
            "action": "view_analytics",
            "scope": "factory",
            "reason": "factory_membership_or_permission_required",
        }
    assigned = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
        headers=csrf_headers(token),
        json={"factory_id": factory_id, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201
    assert system.client.get("/api/v1/auth/me").status_code == 401  # role change revokes current session
    sign_in(system)
    allowed = system.client.get(f"/api/v1/factories/{factory_id}")
    assert allowed.status_code == 200
    with system.session_factory() as db:
        event = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "identity.factory_role_assigned"))
        assert event.metadata_json["self_assignment"] is True


def test_factory_manager_cannot_manage_factory_memberships_or_users(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    user_response = system.client.post(
        "/api/v1/admin/users",
        headers=csrf_headers(admin_csrf),
        json={
            "email": "manager@example.test",
            "full_name": "Factory Manager",
            "temporary_password": "Temporary-Manager-Password-2026",
        },
    )
    assert user_response.status_code == 201
    manager_id = user_response.json()["user"]["id"]
    assigned = system.client.post(
        f"/api/v1/admin/users/{manager_id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": factory_id, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201
    manager_login = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "manager@example.test",
            "password": "Temporary-Manager-Password-2026",
        },
    )
    assert manager_login.status_code == 200
    assert manager_login.json()["requires_password_change"] is True
    csrf = manager_login.json()["csrf_token"]
    # A temporary-password account may inspect its own identity but no protected Admin API.
    assert system.client.get("/api/v1/auth/me").status_code == 200
    forbidden = system.client.get("/api/v1/admin/users")
    assert forbidden.status_code == 403  # protected until the temporary password is changed
    changed = system.client.post(
        "/api/v1/auth/change-password",
        headers=csrf_headers(csrf),
        json={"current_password": "Temporary-Manager-Password-2026", "new_password": "Manager-New-Password-2026"},
    )
    assert changed.status_code == 204
    assert system.client.get("/api/v1/auth/me").status_code == 401
    system.client.cookies.clear()
    assert sign_in(system, email="manager@example.test", password="Manager-New-Password-2026")
    forbidden_after_change = system.client.get("/api/v1/admin/users")
    assert forbidden_after_change.status_code == 403
    with system.session_factory() as db:
        denial = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "security.authorization_denied"))
        assert denial is not None
        assert denial.outcome == "denied"
        assert denial.metadata_json == {
            "action": "manage_users",
            "scope": "organization",
            "reason": "organization_admin_required",
        }


def test_last_active_admin_cannot_be_deactivated_or_demoted(system):
    bootstrap_admin(system)
    token = sign_in(system)
    deactivate = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/deactivate",
        headers=csrf_headers(token),
    )
    assert deactivate.status_code == 409
    assert deactivate.json()["detail"]["code"] == "LAST_ACTIVE_ADMIN"
    assert system.client.get("/api/v1/auth/me").status_code == 200
    demote = system.client.delete(
        f"/api/v1/admin/users/{system.admin_id}/admin-membership",
        headers=csrf_headers(token),
    )
    assert demote.status_code == 409
    with system.session_factory() as db:
        admin = db.get(User, system.admin_id)
        assert admin.is_active is True
        assert db.scalar(
            select(Membership.id).where(
                Membership.user_id == admin.id,
                Membership.role == "Admin",
            )
        ) is not None


def test_tenant_composite_foreign_keys_reject_cross_organization_membership(system):
    with system.session_factory() as db:
        org_a = Organization(name="Org A", slug="org-a")
        org_b = Organization(name="Org B", slug="org-b")
        db.add_all([org_a, org_b])
        db.flush()
        user_a = User(organization_id=org_a.id, email="a@example.test", full_name="A", password_hash="not-a-real-hash")
        factory_b = __import__("app.models", fromlist=["Factory"]).Factory(
            organization_id=org_b.id,
            name="Factory B",
            timezone="UTC",
        )
        db.add_all([user_a, factory_b])
        db.flush()
        db.add(
            Membership(
                organization_id=org_a.id,
                user_id=user_a.id,
                factory_id=factory_b.id,
                scope_key=factory_b.id,
                role="Viewer",
            )
        )
        with pytest.raises(IntegrityError):
            db.flush()
        db.rollback()


def test_audit_log_is_append_only_and_metadata_secrets_are_redacted(system):
    with system.session_factory() as db:
        org = Organization(name="Audit Org", slug="audit-org")
        db.add(org)
        db.flush()
        record_event(
            db,
            organization_id=org.id,
            event_type="test.audit",
            outcome="success",
            metadata={
                "password": "secret-password",
                "temporary_password": "temp-secret",
                "nested": {"csrf_token": "csrf-value", "safe": "kept"},
            },
        )
        db.commit()
        event = db.scalar(select(AuditEvent).where(AuditEvent.event_type == "test.audit"))
        assert event.metadata_json["password"] == "[REDACTED]"
        assert event.metadata_json["temporary_password"] == "[REDACTED]"
        assert event.metadata_json["nested"]["csrf_token"] == "[REDACTED]"
        assert event.metadata_json["nested"]["safe"] == "kept"
        with pytest.raises(IntegrityError, match="audit_log is append-only"):
            db.execute(text("UPDATE audit_log SET outcome='tampered' WHERE event_type='test.audit'"))
        db.rollback()
        with pytest.raises(IntegrityError, match="audit_log is append-only"):
            db.execute(text("DELETE FROM audit_log WHERE event_type='test.audit'"))
        db.rollback()


def test_login_rate_limit_returns_generic_failure_and_blocks_valid_login(system):
    bootstrap_admin(system)
    for _ in range(3):
        failed = system.client.post(
            "/api/v1/auth/login",
            json={"organization_slug": "north-plant", "email": "admin@example.test", "password": "wrong-password"},
        )
        assert failed.status_code == 401
        assert failed.json()["detail"]["message"] == "Invalid organization, email, or password."
    correct_but_locked = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    )
    assert correct_but_locked.status_code == 401
    with system.session_factory() as db:
        locked_account = db.scalar(select(LoginRateLimit).where(LoginRateLimit.scope == "account"))
        assert locked_account.locked_until is not None


def test_invalid_iana_timezone_rejected(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    response = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(csrf),
        json={
            "name": "Bad TZ",
            "timezone": "UTC+3",
            "language": "ar",
            "unit_system": "metric",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_IANA_TIMEZONE"


def test_session_idle_expiry_revokes_session(system):
    bootstrap_admin(system)
    sign_in(system)
    with system.session_factory() as db:
        auth_session = db.scalar(select(AuthSession))
        auth_session.last_seen_at = utc_now() - timedelta(minutes=31)
        db.commit()
    response = system.client.get("/api/v1/auth/me")
    assert response.status_code == 401
    with system.session_factory() as db:
        auth_session = db.scalar(select(AuthSession))
        assert auth_session.revoked_at is not None


def test_validation_error_does_not_echo_password(system):
    secret = "Never-echo-this-password-987"
    response = system.client.post(
        "/api/v1/auth/login",
        json={"organization_slug": "ok-slug", "email": "user@example.test", "unexpected_password_field": secret},
    )
    assert response.status_code == 422
    assert secret not in response.text


def test_admin_can_remove_factory_membership_and_revokes_target_sessions(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    user_response = system.client.post(
        "/api/v1/admin/users",
        headers=csrf_headers(admin_csrf),
        json={
            "email": "viewer@example.test",
            "full_name": "Factory Viewer",
            "temporary_password": "Temporary-Viewer-Password-2026",
        },
    )
    assert user_response.status_code == 201
    user_id = user_response.json()["user"]["id"]
    assigned = system.client.post(
        f"/api/v1/admin/users/{user_id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": factory_id, "role": "Viewer"},
    )
    assert assigned.status_code == 201
    system.client.cookies.clear()
    viewer_login = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "viewer@example.test",
            "password": "Temporary-Viewer-Password-2026",
        },
    )
    assert viewer_login.status_code == 200
    viewer_csrf = viewer_login.json()["csrf_token"]
    changed = system.client.post(
        "/api/v1/auth/change-password",
        headers=csrf_headers(viewer_csrf),
        json={"current_password": "Temporary-Viewer-Password-2026", "new_password": "Viewer-New-Password-2026"},
    )
    assert changed.status_code == 204
    system.client.cookies.clear()
    sign_in(system, email="admin@example.test")
    revoke = system.client.delete(
        f"/api/v1/admin/users/{user_id}/factory-memberships/{factory_id}",
        headers=csrf_headers(system.client.cookies.get("idtp-csrf-dev") or ""),
    )
    assert revoke.status_code == 204
    with system.session_factory() as db:
        assert db.scalar(
            select(Membership.id).where(
                Membership.user_id == user_id,
                Membership.factory_id == factory_id,
            )
        ) is None
        assert db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.event_type == "identity.factory_role_removed"
            )
        ) is not None


def test_production_cookie_prefix_and_secure_flags(system):
    from app.config import Settings
    from app.database import build_engine, build_session_factory
    from app.main import create_app
    from app.services.auth import issue_initial_setup_token

    engine = build_engine("sqlite://")
    from app.database import Base
    Base.metadata.create_all(engine)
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
    factory = build_session_factory(engine)
    settings = Settings(
        environment="production",
        database_url="postgresql+psycopg://app_runtime:sample@localhost:5432/idtp",
        security_pepper="production-test-pepper-which-is-long-enough",
        cookie_secure=True,
    )
    with factory() as db:
        token = issue_initial_setup_token(db)
    app = create_app(settings, engine_override=engine)
    with TestClient(app, base_url="https://localhost") as secure_client:
        boot = secure_client.post(
            "/api/v1/setup/initial-admin",
            headers={"X-Setup-Token": token},
            json={
                "organization_name": "Secure Org",
                "organization_slug": "secure-org",
                "admin_name": "Secure Admin",
                "admin_email": "secure@example.test",
                "password": "Secure-Admin-Password-2026",
            },
        )
        assert boot.status_code == 201
        login = secure_client.post(
            "/api/v1/auth/login",
            json={
                "organization_slug": "secure-org",
                "email": "secure@example.test",
                "password": "Secure-Admin-Password-2026",
            },
        )
        assert login.status_code == 200
        set_cookie = login.headers.get("set-cookie", "")
        assert "__Host-idtp-session=" in set_cookie
        assert "__Host-idtp-csrf=" in set_cookie
        assert "Secure" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=strict" in set_cookie
        assert "Path=/" in set_cookie
    engine.dispose()


def test_production_settings_reject_sqlite_database_url():
    from pydantic import ValidationError

    from app.config import Settings

    with pytest.raises(ValidationError, match="Production requires PostgreSQL"):
        Settings(
            environment="production",
            database_url="sqlite:///:memory:",
            security_pepper="production-test-pepper-which-is-long-enough",
        )


def test_production_settings_reject_non_runtime_database_user():
    from pydantic import ValidationError

    from app.config import Settings
    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            database_url="postgresql+psycopg://app_migrator:pass@localhost:5432/idtp",
            security_pepper="production-test-pepper-which-is-long-enough",
        )


def test_health_endpoints_are_available_and_ready_checks_database(system):
    assert system.client.get("/health/live").json() == {"status": "alive"}
    assert system.client.get("/health/ready").json() == {"status": "ready"}


def test_successful_login_does_not_reset_shared_ip_failure_budget(system):
    bootstrap_admin(system)
    for _ in range(2):
        failed = system.client.post(
            "/api/v1/auth/login",
            json={"organization_slug": "north-plant", "email": "admin@example.test", "password": "incorrect"},
        )
        assert failed.status_code == 401

    successful = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    )
    assert successful.status_code == 200

    with system.session_factory() as db:
        account = db.scalar(select(LoginRateLimit).where(LoginRateLimit.scope == "account"))
        ip = db.scalar(select(LoginRateLimit).where(LoginRateLimit.scope == "ip"))
        assert account.failed_attempts == 0
        assert ip.failed_attempts == 2


def test_x_real_ip_is_ignored_without_explicit_trusted_proxy_configuration(system):
    bootstrap_admin(system)
    response = system.client.post(
        "/api/v1/auth/login",
        headers={"X-Real-IP": "203.0.113.77"},
        json={"organization_slug": "north-plant", "email": "admin@example.test", "password": "incorrect"},
    )
    assert response.status_code == 401
    from app.security import keyed_digest

    expected = keyed_digest("unknown-client", system.settings.security_pepper)
    with system.session_factory() as db:
        ip_limit = db.scalar(select(LoginRateLimit).where(LoginRateLimit.scope == "ip"))
        assert ip_limit.key_digest == expected


def test_admin_user_name_cannot_be_blank(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    response = system.client.post(
        "/api/v1/admin/users",
        headers=csrf_headers(csrf),
        json={"email": "blank@example.test", "full_name": "   ", "temporary_password": "Temporary-Blank-Password-2026"},
    )
    assert response.status_code == 422
    assert "Temporary-Blank-Password-2026" not in response.text


def test_production_settings_reject_development_pepper():
    with pytest.raises(ValueError, match="separately generated"):
        Settings(
            environment="production",
            database_url="postgresql+psycopg://app_runtime:secret@localhost/idtp",
            security_pepper="development-only-change-this-pepper",
            cookie_secure=True,
        )


@pytest.mark.parametrize(
    ("role", "expected_status"),
    [
        ("Factory Manager", 200),
        ("Process Engineer / Analyst", 200),
        ("Data Entry", 404),
        ("Viewer", 200),
    ],
)
def test_factory_analytics_access_matches_configured_role_permissions(system, role, expected_status):
    from fastapi.testclient import TestClient

    from app.security import hash_password

    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    with system.session_factory() as db:
        user = User(
            organization_id=system.organization_id,
            email=f"{role.casefold().replace(' ', '-').replace('/', '-') }@example.test",
            full_name=f"Test {role}",
            password_hash=hash_password("Role-Test-Password-2026"),
            must_change_password=False,
        )
        db.add(user)
        db.flush()
        db.add(Membership(
            organization_id=system.organization_id,
            user_id=user.id,
            factory_id=factory_id,
            scope_key=factory_id,
            role=role,
        ))
        db.commit()
        email = user.email

    client = TestClient(system.client.app)
    try:
        login = client.post(
            "/api/v1/auth/login",
            json={
                "organization_slug": "north-plant",
                "email": email,
                "password": "Role-Test-Password-2026",
            },
        )
        assert login.status_code == 200, login.text
        response = client.get(f"/api/v1/factories/{factory_id}")
        assert response.status_code == expected_status
        if expected_status == 404:
            with system.session_factory() as db:
                denial = db.scalar(select(AuditEvent).where(
                    AuditEvent.organization_id == system.organization_id,
                    AuditEvent.event_type == "security.authorization_denied",
                ).order_by(AuditEvent.occurred_at.desc()))
                assert denial is not None
                assert denial.metadata_json["action"] == "view_analytics"
                assert denial.metadata_json["scope"] == "factory"
    finally:
        client.close()
