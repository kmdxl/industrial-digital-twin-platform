from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Factory, Membership
from app.services.audit import record_event
from app.services.auth import AuthContext

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "Admin": frozenset(
        {
            "manage_users", "manage_factory_memberships", "create_factory",
            "archive_factory", "manage_factory_settings", "view_audit_all", "manage_installation", "run_backup",
        }
    ),
    "Factory Manager": frozenset(
        {
            "edit_model", "publish_model", "import_data", "generate_synthetic_data", "view_import_results",
            "void_import", "run_simulation", "view_analytics", "export_data",
            "view_report", "view_audit_factory",
        }
    ),
    "Process Engineer / Analyst": frozenset(
        {
            "edit_model", "import_data", "generate_synthetic_data", "view_import_results", "run_simulation",
            "view_analytics", "export_data", "view_report",
        }
    ),
    "Data Entry": frozenset({"import_data", "view_import_results"}),
    "Viewer": frozenset({"view_analytics", "view_report"}),
}


def record_authorization_denial(
    db: Session,
    context: AuthContext,
    *,
    action: str,
    scope: str,
    factory_id: str | None = None,
    reason: str,
) -> None:
    """Persist a minimal denial event before the request raises its safe API error."""
    record_event(
        db,
        organization_id=context.organization.id,
        actor_user_id=context.user.id,
        factory_id=factory_id,
        event_type="security.authorization_denied",
        outcome="denied",
        metadata={"action": action, "scope": scope, "reason": reason},
    )
    db.commit()


def get_org_admin_membership(db: Session, context: AuthContext) -> Membership | None:
    return db.scalar(select(Membership).where(
        Membership.organization_id == context.organization.id,
        Membership.user_id == context.user.id,
        Membership.factory_id.is_(None),
        Membership.role == "Admin",
    ))


def require_org_admin(db: Session, context: AuthContext, action: str = "manage_users") -> Membership:
    membership = get_org_admin_membership(db, context)
    if membership is None or action not in ROLE_PERMISSIONS["Admin"]:
        record_authorization_denial(
            db,
            context,
            action=action,
            scope="organization",
            reason="organization_admin_required" if membership is None else "unsupported_organization_action",
        )
        from fastapi import HTTPException
        raise HTTPException(
            status_code=403,
            detail={
                "code": "FORBIDDEN",
                "message": "The requested organization action is not permitted.",
            },
        )
    return membership


def require_factory_access(
    db: Session, context: AuthContext, factory_id: str, action: str
) -> tuple[Factory, Membership]:
    from fastapi import HTTPException
    factory = db.scalar(select(Factory).where(
        Factory.id == factory_id,
        Factory.organization_id == context.organization.id,
        Factory.status == "active",
    ))
    if factory is None:
        record_authorization_denial(
            db,
            context,
            action=action,
            scope="factory",
            reason="factory_not_accessible",
        )
        raise HTTPException(status_code=404, detail={"code": "FACTORY_NOT_FOUND", "message": "Factory not found."})
    membership = db.scalar(select(Membership).where(
        Membership.organization_id == context.organization.id,
        Membership.user_id == context.user.id,
        Membership.factory_id == factory.id,
    ))
    if membership is None or action not in ROLE_PERMISSIONS.get(membership.role, frozenset()):
        record_authorization_denial(
            db,
            context,
            action=action,
            scope="factory",
            factory_id=factory.id,
            reason="factory_membership_or_permission_required",
        )
        raise HTTPException(status_code=404, detail={"code": "FACTORY_NOT_FOUND", "message": "Factory not found."})
    return factory, membership
