"""M1-A2 factory-model draft API, authorization and concurrency tests."""
from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

from conftest import bootstrap_admin, create_factory, csrf_headers, sign_in
from sqlalchemy import select

from app.models import (
    Asset,
    AssetType,
    AuditEvent,
    Factory,
    FactoryModelDraft,
    Membership,
    Organization,
    User,
)
from app.security import hash_password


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


def _graph() -> dict:
    department = str(uuid4())
    line = str(uuid4())
    station_a = str(uuid4())
    station_b = str(uuid4())
    machine_a = str(uuid4())
    machine_b = str(uuid4())
    buffer = str(uuid4())
    return {
        "assets": [
            {"id": department, "kind": "department", "code": "DEP-01", "name": "Department"},
            {
                "id": line,
                "kind": "production_line",
                "code": "LINE-01",
                "name": "Line",
                "parent_id": department,
            },
            {
                "id": station_a,
                "kind": "station",
                "code": "ST-01",
                "name": "Station 1",
                "parent_id": line,
                "parallel_policy": "shared_queue",
            },
            {
                "id": station_b,
                "kind": "station",
                "code": "ST-02",
                "name": "Station 2",
                "parent_id": line,
            },
            {
                "id": machine_a,
                "kind": "machine",
                "code": "M-01",
                "name": "Machine 1",
                "parent_id": station_a,
                "sequence": 1,
            },
            {
                "id": machine_b,
                "kind": "machine",
                "code": "M-02",
                "name": "Machine 2",
                "parent_id": station_b,
                "sequence": 1,
            },
            {
                "id": buffer,
                "kind": "buffer",
                "code": "BUF-01",
                "name": "Buffer",
                "parent_id": line,
                "buffer_capacity": 4,
            },
        ],
        "flow_links": [
            {"source_asset_id": station_a, "target_asset_id": station_b},
            {"source_asset_id": station_b, "target_asset_id": station_a},
            {"source_asset_id": station_a, "target_asset_id": station_a},
        ],
    }


def test_factory_manager_can_save_and_reload_a_cyclic_draft_with_etag(system):
    factory_id, csrf = _factory_with_role(system, "Factory Manager")
    with system.session_factory() as db:
        draft = db.scalar(
            select(FactoryModelDraft).where(FactoryModelDraft.factory_id == factory_id)
        )
        assert draft is not None and draft.revision == 0

    initial = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert initial.status_code == 200
    assert initial.headers["etag"] == '"0"'
    assert initial.json()["assets"] == []

    response = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=_graph(),
    )
    assert response.status_code == 200, response.text
    assert response.headers["etag"] == '"1"'
    assert response.json()["revision"] == 1
    assert len(response.json()["assets"]) == 7
    assert len(response.json()["flow_links"]) == 3

    reloaded = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert reloaded.status_code == 200
    assert reloaded.headers["etag"] == '"1"'
    assert reloaded.json() == response.json()



def test_legacy_draft_put_preserves_entry_marker_when_field_is_omitted(system):
    factory_id, csrf = _factory_with_role(system, "Factory Manager")
    original_graph = _graph()
    entry = next(item for item in original_graph["assets"] if item["kind"] == "station")
    compatible_payload = deepcopy(original_graph)
    compatible_entry = next(
        item for item in compatible_payload["assets"] if item["id"] == entry["id"]
    )
    compatible_entry["is_line_entry"] = True

    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=compatible_payload,
    )
    assert saved.status_code == 200, saved.text

    legacy_update = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"1"'},
        json=original_graph,
    )
    assert legacy_update.status_code == 200, legacy_update.text
    stored_entry = next(
        item for item in legacy_update.json()["assets"] if item["id"] == entry["id"]
    )
    assert stored_entry["is_line_entry"] is True



def test_draft_put_requires_if_match_and_rejects_stale_revisions(system):
    factory_id, csrf = _factory_with_role(system)
    url = f"/api/v1/factories/{factory_id}/model-draft"
    missing = system.client.put(url, headers=csrf_headers(csrf), json={"assets": [], "flow_links": []})
    assert missing.status_code == 428
    assert missing.json()["detail"]["code"] == "IF_MATCH_REQUIRED"

    saved = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={"assets": [], "flow_links": []},
    )
    assert saved.status_code == 200
    stale = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={"assets": [], "flow_links": []},
    )
    assert stale.status_code == 412
    assert stale.json()["detail"]["code"] == "DRAFT_REVISION_CONFLICT"


