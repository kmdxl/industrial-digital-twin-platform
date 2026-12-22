from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select, text, update
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from app.job_handlers import JOB_HANDLERS
from app.models import (
    Asset,
    AssetType,
    DowntimeEvent,
    Factory,
    FactoryModelVersion,
    ImportBatch,
    Job,
    MachineProductParameter,
    Organization,
    Product,
    ProductionRecord,
    User,
    utc_now,
)
from app.services.factory_model_publication import snapshot_sha256
from app.services.synthetic_generation import (
    SyntheticGenerationServiceError,
    enqueue_synthetic_generation,
)
from app.worker import run_once

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
MIGRATOR_URL = os.getenv("IDTP_MIGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL or not MIGRATOR_URL,
    reason="PostgreSQL integration requires IDTP_POSTGRES_TEST_URL and IDTP_MIGRATION_DATABASE_URL.",
)

UTC = timezone.utc
PERIOD_START = datetime(2026, 12, 1, tzinfo=UTC)
PERIOD_END = PERIOD_START + timedelta(days=1)


def _asset(
    identifier: str,
    kind: str,
    code: str,
    parent_id: str | None,
) -> dict:
    return {
        "id": identifier,
        "kind": kind,
        "code": code,
        "name": code,
        "parent_id": parent_id,
        "status": "active",
        "attributes": {},
        "sequence": 1 if kind == "machine" else None,
        "parallel_policy": "shared_queue" if kind == "station" else None,
        "buffer_capacity": None,
        "is_line_entry": kind == "station",
    }


def _create_scope(engine, *, is_demo: bool) -> dict[str, str]:
    organization_id = str(uuid4())
    factory_id = str(uuid4())
    user_id = str(uuid4())
    department_id = str(uuid4())
    line_id = str(uuid4())
    station_id = str(uuid4())
    machine_id = str(uuid4())
    product_id = str(uuid4())

    with Session(engine) as db:
        with db.begin():
            asset_type_ids = {
                row.kind: row.id
                for row in db.scalars(select(AssetType)).all()
            }
            assert {"department", "production_line", "station", "machine"} <= set(asset_type_ids)

            organization = Organization(
                id=organization_id,
                name="Synthetic Provenance PG",
                slug=f"synthetic-pg-{uuid4().hex[:12]}",
            )
            db.add(organization)
            db.flush()

            factory = Factory(
                id=factory_id,
                organization_id=organization_id,
                name=f"Synthetic Factory {uuid4().hex[:8]}",
                timezone="Europe/Istanbul",
                language="en",
                unit_system="metric",
                is_demo=is_demo,
            )
            user = User(
                id=user_id,
                organization_id=organization_id,
                email=f"synthetic-{uuid4().hex[:10]}@example.test",
                full_name="Synthetic Generation Test",
                password_hash="postgres-integration-placeholder-hash",
                must_change_password=False,
            )
            db.add_all([factory, user])
            db.flush()

            assets = [
                Asset(
                    id=department_id,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    parent_id=None,
                    asset_type_id=asset_type_ids["department"],
                    kind="department",
                    code="DEP-01",
                    name="Department",
                ),
                Asset(
                    id=line_id,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    parent_id=department_id,
                    asset_type_id=asset_type_ids["production_line"],
                    kind="production_line",
                    code="LINE-01",
                    name="Production Line",
                ),
                Asset(
                    id=station_id,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    parent_id=line_id,
                    asset_type_id=asset_type_ids["station"],
                    kind="station",
                    code="ST-01",
                    name="Station",
                    is_line_entry=True,
                    parallel_policy="shared_queue",
                ),
                Asset(
                    id=machine_id,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    parent_id=station_id,
                    asset_type_id=asset_type_ids["machine"],
                    kind="machine",
                    code="MC-01",
                    name="Machine",
                    sequence=1,
                ),
            ]
            db.add_all(assets)
            product = Product(
                id=product_id,
                organization_id=organization_id,
                factory_id=factory_id,
                code="SKU-01",
                name="Synthetic test product",
                unit="pcs",
            )
            db.add(product)
            db.flush()

            start = PERIOD_START - timedelta(days=1)
            db.add(
                MachineProductParameter(
                    organization_id=organization_id,
                    factory_id=factory_id,
                    machine_asset_id=machine_id,
                    product_id=product_id,
                    ideal_cycle_time_ms=1_250,
                    effective_from=start,
                    effective_to=None,
                )
            )

            snapshot_assets = [
                _asset(department_id, "department", "DEP-01", None),
                _asset(line_id, "production_line", "LINE-01", department_id),
                _asset(station_id, "station", "ST-01", line_id),
                _asset(machine_id, "machine", "MC-01", station_id),
            ]
            snapshot = {
                "schema_version": 2,
                "factory_id": factory_id,
                "is_demo": is_demo,
                "assets": snapshot_assets,
                "flow_links": [],
            }
            db.add(
                FactoryModelVersion(
                    id=str(uuid4()),
                    organization_id=organization_id,
                    factory_id=factory_id,
                    version_number=1,
                    source_draft_revision=1,
                    snapshot_schema_version=2,
                    snapshot_digest=snapshot_sha256(snapshot),
                    snapshot=snapshot,
                    capability_report={"within_supported_topology": True, "warnings": []},
                    published_by_user_id=user_id,
                    published_at=utc_now(),
                )
            )

    return {
        "organization_id": organization_id,
        "factory_id": factory_id,
        "user_id": user_id,
        "machine_id": machine_id,
        "line_id": line_id,
        "product_id": product_id,
    }


