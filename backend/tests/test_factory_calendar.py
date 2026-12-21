"""M1-D production-line calendar semantics and authenticated API tests."""
from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest
from conftest import bootstrap_admin, create_factory, csrf_headers, sign_in
from sqlalchemy import select

from app.domain.factory_calendar import (
    CalendarDefinitionError,
    evaluate_calendar,
    validate_calendar_rows,
)
from app.models import Asset


def _dt(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _shift(
    weekday: int,
    start: str,
    end: str,
    *,
    code: str = "DAY",
    valid_from: str | None = None,
    valid_to: str | None = None,
) -> dict:
    row = {
        "row_type": "shift",
        "shift_code": code,
        "weekday": weekday,
        "start_local_time": start,
        "end_local_time": end,
    }
    if valid_from:
        row["valid_from"] = valid_from
    if valid_to:
        row["valid_to"] = valid_to
    return row


def _evaluate(rows: list[dict], timezone_name: str, start: str, end: str) -> dict:
    return evaluate_calendar(
        rows,
        timezone_name=timezone_name,
        period_start=_dt(start),
        period_end=_dt(end),
    )


def test_evaluation_period_rejects_sub_millisecond_precision():
    with pytest.raises(CalendarDefinitionError) as error:
        _evaluate(
            [],
            "Europe/Istanbul",
            "2026-12-21T06:00:00.000001+00:00",
            "2026-12-21T14:00:00+00:00",
        )
    assert error.value.code == "PRECISION_EXCEEDED"


def test_overnight_shift_uses_start_date_and_actual_elapsed_time():
    result = _evaluate(
        [_shift(1, "21:00", "05:00")],
        "Europe/Istanbul",
        "2026-12-21T18:00:00+00:00",
        "2026-12-22T02:00:00+00:00",
    )
    assert result["available"] is True
    assert result["t_sched_milliseconds"] == 8 * 60 * 60 * 1000
    assert result["t_plan_milliseconds"] == 8 * 60 * 60 * 1000


def test_non_working_full_day_cancels_weekly_shift_starting_on_that_date():
    rows = [
        _shift(1, "20:00", "04:00"),
        {
            "row_type": "exception",
            "date": "2026-12-21",
            "exception_kind": "non_working",
        },
    ]
    result = _evaluate(
        rows,
        "Europe/Istanbul",
        "2026-12-21T17:00:00+00:00",
        "2026-12-22T01:00:00+00:00",
    )
    assert result["t_sched_milliseconds"] == 0
    assert result["t_plan_milliseconds"] == 0


def test_extra_working_unions_and_timed_non_working_subtracts():
    rows = [
        _shift(1, "09:00", "17:00"),
        {
            "row_type": "exception",
            "date": "2026-12-21",
            "exception_kind": "extra_working",
            "start_local_time": "16:00",
            "end_local_time": "20:00",
        },
        {
            "row_type": "exception",
            "date": "2026-12-21",
            "exception_kind": "non_working",
            "start_local_time": "11:00",
            "end_local_time": "12:00",
        },
        {
            "row_type": "planned_stop",
            "date": "2026-12-21",
            "start_local_time": "15:00",
            "end_local_time": "17:00",
        },
        {
            "row_type": "planned_stop",
            "date": "2026-12-21",
            "start_local_time": "16:00",
            "end_local_time": "18:00",
        },
    ]
    result = _evaluate(
        rows,
        "Europe/Istanbul",
        "2026-12-21T06:00:00+00:00",
        "2026-12-21T17:00:00+00:00",
    )
    assert result["t_sched_milliseconds"] == 10 * 60 * 60 * 1000
    assert result["t_plan_milliseconds"] == 7 * 60 * 60 * 1000


def test_overlapping_planned_stops_crossing_midnight_are_unioned_once():
    rows = [
        _shift(1, "20:00", "04:00"),
        {
            "row_type": "planned_stop",
            "date": "2026-12-21",
            "start_local_time": "23:00",
            "end_local_time": "01:00",
        },
        {
            "row_type": "planned_stop",
            "date": "2026-12-22",
            "start_local_time": "00:00",
            "end_local_time": "02:00",
        },
    ]
    result = _evaluate(
        rows,
        "Europe/Istanbul",
        "2026-12-21T17:00:00+00:00",
        "2026-12-22T01:00:00+00:00",
    )
    assert result["t_sched_milliseconds"] == 8 * 60 * 60 * 1000
    assert result["t_plan_milliseconds"] == 5 * 60 * 60 * 1000


def test_spring_forward_shift_duration_uses_elapsed_utc_time():
    result = _evaluate(
        [_shift(7, "01:00", "04:00")],
        "Europe/Berlin",
        "2026-03-29T00:00:00+00:00",
        "2026-03-29T02:00:00+00:00",
    )
    assert result["available"] is True
    assert result["t_sched_milliseconds"] == 2 * 60 * 60 * 1000


def test_fall_back_shift_duration_includes_repeated_hour():
    result = _evaluate(
        [_shift(7, "01:00", "04:00")],
        "Europe/Berlin",
        "2026-10-24T23:00:00+00:00",
        "2026-10-25T03:00:00+00:00",
    )
    assert result["available"] is True
    assert result["t_sched_milliseconds"] == 4 * 60 * 60 * 1000


def test_nonexistent_weekly_boundary_blocks_only_period_intersecting_gap_effect():
    rows = [_shift(7, "02:30", "04:00")]
    affected = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-03-29T01:15:00+00:00",
        "2026-03-29T01:45:00+00:00",
    )
    unaffected_before = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-03-29T00:00:00+00:00",
        "2026-03-29T00:30:00+00:00",
    )
    unaffected_after = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-03-29T02:30:00+00:00",
        "2026-03-29T03:00:00+00:00",
    )
    assert affected["available"] is False
    assert affected["reason"] == "CALENDAR_DST_UNRESOLVED"
    assert affected["warnings"][0]["reason"] == "nonexistent"
    assert unaffected_before["available"] is True
    assert unaffected_before["t_sched_milliseconds"] == 0
    assert unaffected_after["available"] is True
    assert unaffected_after["t_sched_milliseconds"] == 0


