"""Persistence boundary for revisioned production-line calendars."""
from __future__ import annotations

from typing import Any

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.factory_calendar_schemas import FactoryCalendarRowInput
from app.domain.factory_calendar import (
    evaluate_calendar,
    validate_calendar_rows,
)
from app.models import (
    Asset,
    Factory,
    ProductionLineCalendar,
    ProductionLineCalendarRow,
    utc_now,
)
from app.services.audit import record_event


class CalendarNotFound(Exception):
    pass


class CalendarRevisionConflict(Exception):
    pass


def _row_payload(row: ProductionLineCalendarRow) -> dict[str, Any]:
    return {
        "row_type": row.row_type,
        "shift_code": row.shift_code,
        "weekday": row.weekday,
        "date": row.date,
        "start_local_time": row.start_local_time,
        "end_local_time": row.end_local_time,
        "exception_kind": row.exception_kind,
        "valid_from": row.valid_from,
        "valid_to": row.valid_to,
        "start_utc_offset": row.start_utc_offset,
        "end_utc_offset": row.end_utc_offset,
        "note": row.note,
        "reason": row.reason,
    }


def _get_line(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    line_asset_id: str,
) -> tuple[Factory, Asset]:
    factory = db.scalar(
        select(Factory).where(
            Factory.id == factory_id,
            Factory.organization_id == organization_id,
            Factory.status == "active",
        )
    )
    line = db.scalar(
        select(Asset).where(
            Asset.id == line_asset_id,
            Asset.organization_id == organization_id,
            Asset.factory_id == factory_id,
            Asset.kind == "production_line",
            Asset.status == "active",
        )
    )
    if factory is None or line is None:
        raise CalendarNotFound
    return factory, line


def read_production_line_calendar(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    line_asset_id: str,
) -> dict[str, Any]:
    factory, _line = _get_line(
        db,
        organization_id=organization_id,
        factory_id=factory_id,
        line_asset_id=line_asset_id,
    )
    calendar = db.scalar(
        select(ProductionLineCalendar)
        .where(
            ProductionLineCalendar.organization_id == organization_id,
            ProductionLineCalendar.factory_id == factory_id,
            ProductionLineCalendar.line_asset_id == line_asset_id,
        )
        .with_for_update(read=True)
    )
    if calendar is None:
        return {
            "factory_id": factory_id,
            "line_asset_id": line_asset_id,
            "timezone": factory.timezone,
            "revision": 0,
            "rows": [],
        }
    rows = db.scalars(
        select(ProductionLineCalendarRow)
        .where(
            ProductionLineCalendarRow.organization_id == organization_id,
            ProductionLineCalendarRow.factory_id == factory_id,
            ProductionLineCalendarRow.calendar_id == calendar.id,
        )
        .order_by(ProductionLineCalendarRow.position)
    ).all()
    return {
        "factory_id": factory_id,
        "line_asset_id": line_asset_id,
        "timezone": factory.timezone,
        "revision": calendar.revision,
        "rows": [_row_payload(row) for row in rows],
    }


def replace_production_line_calendar(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    line_asset_id: str,
    expected_revision: int,
    rows: list[FactoryCalendarRowInput],
    actor_user_id: str,
    source_ip: str | None,
) -> dict[str, Any]:
    factory, _line = _get_line(
        db,
        organization_id=organization_id,
        factory_id=factory_id,
        line_asset_id=line_asset_id,
    )
    payloads = [row.model_dump(mode="json", exclude_none=True) for row in rows]
    normalized = validate_calendar_rows(payloads, timezone_name=factory.timezone)
    calendar = db.scalar(
        select(ProductionLineCalendar).where(
            ProductionLineCalendar.organization_id == organization_id,
            ProductionLineCalendar.factory_id == factory_id,
            ProductionLineCalendar.line_asset_id == line_asset_id,
        )
    )
    if calendar is None:
        if expected_revision != 0:
            raise CalendarRevisionConflict
        calendar = ProductionLineCalendar(
            organization_id=organization_id,
            factory_id=factory_id,
            line_asset_id=line_asset_id,
            revision=1,
            updated_at=utc_now(),
        )
        db.add(calendar)
        try:
            db.flush()
        except IntegrityError as exc:
            raise CalendarRevisionConflict from exc
    else:
        result = db.execute(
            update(ProductionLineCalendar)
            .where(
                ProductionLineCalendar.id == calendar.id,
                ProductionLineCalendar.organization_id == organization_id,
                ProductionLineCalendar.factory_id == factory_id,
                ProductionLineCalendar.revision == expected_revision,
            )
            .values(
                revision=ProductionLineCalendar.revision + 1,
                updated_at=utc_now(),
            )
        )
        if result.rowcount != 1:
            raise CalendarRevisionConflict
        calendar.revision = expected_revision + 1
        db.flush()

    db.execute(
        delete(ProductionLineCalendarRow).where(
            ProductionLineCalendarRow.organization_id == organization_id,
            ProductionLineCalendarRow.factory_id == factory_id,
            ProductionLineCalendarRow.calendar_id == calendar.id,
        )
    )
    db.add_all(
        [
            ProductionLineCalendarRow(
                organization_id=organization_id,
                factory_id=factory_id,
                calendar_id=calendar.id,
                position=position,
                **payload,
            )
            for position, payload in enumerate(normalized)
        ]
    )
    record_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        factory_id=factory_id,
        event_type="factory_calendar.updated",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "line_asset_id": line_asset_id,
            "calendar_revision": calendar.revision,
            "row_count": len(normalized),
        },
    )
    db.commit()
    return read_production_line_calendar(
        db,
        organization_id=organization_id,
        factory_id=factory_id,
        line_asset_id=line_asset_id,
    )


def evaluate_production_line_calendar(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    line_asset_id: str,
    period_start,
    period_end,
) -> dict[str, Any]:
    stored = read_production_line_calendar(
        db,
        organization_id=organization_id,
        factory_id=factory_id,
        line_asset_id=line_asset_id,
    )
    return evaluate_calendar(
        stored["rows"],
        timezone_name=stored["timezone"],
        period_start=period_start,
        period_end=period_end,
    )
