from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import json
import re
import secrets

from sqlalchemy import or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import JOB_TASK_TYPES, Job, utc_now


MAX_JOB_PAYLOAD_BYTES = 64 * 1024
MAX_JOB_ATTEMPTS = 10
MAX_RETRY_DELAY_SECONDS = 300
_ERROR_CODE = re.compile(r"^[A-Z0-9_]{1,80}$")
_FORBIDDEN_PAYLOAD_KEYS = {
    "path",
    "file_path",
    "filesystem_path",
    "absolute_path",
    "file_content",
    "content",
    "bytes",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "lease_token",
}


class JobQueueError(ValueError):
    """Raised when an enqueue or queue operation violates its contract."""


class JobQueueDialectError(RuntimeError):
    """Raised when a PostgreSQL-only queue operation is used on another database."""


class JobLeaseLostError(JobQueueError):
    """Raised when a handler attempts a write after its lease is no longer current."""


@dataclass(frozen=True, slots=True)
class JobLease:
    id: str
    organization_id: str
    factory_id: str
    task_type: str
    payload: dict[str, Any]
    attempts: int
    max_attempts: int
    lease_token: str
    locked_by: str


def _aware_utc(value: datetime | None) -> datetime:
    current = value or utc_now()
    if current.tzinfo is None or current.utcoffset() is None:
        raise JobQueueError("Queue timestamps must be timezone-aware.")
    return current


