from __future__ import annotations

import importlib.util
from datetime import timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from conftest import bootstrap_admin, create_factory
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from app.models import (
    DataSource,
    IngestionBatch,
    IngestionRowIssue,
    utc_now,
)


def _create_source(
    system,
    *,
    factory_id: str,
    storage_key: str | None = None,
) -> DataSource:
    source = DataSource(
        organization_id=system.organization_id,
        factory_id=factory_id,
        uploaded_by_user_id=system.admin_id,
        storage_key=storage_key or uuid4().hex,
        sha256="a" * 64,
        size_bytes=256,
        file_format="csv",
        uploaded_at=utc_now(),
    )
    with system.session_factory() as db:
        db.add(source)
        db.commit()
        db.refresh(source)
    return source


def _create_batch(
    system,
    *,
    factory_id: str,
    source_id: str,
    request_key: str | None = None,
    validation_mode: str = "strict",
) -> IngestionBatch:
    batch = IngestionBatch(
        organization_id=system.organization_id,
        factory_id=factory_id,
        data_source_id=source_id,
        created_by_user_id=system.admin_id,
        template_key="production_records",
        template_version="1.0.0",
        parser_version="csv-reader-1",
        validation_mode=validation_mode,
        request_key=request_key or f"request-{uuid4().hex}",
        request_digest="b" * 64,
    )
    with system.session_factory() as db:
        db.add(batch)
        db.commit()
        db.refresh(batch)
    return batch


def _apply_migration_0014(system) -> None:
    migration_path = Path(__file__).parents[1] / "migrations" / "versions" / "0014_m2_ingestion_batch_lifecycle.py"
    spec = importlib.util.spec_from_file_location("idtp_migration_0014", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with system.engine.begin() as connection:
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            module.upgrade()


def test_ingestion_batch_and_row_issues_are_separate_from_measurement_batches(system) -> None:
    bootstrap_admin(system)
    token = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    ).json()["csrf_token"]
    factory_id = create_factory(system, token)
    source = _create_source(system, factory_id=factory_id)
    batch = _create_batch(
        system,
        factory_id=factory_id,
        source_id=source.id,
        validation_mode="accept_valid_rows",
    )
    issue = IngestionRowIssue(
        organization_id=system.organization_id,
        factory_id=factory_id,
        ingestion_batch_id=batch.id,
        row_number=17,
        column_key="period_start",
        issue_code="INVALID_TIMESTAMP",
        severity="error",
        message_key="imports.errors.invalid_timestamp",
    )

    with system.session_factory() as db:
        db.add(issue)
        db.commit()
        loaded = db.scalar(select(IngestionBatch).where(IngestionBatch.id == batch.id))
        assert loaded is not None
        assert loaded.status == "queued"
        assert loaded.validation_mode == "accept_valid_rows"
        assert loaded.coverage_declarations_json == []
        assert loaded.header_mapping_json == {}
        assert loaded.template_config_json == {}
        assert not hasattr(loaded, "raw_filename")
        assert not hasattr(loaded, "filesystem_path")
        assert not hasattr(issue, "raw_value")
        assert not hasattr(issue, "row_payload")
        assert db.scalar(
            select(IngestionRowIssue).where(IngestionRowIssue.ingestion_batch_id == batch.id)
        ).message_key == "imports.errors.invalid_timestamp"


def test_ingestion_batch_enforces_composite_source_scope(system) -> None:
    bootstrap_admin(system)
    token = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    ).json()["csrf_token"]
    first_factory = create_factory(system, token, name="Factory One")
    second_factory = create_factory(system, token, name="Factory Two")
    source = _create_source(system, factory_id=first_factory)

    mismatched = IngestionBatch(
        organization_id=system.organization_id,
        factory_id=second_factory,
        data_source_id=source.id,
        created_by_user_id=system.admin_id,
        template_key="production_records",
        template_version="1.0.0",
        parser_version="csv-reader-1",
        request_key=f"scope-{uuid4().hex}",
        request_digest="c" * 64,
    )
    with system.session_factory() as db:
        db.add(mismatched)
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()


def test_ingestion_batch_state_machine_review_gate_and_terminal_timestamp(system) -> None:
    bootstrap_admin(system)
    token = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "admin@example.test",
            "password": "A-Strong-Admin-Pass-2026",
        },
    ).json()["csrf_token"]
    factory_id = create_factory(system, token)
    source = _create_source(system, factory_id=factory_id)
    batch = _create_batch(
        system,
        factory_id=factory_id,
        source_id=source.id,
        validation_mode="accept_valid_rows",
    )
    issue = IngestionRowIssue(
        organization_id=system.organization_id,
        factory_id=factory_id,
        ingestion_batch_id=batch.id,
        row_number=22,
        column_key="total_count",
        issue_code="INVALID_COUNT",
        severity="error",
        message_key="imports.errors.invalid_count",
    )
    with system.session_factory() as db:
        db.add(issue)
        db.commit()

    _apply_migration_0014(system)
    now = utc_now()
    with system.session_factory() as db:
        db.execute(
            update(IngestionBatch)
            .where(IngestionBatch.id == batch.id)
            .values(status="validating", started_at=now)
        )
        db.commit()
        db.execute(
            update(IngestionBatch)
            .where(IngestionBatch.id == batch.id)
            .values(
                status="review_pending",
                source_row_count=5,
                accepted_row_count=4,
                rejected_row_count=1,
                error_count=1,
                report_digest="d" * 64,
                normalized_rows_digest="e" * 64,
                validated_at=now,
            )
        )
        db.commit()

        with pytest.raises(IntegrityError):
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch.id)
                .values(status="ready_to_commit")
            )
            db.commit()
        db.rollback()

        db.execute(
            update(IngestionBatch)
            .where(IngestionBatch.id == batch.id)
            .values(
                status="ready_to_commit",
                reviewed_by_user_id=system.admin_id,
                reviewed_at=now + timedelta(seconds=1),
                review_reason="Reviewed rejected rows and accepted the valid subset.",
            )
        )
        db.commit()

        with pytest.raises(IntegrityError):
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch.id)
                .values(status="committed", terminal_at=now + timedelta(seconds=2))
            )
            db.commit()
        db.rollback()

        terminal = now + timedelta(seconds=3)
        db.execute(
            update(IngestionBatch)
            .where(IngestionBatch.id == batch.id)
            .values(status="cancelled", terminal_at=terminal)
        )
        db.commit()
        stored = db.get(IngestionBatch, batch.id)
        assert stored.status == "cancelled"
        assert stored.terminal_at is not None
        assert stored.terminal_at.replace(tzinfo=terminal.tzinfo) == terminal

        with pytest.raises(IntegrityError):
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch.id)
                .values(terminal_at=now + timedelta(minutes=1))
            )
            db.commit()
        db.rollback()

        with pytest.raises(IntegrityError):
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch.id)
                .values(status="validating")
            )
            db.commit()
        db.rollback()

        issue_id = db.scalar(
            select(IngestionRowIssue.id).where(IngestionRowIssue.ingestion_batch_id == batch.id)
        )
        assert issue_id is not None
        with pytest.raises(IntegrityError):
            db.delete(db.get(IngestionRowIssue, issue_id))
            db.commit()
        db.rollback()
