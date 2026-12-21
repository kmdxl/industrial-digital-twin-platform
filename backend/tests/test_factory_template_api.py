"""M1-A3 Packaging template API and transactional behavior tests."""
from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

from conftest import bootstrap_admin, create_factory, csrf_headers, sign_in
from sqlalchemy import select

from app.models import (
    Asset,
    AuditEvent,
    Factory,
    FactoryModelDraft,
    FactoryModelTemplateApplication,
    FlowLink,
)


def _factory_with_role(system, role: str = "Factory Manager") -> tuple[str, str]:
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    assigned = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": factory_id, "role": role},
    )
    assert assigned.status_code == 201, assigned.text
    system.client.cookies.clear()
    return factory_id, sign_in(system)


def _apply(system, factory_id: str, csrf: str):
    return system.client.post(
        f"/api/v1/factories/{factory_id}/templates/packaging",
        headers=csrf_headers(csrf),
    )


def test_packaging_template_creates_eight_station_sample_with_parallel_machines(system):
    factory_id, _csrf = _factory_with_role(system)
    response = _apply(system, factory_id, _csrf)
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["template"]["key"] == "packaging.line.standard"
    assert body["template"]["version"] == "1.1.0"
    assert body["template"]["is_sample_data"] is True
    assert body["template"]["label"]["en"] == "Packaging line sample"
    assert body["template"]["label"]["ar"] == "نموذج خط تعبئة وتغليف"
    assert body["application"]["idempotent_replay"] is False
    assert body["application"]["applied_revision"] == 1
    assert body["draft"]["revision"] == 1

    assets = body["draft"]["assets"]
    links = body["draft"]["flow_links"]
    stations = [item for item in assets if item["kind"] == "station"]
    machines = [item for item in assets if item["kind"] == "machine"]
    buffers = [item for item in assets if item["kind"] == "buffer"]
    parallel_stations = [item for item in stations if item["parallel_policy"] == "shared_queue"]

    assert len(stations) == 8
    assert len(machines) == 12
    assert len(buffers) == 7
    assert len(parallel_stations) == 4
    entry_nodes = [item for item in assets if item["is_line_entry"]]
    assert len(entry_nodes) == 1
    assert entry_nodes[0]["kind"] == "station"
    assert entry_nodes[0]["code"] == "PKG-ST-01"
    assert len(assets) == 29
    assert len(links) == 14
    assert all(item["parallel_policy"] == "shared_queue" for item in parallel_stations)
    assert {item["sequence"] for item in machines} == {1, 2}

    station_by_code = {item["code"]: item for item in stations}
    buffer_by_code = {item["code"]: item for item in buffers}
    link_pairs = {(item["source_asset_id"], item["target_asset_id"]) for item in links}
    for index in range(1, 8):
        before = station_by_code[f"PKG-ST-{index:02d}"]
        buffer = buffer_by_code[f"PKG-BUF-{index:02d}"]
        after = station_by_code[f"PKG-ST-{index + 1:02d}"]
        assert (before["id"], buffer["id"]) in link_pairs
        assert (buffer["id"], after["id"]) in link_pairs

    with system.session_factory() as db:
        factory = db.get(Factory, factory_id)
        assert factory is not None and factory.is_demo is True
        applications = db.scalars(
            select(FactoryModelTemplateApplication).where(
                FactoryModelTemplateApplication.factory_id == factory_id
            )
        ).all()
        assert len(applications) == 1
        assert applications[0].applied_revision == 1


def test_packaging_template_retry_is_idempotent_even_after_draft_edits(system):
    factory_id, csrf = _factory_with_role(system)
    first = _apply(system, factory_id, csrf)
    assert first.status_code == 200, first.text
    draft = first.json()["draft"]
    changed = deepcopy(draft)
    target = next(item for item in changed["assets"] if item["kind"] == "station")
    target["name"] = "User-customised preparation station"

    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"1"'},
        json={"assets": changed["assets"], "flow_links": changed["flow_links"]},
    )
    assert saved.status_code == 200, saved.text
    assert saved.json()["revision"] == 2

    retry = _apply(system, factory_id, csrf)
    assert retry.status_code == 200, retry.text
    body = retry.json()
    assert body["application"]["id"] == first.json()["application"]["id"]
    assert body["application"]["applied_revision"] == 1
    assert body["application"]["idempotent_replay"] is True
    assert body["draft"]["revision"] == 2
    current = next(item for item in body["draft"]["assets"] if item["kind"] == "station")
    assert current["name"] == "User-customised preparation station"


