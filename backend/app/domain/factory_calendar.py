"""Deterministic production-line calendar expansion and DST-safe interval arithmetic.

All intervals are represented as UTC, half-open [start, end) ranges. The factory's
IANA zone is used only to interpret local calendar definitions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

UTC = timezone.utc
DAY = timedelta(days=1)
WEEK_MINUTES = 7 * 24 * 60


class CalendarDefinitionError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True)
class _Resolution:
    instant: datetime | None
    candidates: tuple[datetime, ...] = ()
    transition: datetime | None = None
    state: str = "unique"


def _as_date(value: date | str | None) -> date | None:
    if value is None or (isinstance(value, date) and not isinstance(value, datetime)):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise CalendarDefinitionError(
            "INVALID_CALENDAR_DATE",
            "Calendar dates must use ISO YYYY-MM-DD format.",
        ) from exc


def _as_time(value: time | str | None) -> time | None:
    if value is None:
        return None
    if isinstance(value, time):
        if value.tzinfo is not None:
            raise CalendarDefinitionError("INVALID_LOCAL_TIME", "Calendar local times must not include a timezone.")
        return value.replace(second=0, microsecond=0)
    try:
        parsed = time.fromisoformat(str(value))
    except ValueError as exc:
        raise CalendarDefinitionError(
            "INVALID_LOCAL_TIME", "Calendar local times must use HH:MM format."
        ) from exc
    if parsed.second or parsed.microsecond or parsed.tzinfo is not None:
        raise CalendarDefinitionError(
            "INVALID_LOCAL_TIME",
            "Calendar local times must use HH:MM without seconds or offsets.",
        )
    return parsed


def _offset_delta(value: str | None) -> timedelta | None:
    if value is None:
        return None
    if len(value) != 6 or value[0] not in "+-" or value[3] != ":":
        raise CalendarDefinitionError(
            "INVALID_CALENDAR_UTC_OFFSET", "UTC offsets must use the exact ±HH:MM format."
        )
    try:
        hours = int(value[1:3])
        minutes = int(value[4:6])
    except ValueError as exc:
        raise CalendarDefinitionError(
            "INVALID_CALENDAR_UTC_OFFSET", "UTC offsets must use the exact ±HH:MM format."
        ) from exc
    if hours > 23 or minutes > 59 or value == "-00:00":
        raise CalendarDefinitionError(
            "INVALID_CALENDAR_UTC_OFFSET",
            "The supplied UTC offset is not a known valid offset.",
        )
    result = timedelta(hours=hours, minutes=minutes)
    return result if value[0] == "+" else -result


def _valid_candidates(local_value: datetime, zone: ZoneInfo) -> tuple[datetime, ...]:
    candidates: dict[datetime, datetime] = {}
    for fold in (0, 1):
        attached = local_value.replace(tzinfo=zone, fold=fold)
        instant = attached.astimezone(UTC)
        round_trip = instant.astimezone(zone)
        if round_trip.replace(tzinfo=None) == local_value:
            candidates[instant] = instant
    return tuple(sorted(candidates))


def _gap_transition(local_value: datetime, zone: ZoneInfo) -> datetime:
    """Return the UTC transition instant for a local wall time inside an IANA gap."""
    before: datetime | None = None
    after: datetime | None = None
    for minutes in range(1, 26 * 60 + 1):
        if before is None:
            choices = _valid_candidates(local_value - timedelta(minutes=minutes), zone)
            if choices:
                before = choices[-1]
        if after is None:
            choices = _valid_candidates(local_value + timedelta(minutes=minutes), zone)
            if choices:
                after = choices[0]
        if before is not None and after is not None:
            break
    if before is None or after is None:
        raise CalendarDefinitionError(
            "CALENDAR_TIMEZONE_RESOLUTION_FAILED",
            "The local time could not be resolved against the installed IANA timezone database.",
        )
    # The first valid instant after the gap is the transition boundary.
    return after


def _resolve_local(
    local_value: datetime,
    zone: ZoneInfo,
    explicit_offset: str | None,
) -> _Resolution:
    candidates = _valid_candidates(local_value, zone)
    expected_offset = _offset_delta(explicit_offset)
    if not candidates:
        # An offset cannot manufacture an instant for a nonexistent wall time.
        return _Resolution(None, transition=_gap_transition(local_value, zone), state="nonexistent")

    if expected_offset is not None:
        matching = tuple(
            candidate
            for candidate in candidates
            if candidate.astimezone(zone).utcoffset() == expected_offset
        )
        if not matching:
            raise CalendarDefinitionError(
                "INVALID_CALENDAR_UTC_OFFSET",
                "The explicit UTC offset does not match a valid occurrence of this local time in the factory timezone.",
            )
        return _Resolution(matching[0], state="unique" if len(candidates) == 1 else "resolved")

    if len(candidates) == 1:
        return _Resolution(candidates[0], state="unique")
    return _Resolution(None, candidates=candidates, state="ambiguous")


def _local_day_bounds(day: date, zone: ZoneInfo) -> tuple[datetime | None, datetime | None]:
    """Resolve the UTC extent of a local date, including midnight transitions."""
    def first_instant(local_day: date) -> datetime | None:
        resolution = _resolve_local(datetime.combine(local_day, time.min), zone, None)
        if resolution.instant is not None:
            return resolution.instant
        if resolution.state == "ambiguous":
            return resolution.candidates[0]
        return resolution.transition

    return first_instant(day), first_instant(day + DAY)


def _row_date_matches(row: dict[str, Any], day: date) -> bool:
    exact_date = _as_date(row.get("date"))
    if exact_date is not None:
        return exact_date == day
    weekday = row.get("weekday")
    return weekday is not None and int(weekday) == day.isoweekday()


def _row_valid_on(row: dict[str, Any], day: date) -> bool:
    start = _as_date(row.get("valid_from"))
    end = _as_date(row.get("valid_to"))
    return (start is None or start <= day) and (end is None or day <= end)


def _merge(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    usable = sorted((start, end) for start, end in intervals if start < end)
    merged: list[tuple[datetime, datetime]] = []
    for start, end in usable:
        if not merged or start > merged[-1][1]:
            merged.append((start, end))
        else:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
    return merged


def _subtract(
    source: list[tuple[datetime, datetime]],
    removed: list[tuple[datetime, datetime]],
) -> list[tuple[datetime, datetime]]:
    exclusions = _merge(removed)
    result: list[tuple[datetime, datetime]] = []
    for start, end in _merge(source):
        cursor = start
        for cut_start, cut_end in exclusions:
            if cut_end <= cursor:
                continue
            if cut_start >= end:
                break
            if cut_start > cursor:
                result.append((cursor, min(cut_start, end)))
            cursor = max(cursor, cut_end)
            if cursor >= end:
                break
        if cursor < end:
            result.append((cursor, end))
    return result


def _clip(
    intervals: list[tuple[datetime, datetime]],
    start: datetime,
    end: datetime,
) -> list[tuple[datetime, datetime]]:
    return [
        (max(left, start), min(right, end))
        for left, right in intervals
        if max(left, start) < min(right, end)
    ]


def _duration_ms(intervals: list[tuple[datetime, datetime]]) -> int:
    return sum(
        (end - start).days * 86_400_000
        + (end - start).seconds * 1000
        + (end - start).microseconds // 1000
        for start, end in intervals
    )


def _local_window(
    row: dict[str, Any],
    day: date,
    zone: ZoneInfo,
    query_start: datetime,
    query_end: datetime,
    row_index: int,
) -> tuple[tuple[datetime, datetime] | None, list[dict[str, Any]], bool]:
    local_start = _as_time(row.get("start_local_time"))
    local_end = _as_time(row.get("end_local_time"))
    if local_start is None or local_end is None:
        return None, [], False

    start_naive = datetime.combine(day, local_start)
    end_day = day if local_end > local_start else day + DAY
    end_naive = datetime.combine(end_day, local_end)
    start = _resolve_local(start_naive, zone, row.get("start_utc_offset"))
    end = _resolve_local(end_naive, zone, row.get("end_utc_offset"))

    warnings: list[dict[str, Any]] = []
    impact_ranges: list[tuple[datetime, datetime]] = []

    def record_unresolved(resolution: _Resolution, field: str, other: _Resolution) -> datetime | None:
        if resolution.state not in {"ambiguous", "nonexistent"}:
            return resolution.instant
        warnings.append(
            {
                "code": "CALENDAR_DST_UNRESOLVED",
                "row_index": row_index,
                "row_type": row.get("row_type"),
                "date": day.isoformat(),
                "field": field,
                "reason": resolution.state,
            }
        )
        if resolution.state == "ambiguous":
            impact_start, impact_end = resolution.candidates[0], resolution.candidates[-1]
            if impact_start < impact_end:
                impact_ranges.append((impact_start, impact_end))
            return resolution.candidates[0]
        transition = resolution.transition
        if transition is None:
            return None
        other_instant = other.instant
        if other_instant is not None:
            impact_start, impact_end = sorted((transition, other_instant))
            if impact_start < impact_end:
                impact_ranges.append((impact_start, impact_end))
        else:
            # If both bounds are in a gap/overlap, only this local date is safely
            # excluded from evaluation. Unrelated dates and rows remain usable.
            day_start, day_end = _local_day_bounds(day, zone)
            if day_start is not None and day_end is not None and day_start < day_end:
                impact_ranges.append((day_start, day_end))
        return transition

    start_instant = record_unresolved(start, "start_local_time", end)
    end_instant = record_unresolved(end, "end_local_time", start)
    affected = any(query_start < right and query_end > left for left, right in impact_ranges)

    if start_instant is None or end_instant is None or start_instant >= end_instant:
        return None, warnings, affected
    return (start_instant, end_instant), warnings, affected


def _window_definition(row: dict[str, Any]) -> tuple[int, int] | None:
    start = _as_time(row.get("start_local_time"))
    end = _as_time(row.get("end_local_time"))
    if start is None or end is None:
        return None
    left = start.hour * 60 + start.minute
    right = end.hour * 60 + end.minute
    if right <= left:
        right += 1440
    return left, right


def _validate_conflicts(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate definition-level conflicts; exact duplicate exceptions are idempotent."""
    normalized: list[dict[str, Any]] = []
    seen_exact: set[tuple[Any, ...]] = set()
    for row in rows:
        item = dict(row)
        if item.get("row_type") == "exception":
            identity = tuple(
                item.get(field)
                for field in (
                    "row_type", "date", "exception_kind", "start_local_time", "end_local_time",
                    "start_utc_offset", "end_utc_offset", "note", "reason",
                )
            )
            if identity in seen_exact:
                continue
            seen_exact.add(identity)
        normalized.append(item)

    exceptions = [item for item in normalized if item.get("row_type") == "exception"]
    for index, left in enumerate(exceptions):
        left_date = _as_date(left.get("date"))
        left_window = _window_definition(left)
        left_kind = left.get("exception_kind")
        for right in exceptions[index + 1:]:
            if _as_date(right.get("date")) != left_date:
                continue
            right_window = _window_definition(right)
            right_kind = right.get("exception_kind")
            if left_kind != right_kind:
                extra_working_row = left if left_kind == "extra_working" else right
                non_working_window = left_window if left_kind == "non_working" else right_window
                extra_working_window = left_window if left_kind == "extra_working" else right_window

                # A full-day non_working row cancels that date's weekly shift.
                # A replacement extra_working row is then permitted only when
                # both boundaries are explicitly disambiguated, as required by
                # the accepted DST calendar contract.
                if non_working_window is None and extra_working_window is not None:
                    if not (
                        extra_working_row.get("start_utc_offset")
                        and extra_working_row.get("end_utc_offset")
                    ):
                        raise CalendarDefinitionError(
                            "CALENDAR_CONFLICT",
                            "A full-day non_working replacement requires explicit UTC offsets "
                            "on both extra_working boundaries.",
                        )
                    continue

                if non_working_window is None or extra_working_window is None or (
                    non_working_window[0] < extra_working_window[1]
                    and extra_working_window[0] < non_working_window[1]
                ):
                    raise CalendarDefinitionError(
                        "CALENDAR_CONFLICT",
                        "Overlapping non_working and extra_working exceptions conflict for the same line and date.",
                    )
            elif left_window is None or right_window is None:
                if (
                    left_window != right_window
                    or left.get("note") != right.get("note")
                    or left.get("reason") != right.get("reason")
                ):
                    raise CalendarDefinitionError(
                        "CALENDAR_CONFLICT",
                        "Different exceptions of the same kind conflict on the same date.",
                    )
            elif left_window[0] < right_window[1] and right_window[0] < left_window[1]:
                if (
                    left_window != right_window
                    or left.get("start_utc_offset") != right.get("start_utc_offset")
                    or left.get("end_utc_offset") != right.get("end_utc_offset")
                    or left.get("note") != right.get("note")
                    or left.get("reason") != right.get("reason")
                ):
                    raise CalendarDefinitionError(
                        "CALENDAR_CONFLICT",
                        "Overlapping exceptions of the same kind with different content conflict.",
                    )

    shifts = [item for item in normalized if item.get("row_type") == "shift"]
    for index, left in enumerate(shifts):
        left_day = int(left["weekday"]) - 1
        left_window = _window_definition(left)
        assert left_window is not None
        left_start = left_day * 1440 + left_window[0]
        left_end = left_day * 1440 + left_window[1]
        left_valid_from = _as_date(left.get("valid_from")) or date.min
        left_valid_to = _as_date(left.get("valid_to")) or date.max
        for right in shifts[index + 1:]:
            right_valid_from = _as_date(right.get("valid_from")) or date.min
            right_valid_to = _as_date(right.get("valid_to")) or date.max
            if max(left_valid_from, right_valid_from) > min(left_valid_to, right_valid_to):
                continue
            right_day = int(right["weekday"]) - 1
            right_window = _window_definition(right)
            assert right_window is not None
            right_start = right_day * 1440 + right_window[0]
            right_end = right_day * 1440 + right_window[1]
            collision = False
            for offset in (-WEEK_MINUTES, 0, WEEK_MINUTES):
                if left_start < right_end + offset and right_start + offset < left_end:
                    collision = True
                    break
            if collision:
                raise CalendarDefinitionError(
                    "OVERLAP_RECORD",
                    "Weekly shifts for the same production line overlap during an intersecting validity period.",
                )
    return normalized


