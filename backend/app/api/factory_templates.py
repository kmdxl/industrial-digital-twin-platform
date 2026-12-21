"""Factory-scoped endpoints for versioned sample templates."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.services.auth import AuthContext, source_ip
from app.services.authorization import require_factory_access
from app.services.factory_model import DraftStateMissing
from app.services.factory_template import TemplateApplicationConflict, apply_packaging_template

router = APIRouter(prefix="/api/v1")


@router.post("/factories/{factory_id}/templates/packaging")
def post_packaging_template(
    factory_id: str,
    request: Request,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    try:
        result = apply_packaging_template(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except TemplateApplicationConflict as exc:
        db.rollback()
        status_code = 404 if exc.code == "FACTORY_NOT_FOUND" else 409
        raise HTTPException(
            status_code=status_code,
            detail={"code": exc.code, "message": exc.message},
        ) from exc
    except DraftStateMissing as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"code": "DRAFT_STATE_MISSING", "message": "The factory draft state is not available."},
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "TEMPLATE_APPLICATION_CONFLICT",
                "message": "The template application conflicted with a database constraint.",
            },
        ) from exc

    response.headers["ETag"] = f'"{result["draft"]["revision"]}"'
    return result
