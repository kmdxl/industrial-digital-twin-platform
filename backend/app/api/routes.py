from __future__ import annotations

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.config import Settings
from app.models import AuditEvent, AuthSession, Factory, Membership, Organization, SetupState, User, utc_now
from app.security import hash_password, validate_password_policy, verify_password
from app.services.audit import record_event
from app.services.auth import (
    AuthContext,
    attach_session_cookies,
    authenticate,
    clear_session_cookies,
    create_initial_admin,
    create_session,
    session_cookie_name,
    source_ip,
)
from app.services.authorization import (
    record_authorization_denial,
    require_factory_access,
    require_org_admin,
)
from app.services.governance import (
    assign_factory_role,
    create_factory,
    deactivate_user,
    grant_admin_role,
    list_factory_settings,
    remove_admin_role,
    remove_factory_role,
    update_factory_settings,
)

router = APIRouter(prefix="/api/v1")
SLUG_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,78}[a-z0-9])?$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


class SetupPayload(BaseModel):
    organization_name: str = Field(min_length=2, max_length=160)
    organization_slug: str = Field(min_length=3, max_length=80)
    admin_name: str = Field(min_length=2, max_length=160)
    admin_email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=12, max_length=256)

    @field_validator("organization_name", "admin_name")
    @classmethod
    def nonblank_names(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A non-empty name is required.")
        return value.strip()

    @field_validator("organization_slug")
    @classmethod
    def valid_slug(cls, value: str) -> str:
        if not SLUG_RE.fullmatch(value):
            raise ValueError("Use lowercase letters, numbers, and internal hyphens for the organization slug.")
        return value

    @field_validator("admin_email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        if not EMAIL_RE.fullmatch(value):
            raise ValueError("A valid email address is required.")
        return value.casefold()


class LoginPayload(BaseModel):
    organization_slug: str = Field(min_length=3, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=256)


class FactoryPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=2, max_length=160)
    timezone: str = Field(min_length=1, max_length=80)
    language: Literal["ar", "en"]
    unit_system: Literal["metric", "imperial"]
    is_demo: bool = Field(default=False, strict=True)

    @field_validator("name", "timezone")
    @classmethod
    def nonblank_factory_fields(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("This field cannot be blank.")
        return value.strip()


class UserPayload(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    full_name: str = Field(min_length=2, max_length=160)
    temporary_password: str = Field(min_length=12, max_length=256)

    @field_validator("email")
    @classmethod
    def valid_email(cls, value: str) -> str:
        if not EMAIL_RE.fullmatch(value):
            raise ValueError("A valid email address is required.")
        return value.casefold()

    @field_validator("full_name")
    @classmethod
    def nonblank_full_name(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("A non-empty name is required.")
        return value.strip()


class FactorySettingsPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    language: Literal["ar", "en"]
    unit_system: Literal["metric", "imperial"]


class FactoryMembershipPayload(BaseModel):
    factory_id: str
    role: Literal["Factory Manager", "Process Engineer / Analyst", "Data Entry", "Viewer"]


class ChangePasswordPayload(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class UserOutput(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    email: str
    full_name: str
    is_active: bool
    must_change_password: bool


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _user_summary(db: Session, user: User) -> dict:
    memberships = db.scalars(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.organization_id == user.organization_id,
        )
    ).all()
    return {
        "id": user.id,
        "email": user.email,
        "full_name": user.full_name,
        "is_active": user.is_active,
        "must_change_password": user.must_change_password,
        "memberships": [
            {
                "role": item.role,
                "factory_id": item.factory_id,
                "scope": "organization" if item.factory_id is None else "factory",
            }
            for item in memberships
        ],
    }


@router.get("/setup/status")
def setup_status(db: Annotated[Session, Depends(get_db)]) -> dict:
    state = db.get(SetupState, 1)
    organization_exists = db.scalar(select(Organization.id).limit(1)) is not None
    return {
        "setup_required": not organization_exists,
        "setup_token_issued": state is not None and state.consumed_at is None,
        "setup_completed": organization_exists or (state is not None and state.consumed_at is not None),
    }


@router.post("/setup/initial-admin", status_code=status.HTTP_201_CREATED)
def initial_admin(payload: SetupPayload, request: Request, db: Annotated[Session, Depends(get_db)]) -> dict:
    setup_token = request.headers.get("x-setup-token", "")
    if not setup_token:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "INVALID_SETUP_TOKEN",
                "message": "The setup token is required.",
            },
        )
    try:
        org, user = create_initial_admin(
            db,
            token=setup_token,
            organization_name=payload.organization_name,
            organization_slug=payload.organization_slug,
            admin_name=payload.admin_name,
            admin_email=payload.admin_email,
            password=payload.password,
            source=source_ip(request, _settings(request)),
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SETUP_CONFLICT",
                "message": "The initial setup conflicts with existing data.",
            },
        ) from exc
    return {"organization_id": org.id, "organization_slug": org.slug, "admin": {"id": user.id, "email": user.email}}


@router.post("/auth/login")
def login(payload: LoginPayload, request: Request, response: Response, db: Annotated[Session, Depends(get_db)]) -> dict:
    settings = _settings(request)
    # A fresh sign-in never reuses an existing browser session identifier.
    prior_token = request.cookies.get(session_cookie_name(settings))
    if prior_token:
        from app.security import sha256_digest
        prior_session = db.scalar(
            select(AuthSession).where(
                AuthSession.token_digest == sha256_digest(prior_token),
                AuthSession.revoked_at.is_(None),
            )
        )
        if prior_session is not None:
            prior_session.revoked_at = utc_now()
            db.commit()
    user = authenticate(
        db,
        organization_slug=payload.organization_slug,
        email=payload.email,
        password=payload.password,
        client_ip=source_ip(request, settings),
        settings=settings,
    )
    _session, raw_session, raw_csrf = create_session(db, user, settings)
    attach_session_cookies(response, raw_session, raw_csrf, settings)
    db.commit()
    return {
        "user": _user_summary(db, user),
        "csrf_token": raw_csrf,
        "requires_password_change": user.must_change_password,
    }


@router.get("/auth/csrf")
def rotate_csrf_token(
    response: Response,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    from app.security import new_secret, sha256_digest
    raw_csrf = new_secret(32)
    context.auth_session.csrf_digest = sha256_digest(raw_csrf)
    db.commit()
    settings = _settings(request)
    common = {
        "secure": settings.secure_cookies,
        "samesite": "strict",
        "path": "/",
        "max_age": settings.session_absolute_hours * 60 * 60,
    }
    from app.services.auth import csrf_cookie_name
    response.set_cookie(csrf_cookie_name(settings), raw_csrf, httponly=True, **common)
    return {"csrf_token": raw_csrf}


@router.get("/auth/me")
def current_user(
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    return {
        "organization": {
            "id": context.organization.id,
            "name": context.organization.name,
            "slug": context.organization.slug,
        },
        "user": _user_summary(db, context.user),
    }


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    context.auth_session.revoked_at = utc_now()
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        event_type="identity.logout",
        outcome="success",
        source_ip=source_ip(request, _settings(request)),
    )
    db.commit()
    clear_session_cookies(response, _settings(request))
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/auth/change-password", status_code=status.HTTP_204_NO_CONTENT)
def change_password(
    payload: ChangePasswordPayload,
    request: Request,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    if not verify_password(context.user.password_hash, payload.current_password):
        raise HTTPException(
            status_code=400,
            detail={
                "code": "CURRENT_PASSWORD_INVALID",
                "message": "The current password is incorrect.",
            },
        )
    try:
        validate_password_policy(payload.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "PASSWORD_POLICY", "message": str(exc)}) from exc
    context.user.password_hash = hash_password(payload.new_password)
    context.user.must_change_password = False
    for auth_session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == context.user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
        auth_session.revoked_at = utc_now()
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        event_type="identity.password_changed",
        outcome="success",
        source_ip=source_ip(request, _settings(request)),
    )
    db.commit()
    clear_session_cookies(response, _settings(request))
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/admin/users")
def list_users(context: Annotated[AuthContext, Depends(get_context)], db: Annotated[Session, Depends(get_db)]) -> dict:
    require_org_admin(db, context, "manage_users")
    users = db.scalars(
        select(User)
        .where(User.organization_id == context.organization.id)
        .order_by(User.created_at)
    ).all()
    return {"items": [_user_summary(db, item) for item in users]}


@router.post("/admin/users", status_code=status.HTTP_201_CREATED)
def create_user(
    payload: UserPayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_org_admin(db, context, "manage_users")
    try:
        validate_password_policy(payload.temporary_password)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail={"code": "PASSWORD_POLICY", "message": str(exc)}) from exc
    user = User(
        organization_id=context.organization.id,
        email=payload.email,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.temporary_password),
        must_change_password=True,
    )
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "USER_ALREADY_EXISTS",
                "message": "A user with this email already exists in the organization.",
            },
        ) from exc
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        event_type="identity.user_created",
        outcome="success",
        source_ip=source_ip(request, _settings(request)),
        metadata={"target_user_id": user.id, "temporary_password": "[redacted]"},
    )
    db.commit()
    return {"user": _user_summary(db, user)}


