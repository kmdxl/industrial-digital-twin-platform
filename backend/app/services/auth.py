from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException, Request
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import AuthSession, LoginRateLimit, Organization, SetupState, User
from app.security import (
    DUMMY_PASSWORD_HASH,
    hash_password,
    keyed_digest,
    new_secret,
    sha256_digest,
    validate_password_policy,
    verify_password,
)
from app.services.audit import record_event

SESSION_COOKIE = "__Host-idtp-session"
CSRF_COOKIE = "__Host-idtp-csrf"

def session_cookie_name(settings: Settings) -> str:
    return SESSION_COOKIE if settings.secure_cookies else "idtp-session-dev"

def csrf_cookie_name(settings: Settings) -> str:
    return CSRF_COOKIE if settings.secure_cookies else "idtp-csrf-dev"
GENERIC_LOGIN_ERROR = "Invalid organization, email, or password."


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def as_utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)


def source_ip(request: Request, settings: Settings) -> str | None:
    candidate = request.headers.get("x-real-ip") if settings.trusted_proxy_header else None
    candidate = candidate or (request.client.host if request.client else None)
    if not candidate:
        return None
    # Keep only a valid IP literal. Never trust an arbitrary forwarded chain.
    import ipaddress
    try:
        return str(ipaddress.ip_address(candidate.strip()))
    except ValueError:
        return None


def _upsert_rate_row(db: Session, scope: str, key_digest: str, now: datetime) -> LoginRateLimit:
    table = LoginRateLimit.__table__
    values = {
        "id": __import__("uuid").uuid4().__str__(),
        "scope": scope,
        "key_digest": key_digest,
        "window_started_at": now,
        "failed_attempts": 0,
        "lockout_level": 0,
        "locked_until": None,
        "updated_at": now,
    }
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        statement = pg_insert(table).values(**values).on_conflict_do_nothing(index_elements=["scope", "key_digest"])
    elif dialect == "sqlite":
        statement = sqlite_insert(table).values(**values).on_conflict_do_nothing(index_elements=["scope", "key_digest"])
    else:
        statement = None
    if statement is not None:
        db.execute(statement)
    else:
        row = db.scalar(
            select(LoginRateLimit).where(
                LoginRateLimit.scope == scope,
                LoginRateLimit.key_digest == key_digest,
            )
        )
        if row is None:
            db.add(LoginRateLimit(**values))
            db.flush()
    row = db.scalar(
        select(LoginRateLimit)
        .where(LoginRateLimit.scope == scope, LoginRateLimit.key_digest == key_digest)
        .with_for_update()
    )
    assert row is not None
    return row


def _is_locked(row: LoginRateLimit, now: datetime) -> bool:
    return row.locked_until is not None and as_utc(row.locked_until) > now


def _record_failure(db: Session, scope: str, key_digest: str, settings: Settings, now: datetime) -> None:
    row = _upsert_rate_row(db, scope, key_digest, now)
    started = as_utc(row.window_started_at)
    window = timedelta(minutes=settings.login_failure_window_minutes)
    if now - started > window:
        row.window_started_at = now
        row.failed_attempts = 0
        row.locked_until = None
    row.failed_attempts += 1
    if row.failed_attempts >= settings.login_failure_limit:
        row.lockout_level = min(row.lockout_level + 1, 6)
        lock_seconds = settings.login_lock_minutes * 60 * (2 ** (row.lockout_level - 1))
        row.locked_until = now + timedelta(seconds=min(lock_seconds, 24 * 60 * 60))
        row.failed_attempts = 0


def _clear_rate_limit(db: Session, scope: str, key_digest: str) -> None:
    row = db.scalar(
        select(LoginRateLimit)
        .where(
            LoginRateLimit.scope == scope,
            LoginRateLimit.key_digest == key_digest,
        )
        .with_for_update()
    )
    if row is not None:
        row.failed_attempts = 0
        row.lockout_level = 0
        row.locked_until = None
        row.window_started_at = utc_now()


