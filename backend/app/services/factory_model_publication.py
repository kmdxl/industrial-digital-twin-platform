"""Structural publication, capability reporting, and immutable snapshots."""
from __future__ import annotations

import hashlib
import json
from collections import Counter
from typing import Any

from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.factory_model_schemas import FactoryModelDraftPut
from app.models import (
    Asset,
    Factory,
    FactoryModelDraft,
    FactoryModelVersion,
    FlowLink,
    utc_now,
)
from app.services.audit import record_event
from app.services.factory_model import (
    DraftStateMissing,
    DraftValidationError,
    _asset_dict,
    _validate_graph,
)

SNAPSHOT_SCHEMA_VERSION = 1
CAPABILITY_PROFILE_VERSION = "production-line.v1"
_SUPPORTED_PARALLEL_POLICY = "shared_queue"
_SNAPSHOT_ASSET_FIELDS = (
    "id",
    "kind",
    "code",
    "name",
    "parent_id",
    "status",
    "attributes",
    "sequence",
    "parallel_policy",
    "buffer_capacity",
)


class ModelPublicationValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


class ModelPublicationConflict(Exception):
    pass


class ModelVersionNotFound(Exception):
    pass


def _assert_canonical_json_types(value: Any, path: str = "$") -> None:
    if value is None or type(value) in (str, int, bool):
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            _assert_canonical_json_types(item, f"{path}[{index}]")
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise TypeError(f"Canonical JSON object keys must be strings at {path}.")
            _assert_canonical_json_types(item, f"{path}.{key}")
        return
    raise TypeError(
        f"Unsupported canonical JSON value at {path}: {type(value).__name__}. "
        "Snapshot schema v1 accepts strings, integers, booleans, arrays, objects, and null only."
    )


