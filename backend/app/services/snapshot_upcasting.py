"""Strict, read-time upcasters for immutable factory-model snapshots.

Stored snapshots are never rewritten. Each supported source schema is validated
before a pure, version-by-version conversion produces the current read model.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Callable

SNAPSHOT_SCHEMA_VERSION = 2

_ROOT_FIELDS = frozenset({
    "schema_version",
    "factory_id",
    "is_demo",
    "assets",
    "flow_links",
})
_ASSET_FIELDS_V1 = frozenset({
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
})
_ASSET_FIELDS_V2 = _ASSET_FIELDS_V1 | {"is_line_entry"}
_FLOW_LINK_FIELDS = frozenset({
    "source_asset_id",
    "target_asset_id",
    "kind",
})


class SnapshotReadError(Exception):
    """A persisted snapshot cannot be validated or represented safely."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _fail(code: str, message: str) -> None:
    raise SnapshotReadError(code, message)


def _validate_json_value(value: Any, path: str) -> None:
    if value is None or type(value) in (str, int, bool):
        return
    if type(value) is list:
        for index, item in enumerate(value):
            _validate_json_value(item, f"{path}[{index}]")
        return
    if type(value) is dict:
        for key, item in value.items():
            if type(key) is not str:
                _fail("SNAPSHOT_JSON_KEY_INVALID", f"Snapshot object keys must be strings at {path}.")
            _validate_json_value(item, f"{path}.{key}")
        return
    _fail(
        "SNAPSHOT_JSON_VALUE_INVALID",
        f"Snapshot contains a non-canonical JSON value at {path}: {type(value).__name__}.",
    )


def validate_snapshot_payload(snapshot: Any, schema_version: int) -> None:
    """Validate one stored schema without coercion, defaults, or data loss."""
    if type(schema_version) is not int or schema_version not in {1, SNAPSHOT_SCHEMA_VERSION}:
        _fail(
            "UNSUPPORTED_SNAPSHOT_SCHEMA_VERSION",
            f"Snapshot schema version {schema_version!r} is not supported for reading.",
        )
    if type(snapshot) is not dict:
        _fail("SNAPSHOT_SHAPE_INVALID", "The stored snapshot must be a JSON object.")
    if set(snapshot) != _ROOT_FIELDS:
        _fail("SNAPSHOT_SHAPE_INVALID", "The stored snapshot has missing or unsupported top-level fields.")

    embedded_version = snapshot.get("schema_version")
    if type(embedded_version) is not int or embedded_version != schema_version:
        _fail(
            "SNAPSHOT_SCHEMA_VERSION_MISMATCH",
            "The stored snapshot schema version does not match its database version marker.",
        )
    if type(snapshot.get("factory_id")) is not str or not snapshot["factory_id"]:
        _fail("SNAPSHOT_SHAPE_INVALID", "The stored snapshot has an invalid factory identifier.")
    if type(snapshot.get("is_demo")) is not bool:
        _fail("SNAPSHOT_SHAPE_INVALID", "The stored snapshot has an invalid demo marker.")
    if type(snapshot.get("assets")) is not list or type(snapshot.get("flow_links")) is not list:
        _fail("SNAPSHOT_SHAPE_INVALID", "The stored snapshot assets and flow_links must be arrays.")

    expected_asset_fields = _ASSET_FIELDS_V1 if schema_version == 1 else _ASSET_FIELDS_V2
    for index, asset in enumerate(snapshot["assets"]):
        path = f"$.assets[{index}]"
        if type(asset) is not dict or set(asset) != expected_asset_fields:
            _fail(
                "SNAPSHOT_ASSET_SHAPE_INVALID",
                f"Asset at {path} does not match snapshot schema v{schema_version}.",
            )
        for field in ("id", "kind", "code", "name", "status"):
            if type(asset[field]) is not str or not asset[field]:
                _fail(
                    "SNAPSHOT_ASSET_FIELD_INVALID",
                    f"Asset field {field} at {path} must be a non-empty string.",
                )
        if asset["parent_id"] is not None and type(asset["parent_id"]) is not str:
            _fail("SNAPSHOT_ASSET_FIELD_INVALID", f"Asset parent_id at {path} must be a string or null.")
        if type(asset["attributes"]) is not dict:
            _fail("SNAPSHOT_ASSET_FIELD_INVALID", f"Asset attributes at {path} must be an object.")
        if asset["sequence"] is not None and type(asset["sequence"]) is not int:
            _fail("SNAPSHOT_ASSET_FIELD_INVALID", f"Asset sequence at {path} must be an integer or null.")
        if asset["parallel_policy"] is not None and type(asset["parallel_policy"]) is not str:
            _fail("SNAPSHOT_ASSET_FIELD_INVALID", f"Asset parallel_policy at {path} must be a string or null.")
        if asset["buffer_capacity"] is not None and type(asset["buffer_capacity"]) is not int:
            _fail(
                "SNAPSHOT_ASSET_FIELD_INVALID",
                f"Asset buffer_capacity at {path} must be an integer or null.",
            )
        if schema_version >= 2 and type(asset["is_line_entry"]) is not bool:
            _fail("SNAPSHOT_ASSET_FIELD_INVALID", f"Asset is_line_entry at {path} must be a boolean.")
        _validate_json_value(asset["attributes"], f"{path}.attributes")

    for index, link in enumerate(snapshot["flow_links"]):
        path = f"$.flow_links[{index}]"
        if type(link) is not dict or set(link) != _FLOW_LINK_FIELDS:
            _fail("SNAPSHOT_FLOW_LINK_SHAPE_INVALID", f"Flow link at {path} has an invalid shape.")
        for field in _FLOW_LINK_FIELDS:
            if type(link[field]) is not str or not link[field]:
                _fail(
                    "SNAPSHOT_FLOW_LINK_FIELD_INVALID",
                    f"Flow link field {field} at {path} must be a non-empty string.",
                )