def test_ambiguous_weekly_boundary_blocks_only_uncertainty_window():
    rows = [_shift(7, "02:30", "04:00")]
    affected = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-10-25T00:45:00+00:00",
        "2026-10-25T01:00:00+00:00",
    )
    after_both_occurrences = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-10-25T02:00:00+00:00",
        "2026-10-25T03:00:00+00:00",
    )
    assert affected["available"] is False
    assert affected["warnings"][0]["reason"] == "ambiguous"
    assert after_both_occurrences["available"] is True
    assert after_both_occurrences["t_sched_milliseconds"] == 60 * 60 * 1000


def test_explicit_offset_resolves_ambiguous_exception_boundary():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-10-25",
            "exception_kind": "extra_working",
            "start_local_time": "02:30",
            "end_local_time": "04:00",
            "start_utc_offset": "+01:00",
            "end_utc_offset": "+01:00",
        }
    ]
    result = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-10-25T01:30:00+00:00",
        "2026-10-25T03:00:00+00:00",
    )
    assert result["available"] is True
    assert result["warnings"] == []
    assert result["t_sched_milliseconds"] == 90 * 60 * 1000


def test_explicit_offset_mismatch_for_unambiguous_local_time_is_rejected():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-01-05",
            "exception_kind": "extra_working",
            "start_local_time": "09:00",
            "end_local_time": "17:00",
            "start_utc_offset": "+02:00",
        }
    ]
    with pytest.raises(CalendarDefinitionError) as error:
        validate_calendar_rows(rows, timezone_name="Europe/Berlin")
    assert error.value.code == "INVALID_CALENDAR_UTC_OFFSET"


def test_offset_cannot_resolve_nonexistent_local_time():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-03-29",
            "exception_kind": "extra_working",
            "start_local_time": "02:30",
            "end_local_time": "04:00",
            "start_utc_offset": "+01:00",
        }
    ]
    result = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-03-29T01:15:00+00:00",
        "2026-03-29T01:45:00+00:00",
    )
    assert result["available"] is False
    assert result["reason"] == "CALENDAR_DST_UNRESOLVED"


