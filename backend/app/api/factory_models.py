"""Authenticated HTTP endpoints for factory-model drafts."""
from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.api.factory_model_schemas import FactoryModelDraftPut
from app.services.auth import AuthContext, source_ip
from app.services.authorization import require_factory_access
from app.services.factory_model import (
    DraftRevisionConflict,
    DraftStateMissing,
    DraftValidationError,
    read_factory_model_draft,
    replace_factory_model_draft,
)

router = APIRouter(prefix="/api/v1")


def _set_etag(response: Response, revision: int) -> None:
    response.headers["ETag"] = f'"{revision}"'


def _expected_revision(value: str | None) -> int:
    if value is None:
        raise HTTPException(
            status_code=428,
            detail={"code": "IF_MATCH_REQUIRED", "message": "If-Match is required to replace a draft."},
        )
    match = re.fullmatch(r'"([0-9]+)"', value.strip())
    if match is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_IF_MATCH", "message": "If-Match must contain the strong draft ETag."},
        )
    return int(match.group(1))


@router.get("/factories/{factory_id}/model-draft")
def get_model_draft(
    factory_id: str,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    try:
        snapshot = read_factory_model_draft(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
        )
    except DraftStateMissing as exc:
        raise HTTPException(
            status_code=409,
            detail={"code": "DRAFT_STATE_MISSING", "message": "The factory draft state is not available."},
        ) from exc
    _set_etag(response, snapshot["revision"])
    return snapshot


@router.put("/factories/{factory_id}/model-draft")
def put_model_draft(
    factory_id: str,
    payload: FactoryModelDraftPut,
    request: Request,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    expected = _expected_revision(if_match)
    try:
        snapshot = replace_factory_model_draft(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            expected_revision=expected,
            payload=payload,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except DraftRevisionConflict as exc:
        db.rollback()
        raise HTTPException(
            status_code=412,
            detail={"code": "DRAFT_REVISION_CONFLICT", "message": "The draft changed. Reload it before saving again."},
        ) from exc
    except DraftValidationError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail={"code": exc.code, "message": exc.message}) from exc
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
            detail={"code": "MODEL_CONSTRAINT_CONFLICT", "message": "The draft conflicts with a database constraint."},
        ) from exc
    _set_etag(response, snapshot["revision"])
    return snapshot
