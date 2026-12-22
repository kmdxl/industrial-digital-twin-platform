from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session, sessionmaker

from app.services.job_queue import JobLease


@dataclass(frozen=True, slots=True)
class JobContext:
    """Scope all handler access to lease IDs and fence domain writes in-transaction.

    Handlers must be idempotent. Before writing business rows, call
    lock_current_job_lease() using a Session from session_factory and keep
    that transaction open through the writes.
    """

    lease: JobLease
    session_factory: sessionmaker[Session]


JobHandler = Callable[[JobContext], dict[str, Any] | None]

# M2-C and M2-D register their task handlers here. Keeping this registry explicit
# means a queue row can never select an arbitrary import path or Python callable.
JOB_HANDLERS: dict[str, JobHandler] = {}