def test_conflicting_exception_kinds_are_rejected():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-12-21",
            "exception_kind": "non_working",
            "start_local_time": "10:00",
            "end_local_time": "12:00",
        },
        {
            "row_type": "exception",
            "date": "2026-12-21",
            "exception_kind": "extra_working",
            "start_local_time": "11:00",
            "end_local_time": "13:00",
        },
    ]
    with pytest.raises(CalendarDefinitionError) as error:
        validate_calendar_rows(rows)
    assert error.value.code == "CALENDAR_CONFLICT"


def test_exact_duplicate_exception_is_idempotently_deduplicated():
    exception = {
        "row_type": "exception",
        "date": "2026-12-21",
        "exception_kind": "extra_working",
        "start_local_time": "10:00",
        "end_local_time": "12:00",
    }
    assert validate_calendar_rows([exception, dict(exception)]) == [exception]


def test_overlapping_same_kind_exceptions_with_different_offsets_conflict():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-10-25",
            "exception_kind": "extra_working",
            "start_local_time": "02:30",
            "end_local_time": "03:30",
            "start_utc_offset": "+02:00",
            "end_utc_offset": "+01:00",
        },
        {
            "row_type": "exception",
            "date": "2026-10-25",
            "exception_kind": "extra_working",
            "start_local_time": "02:30",
            "end_local_time": "03:30",
            "start_utc_offset": "+01:00",
            "end_utc_offset": "+01:00",
        },
    ]
    with pytest.raises(CalendarDefinitionError) as error:
        validate_calendar_rows(rows, timezone_name="Europe/Berlin")
    assert error.value.code == "CALENDAR_CONFLICT"


def test_overlapping_weekly_shifts_are_rejected_only_when_validity_ranges_overlap():
    left = _shift(1, "08:00", "12:00", code="A", valid_from="2026-01-01", valid_to="2026-06-30")
    right = _shift(1, "11:00", "13:00", code="B", valid_from="2026-06-01", valid_to="2026-12-31")
    with pytest.raises(CalendarDefinitionError) as error:
        validate_calendar_rows([left, right])
    assert error.value.code == "OVERLAP_RECORD"

    right["valid_from"] = "2026-07-01"
    assert len(validate_calendar_rows([left, right])) == 2


def test_full_day_non_working_allows_explicit_extra_working_dst_replacement():
    rows = [
        _shift(7, "02:30", "04:00"),
        {
            "row_type": "exception",
            "date": "2026-03-29",
            "exception_kind": "non_working",
        },
        {
            "row_type": "exception",
            "date": "2026-03-29",
            "exception_kind": "extra_working",
            "start_local_time": "03:00",
            "end_local_time": "04:00",
            "start_utc_offset": "+02:00",
            "end_utc_offset": "+02:00",
        },
    ]
    result = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-03-29T01:00:00+00:00",
        "2026-03-29T02:00:00+00:00",
    )
    assert result["available"] is True
    assert result["warnings"] == []
    assert result["t_sched_milliseconds"] == 60 * 60 * 1000


def test_full_day_non_working_replacement_requires_both_explicit_offsets():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-03-29",
            "exception_kind": "non_working",
        },
        {
            "row_type": "exception",
            "date": "2026-03-29",
            "exception_kind": "extra_working",
            "start_local_time": "03:00",
            "end_local_time": "04:00",
        },
    ]
    with pytest.raises(CalendarDefinitionError) as error:
        validate_calendar_rows(rows, timezone_name="Europe/Berlin")
    assert error.value.code == "CALENDAR_CONFLICT"


