from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.services.job_queue import JobLease
from app.services.synthetic_generation import process_synthetic_generation_batch


@dataclass(frozen=True, slots=True)
class JobContext:
    """Scope handler access to lease IDs and fence domain writes in-transaction.

    Handlers must be idempotent. Before writing business rows, call
    lock_current_job_lease() using a Session from session_factory and keep
    that transaction open through the writes.
    """

    lease: JobLease
    session_factory: sessionmaker[Session]
    lease_timeout_seconds: int = 60


JobHandler = Callable[[JobContext], dict[str, Any] | None]


def _handle_synthetic_generation(context: JobContext) -> dict[str, Any]:
    return process_synthetic_generation_batch(
        context.lease,
        context.session_factory,
        lease_timeout_seconds=context.lease_timeout_seconds,
    )


# Explicit task allowlist. Handlers never come from arbitrary job payload imports.
JOB_HANDLERS: dict[str, JobHandler] = {
    "synthetic.generate": _handle_synthetic_generation,
}
