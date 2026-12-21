"""Pydantic contracts for production-line calendars."""
from __future__ import annotations

from datetime import date as Date, datetime, time
import re
from typing import Literal

import pydantic

CalendarRowType = Literal["shift", "exception", "planned_stop"]
ExceptionKind = Literal["non_working", "extra_working"]
_LOCAL_TIME_RE = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d$")
_OFFSET_RE = re.compile(r"^[+-](?:[01]\d|2[0-3]):[0-5]\d$")


class FactoryCalendarRowInput(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")

    row_type: CalendarRowType
    shift_code: str | None = pydantic.Field(default=None, min_length=1, max_length=40)
    weekday: pydantic.StrictInt | None = pydantic.Field(default=None, ge=1, le=7)
    date: Date | None = None
    start_local_time: str | None = None
    end_local_time: str | None = None
    exception_kind: ExceptionKind | None = None
    valid_from: Date | None = None
    valid_to: Date | None = None
    start_utc_offset: str | None = None
    end_utc_offset: str | None = None
    note: str | None = pydantic.Field(default=None, max_length=500)
    reason: str | None = pydantic.Field(default=None, max_length=500)

    @pydantic.field_validator("shift_code", "note", "reason")
    @classmethod
    def trim_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @pydantic.field_validator("start_local_time", "end_local_time")
    @classmethod
    def validate_local_time(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _LOCAL_TIME_RE.fullmatch(value):
            raise ValueError("Local times must use HH:MM.")
        time.fromisoformat(value)
        return value

    @pydantic.field_validator("start_utc_offset", "end_utc_offset")
    @classmethod
    def validate_utc_offset(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _OFFSET_RE.fullmatch(value) or value == "-00:00":
            raise ValueError("UTC offsets must use a known ±HH:MM value.")
        return value

    @pydantic.model_validator(mode="after")
    def validate_row_contract(self) -> "FactoryCalendarRowInput":
        if self.valid_from and self.valid_to and self.valid_from > self.valid_to:
            raise ValueError("valid_from must be on or before valid_to.")

        has_start = self.start_local_time is not None
        has_end = self.end_local_time is not None
        if has_start != has_end:
            raise ValueError("start_local_time and end_local_time must be supplied together.")

        if self.row_type == "shift":
            if self.shift_code is None or self.weekday is None or not has_start:
                raise ValueError("A shift requires shift_code, weekday, and both local-time boundaries.")
            if self.date is not None or self.exception_kind is not None:
                raise ValueError("A shift cannot contain date or exception_kind.")
            if self.start_utc_offset is not None or self.end_utc_offset is not None:
                raise ValueError("Weekly shift rows do not accept UTC offset fields.")
        elif self.row_type == "exception":
            if self.date is None or self.exception_kind is None:
                raise ValueError("An exception requires date and exception_kind.")
            if self.weekday is not None or self.shift_code is not None or self.valid_from or self.valid_to:
                raise ValueError("An exception cannot contain weekday, shift_code, or validity-range fields.")
            if self.exception_kind == "non_working" and not has_start and (
                self.start_utc_offset is not None or self.end_utc_offset is not None
            ):
                raise ValueError("A full-day non_working exception does not accept UTC offsets.")
            if self.exception_kind == "extra_working" and not has_start:
                raise ValueError("An extra_working exception requires both local-time boundaries.")
        else:
            if (self.date is None) == (self.weekday is None) or not has_start:
                raise ValueError(
                    "A planned_stop requires exactly one of date or weekday "
                    "and both local-time boundaries."
                )
            if self.shift_code is not None or self.exception_kind is not None:
                raise ValueError("A planned_stop cannot contain shift_code or exception_kind.")
        return self


class FactoryCalendarPut(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")
    rows: list[FactoryCalendarRowInput] = pydantic.Field(default_factory=list, max_length=1000)


class CalendarEvaluationInput(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")
    period_start: datetime
    period_end: datetime

    @pydantic.model_validator(mode="after")
    def validate_period(self) -> "CalendarEvaluationInput":
        if self.period_start.tzinfo is None or self.period_start.utcoffset() is None:
            raise ValueError("period_start must include an explicit timezone offset.")
        if self.period_end.tzinfo is None or self.period_end.utcoffset() is None:
            raise ValueError("period_end must include an explicit timezone offset.")
        if self.period_start >= self.period_end:
            raise ValueError("period_end must be after period_start.")
        return self