def test_extra_working_fully_contained_in_weekly_shift_emits_non_blocking_warning():
    rows = [
        _shift(1, "09:00", "17:00"),
        {
            "row_type": "exception",
            "date": "2026-12-21",
            "exception_kind": "extra_working",
            "start_local_time": "10:00",
            "end_local_time": "12:00",
        },
    ]
    result = _evaluate(
        rows,
        "Europe/Istanbul",
        "2026-12-21T06:00:00+00:00",
        "2026-12-21T14:00:00+00:00",
    )
    assert result["available"] is True
    assert result["t_sched_milliseconds"] == 8 * 60 * 60 * 1000
    assert any(item["code"] == "EXTRA_WORKING_WITHIN_SHIFT" for item in result["warnings"])


def test_explicit_offset_can_select_first_occurrence_of_ambiguous_boundary():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-10-25",
            "exception_kind": "extra_working",
            "start_local_time": "02:30",
            "end_local_time": "04:00",
            "start_utc_offset": "+02:00",
            "end_utc_offset": "+01:00",
        }
    ]
    result = _evaluate(
        rows,
        "Europe/Berlin",
        "2026-10-25T00:30:00+00:00",
        "2026-10-25T03:00:00+00:00",
    )
    assert result["available"] is True
    assert result["t_sched_milliseconds"] == 150 * 60 * 1000


def test_explicit_offset_that_matches_neither_ambiguous_occurrence_is_rejected():
    rows = [
        {
            "row_type": "exception",
            "date": "2026-10-25",
            "exception_kind": "extra_working",
            "start_local_time": "02:30",
            "end_local_time": "04:00",
            "start_utc_offset": "+03:00",
        }
    ]
    with pytest.raises(CalendarDefinitionError) as error:
        validate_calendar_rows(rows, timezone_name="Europe/Berlin")
    assert error.value.code == "INVALID_CALENDAR_UTC_OFFSET"


def test_overnight_dated_stop_validates_end_offset_against_next_local_date():
    row = {
        "row_type": "planned_stop",
        "date": "2026-10-24",
        "start_local_time": "23:00",
        "end_local_time": "02:30",
        "start_utc_offset": "+02:00",
        "end_utc_offset": "+01:00",
    }
    assert validate_calendar_rows([row], timezone_name="Europe/Berlin") == [row]


def _factory_with_calendar_line(system, role: str = "Factory Manager") -> tuple[str, str, str]:
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    assigned = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": factory_id, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201, assigned.text
    system.client.cookies.clear()
    csrf = sign_in(system)
    applied = system.client.post(
        f"/api/v1/factories/{factory_id}/templates/packaging",
        headers=csrf_headers(csrf),
    )
    assert applied.status_code == 200, applied.text
    if role != "Factory Manager":
        changed = system.client.post(
            f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
            headers=csrf_headers(csrf),
            json={"factory_id": factory_id, "role": role},
        )
        assert changed.status_code == 201, changed.text
        system.client.cookies.clear()
        csrf = sign_in(system)
    with system.session_factory() as db:
        line = db.scalar(
            select(Asset).where(
                Asset.organization_id == system.organization_id,
                Asset.factory_id == factory_id,
                Asset.kind == "production_line",
                Asset.status == "active",
            )
        )
        assert line is not None
        line_id = line.id
    return factory_id, line_id, csrf


def test_manager_can_save_read_and_evaluate_calendar_with_etag(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system)
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"
    initial = system.client.get(url)
    assert initial.status_code == 200
    assert initial.headers["etag"] == '"0"'
    assert initial.json()["rows"] == []

    saved = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={
            "rows": [
                {
                    "row_type": "shift",
                    "shift_code": "DAY",
                    "weekday": 1,
                    "start_local_time": "09:00",
                    "end_local_time": "17:00",
                }
            ]
        },
    )
    assert saved.status_code == 200, saved.text
    assert saved.headers["etag"] == '"1"'
    assert saved.json()["revision"] == 1

    reloaded = system.client.get(url)
    assert reloaded.status_code == 200
    assert reloaded.json() == saved.json()

    evaluated = system.client.post(
        f"{url}/evaluate",
        headers=csrf_headers(csrf),
        json={
            "period_start": "2026-12-21T06:00:00+00:00",
            "period_end": "2026-12-21T14:00:00+00:00",
        },
    )
    assert evaluated.status_code == 200, evaluated.text
    assert evaluated.json()["available"] is True
    assert evaluated.json()["t_sched_milliseconds"] == 8 * 60 * 60 * 1000


