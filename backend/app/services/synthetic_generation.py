"""Queueing and durable persistence for deterministic demo-factory synthetic measurements."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.domain.synthetic_data import (
    GENERATOR_NAME,
    GENERATOR_VERSION,
    MAX_PERIOD_DAYS,
    MAX_SEED,
    SyntheticDataError,
    SyntheticGenerationConfig,
    generate_synthetic_preview,
)
from app.models import (
    DowntimeEvent,
    Factory,
    FactoryModelVersion,
    ImportBatch,
    Job,
    MachineProductParameter,
    Product,
    ProductionRecord,
    utc_now,
)
from app.services.audit import record_event
from app.services.factory_model_publication import read_factory_model_version
from app.services.job_queue import JobLease, enqueue_job, lock_current_job_lease


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _catalog_digest(products: list[Product], parameters: list[MachineProductParameter]) -> str:
    payload = {
        "products": [
            {"id": item.id, "code": item.code, "unit": item.unit}
            for item in sorted(products, key=lambda row: (row.code, row.id))
        ],
        "parameters": [
            {
                "machine_asset_id": item.machine_asset_id,
                "product_id": item.product_id,
                "ideal_cycle_time_ms": item.ideal_cycle_time_ms,
                "effective_from": _utc_iso(item.effective_from),
                "effective_to": _utc_iso(item.effective_to) if item.effective_to is not None else None,
            }
            for item in sorted(
                parameters,
                key=lambda row: (
                    row.machine_asset_id,
                    row.product_id,
                    row.effective_from,
                    row.ideal_cycle_time_ms,
                ),
            )
        ],
    }
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class SyntheticGenerationServiceError(ValueError):
    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        super().__init__(message)


def _request_digest(
    *,
    profile: str,
    seed: int,
    period_start: datetime,
    period_end: datetime,
    slot_minutes: int,
    model_version_number: int,
    model_snapshot_digest: str,
    catalog_digest: str,
) -> str:
    payload = {
        "generator": GENERATOR_NAME,
        "generator_version": GENERATOR_VERSION,
        "profile": profile,
        "seed": seed,
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "slot_minutes": slot_minutes,
        "model_version_number": model_version_number,
        "model_snapshot_digest": model_snapshot_digest,
        "catalog_digest": catalog_digest,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _batch_output(batch: ImportBatch, job: Job | None) -> dict[str, Any]:
    queue_status = job.status if job is not None else None
    status = batch.status
    if status == "queued" and queue_status == "failed":
        status = "failed"
    return {
        "id": batch.id,
        "factory_id": batch.factory_id,
        "batch_type": batch.batch_type,
        "source_kind": batch.source_kind,
        "status": status,
        "profile": batch.profile,
        "seed": int(batch.seed),
        "period_start": batch.period_start.isoformat(),
        "period_end": batch.period_end.isoformat(),
        "slot_minutes": batch.slot_minutes,
        "model_version_number": batch.model_version_number,
        "model_snapshot_digest": batch.model_snapshot_digest,
        "catalog_digest": batch.catalog_digest,
        "configuration_digest": batch.configuration_digest,
        "production_record_count": batch.production_record_count,
        "measurement_gap_count": batch.measurement_gap_count,
        "downtime_event_count": batch.downtime_event_count,
        "last_error_code": batch.last_error_code or (job.last_error_code if job else None),
        "created_at": batch.created_at.isoformat(),
        "completed_at": batch.completed_at.isoformat() if batch.completed_at else None,
        "job": (
            {
                "id": job.id,
                "status": job.status,
                "attempts": job.attempts,
                "max_attempts": job.max_attempts,
                "last_error_code": job.last_error_code,
            }
            if job is not None
            else None
        ),
    }


def enqueue_synthetic_generation(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    profile: str,
    seed: int,
    period_start: datetime,
    period_end: datetime,
    slot_minutes: int,
    request_key: str,
    actor_user_id: str,
    source_ip: str | None = None,
) -> dict[str, Any]:
    """Create a demo-only batch and its queue job in the caller's single transaction."""
    request_key = request_key.strip() if isinstance(request_key, str) else ""
    if not request_key or len(request_key) > 128:
        raise SyntheticGenerationServiceError(
            "INVALID_IDEMPOTENCY_KEY", "Idempotency-Key must contain 1-128 characters."
        )
    if profile not in {"steady", "frequent_downtime", "high_waste", "bottleneck_station"}:
        raise SyntheticGenerationServiceError("UNKNOWN_PROFILE", "The requested synthetic profile is not supported.")
    if type(seed) is not int or not 0 <= seed <= MAX_SEED:
        raise SyntheticGenerationServiceError(
            "INVALID_SEED", "Seed must be an integer between 0 and 2^64-1."
        )
    if type(slot_minutes) is not int or not 5 <= slot_minutes <= 1440:
        raise SyntheticGenerationServiceError(
            "INVALID_SLOT_SIZE", "slot_minutes must be an integer between 5 and 1440."
        )
    if period_start.tzinfo is None or period_start.utcoffset() is None:
        raise SyntheticGenerationServiceError("NAIVE_TIMESTAMP", "period_start must include an explicit UTC offset.")
    if period_end.tzinfo is None or period_end.utcoffset() is None:
        raise SyntheticGenerationServiceError("NAIVE_TIMESTAMP", "period_end must include an explicit UTC offset.")
    if period_start.microsecond % 1000 or period_end.microsecond % 1000:
        raise SyntheticGenerationServiceError(
            "PRECISION_EXCEEDED", "Period timestamps support millisecond precision only."
        )
    period_start = period_start.astimezone(timezone.utc)
    period_end = period_end.astimezone(timezone.utc)
    if period_end <= period_start:
        raise SyntheticGenerationServiceError("INVALID_PERIOD", "period_end must be later than period_start.")
    if period_end - period_start > timedelta(days=MAX_PERIOD_DAYS):
        raise SyntheticGenerationServiceError(
            "PERIOD_TOO_LARGE",
            f"Synthetic generation is limited to {MAX_PERIOD_DAYS} days per batch.",
        )

    factory = db.scalar(
        select(Factory)
        .where(
            Factory.id == factory_id,
            Factory.organization_id == organization_id,
            Factory.status == "active",
        )
        .with_for_update()
    )
    if factory is None:
        raise SyntheticGenerationServiceError("FACTORY_NOT_FOUND", "Factory not found.", 404)
    if factory.is_demo is not True:
        raise SyntheticGenerationServiceError(
            "SYNTHETIC_REQUIRES_DEMO_FACTORY",
            "Synthetic generation is allowed only for a demo factory.",
            409,
        )

    model_version = db.scalar(
        select(FactoryModelVersion)
        .where(
            FactoryModelVersion.organization_id == organization_id,
            FactoryModelVersion.factory_id == factory_id,
        )
        .order_by(FactoryModelVersion.version_number.desc())
        .limit(1)
    )
    if model_version is None:
        raise SyntheticGenerationServiceError(
            "PUBLISHED_MODEL_REQUIRED",
            "Publish a valid factory model before generating synthetic measurements.",
            409,
        )
    try:
        version_data = read_factory_model_version(
            db,
            organization_id=organization_id,
            factory_id=factory_id,
            version_number=model_version.version_number,
            representation="current",
        )
    except Exception as exc:
        raise SyntheticGenerationServiceError(
            "MODEL_SNAPSHOT_INVALID",
            "The latest published model snapshot failed integrity validation.",
            409,
        ) from exc
    snapshot = version_data["snapshot"]
    if snapshot.get("is_demo") is not True:
        raise SyntheticGenerationServiceError(
            "SYNTHETIC_REQUIRES_DEMO_FACTORY",
            "The published model snapshot is not marked as a demo factory.",
            409,
        )

    catalog_products = db.scalars(
        select(Product)
        .where(
            Product.organization_id == organization_id,
            Product.factory_id == factory_id,
        )
        .order_by(Product.code, Product.id)
    ).all()
    catalog_parameters = db.scalars(
        select(MachineProductParameter)
        .where(
            MachineProductParameter.organization_id == organization_id,
            MachineProductParameter.factory_id == factory_id,
        )
        .order_by(
            MachineProductParameter.machine_asset_id,
            MachineProductParameter.product_id,
            MachineProductParameter.effective_from,
        )
    ).all()
    catalog_digest = _catalog_digest(catalog_products, catalog_parameters)
    digest = _request_digest(
        profile=profile,
        seed=seed,
        period_start=period_start,
        period_end=period_end,
        slot_minutes=slot_minutes,
        model_version_number=model_version.version_number,
        model_snapshot_digest=model_version.snapshot_digest,
        catalog_digest=catalog_digest,
    )
    prior = db.scalar(
        select(ImportBatch).where(
            ImportBatch.organization_id == organization_id,
            ImportBatch.factory_id == factory_id,
            ImportBatch.request_key == request_key,
        )
    )
    if prior is not None:
        if prior.request_digest != digest:
            raise SyntheticGenerationServiceError(
                "IDEMPOTENCY_KEY_REUSED",
                "The Idempotency-Key was already used for a different generation request.",
                409,
            )
        prior_job = db.scalar(
            select(Job).where(
                Job.organization_id == organization_id,
                Job.factory_id == factory_id,
                Job.task_type == "synthetic.generate",
                Job.unique_key == prior.id,
            )
        )
        return _batch_output(prior, prior_job)

    batch = ImportBatch(
        organization_id=organization_id,
        factory_id=factory_id,
        batch_type="synthetic_generation",
        source_kind="synthetic",
        status="queued",
        request_key=request_key,
        request_digest=digest,
        profile=profile,
        seed=Decimal(seed),
        period_start=period_start,
        period_end=period_end,
        slot_minutes=slot_minutes,
        model_version_number=model_version.version_number,
        model_snapshot_digest=model_version.snapshot_digest,
        catalog_digest=catalog_digest,
        generator_name=GENERATOR_NAME,
        generator_version=GENERATOR_VERSION,
        created_by_user_id=actor_user_id,
        created_at=utc_now(),
    )
    db.add(batch)
    db.flush()

    job = enqueue_job(
        db,
        organization_id=organization_id,
        factory_id=factory_id,
        task_type="synthetic.generate",
        payload={"batch_id": batch.id},
        max_attempts=3,
        unique_key=batch.id,
    )
    record_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        factory_id=factory_id,
        event_type="factory.synthetic_generation_queued",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "batch_id": batch.id,
            "job_id": job.id,
            "profile": profile,
            "request_digest": digest,
            "model_version_number": model_version.version_number,
            "model_snapshot_digest": model_version.snapshot_digest,
        },
    )
    db.commit()
    db.refresh(batch)
    return _batch_output(batch, job)


