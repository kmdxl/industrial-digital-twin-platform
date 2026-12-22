from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Asset, Factory, MachineProductParameter, Organization, Product

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
MIGRATOR_URL = os.getenv("IDTP_MIGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL or not MIGRATOR_URL,
    reason="PostgreSQL integration requires IDTP_POSTGRES_TEST_URL and IDTP_MIGRATION_DATABASE_URL.",
)

ASSET_TYPE_IDS = {
    "department": "831450d2-a648-5366-a578-2935321d8b78",
    "production_line": "df227e97-3b04-5c3b-b023-72b70e84d9f9",
    "station": "cbc8517f-87e5-540e-ab65-4c8399ae2261",
    "machine": "dbb1bb5d-c0a9-5a87-86a8-b9d21a33de0c",
}


def _scope(engine):
    org_id = str(uuid4())
    factory_id = str(uuid4())
    machine_id = str(uuid4())
    product_id = str(uuid4())
    ids = {kind: str(uuid4()) for kind in ("department", "line", "station")}

    with Session(engine) as db:
        with db.begin():
            organization = Organization(id=org_id, name="Product Parameter PG", slug=f"product-pg-{uuid4().hex[:10]}")
            factory = Factory(
                id=factory_id,
                organization_id=org_id,
                name=f"Product Factory {uuid4().hex[:6]}",
                timezone="Europe/Istanbul",
                language="en",
                unit_system="metric",
            )
            db.add(organization)
            db.flush()
            db.add(factory)
            db.flush()
            db.add_all(
                [
                    Asset(
                        id=ids["department"],
                        organization_id=org_id,
                        factory_id=factory_id,
                        parent_id=None,
                        asset_type_id=ASSET_TYPE_IDS["department"],
                        kind="department",
                        code=f"D-{uuid4().hex[:6]}",
                        name="Department",
                    ),
                    Asset(
                        id=ids["line"],
                        organization_id=org_id,
                        factory_id=factory_id,
                        parent_id=ids["department"],
                        asset_type_id=ASSET_TYPE_IDS["production_line"],
                        kind="production_line",
                        code=f"L-{uuid4().hex[:6]}",
                        name="Line",
                    ),
                    Asset(
                        id=ids["station"],
                        organization_id=org_id,
                        factory_id=factory_id,
                        parent_id=ids["line"],
                        asset_type_id=ASSET_TYPE_IDS["station"],
                        kind="station",
                        code=f"S-{uuid4().hex[:6]}",
                        name="Station",
                    ),
                    Asset(
                        id=machine_id,
                        organization_id=org_id,
                        factory_id=factory_id,
                        parent_id=ids["station"],
                        asset_type_id=ASSET_TYPE_IDS["machine"],
                        kind="machine",
                        code=f"M-{uuid4().hex[:6]}",
                        name="Machine",
                        sequence=1,
                    ),
                ]
            )
            db.add(
                Product(
                    id=product_id,
                    organization_id=org_id,
                    factory_id=factory_id,
                    code="PG-SKU",
                    name="PostgreSQL test product",
                    unit="pcs",
                )
            )
    return org_id, factory_id, machine_id, product_id


def _parameter(org_id, factory_id, machine_id, product_id, start, end):
    return MachineProductParameter(
        organization_id=org_id,
        factory_id=factory_id,
        machine_asset_id=machine_id,
        product_id=product_id,
        ideal_cycle_time_ms=1250,
        effective_from=start,
        effective_to=end,
    )


def test_postgres_machine_product_parameter_trigger_enforces_scope_kind_and_half_open_overlap():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        org_id, factory_id, machine_id, product_id = _scope(engine)
        start = datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc)
        end = start + timedelta(days=1)

        with Session(engine) as db:
            with db.begin():
                db.add(_parameter(org_id, factory_id, machine_id, product_id, start, end))

        # Half-open ranges permit adjacency exactly at the existing exclusive end.
        with Session(engine) as db:
            with db.begin():
                db.add(_parameter(org_id, factory_id, machine_id, product_id, end, None))

        with Session(engine) as db:
            with pytest.raises(IntegrityError):
                with db.begin_nested():
                    db.add(
                        _parameter(
                            org_id,
                            factory_id,
                            machine_id,
                            product_id,
                            end - timedelta(hours=1),
                            end + timedelta(hours=2),
                        )
                    )
                    db.flush()
            db.rollback()

        with Session(engine) as db:
            assert db.scalar(
                select(MachineProductParameter.id).where(
                    MachineProductParameter.organization_id == org_id,
                    MachineProductParameter.factory_id == factory_id,
                )
            ) is not None
    finally:
        engine.dispose()


def test_postgres_machine_product_parameter_trigger_serializes_concurrent_overlaps():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True, pool_size=4, max_overflow=0)
    try:
        org_id, factory_id, machine_id, product_id = _scope(engine)
        start = datetime(2026, 12, 22, 0, 0, tzinfo=timezone.utc)
        barrier = Barrier(2)

        def insert_one(offset: int) -> str:
            with Session(engine) as db:
                try:
                    with db.begin():
                        barrier.wait(timeout=10)
                        db.add(
                            _parameter(
                                org_id,
                                factory_id,
                                machine_id,
                                product_id,
                                start + timedelta(minutes=offset),
                                start + timedelta(hours=2 + offset),
                            )
                        )
                        db.flush()
                        time.sleep(0.15)
                    return "inserted"
                except IntegrityError:
                    db.rollback()
                    return "overlap"

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(insert_one, (0, 1)))

        assert sorted(outcomes) == ["inserted", "overlap"]
        with Session(engine) as db:
            count = db.scalar(
                select(MachineProductParameter.id).where(
                    MachineProductParameter.machine_asset_id == machine_id,
                    MachineProductParameter.product_id == product_id,
                )
            )
            rows = db.scalars(
                select(MachineProductParameter).where(
                    MachineProductParameter.machine_asset_id == machine_id,
                    MachineProductParameter.product_id == product_id,
                )
            ).all()
            assert len(rows) == 1
            assert count is not None
    finally:
        engine.dispose()


def test_postgres_machine_product_parameter_rejects_non_machine_asset():
    assert RUNTIME_URL
    engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        org_id, factory_id, machine_id, product_id = _scope(engine)
        with Session(engine) as db:
            station = db.scalar(
                select(Asset).where(
                    Asset.factory_id == factory_id,
                    Asset.organization_id == org_id,
                    Asset.kind == "station",
                )
            )
            assert station is not None
            station_id = station.id
            db.commit()
            with pytest.raises(IntegrityError):
                with db.begin():
                    db.add(
                        _parameter(
                            org_id,
                            factory_id,
                            station_id,
                            product_id,
                            datetime(2026, 12, 22, tzinfo=timezone.utc),
                            None,
                        )
                    )
                    db.flush()
    finally:
        engine.dispose()
