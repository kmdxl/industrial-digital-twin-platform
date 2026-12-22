"""M1-B publication, deterministic snapshots, capability profile, and access tests."""
from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from uuid import uuid4

import pytest
from conftest import bootstrap_admin, create_factory, csrf_headers, sign_in
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError

from app.api.factory_model_schemas import AssetDraftInput
from app.models import Asset, AuditEvent, FactoryModelVersion, utc_now
from app.services.asset_attributes import AssetAttributesValidationError, validate_asset_attributes
from app.services.factory_model_publication import (
    canonical_snapshot_bytes,
    evaluate_capability_profile,
    snapshot_sha256,
)
from app.services.snapshot_upcasting import SnapshotReadError, upcast_snapshot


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
            {
                "id": department,
                "kind": "department",
                "status": "active",
                "code": "DEP-01",
                "name": "Department",
                "parent_id": None,
            },
            {
                "id": line,
                "kind": "production_line",
                "status": "active",
                "code": "LINE-01",
                "name": "Line",
                "parent_id": department,
            },
            {
                "id": station_a,
                "kind": "station",
                "status": "active",
                "code": "ST-01",
                "name": "Station 1",
                "parent_id": line,
                "is_line_entry": True,
                "parallel_policy": "shared_queue",
            },
            {
                "id": station_b,
                "kind": "station",
                "status": "active",
                "code": "ST-02",
                "name": "Station 2",
                "parent_id": line,
                "parallel_policy": None,
            },
            {
                "id": machine_a,
                "kind": "machine",
                "status": "active",
                "code": "M-01",
                "name": "Machine 1",
                "parent_id": station_a,
                "sequence": 1,
            },
            {
                "id": machine_b,
                "kind": "machine",
                "status": "active",
                "code": "M-02",
                "name": "Machine 2",
                "parent_id": station_b,
                "sequence": 1,
            },
            {
                "id": buffer,
                "kind": "buffer",
                "status": "active",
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


def _apply_packaging(system, factory_id: str, csrf: str) -> dict:
    response = system.client.post(
        f"/api/v1/factories/{factory_id}/templates/packaging",
        headers=csrf_headers(csrf),
    )
    assert response.status_code == 200, response.text
    return response.json()["draft"]


def _publish(system, factory_id: str, csrf: str, revision: int):
    return system.client.post(
        f"/api/v1/factories/{factory_id}/model-versions",
        headers={**csrf_headers(csrf), "If-Match": f'"{revision}"'},
    )




def test_entry_flag_schema_accepts_only_active_stations_and_buffers():
    line_id = uuid4()
    station = AssetDraftInput(
        id=uuid4(),
        kind="station",
        code="ST-ENTRY",
        name="Entry station",
        parent_id=line_id,
        is_line_entry=True,
    )
    buffer = AssetDraftInput(
        id=uuid4(),
        kind="buffer",
        code="BUF-ENTRY",
        name="Entry buffer",
        parent_id=line_id,
        is_line_entry=True,
    )
    assert station.is_line_entry is True
    assert buffer.is_line_entry is True

    with pytest.raises(ValueError):
        AssetDraftInput(
            id=uuid4(),
            kind="machine",
            code="M-ENTRY",
            name="Invalid machine entry",
            parent_id=station.id,
            sequence=1,
            is_line_entry=True,
        )
    with pytest.raises(ValueError):
        AssetDraftInput(
            id=uuid4(),
            kind="station",
            code="ST-ARCHIVED",
            name="Archived entry",
            parent_id=line_id,
            status="archived",
            is_line_entry=True,
        )


def test_capability_profile_requires_an_entry_for_each_active_line():
    graph = _graph()
    next(item for item in graph["assets"] if item["kind"] == "station")["is_line_entry"] = False
    report = evaluate_capability_profile(graph["assets"], graph["flow_links"])
    codes = {item["code"] for item in report["warnings"]}
    assert "PRODUCTION_LINE_ENTRY_REQUIRED" in codes
    assert "FLOW_UNREACHABLE_NODES" not in codes


def test_capability_profile_reports_unreachable_station_and_buffer_nodes():
    graph = _graph()
    report = evaluate_capability_profile(graph["assets"], graph["flow_links"])
    unreachable = next(item for item in report["warnings"] if item["code"] == "FLOW_UNREACHABLE_NODES")
    assert unreachable["asset_ids"] == [
        next(item["id"] for item in graph["assets"] if item["kind"] == "buffer")
    ]


def test_capability_profile_supports_multiple_entry_nodes():
    graph = _graph()
    station_a, station_b = [item for item in graph["assets"] if item["kind"] == "station"]
    station_b["is_line_entry"] = True
    buffer = next(item for item in graph["assets"] if item["kind"] == "buffer")
    graph["flow_links"] = [
        {"source_asset_id": station_a["id"], "target_asset_id": buffer["id"], "kind": "material_flow"},
        {"source_asset_id": buffer["id"], "target_asset_id": station_b["id"], "kind": "material_flow"},
    ]
    report = evaluate_capability_profile(graph["assets"], graph["flow_links"])
    codes = {item["code"] for item in report["warnings"]}
    assert "PRODUCTION_LINE_ENTRY_REQUIRED" not in codes
    assert "FLOW_UNREACHABLE_NODES" not in codes
    assert report["within_supported_topology"] is True


def test_capability_profile_warns_about_unsupported_and_cross_line_links():
    graph = _graph()
    department_id = str(uuid4())
    second_line_id = str(uuid4())
    second_station_id = str(uuid4())
    graph["assets"].extend(
        [
            {
                "id": department_id,
                "kind": "department",
                "code": "DEP-02",
                "name": "Department 2",
                "parent_id": None,
                "status": "active",
                "is_line_entry": False,
                "parallel_policy": None,
            },
            {
                "id": second_line_id,
                "kind": "production_line",
                "code": "LINE-02",
                "name": "Line 2",
                "parent_id": department_id,
                "status": "active",
                "is_line_entry": False,
                "parallel_policy": None,
            },
            {
                "id": second_station_id,
                "kind": "station",
                "code": "ST-03",
                "name": "Station 3",
                "parent_id": second_line_id,
                "status": "active",
                "is_line_entry": True,
                "parallel_policy": None,
            },
        ]
    )
    station_a = next(item for item in graph["assets"] if item["code"] == "ST-01")
    machine = next(item for item in graph["assets"] if item["kind"] == "machine")
    graph["flow_links"].extend(
        [
            {"source_asset_id": station_a["id"], "target_asset_id": second_station_id, "kind": "material_flow"},
            {"source_asset_id": station_a["id"], "target_asset_id": machine["id"], "kind": "material_flow"},
        ]
    )
    report = evaluate_capability_profile(graph["assets"], graph["flow_links"])
    codes = {item["code"] for item in report["warnings"]}
    assert "FLOW_LINK_CROSSES_PRODUCTION_LINES" in codes
    assert "FLOW_LINK_ENDPOINT_UNSUPPORTED" in codes


def test_capability_profile_handles_the_maximum_model_node_budget_iteratively():
    line_id = "line-1"
    node_count = 4999
    assets = [
        {
            "id": line_id,
            "kind": "production_line",
            "code": "LINE-01",
            "name": "Line 1",
            "parent_id": None,
            "status": "active",
            "is_line_entry": False,
            "parallel_policy": None,
        }
    ]
    for index in range(node_count):
        kind = "station" if index % 2 == 0 else "buffer"
        assets.append(
            {
                "id": f"node-{index:04d}",
                "kind": kind,
                "code": f"NODE-{index:04d}",
                "name": f"Node {index}",
                "parent_id": line_id,
                "status": "active",
                "is_line_entry": index == 0,
                "parallel_policy": None,
            }
        )
    links = [
        {
            "source_asset_id": f"node-{index:04d}",
            "target_asset_id": f"node-{index + 1:04d}",
            "kind": "material_flow",
        }
        for index in range(node_count - 1)
    ]
    report = evaluate_capability_profile(assets, links)
    assert report["within_supported_topology"] is True
    assert report["warnings"] == []

def test_canonical_snapshot_bytes_have_a_known_digest_and_reject_floats():
    snapshot = {"b": "x", "a": 1}
    assert canonical_snapshot_bytes(snapshot) == b'{"a":1,"b":"x"}'
    assert snapshot_sha256(snapshot) == "ecf9e98ec0641e23113ff3ce8bdc78d0ddd249886517fd4a7f68cc83d4e65667"
    with pytest.raises(TypeError):
        canonical_snapshot_bytes({"layout_value": 1.25})


def test_canonical_snapshot_bytes_ignore_object_key_order():
    first = {
        "schema_version": 2,
        "factory_id": "factory-1",
        "assets": [{"id": "asset-1", "code": "A-1", "kind": "station"}],
        "flow_links": [],
    }
    reordered = {
        "flow_links": [],
        "assets": [{"kind": "station", "code": "A-1", "id": "asset-1"}],
        "factory_id": "factory-1",
        "schema_version": 2,
    }
    assert canonical_snapshot_bytes(first) == canonical_snapshot_bytes(reordered)


def test_factory_manager_can_publish_and_read_an_immutable_version(system):
    factory_id, csrf = _factory_with_role(system)
    draft = _apply_packaging(system, factory_id, csrf)
    published = _publish(system, factory_id, csrf, draft["revision"])
    assert published.status_code == 201, published.text

    body = published.json()
    assert body["version_number"] == 1
    assert body["source_draft_revision"] == 1
    assert body["snapshot_schema_version"] == 2
    assert len(body["snapshot_digest"]) == 64
    assert body["snapshot"]["schema_version"] == 2
    assert body["snapshot"]["factory_id"] == factory_id
    assert body["snapshot"]["is_demo"] is True
    assert len(body["snapshot"]["assets"]) == 29
    assert len(body["snapshot"]["flow_links"]) == 14
    entry_nodes = [item for item in body["snapshot"]["assets"] if item["is_line_entry"]]
    assert len(entry_nodes) == 1 and entry_nodes[0]["code"] == "PKG-ST-01"
    assert body["capability_report"]["profile_version"] == "production-line.v2"
    assert body["capability_report"]["within_supported_topology"] is True
    assert body["capability_report"]["warnings"] == []
    assert all("layout_x" not in item and "layout_y" not in item for item in body["snapshot"]["assets"])

    history = system.client.get(f"/api/v1/factories/{factory_id}/model-versions")
    assert history.status_code == 200
    assert history.json()["count"] == 1
    assert history.json()["items"][0]["snapshot_digest"] == body["snapshot_digest"]

    read_back = system.client.get(f"/api/v1/factories/{factory_id}/model-versions/1")
    assert read_back.status_code == 200
    assert read_back.json()["snapshot"] == body["snapshot"]

    with system.session_factory() as db:
        audit = db.scalar(
            select(AuditEvent).where(
                AuditEvent.factory_id == factory_id,
                AuditEvent.event_type == "factory_model.version_published",
            )
        )
        assert audit is not None
        assert audit.outcome == "success"
        assert audit.metadata_json["model_version_id"] == body["id"]
        assert audit.metadata_json["snapshot_digest"] == body["snapshot_digest"]


def test_layout_only_draft_changes_do_not_change_computational_digest(system):
    factory_id, csrf = _factory_with_role(system)
    draft = _apply_packaging(system, factory_id, csrf)
    first = _publish(system, factory_id, csrf, draft["revision"])
    assert first.status_code == 201, first.text

    changed = deepcopy(draft)
    station = next(item for item in changed["assets"] if item["kind"] == "station")
    station["layout_x"] = 987.25
    station["layout_y"] = 654.5
    revision = draft["revision"]
    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": f'"{revision}"'},
        json={"assets": changed["assets"], "flow_links": changed["flow_links"]},
    )
    assert saved.status_code == 200, saved.text

    second = _publish(system, factory_id, csrf, saved.json()["revision"])
    assert second.status_code == 201, second.text
    assert second.json()["version_number"] == 2
    assert second.json()["snapshot_digest"] == first.json()["snapshot_digest"]
    assert second.json()["snapshot"] == first.json()["snapshot"]