def get_synthetic_generation_batch(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    batch_id: str,
) -> dict[str, Any]:
    batch = db.scalar(
        select(ImportBatch).where(
            ImportBatch.id == batch_id,
            ImportBatch.organization_id == organization_id,
            ImportBatch.factory_id == factory_id,
            ImportBatch.batch_type == "synthetic_generation",
        )
    )
    if batch is None:
        raise SyntheticGenerationServiceError("BATCH_NOT_FOUND", "Synthetic generation batch not found.", 404)
    job = db.scalar(
        select(Job).where(
            Job.organization_id == organization_id,
            Job.factory_id == factory_id,
            Job.task_type == "synthetic.generate",
            Job.unique_key == batch.id,
        )
    )
    return _batch_output(batch, job)


def _fail_batch(
    db: Session,
    batch: ImportBatch,
    *,
    code: str,
) -> dict[str, Any]:
    batch.status = "failed"
    batch.last_error_code = code[:80]
    batch.completed_at = utc_now()
    record_event(
        db,
        organization_id=batch.organization_id,
        actor_user_id=batch.created_by_user_id,
        factory_id=batch.factory_id,
        event_type="factory.synthetic_generation_failed",
        outcome="failed",
        metadata={"batch_id": batch.id, "error_code": batch.last_error_code},
    )
    return {
        "batch_id": batch.id,
        "batch_status": "failed",
        "error_code": batch.last_error_code,
    }


