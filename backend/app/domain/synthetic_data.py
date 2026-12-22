"""Deterministic, preview-only synthetic datasets for demo factory models.

This module is deliberately independent from the simulation engine and persistence
layers. It creates template-shaped values in memory; callers must not persist these
measurements until source-kind and demo-isolation contracts are approved and implemented.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

GENERATOR_NAME = "idtp.synthetic-data"
GENERATOR_VERSION = "1.0.0"
MAX_PERIOD_DAYS = 31
MAX_PRODUCTION_CANDIDATES = 100_000
MAX_SEED = (1 << 64) - 1

_PROFILE_SETTINGS = {
    "steady": {
        "count_range": (40, 68),
        "reject_basis_points": (100, 350),
        "missing_basis_points": 500,
        "downtime_basis_points": 800,
    },
    "frequent_downtime": {
        "count_range": (18, 40),
        "reject_basis_points": (200, 550),
        "missing_basis_points": 1_000,
        "downtime_basis_points": 3_200,
    },
    "high_waste": {
        "count_range": (38, 66),
        "reject_basis_points": (1_400, 2_800),
        "missing_basis_points": 650,
        "downtime_basis_points": 1_200,
    },
    "bottleneck_station": {
        "count_range": (48, 76),
        "bottleneck_count_range": (12, 25),
        "reject_basis_points": (200, 500),
        "missing_basis_points": 700,
        "downtime_basis_points": 1_500,
    },
}
_REASON_CODES = (
    ("MICRO_STOP", "Unplanned short production interruption"),
    ("MATERIAL_SHORTAGE", "Material supply interruption"),
    ("QUALITY_CHECK", "Quality inspection interruption"),
    ("CHANGEOVER", "Product changeover interruption"),
    ("MAINTENANCE", "Planned maintenance interruption"),
)
_ASSET_FIELDS = frozenset(
    {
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
        "is_line_entry",
    }
)
_ROOT_FIELDS = frozenset({"schema_version", "factory_id", "is_demo", "assets", "flow_links"})
_FLOW_LINK_FIELDS = frozenset({"source_asset_id", "target_asset_id", "kind"})


class SyntheticDataError(ValueError):
    """Invalid model, product, parameter, or configuration for synthetic generation."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@dataclass(frozen=True, slots=True)
class SyntheticGenerationConfig:
    profile: str
    seed: int
    period_start: datetime
    period_end: datetime
    slot_minutes: int = 60


def _fail(code: str, message: str) -> None:
    raise SyntheticDataError(code, message)


def _canonical_digest(value: Any) -> str:
    try:
        encoded = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    except (TypeError, ValueError, RecursionError) as exc:
        raise SyntheticDataError("INPUT_NOT_CANONICAL", "Generator inputs must be canonical JSON values.") from exc
    return hashlib.sha256(encoded).hexdigest()


def _draw(seed: int, domain: str, *parts: Any) -> int:
    """A stable SHA-256-derived draw, independent of Python's random implementation."""
    key = json.dumps(
        [seed, domain, *parts],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return int.from_bytes(hashlib.sha256(b"IDTP-SYNTHETIC-V1\x00" + key).digest()[:8], "big")


def _between(seed: int, domain: str, parts: tuple[Any, ...], low: int, high: int) -> int:
    if high < low:
        raise ValueError("high must be greater than or equal to low")
    return low + (_draw(seed, domain, *parts) % (high - low + 1))


def _as_utc(value: datetime | str, *, label: str) -> datetime:
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str) and value:
        try:
            parsed = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
        except ValueError as exc:
            raise SyntheticDataError(
                "INVALID_TIMESTAMP",
                f"{label} must be a valid ISO timestamp with an explicit UTC offset.",
            ) from exc
    else:
        _fail("INVALID_TIMESTAMP", f"{label} must be an ISO timestamp with an explicit UTC offset.")

    if parsed.tzinfo is None or parsed.utcoffset() is None:
        _fail("NAIVE_TIMESTAMP", f"{label} must include an explicit UTC offset.")
    if parsed.microsecond % 1000:
        _fail("PRECISION_EXCEEDED", f"{label} supports millisecond precision only.")
    return parsed.astimezone(timezone.utc)


def _format_timestamp(value: datetime) -> str:
    return value.astimezone(timezone.utc).isoformat(timespec="milliseconds")