def test_publish_keeps_flow_cycles_as_capability_warnings(system):
    factory_id, csrf = _factory_with_role(system)
    graph = _graph()
    station_a = next(item for item in graph["assets"] if item["code"] == "ST-01")
    station_a["parallel_policy"] = None
    graph["assets"].append(
        {
            "id": str(uuid4()),
            "kind": "machine",
            "code": "M-03",
            "name": "Second parallel machine",
            "parent_id": station_a["id"],
            "sequence": 2,
        }
    )
    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": '"0"'},
        json=graph,
    )
    assert saved.status_code == 200, saved.text

    published = _publish(system, factory_id, csrf, saved.json()["revision"])
    assert published.status_code == 201, published.text
    report = published.json()["capability_report"]
    codes = {item["code"] for item in report["warnings"]}
    assert {"FLOW_SELF_LOOP", "FLOW_CYCLE", "PARALLEL_POLICY_REQUIRED"} <= codes
    assert report["within_supported_topology"] is False
    assert report["analysis_boundary"].startswith("Reachability is evaluated")
    unreachable = next(item for item in report["warnings"] if item["code"] == "FLOW_UNREACHABLE_NODES")
    assert unreachable["asset_ids"] == [next(item["id"] for item in graph["assets"] if item["kind"] == "buffer")]