def canonical_snapshot_bytes(snapshot: dict[str, Any]) -> bytes:
    """Serialize schema-v1 values to deterministic UTF-8 JSON bytes."""
    _assert_canonical_json_types(snapshot)
    return json.dumps(
        snapshot,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def snapshot_sha256(snapshot: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_snapshot_bytes(snapshot)).hexdigest()


def _snapshot_asset(data: dict[str, Any]) -> dict[str, Any]:
    # Presentation coordinates are deliberately excluded from computational snapshots.
    return {field: data[field] for field in _SNAPSHOT_ASSET_FIELDS}


def _build_snapshot(
    *,
    factory_id: str,
    is_demo: bool,
    assets: dict[str, dict[str, Any]],
    links: list[dict[str, str]],
) -> dict[str, Any]:
    ordered_assets = sorted(
        (_snapshot_asset(item) for item in assets.values()),
        key=lambda item: (item["kind"], item["code"], item["id"]),
    )
    ordered_links = sorted(
        (
            {
                "source_asset_id": item["source_asset_id"],
                "target_asset_id": item["target_asset_id"],
                "kind": item["kind"],
            }
            for item in links
        ),
        key=lambda item: (
            item["source_asset_id"],
            item["target_asset_id"],
            item["kind"],
        ),
    )
    return {
        "schema_version": SNAPSHOT_SCHEMA_VERSION,
        "factory_id": factory_id,
        "is_demo": bool(is_demo),
        "assets": ordered_assets,
        "flow_links": ordered_links,
    }


def _flow_cycles(
    active_asset_ids: set[str],
    links: list[dict[str, str]],
) -> list[list[str]]:
    adjacency: dict[str, list[str]] = {asset_id: [] for asset_id in active_asset_ids}
    for link in links:
        source_id = link["source_asset_id"]
        target_id = link["target_asset_id"]
        if source_id != target_id:
            adjacency[source_id].append(target_id)
    for neighbors in adjacency.values():
        neighbors.sort()

    color: dict[str, int] = {}
    cycles: dict[tuple[str, ...], list[str]] = {}
    for start in sorted(adjacency):
        if color.get(start, 0) != 0:
            continue
        color[start] = 1
        path = [start]
        positions = {start: 0}
        stack: list[tuple[str, int]] = [(start, 0)]
        while stack:
            node, neighbor_index = stack[-1]
            neighbors = adjacency[node]
            if neighbor_index >= len(neighbors):
                stack.pop()
                color[node] = 2
                path.pop()
                positions.pop(node, None)
                continue

            neighbor = neighbors[neighbor_index]
            stack[-1] = (node, neighbor_index + 1)
            state = color.get(neighbor, 0)
            if state == 0:
                color[neighbor] = 1
                positions[neighbor] = len(path)
                path.append(neighbor)
                stack.append((neighbor, 0))
            elif state == 1:
                cycle_path = path[positions[neighbor] :] + [neighbor]
                key = tuple(sorted(set(cycle_path)))
                if len(key) > 1:
                    cycles.setdefault(key, cycle_path)
    return [cycles[key] for key in sorted(cycles)]


def evaluate_capability_profile(
    assets: list[dict[str, Any]],
    links: list[dict[str, str]],
) -> dict[str, Any]:
    active_assets = [item for item in assets if item["status"] == "active"]
    active_ids = {item["id"] for item in active_assets}
    active_machines_by_station = Counter(
        item["parent_id"]
        for item in active_assets
        if item["kind"] == "machine"
    )
    warnings: list[dict[str, Any]] = []

    for link in links:
        if link["source_asset_id"] == link["target_asset_id"]:
            asset_id = link["source_asset_id"]
            warnings.append(
                {
                    "code": "FLOW_SELF_LOOP",
                    "asset_ids": [asset_id],
                    "path": [asset_id, asset_id],
                    "message": (
                        "A material-flow self-loop is stored in the draft and is not supported "
                        "by the first production-line profile."
                    ),
                }
            )

    for path in _flow_cycles(active_ids, links):
        warnings.append(
            {
                "code": "FLOW_CYCLE",
                "asset_ids": sorted(set(path)),
                "path": path,
                "message": (
                    "A directed material-flow cycle is stored in the draft and is not supported "
                    "by the first production-line profile."
                ),
            }
        )

    for station in sorted(
        (item for item in active_assets if item["kind"] == "station"),
        key=lambda item: (item["code"], item["id"]),
    ):
        machine_count = active_machines_by_station.get(station["id"], 0)
        policy = station["parallel_policy"]
        if policy is not None and policy != _SUPPORTED_PARALLEL_POLICY:
            warnings.append(
                {
                    "code": "UNSUPPORTED_PARALLEL_POLICY",
                    "asset_ids": [station["id"]],
                    "path": [],
                    "message": (
                        "The station declares a parallel-machine policy that is not supported "
                        "by the first profile."
                    ),
                }
            )
        elif machine_count > 1 and policy != _SUPPORTED_PARALLEL_POLICY:
            warnings.append(
                {
                    "code": "PARALLEL_POLICY_REQUIRED",
                    "asset_ids": [station["id"]],
                    "path": [],
                    "message": "A station with multiple active machines must explicitly declare shared_queue.",
                }
            )

    warnings.sort(key=lambda item: (item["code"], item["asset_ids"], item["path"]))
    return {
        "profile_version": CAPABILITY_PROFILE_VERSION,
        "within_supported_topology": not warnings,
        "warnings": warnings,
        "analysis_boundary": (
            "Cycle, self-loop, and parallel-machine policy checks are evaluated. "
            "Unreachable-node analysis is deferred because the current model has no explicit "
            "production-line entry-node contract."
        ),
    }


def _validate_persisted_draft(
    assets: list[Asset],
    links: list[FlowLink],
) -> dict[str, dict[str, Any]]:
    raw_payload = {
        "assets": [_asset_dict(item) for item in assets],
        "flow_links": [
            {
                "source_asset_id": item.source_asset_id,
                "target_asset_id": item.target_asset_id,
                "kind": item.kind,
            }
            for item in links
        ],
    }
    try:
        payload = FactoryModelDraftPut.model_validate(raw_payload)
    except ValidationError as exc:
        first = exc.errors(include_input=False)[0]
        location = ".".join(str(part) for part in first.get("loc", ()))
        message = str(first.get("msg", "The persisted factory model is structurally invalid."))
        raise ModelPublicationValidationError(
            "MODEL_STRUCTURAL_INVALID",
            f"The persisted factory model is structurally invalid at {location or 'model'}: {message}",
        ) from exc

    incoming: dict[str, dict[str, Any]] = {}
    for item in payload.assets:
        data = item.model_dump(mode="json")
        asset_id = data["id"]
        if asset_id in incoming:
            raise ModelPublicationValidationError(
                "DUPLICATE_ASSET_ID",
                "The factory model contains duplicate asset identifiers.",
            )
        incoming[asset_id] = data

    existing_by_id = {item.id: item for item in assets}
    link_data = [
        {
            "source_asset_id": str(item.source_asset_id),
            "target_asset_id": str(item.target_asset_id),
            "kind": item.kind,
        }
        for item in payload.flow_links
    ]
    try:
        desired = _validate_graph(incoming, existing_by_id, link_data)
    except DraftValidationError as exc:
        raise ModelPublicationValidationError(exc.code, exc.message) from exc

    active_lines = [
        item for item in desired.values()
        if item["kind"] == "production_line" and item["status"] == "active"
    ]
    if not active_lines:
        raise ModelPublicationValidationError(
            "MODEL_REQUIRES_ACTIVE_LINE",
            "At least one active production line is required before publishing a factory model.",
        )
    return desired


def publish_factory_model_version(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    expected_revision: int,
    actor_user_id: str,
    source_ip: str | None,
) -> dict[str, Any]:
    # The draft row serializes publication against draft writes and other publications.
    draft = db.scalar(
        select(FactoryModelDraft)
        .where(
            FactoryModelDraft.organization_id == organization_id,
            FactoryModelDraft.factory_id == factory_id,
        )
        .with_for_update()
    )
    if draft is None:
        raise DraftStateMissing("The factory draft state has not been provisioned.")
    if draft.revision != expected_revision:
        raise ModelPublicationConflict

    factory = db.scalar(
        select(Factory).where(
            Factory.organization_id == organization_id,
            Factory.id == factory_id,
            Factory.status == "active",
        )
    )
    if factory is None:
        raise DraftStateMissing("The factory is not available for publication.")

    asset_rows = db.scalars(
        select(Asset).where(
            Asset.organization_id == organization_id,
            Asset.factory_id == factory_id,
        )
    ).all()
    link_rows = db.scalars(
        select(FlowLink).where(
            FlowLink.organization_id == organization_id,
            FlowLink.factory_id == factory_id,
        )
    ).all()
    desired = _validate_persisted_draft(asset_rows, link_rows)

    snapshot = _build_snapshot(
        factory_id=factory_id,
        is_demo=factory.is_demo,
        assets=desired,
        links=[
            {
                "source_asset_id": item.source_asset_id,
                "target_asset_id": item.target_asset_id,
                "kind": item.kind,
            }
            for item in link_rows
        ],
    )
    digest = snapshot_sha256(snapshot)
    capability_report = evaluate_capability_profile(
        list(desired.values()),
        [
            {
                "source_asset_id": item.source_asset_id,
                "target_asset_id": item.target_asset_id,
                "kind": item.kind,
            }
            for item in link_rows
        ],
    )
    latest_number = db.scalar(
        select(func.max(FactoryModelVersion.version_number)).where(
            FactoryModelVersion.organization_id == organization_id,
            FactoryModelVersion.factory_id == factory_id,
        )
    )
    version = FactoryModelVersion(
        organization_id=organization_id,
        factory_id=factory_id,
        version_number=(latest_number or 0) + 1,
        source_draft_revision=draft.revision,
        snapshot_schema_version=SNAPSHOT_SCHEMA_VERSION,
        snapshot_digest=digest,
        snapshot=snapshot,
        capability_report=capability_report,
        published_by_user_id=actor_user_id,
        published_at=utc_now(),
    )
    db.add(version)
    db.flush()

    record_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        factory_id=factory_id,
        event_type="factory_model.version_published",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "model_version_id": version.id,
            "version_number": version.version_number,
            "source_draft_revision": draft.revision,
            "snapshot_schema_version": SNAPSHOT_SCHEMA_VERSION,
            "snapshot_digest": digest,
            "capability_profile_version": CAPABILITY_PROFILE_VERSION,
            "capability_warning_codes": sorted(
                {item["code"] for item in capability_report["warnings"]}
            ),
        },
    )
    db.commit()
    return _version_response(version, include_snapshot=True)


