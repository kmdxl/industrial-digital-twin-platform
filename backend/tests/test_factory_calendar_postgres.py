from __future__ import annotations

import os
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.models import (
    Asset,
    AssetType,
    Factory,
    Organization,
    ProductionLineCalendar,
    ProductionLineCalendarRow,
)

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
BACKUP_PASSWORD = os.getenv("APP_BACKUP_PASSWORD")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL or not BACKUP_PASSWORD,
    reason="PostgreSQL calendar integration requires runtime and backup credentials.",
)


def test_calendar_schema_roles_and_factory_scope_constraints():
    assert RUNTIME_URL and BACKUP_PASSWORD
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    backup_url = make_url(RUNTIME_URL).set(
        username="app_backup",
        password=BACKUP_PASSWORD,
    )
    backup_engine = create_engine(backup_url, pool_pre_ping=True)
    try:
        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            privileges = connection.execute(
                text("""
                    SELECT
                        has_table_privilege('app_runtime', 'production_line_calendars', 'SELECT'),
                        has_table_privilege('app_runtime', 'production_line_calendars', 'INSERT'),
                        has_table_privilege('app_runtime', 'production_line_calendars', 'UPDATE'),
                        has_table_privilege('app_runtime', 'production_line_calendars', 'DELETE'),
                        has_table_privilege('app_backup', 'production_line_calendars', 'SELECT'),
                        has_table_privilege('app_backup', 'production_line_calendars', 'INSERT'),
                        has_table_privilege('app_runtime', 'production_line_calendar_rows', 'INSERT')
                """)
            ).one()
            assert privileges == (True, True, True, True, True, False, True)

        with Session(runtime_engine) as db:
            organization = Organization(
                name="Calendar Integration Organization",
                slug=f"calendar-{uuid4().hex[:12]}",
            )
            db.add(organization)
            db.flush()
            factory_a = Factory(
                organization_id=organization.id,
                name="Calendar Factory A",
                timezone="Europe/Berlin",
            )
            factory_b = Factory(
                organization_id=organization.id,
                name="Calendar Factory B",
                timezone="Europe/Berlin",
            )
            db.add_all([factory_a, factory_b])
            db.flush()
            department_type = db.scalar(
                select(AssetType).where(AssetType.kind == "department")
            )
            line_type = db.scalar(
                select(AssetType).where(AssetType.kind == "production_line")
            )
            department = Asset(
                organization_id=organization.id,
                factory_id=factory_a.id,
                asset_type_id=department_type.id,
                kind="department",
                code="CAL-DEP-A",
                name="Calendar Department A",
            )
            foreign_department = Asset(
                organization_id=organization.id,
                factory_id=factory_b.id,
                asset_type_id=department_type.id,
                kind="department",
                code="CAL-DEP-B",
                name="Calendar Department B",
            )
            db.add_all([department, foreign_department])
            db.flush()
            line = Asset(
                organization_id=organization.id,
                factory_id=factory_a.id,
                parent_id=department.id,
                asset_type_id=line_type.id,
                kind="production_line",
                code="CAL-LINE-A",
                name="Calendar Line A",
            )
            foreign_line = Asset(
                organization_id=organization.id,
                factory_id=factory_b.id,
                parent_id=foreign_department.id,
                asset_type_id=line_type.id,
                kind="production_line",
                code="CAL-LINE-B",
                name="Calendar Line B",
            )
            db.add_all([line, foreign_line])
            db.flush()

            calendar = ProductionLineCalendar(
                organization_id=organization.id,
                factory_id=factory_a.id,
                line_asset_id=line.id,
                revision=1,
            )
            db.add(calendar)
            db.flush()
            db.add(
                ProductionLineCalendarRow(
                    organization_id=organization.id,
                    factory_id=factory_a.id,
                    calendar_id=calendar.id,
                    position=0,
                    row_type="shift",
                    shift_code="DAY",
                    weekday=1,
                    start_local_time="09:00",
                    end_local_time="17:00",
                )
            )
            db.commit()
            calendar_id = calendar.id
            foreign_line_id = foreign_line.id
            factory_a_id = factory_a.id
            org_id = organization.id

        with Session(runtime_engine) as db:
            stored = db.scalar(
                select(ProductionLineCalendar).where(
                    ProductionLineCalendar.id == calendar_id
                )
            )
            assert stored is not None and stored.revision == 1

        # The composite line foreign key prevents a calendar in Factory A from
        # referring to a Production Line that belongs to Factory B.
        with pytest.raises(DBAPIError):
            with runtime_engine.begin() as connection:
                connection.execute(
                    text("""
                        INSERT INTO production_line_calendars
                            (id, organization_id, factory_id, line_asset_id, revision, updated_at)
                        VALUES
                            (:id, :org, :factory_a, :foreign_line, 1, CURRENT_TIMESTAMP)
                    """),
                    {
                        "id": str(uuid4()),
                        "org": org_id,
                        "factory_a": factory_a_id,
                        "foreign_line": foreign_line_id,
                    },
                )

        with backup_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_backup"
            assert connection.scalar(
                text("SELECT count(*) FROM production_line_calendars WHERE id = :id"),
                {"id": calendar_id},
            ) == 1
            with pytest.raises(DBAPIError):
                connection.execute(
                    text("""
                        INSERT INTO production_line_calendars
                            (id, organization_id, factory_id, line_asset_id, revision, updated_at)
                        SELECT id, organization_id, factory_id, line_asset_id, revision, updated_at
                        FROM production_line_calendars WHERE id = :id
                    """),
                    {"id": calendar_id},
                )
    finally:
        runtime_engine.dispose()
        backup_engine.dispose()
