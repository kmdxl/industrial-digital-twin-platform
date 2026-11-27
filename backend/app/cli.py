from __future__ import annotations

import argparse

from sqlalchemy import select

from app.config import get_settings
from app.database import Base, build_engine, build_session_factory
from app.models import AuthSession, Membership, User, utc_now
from app.security import hash_password, new_secret
from app.services.auth import issue_initial_setup_token
from app.services.audit import record_event


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="idtp",
        description="Host-operator commands for the Industrial Digital Twin Platform",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)
    subparsers.add_parser("init-dev-db", help="Create a local SQLite development database; never use in production")
    subparsers.add_parser("issue-setup-token", help="Issue the one-time initial setup token")
    reset_parser = subparsers.add_parser(
        "reset-admin-password",
        help="Issue a one-time temporary password for a known Admin",
    )
    reset_parser.add_argument("--email", required=True)
    reset_parser.add_argument("--organization-slug", required=True)

    args = parser.parse_args()
    settings = get_settings()
    if args.command == "init-dev-db":
        if settings.environment == "production" or not settings.database_url.startswith("sqlite"):
            raise SystemExit("init-dev-db is restricted to a non-production SQLite database.")
        engine = build_engine(settings.database_url)
        Base.metadata.create_all(engine)
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TRIGGER IF NOT EXISTS audit_log_no_update "
                "BEFORE UPDATE ON audit_log BEGIN "
                "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
            )
            connection.exec_driver_sql(
                "CREATE TRIGGER IF NOT EXISTS audit_log_no_delete "
                "BEFORE DELETE ON audit_log BEGIN "
                "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
            )
        print("Development database initialized.")
        return

    engine = build_engine(settings.database_url)
    factory = build_session_factory(engine)
    db = factory()
    try:
        if args.command == "issue-setup-token":
            token = issue_initial_setup_token(db)
            print("One-time initial setup token (displayed once; store securely):")
            print(token)
            return

        if args.command == "reset-admin-password":
            from app.models import Organization
            organization = db.scalar(select(Organization).where(Organization.slug == args.organization_slug.casefold()))
            if organization is None:
                raise SystemExit("Organization not found.")
            user = db.scalar(
                select(User).where(
                    User.organization_id == organization.id,
                    User.email == args.email.casefold(),
                    User.is_active.is_(True),
                )
            )
            if user is None:
                raise SystemExit("Active user not found.")
            admin_membership = db.scalar(
                select(Membership.id).where(
                    Membership.organization_id == organization.id,
                    Membership.user_id == user.id,
                    Membership.factory_id.is_(None),
                    Membership.role == "Admin",
                )
            )
            if admin_membership is None:
                raise SystemExit("The target user does not have an organization Admin role.")
            temporary_password = new_secret(24)
            user.password_hash = hash_password(temporary_password)
            user.must_change_password = True
            for auth_session in db.scalars(
                select(AuthSession).where(
                    AuthSession.user_id == user.id,
                    AuthSession.revoked_at.is_(None),
                )
            ):
                auth_session.revoked_at = utc_now()
            record_event(
                db,
                organization_id=organization.id,
                actor_user_id=None,
                event_type="identity.admin_password_recovered_by_host_operator",
                outcome="success",
                metadata={"target_user_id": user.id, "temporary_password": "[redacted]"},
            )
            db.commit()
            print("Temporary password (displayed once; user must change it at next sign-in):")
            print(temporary_password)
    finally:
        db.close()
        engine.dispose()


if __name__ == "__main__":
    main()
