"""Factory-scoped synthetic measurement generation endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.services.auth import AuthContext, source_ip
from app.services.authorization import require_factory_access
from app.services.synthetic_generation import (
    SyntheticGenerationServiceError,
    enqueue_synthetic_generation,
    get_synthetic_generation_batch,
)

router = APIRouter(prefix="/api/v1")


class SyntheticGenerationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    profile: Literal["steady", "frequent_downtime", "high_waste", "bottleneck_station"]
    seed: int = Field(strict=True, ge=0, le=(1 << 64) - 1)
    period_start: datetime
    period_end: datetime
    slot_minutes: int = Field(default=60, ge=5, le=1440)

    @field_validator("period_start", "period_end")
    @classmethod
    def require_explicit_offset(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("An explicit UTC offset is required.")
        return value

    @model_validator(mode="after")
    def validate_period(self):
        if self.period_end <= self.period_start:
            raise ValueError("period_end must be later than period_start.")
        if self.period_end - self.period_start > timedelta(days=31):
            raise ValueError("Synthetic generation is limited to 31 days per batch.")
        return self


def _raise_service_error(exc: SyntheticGenerationServiceError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


@router.post("/factories/{factory_id}/synthetic-generations", status_code=202)
def post_synthetic_generation(
    factory_id: UUID,
    payload: SyntheticGenerationPayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> dict:
    require_factory_access(db, context, str(factory_id), "generate_synthetic_data")
    request_key = idempotency_key or str(uuid4())
    try:
        result = enqueue_synthetic_generation(
            db,
            organization_id=context.organization.id,
            factory_id=str(factory_id),
            profile=payload.profile,
            seed=payload.seed,
            period_start=payload.period_start,
            period_end=payload.period_end,
            slot_minutes=payload.slot_minutes,
            request_key=request_key,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except SyntheticGenerationServiceError as exc:
        db.rollback()
        raise _raise_service_error(exc) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "SYNTHETIC_REQUEST_CONFLICT",
                "message": "The synthetic generation request conflicts with persisted factory data.",
            },
        ) from exc
    return result


@router.get("/factories/{factory_id}/synthetic-generations/{batch_id}")
def get_synthetic_generation(
    factory_id: UUID,
    batch_id: UUID,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, str(factory_id), "view_import_results")
    try:
        return get_synthetic_generation_batch(
            db,
            organization_id=context.organization.id,
            factory_id=str(factory_id),
            batch_id=str(batch_id),
        )
    except SyntheticGenerationServiceError as exc:
        raise _raise_service_error(exc) from exc