def _validate_config(config: SyntheticGenerationConfig) -> tuple[datetime, datetime]:
    if config.profile not in _PROFILE_SETTINGS:
        _fail("UNKNOWN_PROFILE", "The requested synthetic profile is not supported.")
    if isinstance(config.seed, bool) or not isinstance(config.seed, int) or not 0 <= config.seed <= MAX_SEED:
        _fail("INVALID_SEED", "Seed must be an integer between 0 and 2^64-1.")
    if (
        isinstance(config.slot_minutes, bool)
        or not isinstance(config.slot_minutes, int)
        or not 5 <= config.slot_minutes <= 1_440
    ):
        _fail("INVALID_SLOT_SIZE", "slot_minutes must be an integer between 5 and 1440.")

    start = _as_utc(config.period_start, label="period_start")
    end = _as_utc(config.period_end, label="period_end")
    if end <= start:
        _fail("INVALID_PERIOD", "period_end must be later than period_start.")
    if end - start > timedelta(days=MAX_PERIOD_DAYS):
        _fail("PERIOD_TOO_LARGE", f"Synthetic previews are limited to {MAX_PERIOD_DAYS} days.")
    return start, end


def _normalise_snapshot(
    snapshot: Any,
) -> tuple[str, list[dict[str, str]], dict[str, Any], set[str]]:
    if not isinstance(snapshot, dict) or set(snapshot) != _ROOT_FIELDS:
        _fail("INVALID_MODEL_SNAPSHOT", "A current factory model snapshot is required.")
    if snapshot.get("schema_version") != 2:
        _fail("UNSUPPORTED_MODEL_SNAPSHOT", "Synthetic generation requires factory model snapshot schema v2.")
    if not isinstance(snapshot.get("factory_id"), str) or not snapshot["factory_id"]:
        _fail("INVALID_MODEL_SNAPSHOT", "The snapshot factory identifier is invalid.")
    if snapshot.get("is_demo") is not True:
        _fail("DEMO_FACTORY_REQUIRED", "Synthetic generation is permitted only for a demo factory.")
    if not isinstance(snapshot.get("assets"), list) or not isinstance(snapshot.get("flow_links"), list):
        _fail("INVALID_MODEL_SNAPSHOT", "Snapshot assets and flow_links must be arrays.")

    assets: list[dict[str, Any]] = []
    asset_ids: set[str] = set()
    asset_codes: set[str] = set()
    for item in snapshot["assets"]:
        if not isinstance(item, dict) or set(item) != _ASSET_FIELDS:
            _fail("INVALID_MODEL_SNAPSHOT", "Every asset must match the current computational snapshot schema.")
        if any(not isinstance(item.get(field), str) or not item[field] for field in ("id", "kind", "code", "name")):
            _fail("INVALID_MODEL_SNAPSHOT", "Asset identifiers, kinds, codes, and names must be non-empty strings.")
        if item["id"] in asset_ids or item["code"] in asset_codes:
            _fail("INVALID_MODEL_SNAPSHOT", "Asset identifiers and factory codes must be unique.")
        if item["kind"] not in {"department", "production_line", "station", "machine", "buffer"}:
            _fail("INVALID_MODEL_SNAPSHOT", "Snapshot contains an unsupported asset kind.")
        if item["status"] not in {"active", "archived"}:
            _fail("INVALID_MODEL_SNAPSHOT", "Snapshot contains an unsupported asset status.")
        if item["parent_id"] is not None and not isinstance(item["parent_id"], str):
            _fail("INVALID_MODEL_SNAPSHOT", "Asset parent_id must be a string or null.")
        if not isinstance(item["attributes"], dict) or type(item["is_line_entry"]) is not bool:
            _fail("INVALID_MODEL_SNAPSHOT", "Asset attributes and line-entry marker are invalid.")
        asset_ids.add(item["id"])
        asset_codes.add(item["code"])
        assets.append(dict(item))

    links: list[dict[str, str]] = []
    for link in snapshot["flow_links"]:
        if (
            not isinstance(link, dict)
            or set(link) != _FLOW_LINK_FIELDS
            or any(not isinstance(link.get(field), str) or not link[field] for field in _FLOW_LINK_FIELDS)
        ):
            _fail("INVALID_MODEL_SNAPSHOT", "Every flow link must match the current snapshot schema.")
        if link["source_asset_id"] not in asset_ids or link["target_asset_id"] not in asset_ids:
            _fail("INVALID_MODEL_SNAPSHOT", "Flow links must reference assets in the same snapshot.")
        links.append(dict(link))

    active = {item["id"]: item for item in assets if item["status"] == "active"}
    all_machine_ids = {item["id"] for item in assets if item["kind"] == "machine"}
    machines: list[dict[str, str]] = []
    for item in active.values():
        if item["kind"] != "machine":
            continue
        station = active.get(item["parent_id"])
        line = active.get(station["parent_id"]) if station and station["kind"] == "station" else None
        if station is None or station["kind"] != "station" or line is None or line["kind"] != "production_line":
            continue
        machines.append(
            {
                "id": item["id"],
                "code": item["code"],
                "station_id": station["id"],
                "station_code": station["code"],
                "line_id": line["id"],
                "line_code": line["code"],
            }
        )
    machines.sort(key=lambda item: (item["code"], item["id"]))
    if not machines:
        _fail("NO_ACTIVE_MACHINES", "The demo model has no active machines under production stations.")

    ordered_snapshot = {
        "schema_version": 2,
        "factory_id": snapshot["factory_id"],
        "is_demo": True,
        "assets": sorted(assets, key=lambda item: (item["kind"], item["code"], item["id"])),
        "flow_links": sorted(
            links,
            key=lambda item: (item["source_asset_id"], item["target_asset_id"], item["kind"]),
        ),
    }
    return snapshot["factory_id"], machines, ordered_snapshot, all_machine_ids