def process_synthetic_generation_batch(
    lease: JobLease,
    session_factory: sessionmaker[Session],
    *,
    lease_timeout_seconds: int = 60,
) -> dict[str, Any]:
    """Generate and persist one batch atomically while holding the current fenced lease."""
    batch_id = lease.payload.get("batch_id")
    if not isinstance(batch_id, str) or not batch_id:
        raise SyntheticGenerationServiceError("INVALID_JOB_PAYLOAD", "A synthetic job requires an opaque batch_id.")

    with session_factory() as db:
        with db.begin():
            lock_current_job_lease(
                db,
                lease=lease,
                lease_timeout_seconds=lease_timeout_seconds,
            )
            batch = db.scalar(
                select(ImportBatch)
                .where(
                    ImportBatch.id == batch_id,
                    ImportBatch.organization_id == lease.organization_id,
                    ImportBatch.factory_id == lease.factory_id,
                    ImportBatch.batch_type == "synthetic_generation",
                )
                .with_for_update()
            )
            if batch is None:
                raise SyntheticGenerationServiceError(
                    "BATCH_NOT_FOUND", "The queued synthetic batch no longer exists.", 404
                )
            if batch.status == "succeeded":
                return {
                    "batch_id": batch.id,
                    "batch_status": "succeeded",
                    "production_record_count": batch.production_record_count,
                    "downtime_event_count": batch.downtime_event_count,
                }
            if batch.status != "queued":
                return {"batch_id": batch.id, "batch_status": batch.status}

            factory = db.scalar(
                select(Factory)
                .where(
                    Factory.id == lease.factory_id,
                    Factory.organization_id == lease.organization_id,
                    Factory.status == "active",
                )
                .with_for_update()
            )
            if factory is None or factory.is_demo is not True:
                return _fail_batch(db, batch, code="SYNTHETIC_REQUIRES_DEMO_FACTORY")

            try:
                version_data = read_factory_model_version(
                    db,
                    organization_id=lease.organization_id,
                    factory_id=lease.factory_id,
                    version_number=batch.model_version_number,
                    representation="current",
                )
            except Exception:
                return _fail_batch(db, batch, code="MODEL_SNAPSHOT_INVALID")
            snapshot = version_data["snapshot"]
            if (
                snapshot.get("is_demo") is not True
                or version_data.get("snapshot_digest") != batch.model_snapshot_digest
            ):
                return _fail_batch(db, batch, code="MODEL_SNAPSHOT_CHANGED")

            products = db.scalars(
                select(Product)
                .where(
                    Product.organization_id == lease.organization_id,
                    Product.factory_id == lease.factory_id,
                )
                .order_by(Product.code, Product.id)
            ).all()
            parameters = db.scalars(
                select(MachineProductParameter)
                .where(
                    MachineProductParameter.organization_id == lease.organization_id,
                    MachineProductParameter.factory_id == lease.factory_id,
                )
                .order_by(
                    MachineProductParameter.machine_asset_id,
                    MachineProductParameter.product_id,
                    MachineProductParameter.effective_from,
                )
            ).all()
            if _catalog_digest(products, parameters) != batch.catalog_digest:
                return _fail_batch(db, batch, code="GENERATOR_INPUTS_CHANGED")

            config = SyntheticGenerationConfig(
                profile=batch.profile,
                seed=int(batch.seed),
                period_start=batch.period_start,
                period_end=batch.period_end,
                slot_minutes=batch.slot_minutes,
            )
            try:
                preview = generate_synthetic_preview(
                    snapshot=snapshot,
                    products=[
                        {
                            "id": product.id,
                            "factory_id": product.factory_id,
                            "code": product.code,
                            "unit": product.unit,
                        }
                        for product in products
                    ],
                    parameters=[
                        {
                            "factory_id": parameter.factory_id,
                            "machine_asset_id": parameter.machine_asset_id,
                            "product_id": parameter.product_id,
                            "ideal_cycle_time_ms": parameter.ideal_cycle_time_ms,
                            "effective_from": parameter.effective_from,
                            "effective_to": parameter.effective_to,
                        }
                        for parameter in parameters
                    ],
                    config=config,
                )
            except SyntheticDataError as exc:
                return _fail_batch(db, batch, code=exc.code)

            assets_by_code = {
                (item["kind"], item["code"]): item
                for item in snapshot["assets"]
                if item["status"] == "active"
            }
            products_by_code = {product.code: product for product in products}
            received_at = utc_now()
            production_rows: list[ProductionRecord] = []
            for row in preview["production_records"]:
                machine = assets_by_code.get(("machine", row["machine_code"]))
                line = assets_by_code.get(("production_line", row["line_code"]))
                product = products_by_code.get(row["product_code"])
                if machine is None or line is None or product is None:
                    return _fail_batch(db, batch, code="GENERATED_REFERENCE_NOT_FOUND")
                production_rows.append(
                    ProductionRecord(
                        organization_id=lease.organization_id,
                        factory_id=lease.factory_id,
                        import_batch_id=batch.id,
                        source_kind="synthetic",
                        received_at=received_at,
                        line_asset_id=line["id"],
                        machine_asset_id=machine["id"],
                        product_id=product.id,
                        period_start=datetime.fromisoformat(row["period_start"]),
                        period_end=datetime.fromisoformat(row["period_end"]),
                        total_count=row["total_count"],
                        good_count=row["good_count"],
                        reject_count=row["reject_count"],
                        unit=row["unit"],
                    )
                )

            downtime_rows: list[DowntimeEvent] = []
            for row in preview["downtime_events"]:
                machine = assets_by_code.get(("machine", row["machine_code"]))
                if machine is None:
                    return _fail_batch(db, batch, code="GENERATED_REFERENCE_NOT_FOUND")
                downtime_rows.append(
                    DowntimeEvent(
                        organization_id=lease.organization_id,
                        factory_id=lease.factory_id,
                        import_batch_id=batch.id,
                        source_kind="synthetic",
                        received_at=received_at,
                        machine_asset_id=machine["id"],
                        start_time=datetime.fromisoformat(row["start_time"]),
                        end_time=datetime.fromisoformat(row["end_time"]),
                        category=row["category"],
                        reason_code=row["reason_code"],
                        reason_text=row["reason_text"],
                    )
                )

            try:
                with db.begin_nested():
                    db.add_all(production_rows)
                    db.add_all(downtime_rows)
                    db.flush()
            except IntegrityError:
                return _fail_batch(db, batch, code="MEASUREMENT_CONSTRAINT_CONFLICT")

            batch.status = "succeeded"
            batch.configuration_digest = preview["provenance"]["configuration_digest"]
            batch.production_record_count = len(production_rows)
            batch.measurement_gap_count = preview["summary"]["measurement_gaps"]
            batch.downtime_event_count = len(downtime_rows)
            batch.completed_at = received_at
            batch.last_error_code = None
            record_event(
                db,
                organization_id=lease.organization_id,
                actor_user_id=batch.created_by_user_id,
                factory_id=lease.factory_id,
                event_type="factory.synthetic_generation_completed",
                outcome="success",
                metadata={
                    "batch_id": batch.id,
                    "profile": batch.profile,
                    "configuration_digest": batch.configuration_digest,
                    "model_snapshot_digest": batch.model_snapshot_digest,
                    "production_record_count": batch.production_record_count,
                    "measurement_gap_count": batch.measurement_gap_count,
                    "downtime_event_count": batch.downtime_event_count,
                },
            )
            return {
                "batch_id": batch.id,
                "batch_status": "succeeded",
                "production_record_count": batch.production_record_count,
                "measurement_gap_count": batch.measurement_gap_count,
                "downtime_event_count": batch.downtime_event_count,
            }
