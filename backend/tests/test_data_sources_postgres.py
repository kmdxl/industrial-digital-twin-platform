from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.models import DataSource, Factory, Organization, User, utc_now

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL,
    reason="PostgreSQL integration requires IDTP_POSTGRES_TEST_URL.",
)


def test_data_source_metadata_scope_and_database_privileges() -> None:
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    organization_id = str(uuid4())
    factory_id = str(uuid4())
    user_id = str(uuid4())
    source_id = str(uuid4())
    storage_key = uuid4().hex

    try:
        with Session(engine) as db:
            organization = Organization(
                id=organization_id,
                name="Data Source Metadata Test",
                slug=f"source-{uuid4().hex[:12]}",
            )
            factory = Factory(
                id=factory_id,
                organization_id=organization_id,
                name=f"Source Factory {uuid4().hex[:8]}",
                timezone="Europe/Istanbul",
                language="en",
                unit_system="metric",
                is_demo=True,
            )
            user = User(
                id=user_id,
                organization_id=organization_id,
                email=f"source-{uuid4().hex[:10]}@example.test",
                full_name="Source Metadata Test",
                password_hash="integration-placeholder-hash",
                must_change_password=False,
            )
            db.add(organization)
            db.flush()
            db.add(factory)
            db.add(user)
            db.commit()

            source = DataSource(
                id=source_id,
                organization_id=organization_id,
                factory_id=factory_id,
                uploaded_by_user_id=user_id,
                storage_key=storage_key,
                sha256="b" * 64,
                size_bytes=512,
                file_format="xlsx",
                uploaded_at=utc_now(),
            )
            db.add(source)
            db.commit()

        with engine.connect() as connection:
            privileges = connection.execute(
                text(
                    """
                    SELECT
                        has_table_privilege('app_runtime', 'public.data_sources', 'SELECT'),
                        has_table_privilege('app_runtime', 'public.data_sources', 'INSERT'),
                        has_table_privilege('app_runtime', 'public.data_sources', 'UPDATE'),
                        has_table_privilege('app_runtime', 'public.data_sources', 'DELETE'),
                        has_table_privilege('app_runtime', 'public.data_sources', 'TRUNCATE'),
                        has_table_privilege('app_backup', 'public.data_sources', 'SELECT'),
                        has_table_privilege('app_backup', 'public.data_sources', 'INSERT'),
                        has_table_privilege('app_maintenance', 'public.data_sources', 'SELECT')
                    """
                )
            ).one()
            assert tuple(privileges) == (True, True, False, False, False, True, False, False)

            with pytest.raises(DBAPIError):
                connection.execute(
                    text("UPDATE public.data_sources SET size_bytes = 513 WHERE id = :id"),
                    {"id": source_id},
                )
            connection.rollback()

            with pytest.raises(DBAPIError):
                connection.execute(
                    text("DELETE FROM public.data_sources WHERE id = :id"),
                    {"id": source_id},
                )
            connection.rollback()

        with Session(engine) as db:
            invalid = DataSource(
                id=str(uuid4()),
                organization_id=organization_id,
                factory_id=factory_id,
                uploaded_by_user_id=user_id,
                storage_key="g" * 32,
                sha256="c" * 64,
                size_bytes=1,
                file_format="csv",
                uploaded_at=utc_now(),
            )
            db.add(invalid)
            with pytest.raises(IntegrityError):
                db.commit()
            db.rollback()

    finally:
        engine.dispose()