def test_empty_draft_cannot_be_published(system):
    factory_id, csrf = _factory_with_role(system)
    rejected = _publish(system, factory_id, csrf, 0)
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "MODEL_REQUIRES_ACTIVE_LINE"
    history = system.client.get(f"/api/v1/factories/{factory_id}/model-versions")
    assert history.status_code == 200
    assert history.json()["count"] == 0


def test_publish_permission_is_separate_from_version_read_permission(system):
    factory_id, csrf = _factory_with_role(system, "Process Engineer / Analyst")
    denied = _publish(system, factory_id, csrf, 0)
    assert denied.status_code == 404
    history = system.client.get(f"/api/v1/factories/{factory_id}/model-versions")
    assert history.status_code == 200
    assert history.json()["count"] == 0


def test_sqlite_rejects_updates_and_deletes_of_published_versions(system):
    factory_id, csrf = _factory_with_role(system)
    draft = _apply_packaging(system, factory_id, csrf)
    published = _publish(system, factory_id, csrf, draft["revision"])
    assert published.status_code == 201, published.text
    version_id = published.json()["id"]

    with pytest.raises(DBAPIError):
        with system.engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE factory_model_versions SET snapshot_digest = ? WHERE id = ?",
                ("0" * 64, version_id),
            )
    with pytest.raises(DBAPIError):
        with system.engine.begin() as connection:
            connection.exec_driver_sql(
                "DELETE FROM factory_model_versions WHERE id = ?",
                (version_id,),
            )

    with system.session_factory() as db:
        version = db.scalar(
            select(FactoryModelVersion).where(FactoryModelVersion.id == version_id)
        )
        assert version is not None
        assert len(version.snapshot_digest) == 64