def _normalise_products(products: list[dict[str, Any]], *, factory_id: str) -> list[dict[str, str]]:
    if not isinstance(products, list):
        _fail("INVALID_PRODUCTS", "Products must be provided as a list.")
    result: list[dict[str, str]] = []
    identifiers: set[str] = set()
    codes: set[str] = set()
    for item in products:
        if not isinstance(item, dict):
            _fail("INVALID_PRODUCTS", "Every product must be an object.")
        identifier = item.get("id")
        code = item.get("code")
        unit = item.get("unit")
        if item.get("factory_id") != factory_id:
            _fail("PRODUCT_FACTORY_MISMATCH", "Every product must belong to the snapshot factory.")
        if not all(isinstance(value, str) and value.strip() for value in (identifier, code, unit)):
            _fail("INVALID_PRODUCTS", "Product id, code, and unit must be non-empty strings.")
        if identifier in identifiers or code in codes:
            _fail("INVALID_PRODUCTS", "Product ids and codes must be unique.")
        identifiers.add(identifier)
        codes.add(code)
        result.append({"id": identifier, "code": code, "unit": unit})
    result.sort(key=lambda item: (item["code"], item["id"]))
    if not result:
        _fail("NO_PRODUCTS", "At least one existing product is required for synthetic generation.")
    return result


def _normalise_parameters(
    parameters: list[dict[str, Any]],
    *,
    factory_id: str,
    machine_ids: set[str],
    product_ids: set[str],
) -> list[dict[str, Any]]:
    if not isinstance(parameters, list):
        _fail("INVALID_PARAMETERS", "Machine-product parameters must be provided as a list.")

    result: list[dict[str, Any]] = []
    by_pair: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in parameters:
        if not isinstance(item, dict):
            _fail("INVALID_PARAMETERS", "Every machine-product parameter must be an object.")
        machine_id = item.get("machine_asset_id")
        product_id = item.get("product_id")
        cycle_time = item.get("ideal_cycle_time_ms")
        if item.get("factory_id") != factory_id:
            _fail("PARAMETER_FACTORY_MISMATCH", "Every parameter must belong to the snapshot factory.")
        if not isinstance(machine_id, str) or machine_id not in machine_ids:
            _fail("PARAMETER_REFERENCE_INVALID", "A parameter references a machine outside this snapshot.")
        if not isinstance(product_id, str) or product_id not in product_ids:
            _fail("PARAMETER_REFERENCE_INVALID", "A parameter references a product outside this input.")
        if isinstance(cycle_time, bool) or not isinstance(cycle_time, int) or cycle_time < 1:
            _fail("INVALID_CYCLE_TIME", "ideal_cycle_time_ms must be a positive integer.")
        start = _as_utc(item.get("effective_from"), label="effective_from")
        end_value = item.get("effective_to")
        end = _as_utc(end_value, label="effective_to") if end_value is not None else None
        if end is not None and end <= start:
            _fail("PARAMETER_PERIOD_ORDER", "Parameter effective_to must be later than effective_from.")
        normalized = {
            "machine_asset_id": machine_id,
            "product_id": product_id,
            "ideal_cycle_time_ms": cycle_time,
            "effective_from": start,
            "effective_to": end,
        }
        by_pair.setdefault((machine_id, product_id), []).append(normalized)
        result.append(normalized)

    for pair, rows in by_pair.items():
        ordered = sorted(rows, key=lambda item: item["effective_from"])
        for previous, current in zip(ordered, ordered[1:]):
            if previous["effective_to"] is None or current["effective_from"] < previous["effective_to"]:
                _fail(
                    "PARAMETER_PERIOD_OVERLAP",
                    f"Machine-product parameter periods overlap for pair {pair[0]} / {pair[1]}.",
                )

    result.sort(
        key=lambda item: (
            item["machine_asset_id"],
            item["product_id"],
            item["effective_from"],
            item["ideal_cycle_time_ms"],
        )
    )
    return result