def _version_response(version: FactoryModelVersion, *, include_snapshot: bool) -> dict[str, Any]:
    response = {
        "id": version.id,
        "version_number": version.version_number,
        "source_draft_revision": version.source_draft_revision,
        "snapshot_schema_version": version.snapshot_schema_version,
        "snapshot_digest": version.snapshot_digest,
        "published_by_user_id": version.published_by_user_id,
        "published_at": version.published_at,
        "capability_report": version.capability_report,
    }
    if include_snapshot:
        response["snapshot"] = version.snapshot
    return response


def list_factory_model_versions(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    limit: int = 50,
) -> list[dict[str, Any]]:
    versions = db.scalars(
        select(FactoryModelVersion)
        .where(
            FactoryModelVersion.organization_id == organization_id,
            FactoryModelVersion.factory_id == factory_id,
        )
        .order_by(FactoryModelVersion.version_number.desc())
        .limit(limit)
    ).all()
    return [_version_response(item, include_snapshot=False) for item in versions]


def read_factory_model_version(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    version_number: int,
) -> dict[str, Any]:
    version = db.scalar(
        select(FactoryModelVersion).where(
            FactoryModelVersion.organization_id == organization_id,
            FactoryModelVersion.factory_id == factory_id,
            FactoryModelVersion.version_number == version_number,
        )
    )
    if version is None:
        raise ModelVersionNotFound
    return _version_response(version, include_snapshot=True)