def test_invalid_graph_does_not_advance_revision_or_partially_save(system):
    factory_id, csrf = _factory_with_role(system)
    graph = _graph()
    graph["assets"][1]["parent_id"] = graph["assets"][2]["id"]
    response = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=graph,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "INVALID_ASSET_PARENT"
    current = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert current.headers["etag"] == '"0"'
    assert current.json()["assets"] == []


def test_omitted_assets_are_archived_not_deleted(system):
    factory_id, csrf = _factory_with_role(system)
    graph = _graph()
    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=graph,
    )
    assert saved.status_code == 200, saved.text
    omitted_id = graph["assets"][4]["id"]
    smaller = {
        "assets": [item for item in graph["assets"] if item["id"] != omitted_id],
        "flow_links": graph["flow_links"],
    }
    updated = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"1"'},
        json=smaller,
    )
    assert updated.status_code == 200, updated.text
    omitted = next(item for item in updated.json()["assets"] if item["id"] == omitted_id)
    assert omitted["status"] == "archived"
    with system.session_factory() as db:
        persisted = db.scalar(select(Asset).where(Asset.id == omitted_id))
        assert persisted is not None and persisted.status == "archived"


def test_admin_without_factory_membership_cannot_read_draft_and_denial_is_audited(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    factory_id = create_factory(system, csrf)
    response = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert response.status_code == 404
    with system.session_factory() as db:
        denial = db.scalar(
            select(AuditEvent).where(
                AuditEvent.organization_id == system.organization_id,
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "security.authorization_denied",
            )
        )
        assert denial is not None


def test_cross_factory_draft_idor_is_concealed(system):
    bootstrap_admin(system)
    csrf = sign_in(system)
    factory_a = create_factory(system, csrf, name="Factory A")
    factory_b = create_factory(system, csrf, name="Factory B")
    assigned = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
        headers=csrf_headers(csrf),
        json={"factory_id": factory_a, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201
    system.client.cookies.clear()
    sign_in(system)
    denied = system.client.get(f"/api/v1/factories/{factory_b}/model-draft")
    assert denied.status_code == 404


def test_data_entry_cannot_edit_factory_model_draft(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    factory_id = create_factory(system, admin_csrf)
    with system.session_factory() as db:
        user = User(
            organization_id=system.organization_id,
            email="data-entry@example.test",
            full_name="Data Entry",
            password_hash=hash_password("Data-Entry-Password-2026"),
            must_change_password=False,
        )
        db.add(user)
        db.flush()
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
    login = system.client.post(
        "/api/v1/auth/login",
        json={
            "organization_slug": "north-plant",
            "email": "data-entry@example.test",
            "password": "Data-Entry-Password-2026",
        },
    )
    assert login.status_code == 200
    denied = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert denied.status_code == 404


def test_process_engineer_can_edit_factory_model_draft(system):
    factory_id, csrf = _factory_with_role(system, "Process Engineer / Analyst")
    response = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={"assets": [], "flow_links": []},
    )
    assert response.status_code == 200, response.text
    assert response.json()["revision"] == 1


def test_duplicate_active_machine_sequence_is_rejected_without_revision_change(system):
    factory_id, csrf = _factory_with_role(system)
    graph = _graph()
    graph["assets"][5]["parent_id"] = graph["assets"][2]["id"]
    graph["assets"][5]["sequence"] = 1
    response = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=graph,
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "DUPLICATE_MACHINE_SEQUENCE"
    current = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert current.headers["etag"] == '"0"'


def test_archive_transition_is_audited_once_per_batch_not_per_save(system):
    factory_id, csrf = _factory_with_role(system)
    graph = _graph()
    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=graph,
    )
    assert saved.status_code == 200, saved.text
    omitted_id = graph["assets"][4]["id"]
    smaller = {
        "assets": [item for item in graph["assets"] if item["id"] != omitted_id],
        "flow_links": graph["flow_links"],
    }
    archived = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"1"'},
        json=smaller,
    )
    assert archived.status_code == 200, archived.text
    with system.session_factory() as db:
        events = db.scalars(
            select(AuditEvent).where(
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "factory_model.assets_archived",
            )
        ).all()
        assert len(events) == 1
        assert events[0].metadata_json["count"] == 1


