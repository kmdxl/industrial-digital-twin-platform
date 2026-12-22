"""Factory-scoped product and machine-product parameter endpoints."""
from __future__ import annotations

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.dependencies import get_context, get_db
from app.services.auth import AuthContext, source_ip
from app.services.authorization import require_factory_access
from app.services.product_catalog import (
    ProductCatalogError,
    create_machine_product_parameter,
    create_product,
    list_machine_product_parameters,
    list_products,
)

router = APIRouter(prefix="/api/v1")


class ProductCreatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1, max_length=160)
    unit: str = Field(min_length=1, max_length=32)

    @field_validator("code", "name", "unit")
    @classmethod
    def trim_nonblank(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("This field cannot be blank.")
        return normalized


class MachineProductParameterCreatePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    machine_asset_id: UUID
    product_id: UUID
    ideal_cycle_time: str = Field(min_length=1, max_length=40)
    cycle_time_unit: Literal["ms", "s", "min"]
    effective_from: str = Field(min_length=10, max_length=64)
    effective_to: str | None = Field(default=None, max_length=64)


def _raise_catalog_error(exc: ProductCatalogError) -> HTTPException:
    return HTTPException(
        status_code=exc.status_code,
        detail={"code": exc.code, "message": exc.message},
    )


@router.get("/factories/{factory_id}/products")
def get_products(
    factory_id: str,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    try:
        items = list_products(db, organization_id=context.organization.id, factory_id=factory_id)
    except ProductCatalogError as exc:
        raise _raise_catalog_error(exc) from exc
    return {"items": items, "count": len(items)}


@router.post("/factories/{factory_id}/products", status_code=201)
def post_product(
    factory_id: str,
    payload: ProductCreatePayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    try:
        return create_product(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            code=payload.code,
            name=payload.name,
            unit=payload.unit,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except ProductCatalogError as exc:
        db.rollback()
        raise _raise_catalog_error(exc) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "PRODUCT_CONSTRAINT_CONFLICT",
                "message": "The product conflicts with a persisted constraint.",
            },
        ) from exc


@router.get("/factories/{factory_id}/machine-product-parameters")
def get_machine_product_parameters(
    factory_id: str,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
    machine_asset_id: UUID | None = None,
    product_id: UUID | None = None,
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    try:
        items = list_machine_product_parameters(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            machine_asset_id=str(machine_asset_id) if machine_asset_id else None,
            product_id=str(product_id) if product_id else None,
        )
    except ProductCatalogError as exc:
        raise _raise_catalog_error(exc) from exc
    return {"items": items, "count": len(items)}


@router.post("/factories/{factory_id}/machine-product-parameters", status_code=201)
def post_machine_product_parameter(
    factory_id: str,
    payload: MachineProductParameterCreatePayload,
    request: Request,
    context: Annotated[AuthContext, Depends(get_context)],
    db: Annotated[Session, Depends(get_db)],
) -> dict:
    require_factory_access(db, context, factory_id, "edit_model")
    try:
        return create_machine_product_parameter(
            db,
            organization_id=context.organization.id,
            factory_id=factory_id,
            machine_asset_id=str(payload.machine_asset_id),
            product_id=str(payload.product_id),
            ideal_cycle_time=payload.ideal_cycle_time,
            cycle_time_unit=payload.cycle_time_unit,
            effective_from=payload.effective_from,
            effective_to=payload.effective_to,
            actor_user_id=context.user.id,
            source_ip=source_ip(request, request.app.state.settings),
        )
    except ProductCatalogError as exc:
        db.rollback()
        raise _raise_catalog_error(exc) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail={
                "code": "PARAMETER_CONSTRAINT_CONFLICT",
                "message": "The machine-product parameter conflicts with a persisted constraint.",
            },
        ) from exc