def _effective_parameter(rows: list[dict[str, Any]], *, start: datetime, end: datetime) -> dict[str, Any] | None:
    for item in rows:
        effective_to = item["effective_to"]
        if item["effective_from"] <= start and (effective_to is None or end <= effective_to):
            return item
    return None


def _event_record(
    *,
    seed: int,
    profile: str,
    machine: dict[str, str],
    slot_index: int,
    slot_start: datetime,
    slot_end: datetime,
) -> dict[str, str] | None:
    threshold = _PROFILE_SETTINGS[profile]["downtime_basis_points"]
    if _draw(seed, "downtime-presence", machine["code"], slot_index) % 10_000 >= threshold:
        return None

    slot_seconds = int((slot_end - slot_start).total_seconds())
    offset_limit = max(0, min(10, int((slot_seconds - 1) // 60)))
    offset_minutes = _between(seed, "downtime-offset", (machine["code"], slot_index), 0, offset_limit)
    event_start = slot_start + timedelta(minutes=offset_minutes)
    remaining_seconds = max(1, int((slot_end - event_start).total_seconds()))
    duration_seconds = min(
        _between(seed, "downtime-duration", (machine["code"], slot_index), 5, 30) * 60,
        remaining_seconds,
    )
    event_end = event_start + timedelta(seconds=duration_seconds)
    reason_index = _draw(seed, "downtime-reason", machine["code"], slot_index) % len(_REASON_CODES)
    reason_code, reason_text = _REASON_CODES[reason_index]
    category = (
        "planned"
        if _draw(seed, "downtime-category", machine["code"], slot_index) % 10_000 < 1_200
        else "unplanned"
    )
    return {
        "machine_code": machine["code"],
        "start_time": _format_timestamp(event_start),
        "end_time": _format_timestamp(event_end),
        "category": category,
        "reason_code": reason_code,
        "reason_text": reason_text,
    }


def generate_synthetic_preview(
    *,
    snapshot: dict[str, Any],
    products: list[dict[str, Any]],
    parameters: list[dict[str, Any]],
    config: SyntheticGenerationConfig,
) -> dict[str, Any]:
    """Create a deterministic, in-memory preview; this function performs no persistence."""
    start, end = _validate_config(config)
    factory_id, machines, ordered_snapshot, all_machine_ids = _normalise_snapshot(snapshot)
    normalized_products = _normalise_products(products, factory_id=factory_id)
    normalized_parameters = _normalise_parameters(
        parameters,
        factory_id=factory_id,
        machine_ids=all_machine_ids,
        product_ids={item["id"] for item in normalized_products},
    )

    product_by_id = {item["id"]: item for item in normalized_products}
    machine_product_rows: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for item in normalized_parameters:
        machine_product_rows.setdefault((item["machine_asset_id"], item["product_id"]), []).append(item)

    stations_with_machines = sorted({item["station_code"] for item in machines})
    bottleneck_station = None
    if config.profile == "bottleneck_station":
        bottleneck_station = stations_with_machines[
            _draw(config.seed, "bottleneck-station", factory_id) % len(stations_with_machines)
        ]

    slots: list[tuple[int, datetime, datetime]] = []
    cursor = start
    slot_index = 0
    step = timedelta(minutes=config.slot_minutes)
    while cursor < end:
        slot_end = min(cursor + step, end)
        slots.append((slot_index, cursor, slot_end))
        cursor = slot_end
        slot_index += 1

    candidates = 0
    active_pairs: list[tuple[dict[str, str], dict[str, str], list[dict[str, Any]]]] = []
    for machine in machines:
        for product in normalized_products:
            rows = machine_product_rows.get((machine["id"], product["id"]), [])
            if rows and any(
                item["effective_from"] < end
                and (item["effective_to"] is None or item["effective_to"] > start)
                for item in rows
            ):
                active_pairs.append((machine, product, rows))
                candidates += len(slots)

    if not active_pairs:
        _fail(
            "NO_ELIGIBLE_MACHINE_PRODUCTS",
            "No machine/product pair has an effective ideal cycle-time parameter in the requested period.",
        )
    if candidates > MAX_PRODUCTION_CANDIDATES:
        _fail(
            "PREVIEW_TOO_LARGE",
            f"The requested preview exceeds {MAX_PRODUCTION_CANDIDATES} potential production rows.",
        )

    settings = _PROFILE_SETTINGS[config.profile]
    production_records: list[dict[str, Any]] = []
    measurement_gaps = 0
    available_parameter_slots = 0
    for machine, product, rows in active_pairs:
        for index, slot_start, slot_end in slots:
            if _effective_parameter(rows, start=slot_start, end=slot_end) is None:
                continue
            available_parameter_slots += 1
            gap_draw = _draw(
                config.seed,
                "measurement-gap",
                machine["code"],
                product["code"],
                index,
            ) % 10_000
            if gap_draw < settings["missing_basis_points"]:
                measurement_gaps += 1
                continue

            low, high = settings["count_range"]
            if config.profile == "bottleneck_station" and machine["station_code"] == bottleneck_station:
                low, high = settings["bottleneck_count_range"]
            total_count = _between(
                config.seed,
                "production-count",
                (machine["code"], product["code"], index, config.profile),
                low,
                high,
            )
            reject_low, reject_high = settings["reject_basis_points"]
            reject_basis_points = _between(
                config.seed,
                "reject-rate",
                (machine["code"], product["code"], index, config.profile),
                reject_low,
                reject_high,
            )
            reject_count = min(total_count, (total_count * reject_basis_points) // 10_000)
            production_records.append(
                {
                    "line_code": machine["line_code"],
                    "machine_code": machine["code"],
                    "product_code": product["code"],
                    "period_start": _format_timestamp(slot_start),
                    "period_end": _format_timestamp(slot_end),
                    "total_count": total_count,
                    "good_count": total_count - reject_count,
                    "reject_count": reject_count,
                    "unit": product["unit"],
                }
            )

    downtime_events = [
        event
        for machine in machines
        for index, slot_start, slot_end in slots
        if (
            event := _event_record(
                seed=config.seed,
                profile=config.profile,
                machine=machine,
                slot_index=index,
                slot_start=slot_start,
                slot_end=slot_end,
            )
        )
        is not None
    ]
    production_records.sort(
        key=lambda item: (
            item["machine_code"],
            item["product_code"],
            item["period_start"],
            item["period_end"],
        )
    )
    downtime_events.sort(key=lambda item: (item["machine_code"], item["start_time"], item["end_time"]))

    snapshot_digest = _canonical_digest(ordered_snapshot)
    parameter_digest_rows = [
        {
            "machine_asset_id": item["machine_asset_id"],
            "product_id": item["product_id"],
            "ideal_cycle_time_ms": item["ideal_cycle_time_ms"],
            "effective_from": _format_timestamp(item["effective_from"]),
            "effective_to": _format_timestamp(item["effective_to"]) if item["effective_to"] else None,
        }
        for item in normalized_parameters
    ]
    configuration_digest = _canonical_digest(
        {
            "generator": GENERATOR_NAME,
            "generator_version": GENERATOR_VERSION,
            "profile": config.profile,
            "seed": config.seed,
            "period_start": _format_timestamp(start),
            "period_end": _format_timestamp(end),
            "slot_minutes": config.slot_minutes,
            "snapshot_digest": snapshot_digest,
            "products": normalized_products,
            "parameters": parameter_digest_rows,
        }
    )

    return {
        "preview_only": True,
        "data_label": "synthetic_preview",
        "provenance": {
            "generator": GENERATOR_NAME,
            "generator_version": GENERATOR_VERSION,
            "profile": config.profile,
            "seed": config.seed,
            "configuration_digest": configuration_digest,
            "model_snapshot_digest": snapshot_digest,
        },
        "period": {
            "start": _format_timestamp(start),
            "end": _format_timestamp(end),
            "slot_minutes": config.slot_minutes,
        },
        "summary": {
            "eligible_machine_product_pairs": len(active_pairs),
            "available_parameter_slots": available_parameter_slots,
            "production_records": len(production_records),
            "measurement_gaps": measurement_gaps,
            "downtime_events": len(downtime_events),
            "bottleneck_station_code": bottleneck_station,
        },
        "production_records": production_records,
        "downtime_events": downtime_events,
    }
