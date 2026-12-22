"""Exact cycle-time and factory-local effective-period parsing.

All persisted instants are normalized to UTC and all cycle times are integer
milliseconds. No floating-point arithmetic is used.
"""
from __future__ import annotations

import re
from datetime import date, datetime, time, timezone
from decimal import Decimal, InvalidOperation
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc
_CYCLE_TIME_UNITS = {"ms": Decimal("1"), "s": Decimal("1000"), "min": Decimal("60000")}
_TIMESTAMP_RE = re.compile(
    r"^(?P<date>\d{4}-\d{2}-\d{2})(?:T(?P<time>\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?)(?P<offset>Z|[+-]\d{2}:\d{2})?)?$"
)
MAX_CYCLE_TIME_MS = 9_223_372_036_854_775_807


class ProductParameterError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def ideal_cycle_time_to_milliseconds(value: str, unit: str) -> int:
    """Convert an exact decimal value to integer milliseconds without rounding."""
    if unit not in _CYCLE_TIME_UNITS:
        raise ProductParameterError("INVALID_CYCLE_TIME_UNIT", "Cycle-time unit must be ms, s, or min.")
    if not isinstance(value, str) or not value or len(value) > 40:
        raise ProductParameterError("INVALID_CYCLE_TIME", "Cycle time must be a bounded decimal string.")
    try:
        decimal_value = Decimal(value)
    except InvalidOperation as exc:
        raise ProductParameterError("INVALID_CYCLE_TIME", "Cycle time must be a valid decimal number.") from exc
    if not decimal_value.is_finite():
        raise ProductParameterError("INVALID_CYCLE_TIME", "Cycle time must be a finite decimal number.")
    if decimal_value <= 0:
        raise ProductParameterError("INVALID_CYCLE_TIME", "Cycle time must be greater than zero.")

    milliseconds = decimal_value * _CYCLE_TIME_UNITS[unit]
    integral = milliseconds.to_integral_value()
    if milliseconds != integral:
        raise ProductParameterError(
            "PRECISION_EXCEEDED",
            "Cycle time must resolve to an exact whole number of milliseconds; values are never rounded.",
        )
    result = int(integral)
    if result < 1:
        raise ProductParameterError("INVALID_CYCLE_TIME", "Cycle time must be at least one millisecond.")
    if result > MAX_CYCLE_TIME_MS:
        raise ProductParameterError("CYCLE_TIME_OUT_OF_RANGE", "Cycle time exceeds the supported numeric range.")
    return result


def _local_candidates(local_value: datetime, zone: ZoneInfo) -> tuple[datetime, ...]:
    candidates: dict[datetime, datetime] = {}
    for fold in (0, 1):
        attached = local_value.replace(tzinfo=zone, fold=fold)
        instant = attached.astimezone(UTC)
        if instant.astimezone(zone).replace(tzinfo=None) == local_value:
            candidates[instant] = instant
    return tuple(sorted(candidates))


def parse_factory_effective_time(value: str, timezone_name: str) -> datetime:
    """Parse an ISO date/time into a UTC instant using the factory's IANA zone.

    Date-only values mean local midnight. Naive local date-times are accepted
    only when the wall time maps to exactly one instant. Explicit offsets are
    authoritative and are not silently rewritten to the factory's offset.
    """
    if not isinstance(value, str) or not value or len(value) > 64:
        raise ProductParameterError("INVALID_EFFECTIVE_TIME", "Effective times must be ISO date/time strings.")
    match = _TIMESTAMP_RE.fullmatch(value)
    if match is None:
        raise ProductParameterError(
            "INVALID_EFFECTIVE_TIME",
            "Use YYYY-MM-DD or ISO YYYY-MM-DDTHH:MM:SS with an optional millisecond fraction and ±HH:MM offset.",
        )
    if match.group("offset") == "-00:00":
        raise ProductParameterError("INVALID_EFFECTIVE_TIME", "The unknown offset -00:00 is not accepted.")

    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ProductParameterError(
            "INVALID_FACTORY_TIMEZONE",
            "The factory timezone is not a valid IANA zone.",
        ) from exc

    date_part = match.group("date")
    time_part = match.group("time")
    offset_part = match.group("offset")
    try:
        parsed_date = date.fromisoformat(date_part)
        if time_part is None:
            local_value = datetime.combine(parsed_date, time.min)
        else:
            suffix = "Z" if offset_part == "Z" else (offset_part or "")
            parsed = datetime.fromisoformat(f"{date_part}T{time_part}{suffix}")
            if parsed.microsecond % 1000:
                raise ProductParameterError(
                    "PRECISION_EXCEEDED",
                    "Effective timestamps support millisecond precision only.",
                )
            if parsed.tzinfo is None:
                local_value = parsed
            else:
                return parsed.astimezone(UTC)
    except ProductParameterError:
        raise
    except ValueError as exc:
        raise ProductParameterError(
            "INVALID_EFFECTIVE_TIME",
            "Effective time is not a valid calendar date/time.",
        ) from exc

    candidates = _local_candidates(local_value, zone)
    if not candidates:
        raise ProductParameterError(
            "NONEXISTENT_LOCAL_TIME",
            "The local effective time does not exist in the factory timezone because of a clock transition.",
        )
    if len(candidates) > 1:
        raise ProductParameterError(
            "AMBIGUOUS_LOCAL_TIME",
            "The local effective time occurs more than once in the factory timezone; supply an explicit UTC offset.",
        )
    return candidates[0]