def issue_initial_setup_token(db: Session) -> str:
    existing = db.get(SetupState, 1)
    if existing is not None:
        raise RuntimeError("An initial setup token has already been issued. Do not replace it automatically.")
    raw_token = new_secret(32)
    db.add(SetupState(singleton_id=1, token_digest=sha256_digest(raw_token), issued_at=utc_now()))
    db.commit()
    return raw_token


def create_initial_admin(
    db: Session,
    *,
    token: str,
    organization_name: str,
    organization_slug: str,
    admin_name: str,
    admin_email: str,
    password: str,
    source: str | None,
) -> tuple[Organization, User]:
    state = db.scalar(select(SetupState).where(SetupState.singleton_id == 1).with_for_update())
    if state is None or state.consumed_at is not None:
        raise HTTPException(status_code=410, detail={"code": "SETUP_CLOSED", "message": "Initial setup is closed."})
    if not hmac.compare_digest(state.token_digest, sha256_digest(token)):
        raise HTTPException(
            status_code=403,
            detail={
                "code": "INVALID_SETUP_TOKEN",
                "message": "The setup token is invalid.",
            },
        )
    try:
        validate_password_policy(password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "PASSWORD_POLICY", "message": str(exc)}) from exc

    if db.scalar(select(Organization.id).limit(1)) is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "code": "INITIAL_SETUP_ALREADY_COMPLETED",
                "message": "An organization already exists.",
            },
        )

    org = Organization(name=organization_name.strip(), slug=organization_slug.strip().casefold())
    db.add(org)
    db.flush()
    user = User(
        organization_id=org.id,
        email=admin_email.strip().casefold(),
        full_name=admin_name.strip(),
        password_hash=hash_password(password),
    )
    db.add(user)
    db.flush()
    from app.models import Membership
    db.add(Membership(
        organization_id=org.id,
        user_id=user.id,
        factory_id=None,
        scope_key="__organization__",
        role="Admin",
    ))
    state.consumed_at = utc_now()
    record_event(
        db,
        organization_id=org.id,
        actor_user_id=user.id,
        event_type="identity.initial_setup_completed",
        outcome="success",
        source_ip=source,
        metadata={"admin_user_id": user.id},
    )
    db.commit()
    return org, user


def authenticate(
    db: Session,
    *,
    organization_slug: str,
    email: str,
    password: str,
    client_ip: str | None,
    settings: Settings,
) -> User:
    now = utc_now()
    normalized_slug = organization_slug.strip().casefold()
    normalized_email = email.strip().casefold()
    account_digest = keyed_digest(f"{normalized_slug}\0{normalized_email}", settings.security_pepper)
    ip_digest = keyed_digest(client_ip or "unknown-client", settings.security_pepper)

    account_row = _upsert_rate_row(db, "account", account_digest, now)
    ip_row = _upsert_rate_row(db, "ip", ip_digest, now)
    if _is_locked(account_row, now) or _is_locked(ip_row, now):
        db.commit()
        raise HTTPException(status_code=401, detail={"code": "AUTHENTICATION_FAILED", "message": GENERIC_LOGIN_ERROR})

    organization = db.scalar(
        select(Organization).where(
            Organization.slug == normalized_slug,
            Organization.is_active.is_(True),
        )
    )
    user = None
    if organization is not None:
        user = db.scalar(select(User).where(
            User.organization_id == organization.id,
            User.email == normalized_email,
            User.is_active.is_(True),
        ))

    encoded_hash = user.password_hash if user is not None else DUMMY_PASSWORD_HASH
    valid = verify_password(encoded_hash, password)
    if user is None or not valid or not organization:
        _record_failure(db, "account", account_digest, settings, now)
        _record_failure(db, "ip", ip_digest, settings, now)
        if organization is not None:
            record_event(
                db,
                organization_id=organization.id,
                actor_user_id=user.id if user else None,
                event_type="identity.login_failed",
                outcome="denied",
                source_ip=client_ip,
                metadata={"reason": "invalid_credentials"},
            )
        db.commit()
        raise HTTPException(status_code=401, detail={"code": "AUTHENTICATION_FAILED", "message": GENERIC_LOGIN_ERROR})

    # A successful login clears only this account's counter. The shared IP counter
    # remains independent so another account cannot reset an attacker's IP budget.
    _clear_rate_limit(db, "account", account_digest)
    record_event(
        db,
        organization_id=organization.id,
        actor_user_id=user.id,
        event_type="identity.login_succeeded",
        outcome="success",
        source_ip=client_ip,
    )
    db.commit()
    return user


