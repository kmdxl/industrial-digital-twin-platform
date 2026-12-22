from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from sqlalchemy import select

from conftest import bootstrap_admin, create_factory, csrf_headers, insert_user, sign_in
from app.domain.product_parameters import (
    ProductParameterError,
    ideal_cycle_time_to_milliseconds,
    parse_factory_effective_time,
)
from app.models import (
    Asset,
    AuditEvent,
    Factory,
    Membership,
    User,
)


ASSET_TYPE_IDS = {
    "department": "831450d2-a648-5366-a578-2935321d8b78",
    "production_line": "df227e97-3b04-5c3b-b023-72b70e84d9f9",
    "station": "cbc8517f-87e5-540e-ab65-4c8399ae2261",
    "machine": "dbb1bb5d-c0a9-5a87-86a8-b9d21a33de0c",
}


def _manager_context(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    user = insert_user(
        system,
        org_id=system.organization_id,
        email=f"product-manager-{uuid4().hex[:8]}@example.test",
        name="Product Manager",
    )
    with system.session_factory() as db:
        stored = db.get(User, user.id)
        assert stored is not None
        stored.must_change_password = False
        db.add(
            Membership(
                organization_id=system.organization_id,
                user_id=user.id,
                factory_id=factory_id,
                scope_key=factory_id,
                role="Factory Manager",
            )
        )
        db.commit()
    system.client.cookies.clear()
    csrf = sign_in(
        system,
        email=user.email,
        password="Temporary-Password-2026",
    )
    return factory_id, csrf


def _create_machine(system, factory_id: str) -> str:
    ids = {kind: str(uuid4()) for kind in ("department", "production_line", "station", "machine")}
    with system.session_factory() as db:
        db.add_all(
            [
                Asset(
                    id=ids["department"],
                    organization_id=system.organization_id,
                    factory_id=factory_id,
                    parent_id=None,
                    asset_type_id=ASSET_TYPE_IDS["department"],
                    kind="department",
                    code="DEPT",
                    name="Department",
                ),
                Asset(
                    id=ids["production_line"],
                    organization_id=system.organization_id,
                    factory_id=factory_id,
                    parent_id=ids["department"],
                    asset_type_id=ASSET_TYPE_IDS["production_line"],
                    kind="production_line",
                    code="LINE-1",
                    name="Line 1",
                ),
                Asset(
                    id=ids["station"],
                    organization_id=system.organization_id,
                    factory_id=factory_id,
                    parent_id=ids["production_line"],
                    asset_type_id=ASSET_TYPE_IDS["station"],
                    kind="station",
                    code="ST-1",
                    name="Station 1",
                ),
                Asset(
                    id=ids["machine"],
                    organization_id=system.organization_id,
                    factory_id=factory_id,
                    parent_id=ids["station"],
                    asset_type_id=ASSET_TYPE_IDS["machine"],
                    kind="machine",
                    code="MC-1",
                    name="Machine 1",
                    sequence=1,
                ),
            ]
        )
        db.commit()
    return ids["machine"]


def test_cycle_time_conversion_is_exact_and_never_rounds():
    assert ideal_cycle_time_to_milliseconds("0.001", "s") == 1
    assert ideal_cycle_time_to_milliseconds("1.25", "s") == 1250
    assert ideal_cycle_time_to_milliseconds("500", "ms") == 500

    with pytest.raises(ProductParameterError) as error:
        ideal_cycle_time_to_milliseconds("0.0005", "s")
    assert error.value.code == "PRECISION_EXCEEDED"

    with pytest.raises(ProductParameterError) as error:
        ideal_cycle_time_to_milliseconds("0.00001", "min")
    assert error.value.code == "PRECISION_EXCEEDED"

    with pytest.raises(ProductParameterError) as error:
        ideal_cycle_time_to_milliseconds("0", "s")
    assert error.value.code == "INVALID_CYCLE_TIME"


def test_effective_dates_resolve_at_factory_midnight_and_dst_is_not_guessed():
    local_midnight = parse_factory_effective_time("2026-12-22", "Europe/Istanbul")
    assert local_midnight == datetime(2026, 12, 21, 21, 0, tzinfo=timezone.utc)

    with pytest.raises(ProductParameterError) as error:
        parse_factory_effective_time("2026-10-25T02:30:00", "Europe/Berlin")
    assert error.value.code == "AMBIGUOUS_LOCAL_TIME"

    with pytest.raises(ProductParameterError) as error:
        parse_factory_effective_time("2026-03-29T02:30:00", "Europe/Berlin")
    assert error.value.code == "NONEXISTENT_LOCAL_TIME"

    explicit = parse_factory_effective_time("2026-10-25T02:30:00+02:00", "Europe/Berlin")
    assert explicit == datetime(2026, 10, 25, 0, 30, tzinfo=timezone.utc)


def test_product_and_machine_parameter_api_enforces_scope_precision_and_periods(system):
    factory_id, csrf = _manager_context(system)
    machine_id = _create_machine(system, factory_id)
    headers = csrf_headers(csrf)

    created = system.client.post(
        f"/api/v1/factories/{factory_id}/products",
        headers=headers,
        json={"code": "SKU-001", "name": "Widget", "unit": "pcs"},
    )
    assert created.status_code == 201, created.text
    product = created.json()
    assert product["code"] == "SKU-001"
    assert product["unit"] == "pcs"

    duplicate = system.client.post(
        f"/api/v1/factories/{factory_id}/products",
        headers=headers,
        json={"code": "SKU-001", "name": "Duplicate", "unit": "pcs"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "PRODUCT_CODE_CONFLICT"

    parameter = system.client.post(
        f"/api/v1/factories/{factory_id}/machine-product-parameters",
        headers=headers,
        json={
            "machine_asset_id": machine_id,
            "product_id": product["id"],
            "ideal_cycle_time": "1.25",
            "cycle_time_unit": "s",
            "effective_from": "2026-12-22",
            "effective_to": "2026-12-23",
        },
    )
    assert parameter.status_code == 201, parameter.text
    saved = parameter.json()
    assert saved["ideal_cycle_time_ms"] == 1250
    assert saved["effective_from"] == "2026-12-21T21:00:00+00:00"
    assert saved["effective_to"] == "2026-12-22T21:00:00+00:00"

    adjacent = system.client.post(
        f"/api/v1/factories/{factory_id}/machine-product-parameters",
        headers=headers,
        json={
            "machine_asset_id": machine_id,
            "product_id": product["id"],
            "ideal_cycle_time": "0.001",
            "cycle_time_unit": "s",
            "effective_from": "2026-12-23",
            "effective_to": None,
        },
    )
    assert adjacent.status_code == 201, adjacent.text
    assert adjacent.json()["ideal_cycle_time_ms"] == 1

    overlap = system.client.post(
        f"/api/v1/factories/{factory_id}/machine-product-parameters",
        headers=headers,
        json={
            "machine_asset_id": machine_id,
            "product_id": product["id"],
            "ideal_cycle_time": "2",
            "cycle_time_unit": "s",
            "effective_from": "2026-12-22T12:00:00+03:00",
            "effective_to": "2026-12-24",
        },
    )
    assert overlap.status_code == 409
    assert overlap.json()["detail"]["code"] == "PARAMETER_PERIOD_OVERLAP"

    precision = system.client.post(
        f"/api/v1/factories/{factory_id}/machine-product-parameters",
        headers=headers,
        json={
            "machine_asset_id": machine_id,
            "product_id": product["id"],
            "ideal_cycle_time": "0.0005",
            "cycle_time_unit": "s",
            "effective_from": "2027-01-01",
        },
    )
    assert precision.status_code == 422
    assert precision.json()["detail"]["code"] == "PRECISION_EXCEEDED"

    products = system.client.get(f"/api/v1/factories/{factory_id}/products")
    assert products.status_code == 200
    assert products.json()["count"] == 1

    parameters = system.client.get(
        f"/api/v1/factories/{factory_id}/machine-product-parameters",
        params={"machine_asset_id": machine_id, "product_id": product["id"]},
    )
    assert parameters.status_code == 200
    assert parameters.json()["count"] == 2

    with system.session_factory() as db:
        events = db.scalars(
            select(AuditEvent).where(
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type.in_(
                    {"factory.product_created", "factory.machine_product_parameter_created"}
                ),
            )
        ).all()
        assert len(events) == 3
        assert {event.event_type for event in events} == {
            "factory.product_created",
            "factory.machine_product_parameter_created",
        }


def test_parameter_api_rejects_station_ids_and_factory_cross_scope(system):
    factory_id, csrf = _manager_context(system)
    machine_id = _create_machine(system, factory_id)
    product_response = system.client.post(
        f"/api/v1/factories/{factory_id}/products",
        headers=csrf_headers(csrf),
        json={"code": "SKU-002", "name": "Other Widget", "unit": "pcs"},
    )
    assert product_response.status_code == 201
    product_id = product_response.json()["id"]

    with system.session_factory() as db:
        from app.models import Asset
        station_id = db.scalar(select(Asset.id).where(Asset.factory_id == factory_id, Asset.kind == "station"))

    invalid = system.client.post(
        f"/api/v1/factories/{factory_id}/machine-product-parameters",
        headers=csrf_headers(csrf),
        json={
            "machine_asset_id": station_id,
            "product_id": product_id,
            "ideal_cycle_time": "1",
            "cycle_time_unit": "s",
            "effective_from": "2026-12-22",
        },
    )
    assert invalid.status_code == 404
    assert invalid.json()["detail"]["code"] == "MACHINE_NOT_FOUND"

    with system.session_factory() as db:
        other_factory = Factory(
            organization_id=system.organization_id,
            name="Other Factory",
            timezone="Europe/Istanbul",
            language="ar",
            unit_system="metric",
        )
        db.add(other_factory)
        db.commit()
        other_factory_id = other_factory.id
    wrong_factory = system.client.post(
        f"/api/v1/factories/{other_factory_id}/machine-product-parameters",
        headers=csrf_headers(csrf),
        json={
            "machine_asset_id": machine_id,
            "product_id": product_id,
            "ideal_cycle_time": "1",
            "cycle_time_unit": "s",
            "effective_from": "2026-12-22",
        },
    )
    assert wrong_factory.status_code == 404
    assert wrong_factory.json()["detail"]["code"] == "FACTORY_NOT_FOUND"


def test_data_entry_role_cannot_mutate_product_catalog(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    user = insert_user(
        system,
        org_id=system.organization_id,
        email="product-data-entry@example.test",
        name="Data Entry",
    )
    with system.session_factory() as db:
        stored = db.get(User, user.id)
        assert stored is not None
        stored.must_change_password = False
        db.add(
            Membership(
                organization_id=system.organization_id,
                user_id=user.id,
                factory_id=factory_id,
                scope_key=factory_id,
                role="Data Entry",
            )
        )
        db.commit()

    system.client.cookies.clear()
    csrf = sign_in(system, email=user.email, password="Temporary-Password-2026")
    denied = system.client.post(
        f"/api/v1/factories/{factory_id}/products",
        headers=csrf_headers(csrf),
        json={"code": "SKU-003", "name": "Denied", "unit": "pcs"},
    )
    assert denied.status_code == 404