def test_viewer_cannot_read_or_replace_factory_model_draft(system):
    factory_id, csrf = _factory_with_role(system, "Viewer")
    url = f"/api/v1/factories/{factory_id}/model-draft"
    read = system.client.get(url)
    assert read.status_code == 404
    write = system.client.put(
        url,
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={"assets": [], "flow_links": []},
    )
    assert write.status_code == 404


def test_cross_organization_factory_draft_idor_is_concealed(system):
    bootstrap_admin(system)
    admin_csrf = sign_in(system)
    own_factory_id = create_factory(system, admin_csrf, name="Authorized Factory")
    assigned = system.client.post(
        f"/api/v1/admin/users/{system.admin_id}/factory-memberships",
        headers=csrf_headers(admin_csrf),
        json={"factory_id": own_factory_id, "role": "Factory Manager"},
    )
    assert assigned.status_code == 201
    system.client.cookies.clear()
    sign_in(system)

    with system.session_factory() as db:
        other_org = Organization(name="Other Organization", slug="other-organization")
        db.add(other_org)
        db.flush()
        other_factory = Factory(
            organization_id=other_org.id,
            name="Other Organization Factory",
            timezone="Europe/Istanbul",
        )
        db.add(other_factory)
        db.flush()
        db.add(
            FactoryModelDraft(
                organization_id=other_org.id,
                factory_id=other_factory.id,
            )
        )
        db.commit()
        other_factory_id = other_factory.id

    denied = system.client.get(f"/api/v1/factories/{other_factory_id}/model-draft")
    assert denied.status_code == 404


def test_cross_factory_asset_id_cannot_be_reused_in_another_factory_draft(system):
    factory_id, csrf = _factory_with_role(system)
    with system.session_factory() as db:
        type_id = db.scalar(select(AssetType.id).where(AssetType.kind == "department"))
        foreign_factory = Factory(
            organization_id=system.organization_id,
            name="Foreign Factory",
            timezone="Europe/Istanbul",
        )
        db.add(foreign_factory)
        db.flush()
        foreign_asset = Asset(
            organization_id=system.organization_id,
            factory_id=foreign_factory.id,
            asset_type_id=type_id,
            kind="department",
            code="FOREIGN-DEP",
            name="Foreign Department",
        )
        db.add(foreign_asset)
        db.commit()
        foreign_asset_id = foreign_asset.id

    response = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json={
            "assets": [
                {
                    "id": foreign_asset_id,
                    "kind": "department",
                    "code": "FOREIGN-DEP",
                    "name": "Foreign Department",
                }
            ],
            "flow_links": [],
        },
    )
    assert response.status_code == 422
    assert response.json()["detail"]["code"] == "ASSET_ID_CONFLICT"
    current = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert current.headers["etag"] == '"0"'
    assert current.json()["assets"] == []


def test_reactivation_conflict_is_rejected_without_losing_the_archived_asset(system):
    factory_id, csrf = _factory_with_role(system)
    initial = _graph()
    station_a_id = initial["assets"][2]["id"]
    initial["assets"][5]["parent_id"] = station_a_id
    initial["assets"][5]["sequence"] = 2

    first = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=initial,
    )
    assert first.status_code == 200, first.text

    archive_one = deepcopy(initial)
    archive_one["assets"][4]["status"] = "archived"
    archive_one["assets"][5]["sequence"] = 1
    archived = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"1"'},
        json=archive_one,
    )
    assert archived.status_code == 200, archived.text
    assert archived.json()["revision"] == 2

    conflicting_reactivation = deepcopy(archive_one)
    conflicting_reactivation["assets"][4]["status"] = "active"
    rejected = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"2"'},
        json=conflicting_reactivation,
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "DUPLICATE_MACHINE_SEQUENCE"
    after_rejection = system.client.get(f"/api/v1/factories/{factory_id}/model-draft")
    assert after_rejection.headers["etag"] == '"2"'
    archived_asset = next(
        item for item in after_rejection.json()["assets"] if item["id"] == initial["assets"][4]["id"]
    )
    assert archived_asset["status"] == "archived"

    non_conflicting_reactivation = deepcopy(conflicting_reactivation)
    non_conflicting_reactivation["assets"][5]["sequence"] = 2
    accepted = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"2"'},
        json=non_conflicting_reactivation,
    )
    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["revision"] == 3