def test_template_scoped_metadata_is_saved_and_included_in_published_snapshot(system):
    factory_id, csrf = _factory_with_role(system)
    draft = _apply_packaging(system, factory_id, csrf)
    machine = next(item for item in draft["assets"] if item["kind"] == "machine")
    machine["attributes"] = {
        "manufacturer": "Example Machinery",
        "model": "Filler 500",
        "serial_number": "SN-001",
        "rated_power": {"value": "3.5", "unit": "kW"},
    }
    station = next(item for item in draft["assets"] if item["kind"] == "station")
    station["attributes"] = {"process_label": "Filling"}
    buffer = next(item for item in draft["assets"] if item["kind"] == "buffer")
    buffer["attributes"] = {"capacity_unit": "cases"}

    saved = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": f'"{draft["revision"]}"'},
        json={"assets": draft["assets"], "flow_links": draft["flow_links"]},
    )
    assert saved.status_code == 200, saved.text
    saved_body = saved.json()
    persisted_machine = next(item for item in saved_body["assets"] if item["id"] == machine["id"])
    assert persisted_machine["attributes"]["rated_power"] == {"value": "3.5", "unit": "kW"}

    published = _publish(system, factory_id, csrf, saved_body["revision"])
    assert published.status_code == 201, published.text
    snapshot_machine = next(
        item for item in published.json()["snapshot"]["assets"] if item["id"] == machine["id"]
    )
    assert snapshot_machine["attributes"] == machine["attributes"]