def _enqueue(engine, scope: dict[str, str], *, request_key: str = "synthetic-pg-request-01") -> dict:
    with Session(engine) as db:
        return enqueue_synthetic_generation(
            db,
            organization_id=scope["organization_id"],
            factory_id=scope["factory_id"],
            profile="frequent_downtime",
            seed=20261222,
            period_start=PERIOD_START,
            period_end=PERIOD_END,
            slot_minutes=60,
            request_key=request_key,
            actor_user_id=scope["user_id"],
        )


def test_postgres_worker_persists_synthetic_measurements_under_fenced_lease_and_locks_demo_mode():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        scope = _create_scope(engine, is_demo=True)
        batch_response = _enqueue(engine, scope)
        assert batch_response["status"] == "queued"
        batch_id = batch_response["id"]
        with Session(engine) as db:
            queued_job = db.scalar(
                select(Job).where(
                    Job.organization_id == scope["organization_id"],
                    Job.factory_id == scope["factory_id"],
                    Job.task_type == "synthetic.generate",
                    Job.unique_key == batch_id,
                )
            )
            assert queued_job is not None
            assert queued_job.payload == {"batch_id": batch_id}
            assert db.get(ImportBatch, batch_id) is not None

        # A queued generation batch already fixes the source mode, even before
        # the worker has inserted measurements.
        with Session(engine) as db:
            with pytest.raises(DBAPIError):
                with db.begin():
                    db.execute(
                        update(Factory)
                        .where(Factory.id == scope["factory_id"])
                        .values(is_demo=False)
                    )

        claimed = run_once(
            lambda: Session(engine),
            worker_id=f"synthetic-pg-test:{uuid4().hex[:12]}",
            handlers=JOB_HANDLERS,
            lease_timeout_seconds=60,
            heartbeat_seconds=15,
            organization_id=scope["organization_id"],
            factory_id=scope["factory_id"],
        )
        assert claimed is True

        with Session(engine) as db:
            batch = db.get(ImportBatch, batch_id)
            assert batch is not None
            assert batch.status == "succeeded"
            assert batch.source_kind == "synthetic"
            assert len(batch.request_digest) == 64
            assert len(batch.configuration_digest or "") == 64
            assert len(batch.catalog_digest) == 64
            assert batch.model_snapshot_digest

            production = db.scalars(
                select(ProductionRecord).where(
                    ProductionRecord.organization_id == scope["organization_id"],
                    ProductionRecord.factory_id == scope["factory_id"],
                    ProductionRecord.import_batch_id == batch_id,
                )
            ).all()
            downtime = db.scalars(
                select(DowntimeEvent).where(
                    DowntimeEvent.organization_id == scope["organization_id"],
                    DowntimeEvent.factory_id == scope["factory_id"],
                    DowntimeEvent.import_batch_id == batch_id,
                )
            ).all()
            assert production
            assert len(production) == batch.production_record_count
            assert len(downtime) == batch.downtime_event_count
            assert all(item.source_kind == "synthetic" for item in production + downtime)
            assert all(item.received_at is not None for item in production + downtime)
            assert all(item.machine_asset_id == scope["machine_id"] for item in downtime)
            assert all(item.machine_asset_id == scope["machine_id"] for item in production)
            assert all(item.line_asset_id == scope["line_id"] for item in production)
            assert all(item.product_id == scope["product_id"] for item in production)

            job = db.scalar(
                select(Job).where(
                    Job.organization_id == scope["organization_id"],
                    Job.factory_id == scope["factory_id"],
                    Job.task_type == "synthetic.generate",
                    Job.unique_key == batch_id,
                )
            )
            assert job is not None and job.status == "succeeded"

        # Runtime cannot rewrite source lineage or mutate measurement rows.
        with Session(engine) as db:
            with pytest.raises(DBAPIError):
                with db.begin():
                    db.execute(
                        update(ImportBatch)
                        .where(ImportBatch.id == batch_id)
                        .values(profile="steady")
                    )
        with Session(engine) as db:
            with pytest.raises(DBAPIError):
                with db.begin():
                    db.execute(
                        update(ProductionRecord)
                        .where(ProductionRecord.import_batch_id == batch_id)
                        .values(source_kind="imported_historical")
                    )

        # A completed batch is closed to further measurement inserts even though
        # app_runtime retains INSERT for the worker's queued-batch transaction.
        with Session(engine) as db:
            with pytest.raises(IntegrityError) as error:
                with db.begin():
                    db.add(
                        ProductionRecord(
                            organization_id=scope["organization_id"],
                            factory_id=scope["factory_id"],
                            import_batch_id=batch_id,
                            source_kind="synthetic",
                            received_at=utc_now(),
                            line_asset_id=scope["line_id"],
                            machine_asset_id=scope["machine_id"],
                            product_id=scope["product_id"],
                            period_start=PERIOD_END + timedelta(hours=1),
                            period_end=PERIOD_END + timedelta(hours=2),
                            total_count=10,
                            good_count=9,
                            reject_count=1,
                            unit="pcs",
                        )
                    )
                    db.flush()
            assert "MEASUREMENT_BATCH_NOT_QUEUED" in str(error.value.orig)
    finally:
        engine.dispose()