def create_session(db: Session, user: User, settings: Settings) -> tuple[AuthSession, str, str]:
    raw_session = new_secret(32)
    raw_csrf = new_secret(32)
    now = utc_now()
    auth_session = AuthSession(
        organization_id=user.organization_id,
        user_id=user.id,
        token_digest=sha256_digest(raw_session),
        csrf_digest=sha256_digest(raw_csrf),
        issued_at=now,
        last_seen_at=now,
        expires_at=now + timedelta(hours=settings.session_absolute_hours),
    )
    db.add(auth_session)
    db.flush()
    return auth_session, raw_session, raw_csrf


def attach_session_cookies(response, raw_session: str, raw_csrf: str, settings: Settings) -> None:
    max_age = settings.session_absolute_hours * 60 * 60
    common = {"secure": settings.secure_cookies, "samesite": "strict", "path": "/", "max_age": max_age}
    response.set_cookie(session_cookie_name(settings), raw_session, httponly=True, **common)
    response.set_cookie(csrf_cookie_name(settings), raw_csrf, httponly=True, **common)


def clear_session_cookies(response, settings: Settings) -> None:
    response.delete_cookie(
        session_cookie_name(settings),
        path="/",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="strict",
    )
    response.delete_cookie(
        csrf_cookie_name(settings),
        path="/",
        secure=settings.secure_cookies,
        httponly=True,
        samesite="strict",
    )


@dataclass(frozen=True)
class AuthContext:
    user: User
    organization: Organization
    auth_session: AuthSession


def current_context(request: Request, db: Session, settings: Settings) -> AuthContext:
    raw_session = request.cookies.get(session_cookie_name(settings))
    if not raw_session:
        raise HTTPException(
            status_code=401,
            detail={
                "code": "AUTHENTICATION_REQUIRED",
                "message": "Sign in is required.",
            },
        )
    session = db.scalar(select(AuthSession).where(AuthSession.token_digest == sha256_digest(raw_session)))
    if session is None or session.revoked_at is not None:
        raise HTTPException(status_code=401, detail={"code": "SESSION_INVALID", "message": "The session is invalid."})

    now = utc_now()
    if (
        now >= as_utc(session.expires_at)
        or now - as_utc(session.last_seen_at)
        >= timedelta(minutes=settings.session_idle_minutes)
    ):
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail={"code": "SESSION_EXPIRED", "message": "The session has expired."})

    user = db.get(User, session.user_id)
    organization = db.get(Organization, session.organization_id)
    if user is None or not user.is_active or organization is None or not organization.is_active:
        session.revoked_at = now
        db.commit()
        raise HTTPException(status_code=401, detail={"code": "SESSION_INVALID", "message": "The session is invalid."})

    password_change_paths = {
        "/api/v1/auth/change-password",
        "/api/v1/auth/me",
        "/api/v1/auth/csrf",
        "/api/v1/auth/logout",
    }
    if user.must_change_password and request.url.path not in password_change_paths:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "PASSWORD_CHANGE_REQUIRED",
                "message": "Change the temporary password before using the platform.",
            },
        )

    if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
        cookie_csrf = request.cookies.get(csrf_cookie_name(settings), "")
        header_csrf = request.headers.get("x-csrf-token", "")
        if not cookie_csrf or not header_csrf or not hmac.compare_digest(cookie_csrf, header_csrf):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "CSRF_VALIDATION_FAILED",
                    "message": "CSRF validation failed.",
                },
            )
        if not hmac.compare_digest(session.csrf_digest, sha256_digest(header_csrf)):
            raise HTTPException(
                status_code=403,
                detail={
                    "code": "CSRF_VALIDATION_FAILED",
                    "message": "CSRF validation failed.",
                },
            )

    # Refresh the idle timeout on every authenticated request.
    session.last_seen_at = now
    db.commit()
    return AuthContext(user=user, organization=organization, auth_session=session)
