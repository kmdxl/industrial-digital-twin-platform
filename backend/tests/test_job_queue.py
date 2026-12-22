from __future__ import annotations

from datetime import datetime
from uuid import uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.config import Settings
from app.models import Factory, Job, Organization, utc_now
from app.services.job_queue import (
    JobQueueDialectError,
    JobQueueError,
    cancel_queued_job,
    claim_next_job,
    enqueue_job,
)


def _create_factory(system) -> tuple[str, str]:
    with system.session_factory() as db:
        with db.begin():
            organization = Organization(
                name="Job Queue Test",
                slug=f"job-queue-{uuid4().hex[:12]}",
            )
            db.add(organization)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Queue Factory",
                timezone="UTC",
            )
            db.add(factory)
            db.flush()
            return organization.id, factory.id


def test_enqueue_is_scoped_and_idempotent_for_matching_definition(system):
    organization_id, factory_id = _create_factory(system)
    unique_key = f"generation:{uuid4()}"

    with system.session_factory() as db:
        with db.begin():
            first = enqueue_job(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                task_type="synthetic.generate",
                payload={"profile": "steady", "seed": 42},
                unique_key=unique_key,
            )
            second = enqueue_job(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                task_type="synthetic.generate",
                payload={"profile": "steady", "seed": 42},
                unique_key=unique_key,
            )
            assert first.id == second.id

    with system.session_factory() as db:
        job = db.scalar(select(Job).where(Job.id == first.id))
        assert job is not None
        assert job.status == "queued"
        assert job.attempts == 0
        assert job.organization_id == organization_id
        assert job.factory_id == factory_id


def test_enqueue_rejects_idempotency_key_reuse_with_different_definition(system):
    organization_id, factory_id = _create_factory(system)
    unique_key = f"validation:{uuid4()}"

    with system.session_factory() as db:
        with db.begin():
            enqueue_job(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                task_type="ingestion.validate",
                payload={"source_id": "opaque-source-id"},
                unique_key=unique_key,
            )
            with pytest.raises(JobQueueError, match="different job definition"):
                enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="ingestion.validate",
                    payload={"source_id": "different-source-id"},
                    unique_key=unique_key,
                )


@pytest.mark.parametrize(
    "task_type,payload,max_attempts",
    [
        ("unknown.execute", {}, 5),
        ("ingestion.validate", {"nested": {"file_path": "/tmp/customer.csv"}}, 5),
        ("ingestion.validate", {"file": {"content": "untrusted bytes"}}, 5),
        ("ingestion.validate", {"source_id": "x" * 70000}, 5),
        ("ingestion.validate", {"source_id": "valid"}, 0),
        ("ingestion.validate", {"source_id": "valid"}, 11),
    ],
)
def test_enqueue_rejects_unsupported_or_unsafe_job_contracts(system, task_type, payload, max_attempts):
    organization_id, factory_id = _create_factory(system)

    with system.session_factory() as db:
        with db.begin():
            with pytest.raises(JobQueueError):
                enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type=task_type,
                    payload=payload,
                    max_attempts=max_attempts,
                )


def test_only_queued_jobs_can_be_cancelled(system):
    organization_id, factory_id = _create_factory(system)

    with system.session_factory() as db:
        with db.begin():
            queued = enqueue_job(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                task_type="ingestion.validate",
                payload={"source_id": "queued-source"},
            )
            queued_id = queued.id

    with system.session_factory() as db:
        with db.begin():
            assert cancel_queued_job(
                db,
                job_id=queued_id,
                organization_id=organization_id,
                factory_id=factory_id,
            )

    with system.session_factory() as db:
        with db.begin():
            cancelled = db.get(Job, queued_id)
            assert cancelled is not None
            assert cancelled.status == "cancelled"
            assert cancelled.completed_at is not None
            assert not cancel_queued_job(
                db,
                job_id=queued_id,
                organization_id=organization_id,
                factory_id=factory_id,
            )

    with system.session_factory() as db:
        with db.begin():
            running = enqueue_job(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                task_type="ingestion.validate",
                payload={"source_id": "running-source"},
            )
            db.flush()
            db.execute(
                update(Job)
                .where(Job.id == running.id)
                .values(
                    status="running",
                    attempts=1,
                    locked_by="test-worker",
                    locked_at=utc_now(),
                    heartbeat_at=utc_now(),
                    lease_token="test-lease-token",
                )
            )
            running_id = running.id

    with system.session_factory() as db:
        with db.begin():
            assert not cancel_queued_job(
                db,
                job_id=running_id,
                organization_id=organization_id,
                factory_id=factory_id,
            )


def test_database_rejects_unregistered_tasks_and_inconsistent_lease_state(system):
    organization_id, factory_id = _create_factory(system)
    now = utc_now()

    with system.session_factory() as db:
        with db.begin():
            with pytest.raises(IntegrityError):
                with db.begin_nested():
                    db.add(
                        Job(
                            organization_id=organization_id,
                            factory_id=factory_id,
                            task_type="arbitrary.python.call",
                            payload={},
                            status="queued",
                            attempts=0,
                            max_attempts=5,
                            run_after=now,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    db.flush()

            with pytest.raises(IntegrityError):
                with db.begin_nested():
                    db.add(
                        Job(
                            organization_id=organization_id,
                            factory_id=factory_id,
                            task_type="synthetic.generate",
                            payload={},
                            status="running",
                            attempts=1,
                            max_attempts=5,
                            run_after=now,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    db.flush()


def test_enqueue_rejects_naive_scheduled_timestamp(system):
    organization_id, factory_id = _create_factory(system)

    with system.session_factory() as db:
        with db.begin():
            with pytest.raises(JobQueueError, match="timezone-aware"):
                enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="ingestion.validate",
                    payload={"source_id": "source-1"},
                    run_after=datetime(2026, 12, 22, 12, 0, 0),
                )


def test_enqueue_rejects_excessive_payload_nesting(system):
    organization_id, factory_id = _create_factory(system)
    nested = {}
    current = nested
    for _ in range(25):
        child = {}
        current["child"] = child
        current = child

    with system.session_factory() as db:
        with db.begin():
            with pytest.raises(JobQueueError, match="nesting depth"):
                enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="ingestion.validate",
                    payload=nested,
                )


def test_claim_requires_postgresql(system):
    with system.session_factory() as db:
        with db.begin():
            with pytest.raises(JobQueueDialectError, match="require PostgreSQL"):
                claim_next_job(db, worker_id="sqlite-test-worker")


def test_worker_lease_settings_require_heartbeat_margin():
    with pytest.raises(ValueError, match="less than half"):
        Settings(job_lease_seconds=30, job_heartbeat_seconds=15)

    settings = Settings(job_lease_seconds=60, job_heartbeat_seconds=15)
    assert settings.worker_poll_seconds == 2.0
