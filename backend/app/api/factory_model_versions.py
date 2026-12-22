"""Factory-scoped publication and immutable model-version endpoints."""
from __future__ import annotations

import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Path, Query, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.services.auth import AuthContext, source_ip
from app.services.authorization import require_factory_access
from app.services.factory_model import DraftStateMissing
from app.services.snapshot_upcasting import SnapshotReadError
from app.services.factory_model_publication import (
    ModelPublicationConflict,
    ModelPublicationValidationError,
    ModelVersionNotFound,
    list_factory_model_versions,
    publish_factory_model_version,
    read_factory_model_version,
)

router = APIRouter(prefix="/api/v1")


def _expected_revision(value: str | None) -> int:
    if value is None:
        raise HTTPException(
            status_code=428,
            detail={"code": "IF_MATCH_REQUIRED", "message": "If-Match is required to publish the current draft."},
        )
    match = re.fullmatch(r'"([0-9]+)"', value.strip())
    if match is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_IF_MATCH", "message": "If-Match must contain the strong draft ETag."},
        )
    return int(match.group(1))


@router.post("/factories/{factory_id}/model-versions", status_code=201)
def post_model_version(
    factory_id: str,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> dict:
    require_factory_access(db, context, factory_id, "publish_model")
    expected = _expected_revision(if_match)
    try:
        return publish_factory_model_version(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            expected_revision=expected,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except ModelPublicationConflict as exc:
        db.rollback()
        raise HTTPException(
            status_code=412,
            detail={"code": "DRAFT_REVISION_CONFLICT", "message": "The draft changed. Reload it before publishing."},
        ) from exc
    except ModelPublicationValidationError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail={"code": exc.code, "message": exc.message}) from exc
    except DraftStateMissing as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={"code": "DRAFT_STATE_MISSING", "message": "The factory draft is not available for publication."},
        ) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "MODEL_VERSION_CONFLICT",
                "message": "The model version conflicted with a database constraint.",
            },
        ) from exc
    except SnapshotReadError as exc:
        db.rollback()
        raise HTTPException(
            status_code=500,
            detail={
                "code": "MODEL_VERSION_SNAPSHOT_INVALID",
                "message": "The stored immutable snapshot failed integrity or schema validation.",
            },
        ) from exc


@router.get("/factories/{factory_id}/model-versions")
def get_model_versions(
    factory_id: str,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    require_factory_access(db, context, factory_id, "view_analytics")
    items = list_factory_model_versions(
        db,
        organization_id=context.organization.id,
        factory_id=factory_id,
        limit=limit,
    )
    return {"items": items, "count": len(items)}


@router.get("/factories/{factory_id}/model-versions/{version_number}")
def get_model_version(
    factory_id: str,
    version_number: Annotated[int, Path(ge=1)],
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    representation: Annotated[Literal["current", "stored"], Query()] = "current",
) -> dict:
    require_factory_access(db, context, factory_id, "view_analytics")
    try:
        return read_factory_model_version(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            version_number=version_number,
            representation=representation,
        )
    except SnapshotReadError as exc:
        raise HTTPException(
            status_code=500,
            detail={
                "code": "MODEL_VERSION_SNAPSHOT_INVALID",
                "message": "The stored immutable snapshot failed integrity or schema validation.",
            },
        ) from exc
    except ModelVersionNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "MODEL_VERSION_NOT_FOUND", "message": "The requested model version was not found."},
        ) from exc
