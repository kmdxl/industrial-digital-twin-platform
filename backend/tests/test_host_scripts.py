from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_init_env_creates_private_random_credentials_without_overwrite(tmp_path, monkeypatch):
    script = ROOT / "scripts/init-env.py"
    spec = importlib.util.spec_from_file_location("idtp_init_env", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    target = tmp_path / ".env"
    monkeypatch.setattr(module, "TARGET", target)

    module.main()
    assert target.exists()
    if os.name == "posix":
        assert target.stat().st_mode & 0o777 == 0o600
    content = target.read_text(encoding="utf-8")
    expected = {
        "POSTGRES_BOOTSTRAP_PASSWORD",
        "APP_MIGRATOR_PASSWORD",
        "APP_RUNTIME_PASSWORD",
        "APP_BACKUP_PASSWORD",
        "APP_MAINTENANCE_PASSWORD",
        "IDTP_SECURITY_PEPPER",
        "IDTP_HTTPS_PORT",
    }
    keys = {line.split("=", 1)[0] for line in content.splitlines() if line and not line.startswith("#")}
    assert keys == expected
    assert "development-only" not in content

    original = content
    with pytest.raises(SystemExit, match="refusing to overwrite"):
        module.main()
    assert target.read_text(encoding="utf-8") == original


def test_reset_admin_password_rotates_password_revokes_sessions_and_audits(tmp_path, monkeypatch, capsys):
    import sys
    from datetime import timedelta

    from sqlalchemy import select

    import app.cli as cli
    from app.config import Settings
    from app.database import Base, build_engine, build_session_factory
    from app.models import AuditEvent, AuthSession, Membership, Organization, User, utc_now
    from app.security import hash_password, sha256_digest, verify_password

    database_path = tmp_path / "host-operator.sqlite3"
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)
    now = utc_now()

    with factory() as db:
        organization = Organization(name="Recovery Test", slug="recovery-test")
        db.add(organization)
        db.flush()
        admin = User(
            organization_id=organization.id,
            email="admin@example.test",
            full_name="Recovery Admin",
            password_hash=hash_password("Old-Admin-Password-2026"),
            must_change_password=False,
        )
        db.add(admin)
        db.flush()
        db.add(Membership(
            organization_id=organization.id,
            user_id=admin.id,
            factory_id=None,
            scope_key="__organization__",
            role="Admin",
        ))
        session = AuthSession(
            organization_id=organization.id,
            user_id=admin.id,
            token_digest=sha256_digest("old-session-token"),
            csrf_digest=sha256_digest("old-csrf-token"),
            issued_at=now,
            last_seen_at=now,
            expires_at=now + timedelta(hours=12),
            revoked_at=None,
        )
        db.add(session)
        db.commit()
        admin_id = admin.id
        organization_id = organization.id
        session_id = session.id

    monkeypatch.setattr(cli, "get_settings", lambda: Settings(
        environment="test",
        database_url=database_url,
        security_pepper="test-pepper-material-that-is-at-least-32-bytes",
    ))
    monkeypatch.setattr(sys, "argv", [
        "idtp", "reset-admin-password",
        "--organization-slug", "recovery-test",
        "--email", "admin@example.test",
    ])

    try:
        cli.main()
        output = capsys.readouterr().out
        temporary_password = output.splitlines()[-1]
        assert len(temporary_password) >= 24

        with factory() as db:
            updated_admin = db.get(User, admin_id)
            updated_session = db.get(AuthSession, session_id)
            event = db.scalar(select(AuditEvent).where(
                AuditEvent.organization_id == organization_id,
                AuditEvent.event_type == "identity.admin_password_recovered_by_host_operator",
            ))
            assert updated_admin is not None
            assert updated_admin.must_change_password is True
            assert verify_password(updated_admin.password_hash, temporary_password)
            assert not verify_password(updated_admin.password_hash, "Old-Admin-Password-2026")
            assert updated_session is not None and updated_session.revoked_at is not None
            assert event is not None and event.outcome == "success"
            assert event.metadata_json["temporary_password"] == "[REDACTED]"
    finally:
        engine.dispose()


def test_reset_admin_password_refuses_non_admin_target_without_changing_account(tmp_path, monkeypatch):
    import sys

    import app.cli as cli
    from app.config import Settings
    from app.database import Base, build_engine, build_session_factory
    from app.models import Organization, User
    from app.security import hash_password, verify_password

    database_path = tmp_path / "non-admin.sqlite3"
    database_url = f"sqlite:///{database_path.as_posix()}"
    engine = build_engine(database_url)
    Base.metadata.create_all(engine)
    factory = build_session_factory(engine)

    with factory() as db:
        organization = Organization(name="Non Admin Test", slug="non-admin-test")
        db.add(organization)
        db.flush()
        user = User(
            organization_id=organization.id,
            email="user@example.test",
            full_name="Regular User",
            password_hash=hash_password("Old-User-Password-2026"),
            must_change_password=False,
        )
        db.add(user)
        db.commit()
        user_id = user.id

    monkeypatch.setattr(cli, "get_settings", lambda: Settings(
        environment="test",
        database_url=database_url,
        security_pepper="test-pepper-material-that-is-at-least-32-bytes",
    ))
    monkeypatch.setattr(sys, "argv", [
        "idtp", "reset-admin-password",
        "--organization-slug", "non-admin-test",
        "--email", "user@example.test",
    ])

    try:
        with pytest.raises(SystemExit, match="does not have an organization Admin role"):
            cli.main()
        with factory() as db:
            unchanged = db.get(User, user_id)
            assert unchanged is not None
            assert unchanged.must_change_password is False
            assert verify_password(unchanged.password_hash, "Old-User-Password-2026")
    finally:
        engine.dispose()
