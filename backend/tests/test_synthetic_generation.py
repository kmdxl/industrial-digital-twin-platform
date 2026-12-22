from __future__ import annotations

from datetime import datetime, timezone

from conftest import bootstrap_admin, create_factory, csrf_headers, sign_in
from sqlalchemy import func, select

from app.models import Asset, DowntimeEvent, ImportBatch, Job, MachineProductParameter, Product, ProductionRecord


def _factory_manager(system, *, is_demo: bool) -> tuple[str, str]:
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf, is_demo=is_demo)
    assigned = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": factory_id, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201, assigned.text
    system.client.cookies.clear()
    return factory_id, sign_in(system)


def _publish_packaging_model(system, factory_id: str, csrf: str) -> dict:
    applied = system.client.post(
        f"/api/v1/factories/{factory_id}/templates/packaging",
        headers=csrf_headers(csrf),
    )
    assert applied.status_code == 200, applied.text
    draft = applied.json()["draft"]
    published = system.client.post(
        f"/api/v1/factories/{factory_id}/model-versions",
        headers={**csrf_headers(csrf), "If-Match": f'"{draft["revision"]}"'},
    )
    assert published.status_code == 201, published.text
    return published.json()


def _add_product_and_parameters(system, factory_id: str, csrf: str) -> tuple[str, list[str]]:
    created = system.client.post(
        f"/api/v1/factories/{factory_id}/products",
        headers=csrf_headers(csrf),
        json={"code": "SYN-SKU-01", "name": "Synthetic test product", "unit": "pcs"},
    )
    assert created.status_code == 201, created.text
    product_id = created.json()["id"]

    with system.session_factory() as db:
        machines = db.scalars(
            select(Asset).where(
                Asset.factory_id == factory_id,
                Asset.organization_id == system.organization_id,
                Asset.kind == "machine",
                Asset.status == "active",
            )
        ).all()
        machine_ids = [machine.id for machine in machines]
    assert machine_ids, "The packaging model must supply at least one active machine."

    for machine_id in machine_ids:
        response = system.client.post(
            f"/api/v1/factories/{factory_id}/machine-product-parameters",
            headers=csrf_headers(csrf),
            json={
                "machine_asset_id": machine_id,
                "product_id": product_id,
                "ideal_cycle_time": "1.25",
                "cycle_time_unit": "s",
                "effective_from": "2026-11-01T00:00:00+00:00",
                "effective_to": None,
            },
        )
        assert response.status_code == 201, response.text
    return product_id, machine_ids


def test_demo_factory_synthetic_generation_is_queued_idempotently_and_scoped(system):
    factory_id, csrf = _factory_manager(system, is_demo=True)
    model_version = _publish_packaging_model(system, factory_id, csrf)
    _product_id, machine_ids = _add_product_and_parameters(system, factory_id, csrf)

    payload = {
        "profile": "frequent_downtime",
        "seed": 20261222,
        "period_start": "2026-12-01T00:00:00+00:00",
        "period_end": "2026-12-02T00:00:00+00:00",
        "slot_minutes": 60,
    }
    headers = {**csrf_headers(csrf), "Idempotency-Key": "demo-generation-request-001"}
    first = system.client.post(
        f"/api/v1/factories/{factory_id}/synthetic-generations",
        headers=headers,
        json=payload,
    )
    assert first.status_code == 202, first.text
    first_batch = first.json()
    assert first_batch["status"] == "queued"
    assert first_batch["source_kind"] == "synthetic"
    assert first_batch["batch_type"] == "synthetic_generation"
    assert first_batch["model_version_number"] == model_version["version_number"]
    assert first_batch["model_snapshot_digest"] == model_version["snapshot_digest"]
    assert first_batch["job"]["status"] == "queued"

    repeated = system.client.post(
        f"/api/v1/factories/{factory_id}/synthetic-generations",
        headers=headers,
        json=payload,
    )
    assert repeated.status_code == 202, repeated.text
    assert repeated.json()["id"] == first_batch["id"]

    changed_payload = {**payload, "profile": "steady"}
    conflict = system.client.post(
        f"/api/v1/factories/{factory_id}/synthetic-generations",
        headers=headers,
        json=changed_payload,
    )
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "IDEMPOTENCY_KEY_REUSED"

    status = system.client.get(
        f"/api/v1/factories/{factory_id}/synthetic-generations/{first_batch['id']}"
    )
    assert status.status_code == 200, status.text
    assert status.json()["status"] == "queued"

    with system.session_factory() as db:
        batch = db.get(ImportBatch, first_batch["id"])
        job = db.scalar(
            select(Job).where(
                Job.factory_id == factory_id,
                Job.task_type == "synthetic.generate",
                Job.unique_key == first_batch["id"],
            )
        )
        assert batch is not None and batch.status == "queued"
        assert job is not None and job.status == "queued"
        assert db.scalar(
            select(func.count(ProductionRecord.id)).where(ProductionRecord.factory_id == factory_id)
        ) == 0
        assert db.scalar(
            select(func.count(DowntimeEvent.id)).where(DowntimeEvent.factory_id == factory_id)
        ) == 0

    assert len(machine_ids) > 0


def test_non_demo_factory_rejects_synthetic_generation_before_model_lookup(system):
    factory_id, csrf = _factory_manager(system, is_demo=False)
    response = system.client.post(
        f"/api/v1/factories/{factory_id}/synthetic-generations",
        headers={**csrf_headers(csrf), "Idempotency-Key": "non-demo-generation-request"},
        json={
            "profile": "steady",
            "seed": 1,
            "period_start": "2026-12-01T00:00:00+00:00",
            "period_end": "2026-12-02T00:00:00+00:00",
            "slot_minutes": 60,
        },
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "SYNTHETIC_REQUIRES_DEMO_FACTORY"

    with system.session_factory() as db:
        assert db.scalar(
            select(func.count(ImportBatch.id)).where(ImportBatch.factory_id == factory_id)
        ) == 0
        assert db.scalar(
            select(func.count(Job.id)).where(Job.factory_id == factory_id)
        ) == 0


def test_synthetic_generation_rejects_naive_or_unbounded_time_ranges(system):
    factory_id, csrf = _factory_manager(system, is_demo=True)
    naive = system.client.post(
        f"/api/v1/factories/{factory_id}/synthetic-generations",
        headers=csrf_headers(csrf),
        json={
            "profile": "steady",
            "seed": 1,
            "period_start": "2026-12-01T00:00:00",
            "period_end": "2026-12-02T00:00:00",
            "slot_minutes": 60,
        },
    )
    assert naive.status_code == 422

    oversized = system.client.post(
        f"/api/v1/factories/{factory_id}/synthetic-generations",
        headers=csrf_headers(csrf),
        json={
            "profile": "steady",
            "seed": 1,
            "period_start": "2026-12-01T00:00:00+00:00",
            "period_end": "2027-01-02T00:00:00+00:00",
            "slot_minutes": 60,
        },
    )
    assert oversized.status_code == 422
    assert isinstance(datetime.now(timezone.utc), datetime)