def validate_calendar_rows(
    rows: list[dict[str, Any]],
    *,
    timezone_name: str | None = None,
) -> list[dict[str, Any]]:
    if len(rows) > 1000:
        raise CalendarDefinitionError(
            "CALENDAR_TOO_MANY_ROWS",
            "A production-line calendar may contain at most 1000 rows.",
        )
    normalized = _validate_conflicts(rows)
    if timezone_name is not None:
        try:
            zone = ZoneInfo(timezone_name)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise CalendarDefinitionError(
                "INVALID_IANA_TIMEZONE", "A valid IANA factory timezone is required."
            ) from exc
        for row in normalized:
            row_date = _as_date(row.get("date"))
            if row_date is None:
                # Weekday-based planned stops are checked for each expanded date
                # during evaluation because their offset may be seasonal.
                continue

            local_start = _as_time(row.get("start_local_time"))
            local_end = _as_time(row.get("end_local_time"))
            end_date = (
                row_date + DAY
                if local_start is not None and local_end is not None and local_end <= local_start
                else row_date
            )
            for field, offset_field, boundary_date in (
                ("start_local_time", "start_utc_offset", row_date),
                ("end_local_time", "end_utc_offset", end_date),
            ):
                local_time = _as_time(row.get(field))
                explicit_offset = row.get(offset_field)
                if local_time is not None and explicit_offset is not None:
                    _resolve_local(
                        datetime.combine(boundary_date, local_time),
                        zone,
                        explicit_offset,
                    )
    return normalized