def test_packaging_template_refuses_to_overwrite_a_non_empty_draft(system):
    factory_id, csrf = _factory_with_role(system)
    department_id = str(uuid4())
    created = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={
            "assets": [
                {
                    "id": department_id,
                    "kind": "department",
                    "code": "USER-DEP",
                    "name": "User-authored department",
                }
            ],
            "flow_links": [],
        },
    )
    assert created.status_code == 200, created.text

    conflict = _apply(system, factory_id, csrf)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "TEMPLATE_REQUIRES_EMPTY_DRAFT"

    with system.session_factory() as db:
        factory = db.get(Factory, factory_id)
        assert factory is not None and factory.is_demo is False
        assert db.scalar(
            select(FactoryModelDraft.revision).where(FactoryModelDraft.factory_id == factory_id)
        ) == 1
        assert db.scalar(
            select(FactoryModelTemplateApplication.id).where(
                FactoryModelTemplateApplication.factory_id == factory_id
            )
        ) is None
        assert db.scalar(select(Asset.code).where(Asset.factory_id == factory_id)) == "USER-DEP"


def test_packaging_template_rolls_back_graph_demo_flag_and_revision_on_failure(system):
    factory_id, _csrf = _factory_with_role(system)
    with system.engine.begin() as connection:
        connection.exec_driver_sql("""
            CREATE TRIGGER fail_template_application_insert
            BEFORE INSERT ON factory_model_template_applications
            BEGIN
                SELECT RAISE(ABORT, 'injected template marker failure');
            END
        """)

    failed = _apply(system, factory_id, _csrf)
    assert failed.status_code == 409
    with system.engine.begin() as connection:
        connection.exec_driver_sql("DROP TRIGGER fail_template_application_insert")

    with system.session_factory() as db:
        factory = db.get(Factory, factory_id)
        assert factory is not None and factory.is_demo is False
        assert db.scalar(
            select(FactoryModelDraft.revision).where(FactoryModelDraft.factory_id == factory_id)
        ) == 0
        assert db.scalar(select(Asset.id).where(Asset.factory_id == factory_id)) is None
        assert db.scalar(select(FlowLink.id).where(FlowLink.factory_id == factory_id)) is None
        assert db.scalar(
            select(FactoryModelTemplateApplication.id).where(
                FactoryModelTemplateApplication.factory_id == factory_id
            )
        ) is None
        assert db.scalar(
            select(AuditEvent.id).where(
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "factory_model.template_applied",
            )
        ) is None


def test_data_entry_cannot_apply_packaging_template(system):
    factory_id, _csrf = _factory_with_role(system, "Data Entry")
    denied = _apply(system, factory_id, _csrf)
    assert denied.status_code == 404
    assert denied.json()["detail"]["code"] == "FACTORY_NOT_FOUND"


def test_template_application_is_scoped_to_the_requested_factory(system):
    factory_a, _csrf = _factory_with_role(system)
    first = _apply(system, factory_a, _csrf)
    assert first.status_code == 200, first.text

    with system.session_factory() as db:
        organization_id = db.get(Factory, factory_a).organization_id
        factory_b = Factory(
            organization_id=organization_id,
            name="Second Packaging Factory",
            timezone="Europe/Istanbul",
        )
        db.add(factory_b)
        db.flush()
        db.add(FactoryModelDraft(organization_id=organization_id, factory_id=factory_b.id))
        db.commit()
        factory_b_id = factory_b.id

    denied = _apply(system, factory_b_id, _csrf)
    assert denied.status_code == 404
    assert denied.json()["detail"]["code"] == "FACTORY_NOT_FOUND"