def test_postgres_worker_refuses_to_generate_when_catalog_inputs_change_after_enqueue():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        scope = _create_scope(engine, is_demo=True)
        batch_response = _enqueue(engine, scope)
        batch_id = batch_response["id"]

        # New catalog data after enqueue changes the immutable execution inputs.
        with Session(engine) as db:
            with db.begin():
                db.add(
                    Product(
                        organization_id=scope["organization_id"],
                        factory_id=scope["factory_id"],
                        code="SKU-ADDED-AFTER-QUEUE",
                        name="Late catalog addition",
                        unit="pcs",
                    )
                )

        claimed = run_once(
            lambda: Session(engine),
            worker_id=f"synthetic-drift-test:{uuid4().hex[:12]}",
            handlers=JOB_HANDLERS,
            lease_timeout_seconds=60,
            heartbeat_seconds=15,
            organization_id=scope["organization_id"],
            factory_id=scope["factory_id"],
        )
        assert claimed is True

        with Session(engine) as db:
            batch = db.get(ImportBatch, batch_id)
            assert batch is not None
            assert batch.status == "failed"
            assert batch.last_error_code == "GENERATOR_INPUTS_CHANGED"
            assert db.scalar(
                select(ProductionRecord.id).where(
                    ProductionRecord.import_batch_id == batch_id
                )
            ) is None
            assert db.scalar(
                select(DowntimeEvent.id).where(
                    DowntimeEvent.import_batch_id == batch_id
                )
            ) is None
    finally:
        engine.dispose()


def test_postgres_rejects_synthetic_sources_in_real_factories_and_keeps_m0b_gate_closed():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        scope = _create_scope(engine, is_demo=False)

        with Session(engine) as db:
            with pytest.raises(SyntheticGenerationServiceError) as error:
                _enqueue_in_session(db, scope)
            assert error.value.code == "SYNTHETIC_REQUIRES_DEMO_FACTORY"
            db.rollback()

        historical_batch = ImportBatch(
            organization_id=scope["organization_id"],
            factory_id=scope["factory_id"],
            batch_type="historical_import",
            source_kind="imported_historical",
            status="queued",
            request_key="m0b-gate-closed",
            request_digest="1" * 64,
            profile="steady",
            seed=1,
            period_start=PERIOD_START,
            period_end=PERIOD_END,
            slot_minutes=60,
            model_version_number=1,
            model_snapshot_digest="2" * 64,
            catalog_digest="3" * 64,
            generator_name="future.import",
            generator_version="0.0.0",
            created_by_user_id=scope["user_id"],
        )
        with Session(engine) as db:
            with pytest.raises(IntegrityError) as error:
                with db.begin():
                    db.add(historical_batch)
                    db.flush()
            assert "M0B_GATE_CLOSED" in str(error.value.orig)
    finally:
        engine.dispose()


def _enqueue_in_session(db: Session, scope: dict[str, str]) -> None:
    from app.services.synthetic_generation import enqueue_synthetic_generation

    enqueue_synthetic_generation(
        db,
        organization_id=scope["organization_id"],
        factory_id=scope["factory_id"],
        profile="steady",
        seed=1,
        period_start=PERIOD_START,
        period_end=PERIOD_END,
        slot_minutes=60,
        request_key="non-demo-synthetic-request",
        actor_user_id=scope["user_id"],
    )