def _validate_json_object(value: Any, *, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise JobQueueError(f"{label} must be a JSON object.")

    def inspect(item: Any, depth: int = 0) -> None:
        if depth > 24:
            raise JobQueueError(f"{label} exceeds the maximum nesting depth.")
        if isinstance(item, dict):
            for key, child in item.items():
                if not isinstance(key, str):
                    raise JobQueueError(f"{label} object keys must be strings.")
                if key.casefold() in _FORBIDDEN_PAYLOAD_KEYS:
                    raise JobQueueError(f"{label} cannot contain file paths, file contents, or secrets.")
                inspect(child, depth + 1)
        elif isinstance(item, list):
            for child in item:
                inspect(child, depth + 1)

    inspect(value)
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    except (TypeError, ValueError, RecursionError) as exc:
        raise JobQueueError(f"{label} must contain JSON-compatible values.") from exc
    if len(encoded.encode("utf-8")) > MAX_JOB_PAYLOAD_BYTES:
        raise JobQueueError(f"{label} exceeds the {MAX_JOB_PAYLOAD_BYTES}-byte limit.")
    return deepcopy(value)


def _require_postgresql(db: Session) -> None:
    bind = db.get_bind()
    if bind.dialect.name != "postgresql":
        raise JobQueueDialectError("Job claiming and lease transitions require PostgreSQL.")


def _lease_is_current(job_id: str, lease_token: str, *, now: datetime, lease_timeout_seconds: int):
    if not 5 <= lease_timeout_seconds <= 3600:
        raise JobQueueError("Lease timeout must be between 5 and 3600 seconds.")
    return (
        (Job.id == job_id)
        & (Job.status == "running")
        & (Job.lease_token == lease_token)
        & (Job.heartbeat_at >= now - timedelta(seconds=lease_timeout_seconds))
    )


def enqueue_job(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    task_type: str,
    payload: dict[str, Any],
    max_attempts: int = 5,
    run_after: datetime | None = None,
    unique_key: str | None = None,
) -> Job:
    """Add a scoped job; callers own the surrounding transaction."""
    if task_type not in JOB_TASK_TYPES:
        raise JobQueueError("Unsupported job task type.")
    if not organization_id or not factory_id:
        raise JobQueueError("Both organization and factory scope are required.")
    if isinstance(max_attempts, bool) or not 1 <= max_attempts <= MAX_JOB_ATTEMPTS:
        raise JobQueueError(f"max_attempts must be between 1 and {MAX_JOB_ATTEMPTS}.")
    if unique_key is not None and (not unique_key or len(unique_key) > 128):
        raise JobQueueError("unique_key must contain between 1 and 128 characters.")

    created_at = utc_now()
    scheduled_at = _aware_utc(run_after) if run_after is not None else created_at
    safe_payload = _validate_json_object(payload, label="Job payload")

    if unique_key is not None:
        existing = db.scalar(
            select(Job).where(
                Job.organization_id == organization_id,
                Job.factory_id == factory_id,
                Job.task_type == task_type,
                Job.unique_key == unique_key,
            )
        )
        if existing is not None:
            if (
                existing.payload != safe_payload
                or existing.max_attempts != max_attempts
                or (run_after is not None and existing.run_after != scheduled_at)
            ):
                raise JobQueueError("unique_key already exists with a different job definition.")
            return existing

    job = Job(
        organization_id=organization_id,
        factory_id=factory_id,
        task_type=task_type,
        payload=safe_payload,
        status="queued",
        attempts=0,
        max_attempts=max_attempts,
        run_after=scheduled_at,
        unique_key=unique_key,
        created_at=created_at,
        updated_at=created_at,
    )
    try:
        if unique_key is None:
            db.add(job)
            db.flush()
            return job
        # The savepoint lets a concurrent duplicate lose the unique-key race
        # without invalidating the caller's surrounding transaction.
        with db.begin_nested():
            db.add(job)
            db.flush()
        return job
    except IntegrityError as exc:
        if unique_key is None:
            raise
        existing = db.scalar(
            select(Job).where(
                Job.organization_id == organization_id,
                Job.factory_id == factory_id,
                Job.task_type == task_type,
                Job.unique_key == unique_key,
            )
        )
        if existing is None:
            raise
        if (
            existing.payload != safe_payload
            or existing.max_attempts != max_attempts
            or (run_after is not None and existing.run_after != scheduled_at)
        ):
            raise JobQueueError("unique_key already exists with a different job definition.") from exc
        return existing


def cancel_queued_job(
    db: Session,
    *,
    job_id: str,
    organization_id: str,
    factory_id: str,
    now: datetime | None = None,
) -> bool:
    """Cancel a queued job only; active handlers are never falsely reported as stopped."""
    if not job_id or not organization_id or not factory_id:
        raise JobQueueError("Job and factory scope identifiers are required.")
    current = _aware_utc(now)
    result = db.execute(
        update(Job)
        .where(
            Job.id == job_id,
            Job.organization_id == organization_id,
            Job.factory_id == factory_id,
            Job.status == "queued",
        )
        .values(
            status="cancelled",
            locked_by=None,
            locked_at=None,
            heartbeat_at=None,
            lease_token=None,
            completed_at=current,
            updated_at=current,
        )
    )
    return result.rowcount == 1


def claim_next_job(
    db: Session,
    *,
    worker_id: str,
    lease_timeout_seconds: int = 60,
    allowed_task_types: tuple[str, ...] | None = None,
    organization_id: str | None = None,
    factory_id: str | None = None,
    now: datetime | None = None,
) -> JobLease | None:
    """Atomically claim one ready job using PostgreSQL SKIP LOCKED and a new fencing token."""
    _require_postgresql(db)
    current = _aware_utc(now)
    if not worker_id or len(worker_id) > 128:
        raise JobQueueError("worker_id must contain between 1 and 128 characters.")
    if not 5 <= lease_timeout_seconds <= 3600:
        raise JobQueueError("Lease timeout must be between 5 and 3600 seconds.")
    if (organization_id is None) != (factory_id is None):
        raise JobQueueError("Organization and factory claim scopes must be provided together.")
    if organization_id is not None and (not organization_id or not factory_id):
        raise JobQueueError("Claim scope identifiers must be non-empty.")

    if allowed_task_types is not None:
        if any(task_type not in JOB_TASK_TYPES for task_type in allowed_task_types):
            raise JobQueueError("The worker requested an unsupported task type.")
        if not allowed_task_types:
            return None

    expired_before = current - timedelta(seconds=lease_timeout_seconds)

    # Do not leave exhausted leases stuck in 'running' forever.
    exhausted_leases = update(Job).where(
        Job.status == "running",
        Job.heartbeat_at < expired_before,
        Job.attempts >= Job.max_attempts,
    )
    if organization_id is not None and factory_id is not None:
        exhausted_leases = exhausted_leases.where(
            Job.organization_id == organization_id,
            Job.factory_id == factory_id,
        )
    if allowed_task_types is not None:
        exhausted_leases = exhausted_leases.where(Job.task_type.in_(allowed_task_types))
    db.execute(
        exhausted_leases.values(
            status="failed",
            locked_by=None,
            locked_at=None,
            heartbeat_at=None,
            lease_token=None,
            last_error_code="LEASE_EXHAUSTED",
            completed_at=current,
            updated_at=current,
        )
    )

    eligible = or_(
        (Job.status == "queued") & (Job.run_after <= current),
        (Job.status == "running")
        & (Job.heartbeat_at < expired_before)
        & (Job.attempts < Job.max_attempts),
    )
    statement = select(Job).where(eligible)
    if allowed_task_types is not None:
        statement = statement.where(Job.task_type.in_(allowed_task_types))
    if organization_id is not None and factory_id is not None:
        statement = statement.where(
            Job.organization_id == organization_id,
            Job.factory_id == factory_id,
        )
    job = db.scalar(
        statement.order_by(Job.run_after.asc(), Job.created_at.asc(), Job.id.asc())
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if job is None:
        return None

    token = secrets.token_urlsafe(32)
    job.status = "running"
    job.attempts += 1
    job.locked_by = worker_id
    job.locked_at = current
    job.heartbeat_at = current
    job.lease_token = token
    job.updated_at = current
    if job.started_at is None:
        job.started_at = current
    db.flush()

    return JobLease(
        id=job.id,
        organization_id=job.organization_id,
        factory_id=job.factory_id,
        task_type=job.task_type,
        payload=deepcopy(job.payload),
        attempts=job.attempts,
        max_attempts=job.max_attempts,
        lease_token=token,
        locked_by=worker_id,
    )


def lock_current_job_lease(
    db: Session,
    *,
    lease: JobLease,
    lease_timeout_seconds: int = 60,
    now: datetime | None = None,
) -> Job:
    """Lock and verify the current lease inside the caller's business-write transaction.

    A handler must call this before writing domain rows and keep the transaction open
    through those writes. The row lock prevents a concurrent worker from taking over
    the lease until the handler's transaction commits or rolls back.
    """
    _require_postgresql(db)
    current = _aware_utc(now)
    job = db.scalar(
        select(Job)
        .where(
            _lease_is_current(
                lease.id,
                lease.lease_token,
                now=current,
                lease_timeout_seconds=lease_timeout_seconds,
            )
        )
        .with_for_update()
    )
    if job is None:
        raise JobLeaseLostError("The job lease is no longer current.")
    return job


def heartbeat_job(
    db: Session,
    *,
    lease: JobLease,
    lease_timeout_seconds: int = 60,
    now: datetime | None = None,
) -> bool:
    _require_postgresql(db)
    current = _aware_utc(now)
    result = db.execute(
        update(Job)
        .where(
            _lease_is_current(
                lease.id,
                lease.lease_token,
                now=current,
                lease_timeout_seconds=lease_timeout_seconds,
            )
        )
        .values(heartbeat_at=current, updated_at=current)
    )
    return result.rowcount == 1


def complete_job(
    db: Session,
    *,
    lease: JobLease,
    result_json: dict[str, Any] | None = None,
    lease_timeout_seconds: int = 60,
    now: datetime | None = None,
) -> bool:
    _require_postgresql(db)
    current = _aware_utc(now)
    safe_result = _validate_json_object({} if result_json is None else result_json, label="Job result")
    result = db.execute(
        update(Job)
        .where(
            _lease_is_current(
                lease.id,
                lease.lease_token,
                now=current,
                lease_timeout_seconds=lease_timeout_seconds,
            )
        )
        .values(
            status="succeeded",
            result_json=safe_result,
            locked_by=None,
            locked_at=None,
            heartbeat_at=None,
            lease_token=None,
            last_error_code=None,
            completed_at=current,
            updated_at=current,
        )
    )
    return result.rowcount == 1


def fail_job(
    db: Session,
    *,
    lease: JobLease,
    error_code: str = "HANDLER_ERROR",
    retryable: bool = True,
    lease_timeout_seconds: int = 60,
    now: datetime | None = None,
) -> bool:
    _require_postgresql(db)
    current = _aware_utc(now)
    if not _ERROR_CODE.fullmatch(error_code):
        raise JobQueueError("error_code must be a stable uppercase identifier.")

    job = db.scalar(
        select(Job)
        .where(
            _lease_is_current(
                lease.id,
                lease.lease_token,
                now=current,
                lease_timeout_seconds=lease_timeout_seconds,
            )
        )
        .with_for_update()
    )
    if job is None:
        return False

    retry = retryable and job.attempts < job.max_attempts
    retry_delay = min(MAX_RETRY_DELAY_SECONDS, 2 ** max(job.attempts - 1, 0))
    job.status = "queued" if retry else "failed"
    job.run_after = current + timedelta(seconds=retry_delay) if retry else job.run_after
    job.last_error_code = error_code
    job.locked_by = None
    job.locked_at = None
    job.heartbeat_at = None
    job.lease_token = None
    job.completed_at = None if retry else current
    job.updated_at = current
    db.flush()
    return True
