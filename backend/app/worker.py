from __future__ import annotations

import logging
import os
import signal
import socket
import threading
from collections.abc import Mapping
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings
from app.database import build_engine, build_session_factory
from app.job_handlers import JOB_HANDLERS, JobContext, JobHandler
from app.services.job_queue import (
    JobLease,
    JobQueueError,
    claim_next_job,
    complete_job,
    fail_job,
    heartbeat_job,
)


def _heartbeat_loop(
    session_factory: sessionmaker[Session],
    lease: JobLease,
    *,
    lease_timeout_seconds: int,
    heartbeat_seconds: int,
    finished: threading.Event,
    lost: threading.Event,
    logger: logging.Logger,
) -> None:
    while not finished.wait(heartbeat_seconds):
        try:
            with session_factory() as db:
                with db.begin():
                    renewed = heartbeat_job(
                        db,
                        lease=lease,
                        lease_timeout_seconds=lease_timeout_seconds,
                    )
        except Exception as exc:
            logger.error(
                "Job heartbeat failed; job_id=%s exception_type=%s",
                lease.id,
                type(exc).__name__,
            )
            lost.set()
            return
        if not renewed:
            logger.warning("Job lease was lost; job_id=%s", lease.id)
            lost.set()
            return


def run_once(
    session_factory: sessionmaker[Session],
    *,
    worker_id: str,
    handlers: Mapping[str, JobHandler],
    lease_timeout_seconds: int = 60,
    heartbeat_seconds: int = 15,
    organization_id: str | None = None,
    factory_id: str | None = None,
    logger: logging.Logger | None = None,
) -> bool:
    """Claim and execute at most one registered task. Returns whether work was claimed."""
    log = logger or logging.getLogger("idtp.worker")
    if not 5 <= lease_timeout_seconds <= 3600:
        raise ValueError("lease_timeout_seconds must be between 5 and 3600.")
    if not 1 <= heartbeat_seconds <= 120 or heartbeat_seconds * 2 >= lease_timeout_seconds:
        raise ValueError("heartbeat_seconds must be positive and less than half the lease timeout.")
    if (organization_id is None) != (factory_id is None):
        raise ValueError("organization_id and factory_id must be provided together.")
    if not handlers:
        return False

    with session_factory() as db:
        with db.begin():
            lease = claim_next_job(
                db,
                worker_id=worker_id,
                lease_timeout_seconds=lease_timeout_seconds,
                allowed_task_types=tuple(handlers),
                organization_id=organization_id,
                factory_id=factory_id,
            )
    if lease is None:
        return False

    finished = threading.Event()
    lost = threading.Event()
    heartbeat = threading.Thread(
        target=_heartbeat_loop,
        kwargs={
            "session_factory": session_factory,
            "lease": lease,
            "lease_timeout_seconds": lease_timeout_seconds,
            "heartbeat_seconds": heartbeat_seconds,
            "finished": finished,
            "lost": lost,
            "logger": log,
        },
        name=f"job-heartbeat-{lease.id[:8]}",
        daemon=True,
    )
    heartbeat.start()

    try:
        context = JobContext(
            lease=lease,
            session_factory=session_factory,
            lease_timeout_seconds=lease_timeout_seconds,
        )
        result: dict[str, Any] | None = handlers[lease.task_type](context)
    except Exception as exc:
        finished.set()
        heartbeat.join()
        if not lost.is_set():
            with session_factory() as db:
                with db.begin():
                    fail_job(
                        db,
                        lease=lease,
                        error_code="HANDLER_ERROR",
                        lease_timeout_seconds=lease_timeout_seconds,
                    )
        log.error(
            "Job handler failed; job_id=%s task_type=%s exception_type=%s error_code=%s",
            lease.id,
            lease.task_type,
            type(exc).__name__,
            getattr(exc, "code", None),
        )
        return True

    finished.set()
    heartbeat.join()
    if lost.is_set():
        log.warning("Discarded completed output from a worker with a lost lease; job_id=%s", lease.id)
        return True

    try:
        with session_factory() as db:
            with db.begin():
                completed = complete_job(
                    db,
                    lease=lease,
                    result_json=result,
                    lease_timeout_seconds=lease_timeout_seconds,
                )
    except JobQueueError:
        with session_factory() as db:
            with db.begin():
                fail_job(
                    db,
                    lease=lease,
                    error_code="INVALID_HANDLER_RESULT",
                    retryable=False,
                    lease_timeout_seconds=lease_timeout_seconds,
                )
        log.error("Job handler returned an invalid result; job_id=%s", lease.id)
        return True

    if not completed:
        log.warning("Discarded output because the job lease was no longer current; job_id=%s", lease.id)
    return True


def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logger = logging.getLogger("idtp.worker")
    stop_event = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop_event.set())
    signal.signal(signal.SIGINT, lambda *_: stop_event.set())

    engine = build_engine(settings.database_url)
    session_factory = build_session_factory(engine)
    worker_id = f"{socket.gethostname()}:{os.getpid()}"[:128]
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        logger.info(
            "Worker process ready; PostgreSQL job queue polling enabled; registered_handlers=%s.",
            len(JOB_HANDLERS),
        )
        while not stop_event.is_set():
            try:
                worked = run_once(
                    session_factory,
                    worker_id=worker_id,
                    handlers=JOB_HANDLERS,
                    lease_timeout_seconds=settings.job_lease_seconds,
                    heartbeat_seconds=settings.job_heartbeat_seconds,
                    logger=logger,
                )
            except Exception as exc:
                logger.error("Worker iteration failed; exception_type=%s", type(exc).__name__)
                worked = False
            if not worked:
                stop_event.wait(settings.worker_poll_seconds)
    finally:
        engine.dispose()
        logger.info("Worker stopped cleanly.")


if __name__ == "__main__":
    main()