@pytest.mark.parametrize(
    "attributes",
    [
        {"rated_power": {"value": 3.5, "unit": "kW"}},
        {"rated_power": {"value": "0", "unit": "kW"}},
        {"rated_power": {"value": "3.5", "unit": "W"}},
        {"unregistered_field": "not allowed"},
    ],
)
def test_template_schema_rejects_wrong_types_units_and_unknown_fields(system, attributes):
    factory_id, csrf = _factory_with_role(system)
    draft = _apply_packaging(system, factory_id, csrf)
    machine = next(item for item in draft["assets"] if item["kind"] == "machine")
    machine["attributes"] = attributes

    rejected = system.client.put(
        f"/api/v1/factories/{factory_id}/model-draft",
        headers={**csrf_headers(csrf), "If-Match": f'"{draft["revision"]}"'},
        json={"assets": draft["assets"], "flow_links": draft["flow_links"]},
    )
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "INVALID_ASSET_ATTRIBUTES"
    assert "attributes" in rejected.json()["detail"]["message"]


def test_factory_without_template_uses_closed_base_attribute_schema(system):
    factory_id, csrf = _factory_with_role(system)
    with system.session_factory() as db:
        with pytest.raises(AssetAttributesValidationError) as error:
            validate_asset_attributes(
                db,
                organization_id=system.organization_id,
                factory_id=factory_id,
                assets=[{"kind": "machine", "attributes": {"manufacturer": "Example Machinery"}}],
            )
    assert error.value.code == "INVALID_ASSET_ATTRIBUTES"


def test_publish_revalidates_attributes_even_if_database_was_changed_outside_the_api(system):
    factory_id, csrf = _factory_with_role(system)
    draft = _apply_packaging(system, factory_id, csrf)
    machine_id = next(item["id"] for item in draft["assets"] if item["kind"] == "machine")
    with system.session_factory() as db:
        machine = db.scalar(select(Asset).where(Asset.id == machine_id))
        machine.attributes = {"unregistered_field": "invalid"}
        db.commit()

    rejected = _publish(system, factory_id, csrf, draft["revision"])
    assert rejected.status_code == 422
    assert rejected.json()["detail"]["code"] == "INVALID_ASSET_ATTRIBUTES"
    history = system.client.get(f"/api/v1/factories/{factory_id}/model-versions")
    assert history.status_code == 200
    assert history.json()["count"] == 0


def _legacy_v1_fixture(factory_id: str | None = None) -> dict:
    fixture_path = Path(__file__).parent / "fixtures" / "snapshots" / "schema_v1_minimal.json"
    snapshot = json.loads(fixture_path.read_text(encoding="utf-8"))
    if factory_id is not None:
        snapshot["factory_id"] = factory_id
    return snapshot


def test_snapshot_v1_fixture_has_a_golden_digest_and_upcasts_without_mutation():
    stored = _legacy_v1_fixture()
    original = deepcopy(stored)
    assert snapshot_sha256(stored) == "89a34ec5950d9f6d77dbff4127de5a38c03e25e8549949725eee8ef2d652bb9b"

    current = upcast_snapshot(stored, source_schema_version=1)

    assert current["schema_version"] == 2
    assert current["factory_id"] == stored["factory_id"]
    assert len(current["assets"]) == len(stored["assets"])
    assert all(asset["is_line_entry"] is False for asset in current["assets"])
    assert all("is_line_entry" not in asset for asset in stored["assets"])
    assert stored == original
    assert snapshot_sha256(stored) == "89a34ec5950d9f6d77dbff4127de5a38c03e25e8549949725eee8ef2d652bb9b"
    assert snapshot_sha256(current) != snapshot_sha256(stored)


def test_snapshot_v2_read_is_a_copy_and_preserves_current_fields():
    source = _legacy_v1_fixture()
    current = upcast_snapshot(source, source_schema_version=1)
    read_again = upcast_snapshot(current, source_schema_version=2)
    assert read_again == current
    assert read_again is not current
    assert source["schema_version"] == 1