def _upcast_v1_to_v2(snapshot: dict[str, Any]) -> dict[str, Any]:
    result = deepcopy(snapshot)
    for asset in result["assets"]:
        # Schema v1 predates declared production-line entry nodes.
        # Existing rows were migrated with is_line_entry=false, so that is
        # the only lossless representation of their historical semantics.
        asset["is_line_entry"] = False
    result["schema_version"] = 2
    return result


_UPCASTERS: dict[int, Callable[[dict[str, Any]], dict[str, Any]]] = {
    1: _upcast_v1_to_v2,
}


def copy_stored_snapshot(snapshot: Any, source_schema_version: int) -> dict[str, Any]:
    """Return a validated copy in the exact schema in which it was stored."""
    validate_snapshot_payload(snapshot, source_schema_version)
    return deepcopy(snapshot)


def upcast_snapshot(
    snapshot: Any,
    source_schema_version: int,
    target_schema_version: int = SNAPSHOT_SCHEMA_VERSION,
) -> dict[str, Any]:
    """Convert an immutable source snapshot to a supported current read representation."""
    if type(target_schema_version) is not int or target_schema_version != SNAPSHOT_SCHEMA_VERSION:
        _fail(
            "UNSUPPORTED_SNAPSHOT_TARGET_VERSION",
            f"Snapshot read target {target_schema_version!r} is not supported.",
        )
    validate_snapshot_payload(snapshot, source_schema_version)
    if source_schema_version > target_schema_version:
        _fail(
            "SNAPSHOT_DOWNCAST_NOT_SUPPORTED",
            "Snapshot readers do not downcast newer schemas to older representations.",
        )

    result = deepcopy(snapshot)
    current_version = source_schema_version
    while current_version < target_schema_version:
        upcaster = _UPCASTERS.get(current_version)
        if upcaster is None:
            _fail(
                "SNAPSHOT_UPCASTER_MISSING",
                f"No upcaster is registered from snapshot schema v{current_version}.",
            )
        result = upcaster(result)
        current_version += 1
        validate_snapshot_payload(result, current_version)
    return result