def test_postgres_downtime_reason_is_optional_and_category_participates_in_natural_key():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        scope = _create_scope(engine, is_demo=True)
        batch_id = _enqueue(engine, scope)["id"]
        event_start = PERIOD_END + timedelta(hours=1)
        event_end = event_start + timedelta(minutes=15)

        with Session(engine) as db:
            with db.begin():
                db.add_all(
                    [
                        DowntimeEvent(
                            organization_id=scope["organization_id"],
                            factory_id=scope["factory_id"],
                            import_batch_id=batch_id,
                            source_kind="synthetic",
                            received_at=utc_now(),
                            machine_asset_id=scope["machine_id"],
                            start_time=event_start,
                            end_time=event_end,
                            category="planned",
                            reason_code=None,
                            reason_text=None,
                        ),
                        DowntimeEvent(
                            organization_id=scope["organization_id"],
                            factory_id=scope["factory_id"],
                            import_batch_id=batch_id,
                            source_kind="synthetic",
                            received_at=utc_now(),
                            machine_asset_id=scope["machine_id"],
                            start_time=event_start,
                            end_time=event_end,
                            category="unplanned",
                            reason_code=None,
                            reason_text=None,
                        ),
                    ]
                )

        with Session(engine) as db:
            rows = db.scalars(
                select(DowntimeEvent).where(DowntimeEvent.import_batch_id == batch_id)
            ).all()
            assert {(row.category, row.reason_code, row.reason_text) for row in rows} == {
                ("planned", None, None),
                ("unplanned", None, None),
            }

        with Session(engine) as db:
            with pytest.raises(IntegrityError) as error:
                with db.begin():
                    db.add(
                        DowntimeEvent(
                            organization_id=scope["organization_id"],
                            factory_id=scope["factory_id"],
                            import_batch_id=batch_id,
                            source_kind="synthetic",
                            received_at=utc_now(),
                            machine_asset_id=scope["machine_id"],
                            start_time=event_start,
                            end_time=event_end,
                            category="planned",
                            reason_code=None,
                            reason_text=None,
                        )
                    )
                    db.flush()
            assert "uq_downtime_events_natural_period" in str(error.value.orig)
    finally:
        engine.dispose()


def test_postgres_rejects_seed_above_unsigned_64_bit_range():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        scope = _create_scope(engine, is_demo=True)
        with Session(engine) as db:
            with pytest.raises(IntegrityError) as error:
                with db.begin():
                    db.add(
                        ImportBatch(
                            organization_id=scope["organization_id"],
                            factory_id=scope["factory_id"],
                            batch_type="synthetic_generation",
                            source_kind="synthetic",
                            status="queued",
                            request_key=f"seed-overflow-{uuid4().hex[:12]}",
                            request_digest="1" * 64,
                            profile="steady",
                            seed=1 << 64,
                            period_start=PERIOD_START,
                            period_end=PERIOD_END,
                            slot_minutes=60,
                            model_version_number=1,
                            model_snapshot_digest="2" * 64,
                            catalog_digest="3" * 64,
                            generator_name="idtp.synthetic-data",
                            generator_version="1.0.0",
                            created_by_user_id=scope["user_id"],
                        )
                    )
                    db.flush()
            assert "ck_import_batches_seed_range" in str(error.value.orig)
    finally:
        engine.dispose()


def test_postgres_runtime_measurement_privileges_are_append_only_and_batch_updates_are_column_scoped():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            privileges = connection.execute(
                text(
                    "SELECT "
                    "has_table_privilege('app_runtime', 'production_records', 'SELECT'), "
                    "has_table_privilege('app_runtime', 'production_records', 'INSERT'), "
                    "has_table_privilege('app_runtime', 'production_records', 'UPDATE'), "
                    "has_table_privilege('app_runtime', 'production_records', 'DELETE'), "
                    "has_table_privilege('app_runtime', 'import_batches', 'INSERT'), "
                    "has_column_privilege('app_runtime', 'import_batches', 'status', 'UPDATE'), "
                    "has_column_privilege('app_runtime', 'import_batches', 'profile', 'UPDATE'), "
                    "has_table_privilege('app_backup', 'production_records', 'SELECT'), "
                    "has_table_privilege('app_backup', 'production_records', 'INSERT')"
                )
            ).one()
            assert privileges == (True, True, False, False, True, True, False, True, False)
    finally:
        engine.dispose()