@pytest.mark.parametrize(
    ("snapshot", "source_version", "error_code"),
    [
        (_legacy_v1_fixture(), 3, "UNSUPPORTED_SNAPSHOT_SCHEMA_VERSION"),
        ({**_legacy_v1_fixture(), "schema_version": 2}, 1, "SNAPSHOT_SCHEMA_VERSION_MISMATCH"),
    ],
)
def test_snapshot_upcaster_fails_closed_for_unknown_or_mismatched_schema(
    snapshot, source_version, error_code
):
    with pytest.raises(SnapshotReadError) as error:
        upcast_snapshot(snapshot, source_schema_version=source_version)
    assert error.value.code == error_code


def test_snapshot_upcaster_rejects_unknown_asset_fields_and_noncanonical_numbers():
    unknown_field = _legacy_v1_fixture()
    unknown_field["assets"][0]["unexpected"] = True
    with pytest.raises(SnapshotReadError) as error:
        upcast_snapshot(unknown_field, source_schema_version=1)
    assert error.value.code == "SNAPSHOT_ASSET_SHAPE_INVALID"

    noncanonical_number = _legacy_v1_fixture()
    noncanonical_number["assets"][0]["attributes"] = {"unsupported_float": 1.25}
    with pytest.raises(SnapshotReadError) as error:
        upcast_snapshot(noncanonical_number, source_schema_version=1)
    assert error.value.code == "SNAPSHOT_JSON_VALUE_INVALID"


def test_legacy_v1_version_reads_as_current_or_stored_without_rewriting_database_row(system):
    factory_id, _csrf = _factory_with_role(system)
    source = _legacy_v1_fixture(factory_id)
    source_digest = snapshot_sha256(source)
    version_id = str(uuid4())
    with system.session_factory() as db:
        db.add(
            FactoryModelVersion(
                id=version_id,
                organization_id=system.organization_id,
                factory_id=factory_id,
                version_number=1,
                source_draft_revision=1,
                snapshot_schema_version=1,
                snapshot_digest=source_digest,
                snapshot=source,
                capability_report={},
                published_by_user_id=system.admin_id,
                published_at=utc_now(),
            )
        )
        db.commit()

    current_response = system.client.get(
        f"/api/v1/factories/{factory_id}/model-versions/1"
    )
    assert current_response.status_code == 200, current_response.text
    current_body = current_response.json()
    assert current_body["snapshot_schema_version"] == 1
    assert current_body["snapshot_digest"] == source_digest
    assert current_body["snapshot_representation"] == "current"
    assert current_body["snapshot_representation_schema_version"] == 2
    assert current_body["snapshot"]["schema_version"] == 2
    assert all(asset["is_line_entry"] is False for asset in current_body["snapshot"]["assets"])
    assert current_body["snapshot_representation_digest"] == snapshot_sha256(current_body["snapshot"])

    stored_response = system.client.get(
        f"/api/v1/factories/{factory_id}/model-versions/1?representation=stored"
    )
    assert stored_response.status_code == 200, stored_response.text
    stored_body = stored_response.json()
    assert stored_body["snapshot_schema_version"] == 1
    assert stored_body["snapshot_representation"] == "stored"
    assert stored_body["snapshot_representation_schema_version"] == 1
    assert stored_body["snapshot"] == source
    assert stored_body["snapshot_representation_digest"] == source_digest

    with system.session_factory() as db:
        stored_row = db.get(FactoryModelVersion, version_id)
        assert stored_row is not None
        assert stored_row.snapshot_schema_version == 1
        assert stored_row.snapshot == source
        assert stored_row.snapshot_digest == source_digest


def test_legacy_snapshot_reader_rejects_digest_mismatch(system):
    factory_id, _csrf = _factory_with_role(system)
    source = _legacy_v1_fixture(factory_id)
    version_id = str(uuid4())
    with system.session_factory() as db:
        db.add(
            FactoryModelVersion(
                id=version_id,
                organization_id=system.organization_id,
                factory_id=factory_id,
                version_number=1,
                source_draft_revision=1,
                snapshot_schema_version=1,
                snapshot_digest="0" * 64,
                snapshot=source,
                capability_report={},
                published_by_user_id=system.admin_id,
                published_at=utc_now(),
            )
        )
        db.commit()

    rejected = system.client.get(f"/api/v1/factories/{factory_id}/model-versions/1")
    assert rejected.status_code == 500
    assert rejected.json()["detail"]["code"] == "MODEL_VERSION_SNAPSHOT_INVALID"
