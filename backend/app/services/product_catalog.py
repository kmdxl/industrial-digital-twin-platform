"""Factory-scoped product catalogue and time-effective machine parameters."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.domain.product_parameters import (
    ProductParameterError,
    ideal_cycle_time_to_milliseconds,
    parse_factory_effective_time,
)
from app.models import Asset, Factory, MachineProductParameter, Product
from app.services.audit import record_event


class ProductCatalogError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _factory(db: Session, organization_id: str, factory_id: str) -> Factory:
    factory = db.scalar(
        select(Factory).where(
            Factory.id == factory_id,
            Factory.organization_id == organization_id,
            Factory.status == "active",
        )
    )
    if factory is None:
        raise ProductCatalogError("FACTORY_NOT_FOUND", "Factory not found.", 404)
    return factory


def _utc_iso(value: datetime) -> str:
    normalized = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
    return normalized.isoformat()


def _product_output(product: Product) -> dict:
    return {
        "id": product.id,
        "factory_id": product.factory_id,
        "code": product.code,
        "name": product.name,
        "unit": product.unit,
        "created_at": product.created_at.isoformat(),
        "updated_at": product.updated_at.isoformat(),
    }


def _parameter_output(parameter: MachineProductParameter) -> dict:
    return {
        "id": parameter.id,
        "factory_id": parameter.factory_id,
        "machine_asset_id": parameter.machine_asset_id,
        "product_id": parameter.product_id,
        "ideal_cycle_time_ms": parameter.ideal_cycle_time_ms,
        "effective_from": _utc_iso(parameter.effective_from),
        "effective_to": _utc_iso(parameter.effective_to) if parameter.effective_to else None,
        "created_at": parameter.created_at.isoformat(),
    }


def create_product(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    code: str,
    name: str,
    unit: str,
    actor_user_id: str,
    source_ip: str | None,
) -> dict:
    _factory(db, organization_id, factory_id)
    normalized = {
        "code": code.strip(),
        "name": name.strip(),
        "unit": unit.strip(),
    }
    if not all(normalized.values()):
        raise ProductCatalogError("PRODUCT_FIELDS_REQUIRED", "Product code, name, and unit are required.")
    existing = db.scalar(
        select(Product.id).where(
            Product.organization_id == organization_id,
            Product.factory_id == factory_id,
            Product.code == normalized["code"],
        )
    )
    if existing is not None:
        raise ProductCatalogError(
            "PRODUCT_CODE_CONFLICT",
            "A product with this code already exists in the factory.",
            409,
        )

    product = Product(
        organization_id=organization_id,
        factory_id=factory_id,
        code=normalized["code"],
        name=normalized["name"],
        unit=normalized["unit"],
    )
    db.add(product)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ProductCatalogError(
            "PRODUCT_CODE_CONFLICT",
            "A product with this code already exists in the factory.",
            409,
        ) from exc

    record_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        factory_id=factory_id,
        event_type="factory.product_created",
        outcome="success",
        source_ip=source_ip,
        metadata={"product_id": product.id, "product_code": product.code, "unit": product.unit},
    )
    db.commit()
    db.refresh(product)
    return _product_output(product)


def list_products(db: Session, *, organization_id: str, factory_id: str) -> list[dict]:
    _factory(db, organization_id, factory_id)
    products = db.scalars(
        select(Product)
        .where(Product.organization_id == organization_id, Product.factory_id == factory_id)
        .order_by(Product.code, Product.id)
    ).all()
    return [_product_output(item) for item in products]


def create_machine_product_parameter(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    machine_asset_id: str,
    product_id: str,
    ideal_cycle_time: str,
    cycle_time_unit: str,
    effective_from: str,
    effective_to: str | None,
    actor_user_id: str,
    source_ip: str | None,
) -> dict:
    factory = _factory(db, organization_id, factory_id)
    try:
        cycle_time_ms = ideal_cycle_time_to_milliseconds(ideal_cycle_time, cycle_time_unit)
        start = parse_factory_effective_time(effective_from, factory.timezone)
        end = parse_factory_effective_time(effective_to, factory.timezone) if effective_to else None
    except ProductParameterError as exc:
        raise ProductCatalogError(exc.code, exc.message, 422) from exc

    if end is not None and end <= start:
        raise ProductCatalogError(
            "PARAMETER_PERIOD_ORDER",
            "effective_to must be later than effective_from; the end is exclusive.",
        )

    machine = db.scalar(
        select(Asset)
        .where(
            Asset.id == machine_asset_id,
            Asset.organization_id == organization_id,
            Asset.factory_id == factory_id,
            Asset.kind == "machine",
            Asset.status == "active",
        )
        .with_for_update()
    )
    if machine is None:
        raise ProductCatalogError("MACHINE_NOT_FOUND", "An active machine in this factory is required.", 404)

    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.organization_id == organization_id,
            Product.factory_id == factory_id,
        )
    )
    if product is None:
        raise ProductCatalogError("PRODUCT_NOT_FOUND", "The product was not found in this factory.", 404)

    end_limit = end if end is not None else datetime.max.replace(tzinfo=start.tzinfo)
    overlap = and_(
        MachineProductParameter.machine_asset_id == machine_asset_id,
        MachineProductParameter.product_id == product_id,
        MachineProductParameter.effective_from < end_limit,
        or_(
            MachineProductParameter.effective_to.is_(None),
            MachineProductParameter.effective_to > start,
        ),
    )
    existing = db.scalar(
        select(MachineProductParameter.id)
        .where(
            MachineProductParameter.organization_id == organization_id,
            MachineProductParameter.factory_id == factory_id,
            overlap,
        )
        .limit(1)
    )
    if existing is not None:
        raise ProductCatalogError(
            "PARAMETER_PERIOD_OVERLAP",
            "Effective periods for the same machine and product must not overlap.",
            409,
        )

    parameter = MachineProductParameter(
        organization_id=organization_id,
        factory_id=factory_id,
        machine_asset_id=machine_asset_id,
        product_id=product_id,
        ideal_cycle_time_ms=cycle_time_ms,
        effective_from=start,
        effective_to=end,
    )
    db.add(parameter)
    try:
        db.flush()
    except IntegrityError as exc:
        raise ProductCatalogError(
            "PARAMETER_CONSTRAINT_CONFLICT",
            "The machine-product parameter conflicts with a persisted constraint.",
            409,
        ) from exc

    record_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        factory_id=factory_id,
        event_type="factory.machine_product_parameter_created",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "parameter_id": parameter.id,
            "machine_asset_id": machine_asset_id,
            "product_id": product_id,
            "ideal_cycle_time_ms": cycle_time_ms,
            "effective_from": start.isoformat(),
            "effective_to": end.isoformat() if end else None,
        },
    )
    db.commit()
    db.refresh(parameter)
    return _parameter_output(parameter)


def list_machine_product_parameters(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    machine_asset_id: str | None = None,
    product_id: str | None = None,
) -> list[dict]:
    _factory(db, organization_id, factory_id)
    statement = select(MachineProductParameter).where(
        MachineProductParameter.organization_id == organization_id,
        MachineProductParameter.factory_id == factory_id,
    )
    if machine_asset_id is not None:
        statement = statement.where(MachineProductParameter.machine_asset_id == machine_asset_id)
    if product_id is not None:
        statement = statement.where(MachineProductParameter.product_id == product_id)
    rows = db.scalars(
        statement.order_by(
            MachineProductParameter.machine_asset_id,
            MachineProductParameter.product_id,
            MachineProductParameter.effective_from,
        )
    ).all()
    return [_parameter_output(item) for item in rows]
