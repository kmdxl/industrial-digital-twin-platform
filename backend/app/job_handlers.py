from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.services.job_queue import JobLease


JobHandler = Callable[[JobLease], dict[str, Any] | None]

# M2-C and M2-D register their task handlers here. Keeping this registry explicit
# means a queue row can never select an arbitrary import path or Python callable.
JOB_HANDLERS: dict[str, JobHandler] = {}
