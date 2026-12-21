"""Authenticated production-line calendar endpoints."""
from __future__ import annotations

import re
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.api.factory_calendar_schemas import CalendarEvaluationInput, FactoryCalendarPut
from app.domain.factory_calendar import CalendarDefinitionError
from app.services.auth import AuthContext, source_ip
from app.services.authorization import require_factory_access
from app.services.factory_calendar import (
    CalendarNotFound,
    CalendarRevisionConflict,
    evaluate_production_line_calendar,
    read_production_line_calendar,
    replace_production_line_calendar,
)

router = APIRouter(prefix="/api/v1")
_ETAG_RE = re.compile(r'^"([0-9]+)"$')


def _expected_revision(value: str | None) -> int:
    if value is None:
        raise HTTPException(
            status_code=428,
            detail={
                "code": "IF_MATCH_REQUIRED",
                "message": "If-Match is required to replace a production-line calendar.",
            },
        )
    match = _ETAG_RE.fullmatch(value.strip())
    if match is None:
        raise HTTPException(
            status_code=400,
            detail={"code": "INVALID_IF_MATCH", "message": "If-Match must contain the strong calendar ETag."},
        )
    return int(match.group(1))


def _set_etag(response: Response, revision: int) -> None:
    response.headers["ETag"] = f'"{revision}"'


def _calendar_error(exc: CalendarDefinitionError) -> HTTPException:
    return HTTPException(status_code=422, detail={"code": exc.code, "message": exc.message})


@router.get("/factories/{factory_id}/production-lines/{line_asset_id}/calendar")
def get_production_line_calendar(
    factory_id: str,
    line_asset_id: str,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "view_analytics")
    try:
        result = read_production_line_calendar(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            line_asset_id=line_asset_id,
        )
    except CalendarNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "PRODUCTION_LINE_NOT_FOUND", "message": "The active production line was not found."},
        ) from exc
    _set_etag(response, result["revision"])
    return result


@router.put("/factories/{factory_id}/production-lines/{line_asset_id}/calendar")
def put_production_line_calendar(
    factory_id: str,
    line_asset_id: str,
    payload: FactoryCalendarPut,
    request: Request,
    response: Response,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    if_match: Annotated[str | None, Header(alias="If-Match")] = None,
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    expected = _expected_revision(if_match)
    try:
        result = replace_production_line_calendar(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            line_asset_id=line_asset_id,
            expected_revision=expected,
            rows=payload.rows,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except CalendarRevisionConflict as exc:
        db.rollback()
        raise HTTPException(
            status_code=412,
            detail={
                "code": "CALENDAR_REVISION_CONFLICT",
                "message": "The calendar changed. Reload it before saving again.",
            },
        ) from exc
    except CalendarNotFound as exc:
        db.rollback()
        raise HTTPException(
            status_code=404,
            detail={"code": "PRODUCTION_LINE_NOT_FOUND", "message": "The active production line was not found."},
        ) from exc
    except CalendarDefinitionError as exc:
        db.rollback()
        raise _calendar_error(exc) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "CALENDAR_CONSTRAINT_CONFLICT",
                "message": "The calendar conflicts with a persisted constraint.",
            },
        ) from exc
    _set_etag(response, result["revision"])
    return result


@router.post("/factories/{factory_id}/production-lines/{line_asset_id}/calendar/evaluate")
def post_evaluate_production_line_calendar(
    factory_id: str,
    line_asset_id: str,
    payload: CalendarEvaluationInput,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "view_analytics")
    try:
        return evaluate_production_line_calendar(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            line_asset_id=line_asset_id,
            period_start=payload.period_start,
            period_end=payload.period_end,
        )
    except CalendarNotFound as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "PRODUCTION_LINE_NOT_FOUND", "message": "The active production line was not found."},
        ) from exc
    except CalendarDefinitionError as exc:
        raise _calendar_error(exc) from exc
