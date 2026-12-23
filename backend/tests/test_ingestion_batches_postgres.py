from __future__ import annotations

import os
from datetime import timedelta
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models import (
    DataSource,
    Factory,
    IngestionBatch,
    IngestionRowIssue,
    Organization,
    User,
    utc_now,
)

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL,
    reason="PostgreSQL ingestion lifecycle integration requires IDTP_POSTGRES_TEST_URL.",
)


def test_postgres_ingestion_batch_scope_state_machine_and_privileges() -> None:
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    organization_id = str(uuid4())
    factory_id = str(uuid4())
    user_id = str(uuid4())
    source_id = str(uuid4())
    batch_id = str(uuid4())
    issue_id = str(uuid4())
    now = utc_now()

    try:
        with Session(engine) as db:
            organization = Organization(
                id=organization_id,
                name="Ingestion Lifecycle Test",
                slug=f"ingestion-{uuid4().hex[:12]}",
            )
            factory = Factory(
                id=factory_id,
                organization_id=organization_id,
                name=f"Ingestion Factory {uuid4().hex[:8]}",
                timezone="Europe/Zurich",
                language="en",
                unit_system="metric",
                is_demo=False,
            )
            user = User(
                id=user_id,
                organization_id=organization_id,
                email=f"ingestion-{uuid4().hex[:10]}@example.test",
                full_name="Ingestion Lifecycle Test",
                password_hash="integration-placeholder-hash",
                must_change_password=False,
            )
            db.add(organization)
            db.flush()
            db.add_all([factory, user])
            db.flush()
            source = DataSource(
                id=source_id,
                organization_id=organization_id,
                factory_id=factory_id,
                uploaded_by_user_id=user_id,
                storage_key=uuid4().hex,
                sha256="a" * 64,
                size_bytes=1024,
                file_format="xlsx",
                uploaded_at=now,
            )
            db.add(source)
            db.flush()

            batch = IngestionBatch(
                id=batch_id,
                organization_id=organization_id,
                factory_id=factory_id,
                data_source_id=source_id,
                created_by_user_id=user_id,
                template_key="production_records",
                template_version="1.0.0",
                parser_version="xlsx-reader-1",
                validation_mode="accept_valid_rows",
                request_key=f"request-{uuid4().hex}",
                request_digest="b" * 64,
                created_at=now,
                updated_at=now,
            )
            db.add(batch)
            db.flush()
            issue = IngestionRowIssue(
                id=issue_id,
                organization_id=organization_id,
                factory_id=factory_id,
                ingestion_batch_id=batch_id,
                row_number=9,
                column_key="period_start",
                issue_code="INVALID_TIMESTAMP",
                severity="error",
                message_key="imports.errors.invalid_timestamp",
                created_at=now,
            )
            db.add(issue)
            db.commit()

        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            privileges = connection.execute(text("""
                SELECT
                    has_table_privilege('app_runtime', 'public.ingestion_batches', 'SELECT'),
                    has_table_privilege('app_runtime', 'public.ingestion_batches', 'INSERT'),
                    has_table_privilege('app_runtime', 'public.ingestion_batches', 'UPDATE'),
                    has_table_privilege('app_runtime', 'public.ingestion_batches', 'DELETE'),
                    has_table_privilege('app_runtime', 'public.ingestion_batches', 'TRUNCATE'),
                    has_table_privilege('app_runtime', 'public.ingestion_row_issues', 'SELECT'),
                    has_table_privilege('app_runtime', 'public.ingestion_row_issues', 'INSERT'),
                    has_table_privilege('app_runtime', 'public.ingestion_row_issues', 'UPDATE'),
                    has_table_privilege('app_runtime', 'public.ingestion_row_issues', 'DELETE'),
                    has_table_privilege('app_backup', 'public.ingestion_batches', 'SELECT'),
                    has_table_privilege('app_backup', 'public.ingestion_row_issues', 'SELECT'),
                    has_table_privilege('app_maintenance', 'public.ingestion_batches', 'SELECT')
            """)).one()
            assert tuple(privileges) == (
                True, True, False, False, False,
                True, True, False, False,
                True, True, False,
            )

            # Column-level UPDATE grants deliberately prevent edits to identity/configuration.
            assert connection.scalar(text(
                "SELECT has_column_privilege('app_runtime', 'public.ingestion_batches', 'data_source_id', 'UPDATE')"
            )) is False
            assert connection.scalar(text(
                "SELECT has_column_privilege('app_runtime', 'public.ingestion_batches', 'status', 'UPDATE')"
            )) is True

        with Session(engine) as db:
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch_id)
                .values(status="validating", started_at=now)
            )
            db.commit()
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch_id)
                .values(
                    status="ready_to_commit",
                    source_row_count=3,
                    accepted_row_count=3,
                    report_digest="c" * 64,
                    normalized_rows_digest="d" * 64,
                    validated_at=now + timedelta(seconds=1),
                )
            )
            db.commit()
            with pytest.raises(DBAPIError):
                db.execute(
                    update(IngestionBatch)
                    .where(IngestionBatch.id == batch_id)
                    .values(status="committed", terminal_at=now + timedelta(seconds=2))
                )
                db.commit()
            db.rollback()

            terminal = now + timedelta(seconds=3)
            db.execute(
                update(IngestionBatch)
                .where(IngestionBatch.id == batch_id)
                .values(status="cancelled", terminal_at=terminal)
            )
            db.commit()
            stored = db.scalar(select(IngestionBatch).where(IngestionBatch.id == batch_id))
            assert stored is not None
            assert stored.status == "cancelled"
            assert stored.terminal_at == terminal

            with pytest.raises(DBAPIError):
                db.execute(
                    update(IngestionBatch)
                    .where(IngestionBatch.id == batch_id)
                    .values(data_source_id=str(uuid4()))
                )
                db.commit()
            db.rollback()

            with pytest.raises(DBAPIError):
                db.execute(
                    update(IngestionRowIssue)
                    .where(IngestionRowIssue.id == issue_id)
                    .values(message_key="tampered.message")
                )
                db.commit()
            db.rollback()

            with pytest.raises(DBAPIError):
                db.delete(db.get(IngestionBatch, batch_id))
                db.commit()
            db.rollback()

        with Session(engine) as db:
            other_organization = Organization(
                id=str(uuid4()),
                name="Other Ingestion Org",
                slug=f"other-ingestion-{uuid4().hex[:10]}",
            )
            other_factory = Factory(
                id=str(uuid4()),
                organization_id=other_organization.id,
                name="Other Ingestion Factory",
                timezone="Europe/Zurich",
                language="en",
                unit_system="metric",
                is_demo=False,
            )
            db.add(other_organization)
            db.flush()
            other_user = User(
                id=str(uuid4()),
                organization_id=other_organization.id,
                email=f"other-ingestion-{uuid4().hex[:10]}@example.test",
                full_name="Other Ingestion User",
                password_hash="integration-placeholder-hash",
                must_change_password=False,
            )
            db.add_all([other_factory, other_user])
            db.flush()
            mismatched = IngestionBatch(
                organization_id=other_organization.id,
                factory_id=other_factory.id,
                data_source_id=source_id,
                created_by_user_id=other_user.id,
                template_key="production_records",
                template_version="1.0.0",
                parser_version="xlsx-reader-1",
                request_key=f"other-{uuid4().hex}",
                request_digest="e" * 64,
            )
            db.add(mismatched)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

    finally:
        engine.dispose()