def evaluate_calendar(
    rows: list[dict[str, Any]],
    *,
    timezone_name: str,
    period_start: datetime,
    period_end: datetime,
) -> dict[str, Any]:
    """Evaluate T_sched and T_plan for an aware UTC or offset-aware period.

    Unresolved DST boundaries block only evaluation periods intersecting the
    boundary's uncertainty interval. The calendar definitions remain stored.
    """
    if period_start.tzinfo is None or period_start.utcoffset() is None:
        raise CalendarDefinitionError("PERIOD_TIMEZONE_REQUIRED", "Evaluation period start must include a timezone.")
    if period_end.tzinfo is None or period_end.utcoffset() is None:
        raise CalendarDefinitionError("PERIOD_TIMEZONE_REQUIRED", "Evaluation period end must include a timezone.")
    if period_start.microsecond % 1000 or period_end.microsecond % 1000:
        raise CalendarDefinitionError(
            "PRECISION_EXCEEDED",
            "Calendar evaluation period boundaries must use millisecond precision.",
        )
    query_start = period_start.astimezone(UTC)
    query_end = period_end.astimezone(UTC)
    if query_start >= query_end:
        raise CalendarDefinitionError("PERIOD_ORDER", "Evaluation period end must be after its start.")

    try:
        zone = ZoneInfo(timezone_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise CalendarDefinitionError("INVALID_IANA_TIMEZONE", "A valid IANA factory timezone is required.") from exc

    normalized = validate_calendar_rows(rows, timezone_name=timezone_name)
    local_start = query_start.astimezone(zone).date() - DAY
    local_end = query_end.astimezone(zone).date()
    days: list[date] = []
    current = local_start
    while current <= local_end:
        days.append(current)
        current += DAY

    base: list[tuple[datetime, datetime]] = []
    extras: list[tuple[datetime, datetime]] = []
    non_working: list[tuple[datetime, datetime]] = []
    planned_stops: list[tuple[datetime, datetime]] = []
    cancelled_start_dates: set[date] = set()
    warnings: list[dict[str, Any]] = []
    extra_working_windows: list[tuple[tuple[datetime, datetime], int, date]] = []
    affected = False

    for row in normalized:
        row_type = row.get("row_type")
        if row_type == "exception" and row.get("exception_kind") == "non_working" and not row.get("start_local_time"):
            exact_date = _as_date(row.get("date"))
            if exact_date:
                cancelled_start_dates.add(exact_date)

    for row_index, row in enumerate(normalized):
        row_type = row.get("row_type")
        if row_type not in {"shift", "exception", "planned_stop"}:
            continue
        target = {
            "shift": base,
            "exception": extras if row.get("exception_kind") == "extra_working" else non_working,
            "planned_stop": planned_stops,
        }[row_type]
        for day in days:
            if not _row_date_matches(row, day) or not _row_valid_on(row, day):
                continue
            if row_type == "exception" and not row.get("start_local_time"):
                continue
            if row_type == "shift" and day in cancelled_start_dates:
                continue
            window, row_warnings, row_affected = _local_window(
                row,
                day,
                zone,
                query_start,
                query_end,
                row_index,
            )
            warnings.extend(row_warnings)
            affected = affected or row_affected
            if window is not None:
                target.append(window)
                if row_type == "exception" and row.get("exception_kind") == "extra_working":
                    extra_working_windows.append((window, row_index, day))

    for extra_window, row_index, day in extra_working_windows:
        if any(
            base_start <= extra_window[0] and extra_window[1] <= base_end
            for base_start, base_end in base
        ):
            warnings.append(
                {
                    "code": "EXTRA_WORKING_WITHIN_SHIFT",
                    "row_index": row_index,
                    "date": day.isoformat(),
                }
            )

    # A timed non_working exception removes its interval from both ordinary and
    # extra work. A full-day non_working exception was handled by canceling shifts
    # whose start date matches it, matching the accepted start-date rule.
    t_sched = _subtract(_merge(base + extras), _merge(non_working))
    t_sched = _clip(t_sched, query_start, query_end)
    t_plan = _subtract(t_sched, _clip(_merge(planned_stops), query_start, query_end))

    warnings.sort(
        key=lambda item: (
            item.get("date", ""),
            item.get("row_index", -1),
            item.get("field", ""),
            item.get("reason", ""),
            item.get("code", ""),
        )
    )
    unique_warnings: list[dict[str, Any]] = []
    seen_warnings: set[tuple[Any, ...]] = set()
    for warning in warnings:
        key = tuple(warning.items())
        if key not in seen_warnings:
            unique_warnings.append(warning)
            seen_warnings.add(key)

    if affected:
        sched_duration: int | None = None
        plan_duration: int | None = None
        sched_output: list[dict[str, str]] = []
        plan_output: list[dict[str, str]] = []
    else:
        sched_duration = _duration_ms(t_sched)
        plan_duration = _duration_ms(t_plan)
        sched_output = [
            {"start_utc": left.isoformat(), "end_utc": right.isoformat()}
            for left, right in t_sched
        ]
        plan_output = [
            {"start_utc": left.isoformat(), "end_utc": right.isoformat()}
            for left, right in t_plan
        ]

    return {
        "timezone": timezone_name,
        "period_start_utc": query_start.isoformat(),
        "period_end_utc": query_end.isoformat(),
        "available": not affected,
        "reason": None if not affected else "CALENDAR_DST_UNRESOLVED",
        "warnings": unique_warnings,
        "t_sched_milliseconds": sched_duration,
        "t_plan_milliseconds": plan_duration,
        "t_sched_intervals": sched_output,
        "t_plan_intervals": plan_output,
        "semantics": "T_sched = (weekly shifts ∪ extra_working) − non_working; T_plan = T_sched − union(planned_stop).",
    }