def test_stale_calendar_write_is_rejected_without_overwriting(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system)
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"
    payload = {"rows": []}
    first = system.client.put(url, headers={**csrf_headers(csrf), "If-Match": '"0"'}, json=payload)
    assert first.status_code == 200
    stale = system.client.put(url, headers={**csrf_headers(csrf), "If-Match": '"0"'}, json=payload)
    assert stale.status_code == 412
    assert stale.json()["detail"]["code"] == "CALENDAR_REVISION_CONFLICT"
    assert system.client.get(url).headers["etag"] == '"1"'


def test_process_engineer_can_replace_calendar(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(
        system,
        role="Process Engineer / Analyst",
    )
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"
    response = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={"rows": []},
    )
    assert response.status_code == 200, response.text
    assert response.headers["etag"] == '"1"'


def test_calendar_put_requires_a_strong_if_match_precondition(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system)
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"

    missing = system.client.put(
        url,
        headers=csrf_headers(csrf),
        json={"rows": []},
    )
    assert missing.status_code == 428
    assert missing.json()["detail"]["code"] == "IF_MATCH_REQUIRED"

    weak = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": 'W/"0"'},
        json={"rows": []},
    )
    assert weak.status_code == 400
    assert weak.json()["detail"]["code"] == "INVALID_IF_MATCH"


def test_calendar_evaluation_rejects_sub_millisecond_period_boundaries(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system)
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar/evaluate"
    response = system.client.post(
        url,
        headers=csrf_headers(csrf),
        json={
            "period_start": "2026-12-21T06:00:00.000001+00:00",
            "period_end": "2026-12-21T14:00:00+00:00",
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "PRECISION_EXCEEDED"


def test_calendar_conflict_does_not_advance_revision(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system)
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"
    response = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={
            "rows": [
                {
                    "row_type": "exception",
                    "date": "2026-12-21",
                    "exception_kind": "non_working",
                    "start_local_time": "10:00",
                    "end_local_time": "12:00",
                },
                {
                    "row_type": "exception",
                    "date": "2026-12-21",
                    "exception_kind": "extra_working",
                    "start_local_time": "11:00",
                    "end_local_time": "13:00",
                },
            ]
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "CALENDAR_CONFLICT"
    assert system.client.get(url).headers["etag"] == '"0"'


def test_calendar_rejects_offset_not_valid_for_factory_local_time(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system)
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"
    response = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={
            "rows": [
                {
                    "row_type": "exception",
                    "date": "2026-12-21",
                    "exception_kind": "extra_working",
                    "start_local_time": "09:00",
                    "end_local_time": "17:00",
                    "start_utc_offset": "+02:00",
                }
            ]
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_CALENDAR_UTC_OFFSET"
    assert system.client.get(url).headers["etag"] == '"0"'


def test_viewer_can_read_calendar_but_cannot_replace_it(system):
    factory_id, line_id, csrf = _factory_with_calendar_line(system, role="Viewer")
    url = f"/api/v1/factories/{factory_id}/production-lines/{line_id}/calendar"
    assert system.client.get(url).status_code == 200
    evaluated = system.client.post(
        f"{url}/evaluate",
        headers=csrf_headers(csrf),
        json={
            "period_start": "2026-12-21T06:00:00+00:00",
            "period_end": "2026-12-21T14:00:00+00:00",
        },
    )
    assert evaluated.status_code == 200, evaluated.text
    assert evaluated.json()["available"] is True
    denied = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={"rows": []},
    )
    assert denied.status_code == 404


def test_calendar_rejects_nonexistent_line_in_another_factory(system):
    factory_id, _line_id, csrf = _factory_with_calendar_line(system)
    response = system.client.get(f"/api/v1/factories/{factory_id}/production-lines/{uuid4()}/calendar")
    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PRODUCTION_LINE_NOT_FOUND"