@router.post("/admin/users/{user_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
def admin_deactivate_user(
    user_id: str,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    deactivate_user(db, context, user_id=user_id, source_ip=source_ip(request, _settings(request)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/admin/users/{user_id}/admin-membership", status_code=status.HTTP_204_NO_CONTENT)
def admin_remove_role(
    user_id: str,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    remove_admin_role(db, context, user_id=user_id, source_ip=source_ip(request, _settings(request)))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/admin/users/{user_id}/admin-membership", status_code=status.HTTP_201_CREATED)
def admin_grant_org_admin(
    user_id: str,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    membership = grant_admin_role(db, context, user_id=user_id, source_ip=source_ip(request, _settings(request)))
    return {
        "membership_id": membership.id,
        "user_id": membership.user_id,
        "role": membership.role,
        "scope": "organization",
    }


@router.post("/admin/users/{user_id}/factory-memberships", status_code=status.HTTP_201_CREATED)
def admin_assign_factory_role(
    user_id: str,
    payload: FactoryMembershipPayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    membership = assign_factory_role(
        db,
        context,
        user_id=user_id,
        factory_id=payload.factory_id,
        role=payload.role,
        source_ip=source_ip(request, _settings(request)),
    )
    return {
        "membership_id": membership.id,
        "user_id": membership.user_id,
        "factory_id": membership.factory_id,
        "role": membership.role,
    }


@router.delete("/admin/users/{user_id}/factory-memberships/{factory_id}", status_code=status.HTTP_204_NO_CONTENT)
def admin_remove_factory_role(
    user_id: str,
    factory_id: str,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    remove_factory_role(
        db,
        context,
        user_id=user_id,
        factory_id=factory_id,
        source_ip=source_ip(request, _settings(request)),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/admin/factories", status_code=status.HTTP_201_CREATED)
def admin_create_factory(
    payload: FactoryPayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    try:
        factory = create_factory(
            db,
            context,
            name=payload.name,
            timezone_name=payload.timezone,
            language=payload.language,
            unit_system=payload.unit_system,
            source_ip=source_ip(request, _settings(request)),
            is_demo=payload.is_demo,
        )
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "FACTORY_ALREADY_EXISTS",
                "message": "A factory with this name already exists in the organization.",
            },
        ) from exc
    return {
        "id": factory.id,
        "name": factory.name,
        "timezone": factory.timezone,
        "language": factory.language,
        "unit_system": factory.unit_system,
        "is_demo": factory.is_demo,
        "status": factory.status,
    }


@router.get("/admin/factories")
def admin_list_factory_settings(
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    factories = list_factory_settings(db, context)
    return {
        "items": [
            {
                "id": item.id,
                "name": item.name,
                "timezone": item.timezone,
                "language": item.language,
                "unit_system": item.unit_system,
                "is_demo": item.is_demo,
            }
            for item in factories
        ]
    }


@router.put("/admin/factories/{factory_id}/settings")
def admin_update_factory_settings(
    factory_id: str,
    payload: FactorySettingsPayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    factory = update_factory_settings(
        db,
        context,
        factory_id=factory_id,
        language=payload.language,
        unit_system=payload.unit_system,
        source_ip=source_ip(request, _settings(request)),
    )
    return {
        "id": factory.id,
        "name": factory.name,
        "timezone": factory.timezone,
        "language": factory.language,
        "unit_system": factory.unit_system,
        "is_demo": factory.is_demo,
    }


@router.post("/admin/factories/{factory_id}/archive", status_code=status.HTTP_204_NO_CONTENT)
def admin_archive_factory(
    factory_id: str,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> Response:
    require_org_admin(db, context, "archive_factory")
    factory = db.scalar(
        select(Factory)
        .where(
            Factory.id == factory_id,
            Factory.organization_id == context.organization.id,
        )
        .with_for_update()
    )
    if factory is None:
        raise HTTPException(status_code=404, detail={"code": "FACTORY_NOT_FOUND", "message": "Factory not found."})
    factory.status = "archived"
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        factory_id=factory.id,
        event_type="organization.factory_archived",
        outcome="success",
        source_ip=source_ip(request, _settings(request)),
        metadata={"factory_id": factory.id},
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/factories/{factory_id}")
def read_factory(
    factory_id: str,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    factory, membership = require_factory_access(db, context, factory_id, "view_analytics")
    return {
        "id": factory.id,
        "name": factory.name,
        "timezone": factory.timezone,
        "language": factory.language,
        "unit_system": factory.unit_system,
        "is_demo": factory.is_demo,
        "status": factory.status,
        "your_role": membership.role,
    }


@router.get("/audit")
def read_audit(
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    factory_id: str | None = None,
) -> dict:
    from app.services.authorization import get_org_admin_membership, require_factory_access
    if get_org_admin_membership(db, context) is not None:
        query = select(AuditEvent).where(AuditEvent.organization_id == context.organization.id)
        if factory_id:
            query = query.where(AuditEvent.factory_id == factory_id)
    elif factory_id:
        _factory, _membership = require_factory_access(db, context, factory_id, "view_audit_factory")
        query = select(AuditEvent).where(
            AuditEvent.organization_id == context.organization.id,
            AuditEvent.factory_id == factory_id,
        )
    else:
        record_authorization_denial(
            db,
            context,
            action="view_audit_factory",
            scope="factory",
            reason="factory_scope_required",
        )
        raise HTTPException(status_code=403, detail={"code": "FORBIDDEN", "message": "A factory scope is required."})
    items = db.scalars(query.order_by(AuditEvent.occurred_at.desc()).limit(100)).all()
    return {"items": [
        {
            "id": item.id,
            "event_type": item.event_type,
            "outcome": item.outcome,
            "actor_user_id": item.actor_user_id,
            "factory_id": item.factory_id,
            "occurred_at": item.occurred_at.isoformat(),
            "metadata": item.metadata_json,
        }
        for item in items
    ]}
