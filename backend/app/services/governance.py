from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AuthSession, Factory, FactoryModelDraft, Membership, Organization, User, utc_now
from app.services.audit import record_event
from app.services.auth import AuthContext
from app.services.authorization import require_org_admin

ALLOWED_FACTORY_ROLES = {"Factory Manager", "Process Engineer / Analyst", "Data Entry", "Viewer"}


def create_factory(
    db: Session,
    context: AuthContext,
    *,
    name: str,
    timezone_name: str,
    language: str,
    unit_system: str,
    source_ip: str | None,
    is_demo: bool = False,
) -> Factory:
    require_org_admin(db, context, "create_factory")
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
    try:
        ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_IANA_TIMEZONE",
                "message": "A valid IANA timezone name is required.",
            },
        ) from exc
    factory = Factory(
        organization_id=context.organization.id,
        name=name.strip(),
        timezone=timezone_name,
        language=language,
        unit_system=unit_system,
        is_demo=is_demo,
    )
    db.add(factory)
    db.flush()
    db.add(
        FactoryModelDraft(
            organization_id=context.organization.id,
            factory_id=factory.id,
        )
    )
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        factory_id=factory.id,
        event_type="organization.factory_created",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "factory_id": factory.id,
            "timezone": timezone_name,
            "language": language,
            "unit_system": unit_system,
            "is_demo": is_demo,
        },
    )
    db.commit()
    return factory


def list_factory_settings(db: Session, context: AuthContext) -> list[Factory]:
    require_org_admin(db, context, "manage_factory_settings")
    return db.scalars(
        select(Factory)
        .where(
            Factory.organization_id == context.organization.id,
            Factory.status == "active",
        )
        .order_by(Factory.name, Factory.id)
    ).all()


def update_factory_settings(
    db: Session,
    context: AuthContext,
    *,
    factory_id: str,
    language: str,
    unit_system: str,
    source_ip: str | None,
) -> Factory:
    require_org_admin(db, context, "manage_factory_settings")
    factory = db.scalar(
        select(Factory)
        .where(
            Factory.id == factory_id,
            Factory.organization_id == context.organization.id,
            Factory.status == "active",
        )
        .with_for_update()
    )
    if factory is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "FACTORY_NOT_FOUND", "message": "Factory not found."},
        )

    old_language = factory.language
    old_unit_system = factory.unit_system
    if old_language == language and old_unit_system == unit_system:
        return factory

    factory.language = language
    factory.unit_system = unit_system
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        factory_id=factory.id,
        event_type="organization.factory_settings_updated",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "language_from": old_language,
            "language_to": language,
            "unit_system_from": old_unit_system,
            "unit_system_to": unit_system,
        },
    )
    db.commit()
    db.refresh(factory)
    return factory


def assign_factory_role(
    db: Session,
    context: AuthContext,
    *,
    user_id: str,
    factory_id: str,
    role: str,
    source_ip: str | None,
) -> Membership:
    require_org_admin(db, context, "manage_factory_memberships")
    if role not in ALLOWED_FACTORY_ROLES:
        raise HTTPException(
            status_code=422,
            detail={
                "code": "INVALID_FACTORY_ROLE",
                "message": "A non-Admin factory role is required.",
            },
        )
    user = db.scalar(
        select(User).where(
            User.id == user_id,
            User.organization_id == context.organization.id,
            User.is_active.is_(True),
        )
    )
    factory = db.scalar(
        select(Factory)
        .where(
            Factory.id == factory_id,
            Factory.organization_id == context.organization.id,
            Factory.status == "active",
        )
        .with_for_update()
    )
    if user is None or factory is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "RESOURCE_NOT_FOUND", "message": "User or factory not found."},
        )

    membership = db.scalar(select(Membership).where(
        Membership.organization_id == context.organization.id,
        Membership.user_id == user.id,
        Membership.scope_key == factory.id,
    ))
    if membership is None:
        membership = Membership(
            organization_id=context.organization.id,
            user_id=user.id,
            factory_id=factory.id,
            scope_key=factory.id,
            role=role,
        )
        db.add(membership)
    else:
        membership.role = role
    self_assignment = user.id == context.user.id
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        factory_id=factory.id,
        event_type="identity.factory_role_assigned",
        outcome="success",
        source_ip=source_ip,
        metadata={"target_user_id": user.id, "role": role, "self_assignment": self_assignment},
    )
    # Every role change revokes all sessions, including a self-assignment.
    for auth_session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
        auth_session.revoked_at = utc_now()
    db.commit()
    return membership


def _lock_organization(db: Session, organization_id: str) -> None:
    organization = db.scalar(select(Organization).where(Organization.id == organization_id).with_for_update())
    if organization is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "ORGANIZATION_NOT_FOUND",
                "message": "Organization not found.",
            },
        )


def _ensure_admin_remains(
    db: Session,
    *,
    organization_id: str,
    target_user_id: str,
    source_ip: str | None,
    actor_user_id: str,
) -> None:
    target_is_active = db.scalar(select(User.is_active).where(User.id == target_user_id)) is True
    target_has_admin = target_is_active and db.scalar(select(Membership.id).where(
        Membership.organization_id == organization_id,
        Membership.user_id == target_user_id,
        Membership.factory_id.is_(None),
        Membership.role == "Admin",
    )) is not None
    if not target_has_admin:
        return
    active_admin_count = db.scalar(
        select(func.count(Membership.id))
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == organization_id,
            Membership.factory_id.is_(None),
            Membership.role == "Admin",
            User.is_active.is_(True),
        )
    ) or 0
    if active_admin_count <= 1:
        record_event(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            event_type="security.last_admin_change_denied",
            outcome="denied",
            source_ip=source_ip,
            metadata={"target_user_id": target_user_id},
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "LAST_ACTIVE_ADMIN",
                "message": "The operation would leave the organization without an active Admin.",
            },
        )


def deactivate_user(db: Session, context: AuthContext, *, user_id: str, source_ip: str | None) -> None:
    require_org_admin(db, context, "manage_users")
    _lock_organization(db, context.organization.id)
    require_org_admin(db, context, "manage_users")
    user = db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.organization_id == context.organization.id,
        )
        .with_for_update()
    )
    if user is None:
        raise HTTPException(status_code=404, detail={"code": "USER_NOT_FOUND", "message": "User not found."})
    _ensure_admin_remains(
        db,
        organization_id=context.organization.id,
        target_user_id=user.id,
        source_ip=source_ip,
        actor_user_id=context.user.id,
    )
    user.is_active = False
    for auth_session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
        auth_session.revoked_at = utc_now()
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        event_type="identity.user_deactivated",
        outcome="success",
        source_ip=source_ip,
        metadata={"target_user_id": user.id},
    )
    db.commit()


def remove_admin_role(db: Session, context: AuthContext, *, user_id: str, source_ip: str | None) -> None:
    require_org_admin(db, context, "manage_users")
    _lock_organization(db, context.organization.id)
    require_org_admin(db, context, "manage_users")
    user = db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.organization_id == context.organization.id,
        )
        .with_for_update()
    )
    if user is None:
        raise HTTPException(status_code=404, detail={"code": "USER_NOT_FOUND", "message": "User not found."})
    _ensure_admin_remains(
        db,
        organization_id=context.organization.id,
        target_user_id=user.id,
        source_ip=source_ip,
        actor_user_id=context.user.id,
    )
    admin_membership = db.scalar(select(Membership).where(
        Membership.organization_id == context.organization.id,
        Membership.user_id == user.id,
        Membership.factory_id.is_(None),
        Membership.role == "Admin",
    ))
    if admin_membership is not None:
        db.delete(admin_membership)
        for auth_session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
            auth_session.revoked_at = utc_now()
        record_event(
            db,
            organization_id=context.organization.id,
            actor_user_id=context.user.id,
            event_type="identity.admin_role_removed",
            outcome="success",
            source_ip=source_ip,
            metadata={"target_user_id": user.id},
        )
        db.commit()


def grant_admin_role(db: Session, context: AuthContext, *, user_id: str, source_ip: str | None) -> Membership:
    require_org_admin(db, context, "manage_users")
    _lock_organization(db, context.organization.id)
    require_org_admin(db, context, "manage_users")
    user = db.scalar(
        select(User)
        .where(
            User.id == user_id,
            User.organization_id == context.organization.id,
            User.is_active.is_(True),
        )
        .with_for_update()
    )
    if user is None:
        raise HTTPException(status_code=404, detail={"code": "USER_NOT_FOUND", "message": "Active user not found."})
    membership = db.scalar(select(Membership).where(
        Membership.organization_id == context.organization.id,
        Membership.user_id == user.id,
        Membership.factory_id.is_(None),
        Membership.role == "Admin",
    ))
    if membership is None:
        membership = Membership(
            organization_id=context.organization.id,
            user_id=user.id,
            factory_id=None,
            scope_key="__organization__",
            role="Admin",
        )
        db.add(membership)
        for auth_session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
            auth_session.revoked_at = utc_now()
        record_event(
            db,
            organization_id=context.organization.id,
            actor_user_id=context.user.id,
            event_type="identity.admin_role_granted",
            outcome="success",
            source_ip=source_ip,
            metadata={"target_user_id": user.id},
        )
        db.commit()
    return membership


def remove_factory_role(
    db: Session,
    context: AuthContext,
    *,
    user_id: str,
    factory_id: str,
    source_ip: str | None,
) -> None:
    require_org_admin(db, context, "manage_factory_memberships")
    user = db.scalar(select(User).where(User.id == user_id, User.organization_id == context.organization.id))
    factory = db.scalar(
        select(Factory)
        .where(
            Factory.id == factory_id,
            Factory.organization_id == context.organization.id,
        )
        .with_for_update()
    )
    if user is None or factory is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "RESOURCE_NOT_FOUND", "message": "User or factory not found."},
        )
    membership = db.scalar(select(Membership).where(
        Membership.organization_id == context.organization.id,
        Membership.user_id == user.id,
        Membership.factory_id == factory.id,
    ).with_for_update())
    if membership is None:
        raise HTTPException(
            status_code=404,
            detail={
                "code": "MEMBERSHIP_NOT_FOUND",
                "message": "Factory membership not found.",
            },
        )
    old_role = membership.role
    db.delete(membership)
    for auth_session in db.scalars(
        select(AuthSession).where(
            AuthSession.user_id == user.id,
            AuthSession.revoked_at.is_(None),
        )
    ):
        auth_session.revoked_at = utc_now()
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        factory_id=factory.id,
        event_type="identity.factory_role_removed",
        outcome="success",
        source_ip=source_ip,
        metadata={"target_user_id": user.id, "previous_role": old_role},
    )
    db.commit()
