from __future__ import annotations

import ast
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from app.domain.synthetic_data import (
    SyntheticDataError,
    SyntheticGenerationConfig,
    generate_synthetic_preview,
)

UTC = timezone.utc
START = datetime(2026, 12, 1, tzinfo=UTC)
FACTORY_ID = "factory-demo-01"
PRODUCT_ID = "product-01"


def _asset(
    identifier: str,
    kind: str,
    code: str,
    parent_id: str | None,
) -> dict:
    return {
        "id": identifier,
        "kind": kind,
        "code": code,
        "name": code,
        "parent_id": parent_id,
        "status": "active",
        "attributes": {},
        "sequence": 1 if kind == "machine" else None,
        "parallel_policy": "shared_queue" if kind == "station" else None,
        "buffer_capacity": None,
        "is_line_entry": kind == "station" and code == "ST-01",
    }


def _inputs():
    department = _asset("department-01", "department", "DEP-01", None)
    line = _asset("line-01", "production_line", "LINE-01", department["id"])
    station_a = _asset("station-01", "station", "ST-01", line["id"])
    station_b = _asset("station-02", "station", "ST-02", line["id"])
    machine_a = _asset("machine-01", "machine", "MC-01", station_a["id"])
    machine_b = _asset("machine-02", "machine", "MC-02", station_b["id"])
    snapshot = {
        "schema_version": 2,
        "factory_id": FACTORY_ID,
        "is_demo": True,
        "assets": [department, line, station_a, station_b, machine_a, machine_b],
        "flow_links": [],
    }
    products = [
        {
            "id": PRODUCT_ID,
            "factory_id": FACTORY_ID,
            "code": "SKU-01",
            "unit": "pcs",
        }
    ]
    parameters = [
        {
            "factory_id": FACTORY_ID,
            "machine_asset_id": machine_a["id"],
            "product_id": PRODUCT_ID,
            "ideal_cycle_time_ms": 1_250,
            "effective_from": "2026-11-01T00:00:00+00:00",
            "effective_to": None,
        },
        {
            "factory_id": FACTORY_ID,
            "machine_asset_id": machine_b["id"],
            "product_id": PRODUCT_ID,
            "ideal_cycle_time_ms": 1_500,
            "effective_from": "2026-11-01T00:00:00+00:00",
            "effective_to": None,
        },
    ]
    return snapshot, products, parameters


def _config(profile: str = "steady", *, days: int = 7, seed: int = 20261222) -> SyntheticGenerationConfig:
    return SyntheticGenerationConfig(
        profile=profile,
        seed=seed,
        period_start=START,
        period_end=START + timedelta(days=days),
        slot_minutes=60,
    )


def _generate(profile: str = "steady", *, days: int = 7, seed: int = 20261222):
    snapshot, products, parameters = _inputs()
    return generate_synthetic_preview(
        snapshot=snapshot,
        products=products,
        parameters=parameters,
        config=_config(profile, days=days, seed=seed),
    )


def test_synthetic_preview_is_deterministic_and_input_order_independent():
    snapshot, products, parameters = _inputs()
    first = generate_synthetic_preview(
        snapshot=snapshot,
        products=products,
        parameters=parameters,
        config=_config(),
    )
    reordered_snapshot = deepcopy(snapshot)
    reordered_snapshot["assets"].reverse()
    second = generate_synthetic_preview(
        snapshot=reordered_snapshot,
        products=list(reversed(products)),
        parameters=list(reversed(parameters)),
        config=_config(),
    )

    assert first == second
    assert first["preview_only"] is True
    assert first["data_label"] == "synthetic_preview"
    assert first["provenance"]["generator_version"] == "1.0.0"
    assert len(first["provenance"]["configuration_digest"]) == 64
    assert len(first["provenance"]["model_snapshot_digest"]) == 64


def test_all_profiles_generate_template_shaped_records_and_measurement_gaps():
    for profile in ("steady", "frequent_downtime", "high_waste", "bottleneck_station"):
        dataset = _generate(profile)
        assert dataset["production_records"]
        assert dataset["summary"]["available_parameter_slots"] > 0
        assert dataset["summary"]["measurement_gaps"] > 0
        assert dataset["summary"]["production_records"] == len(dataset["production_records"])
        assert dataset["summary"]["downtime_events"] == len(dataset["downtime_events"])

        for row in dataset["production_records"]:
            assert set(row) == {
                "line_code",
                "machine_code",
                "product_code",
                "period_start",
                "period_end",
                "total_count",
                "good_count",
                "reject_count",
                "unit",
            }
            assert row["total_count"] >= row["good_count"] >= 0
            assert row["reject_count"] == row["total_count"] - row["good_count"]
            assert row["unit"] == "pcs"
            assert datetime.fromisoformat(row["period_start"]) < datetime.fromisoformat(row["period_end"])

        for event in dataset["downtime_events"]:
            assert event["category"] in {"planned", "unplanned"}
            assert datetime.fromisoformat(event["start_time"]) < datetime.fromisoformat(event["end_time"])


def test_profiles_have_distinct_waste_downtime_and_bottleneck_characteristics():
    steady = _generate("steady", days=14)
    frequent = _generate("frequent_downtime", days=14)
    high_waste = _generate("high_waste", days=14)
    bottleneck = _generate("bottleneck_station", days=14)

    assert len(frequent["downtime_events"]) > len(steady["downtime_events"])

    steady_reject_rate = sum(row["reject_count"] for row in steady["production_records"]) / sum(
        row["total_count"] for row in steady["production_records"]
    )
    waste_reject_rate = sum(row["reject_count"] for row in high_waste["production_records"]) / sum(
        row["total_count"] for row in high_waste["production_records"]
    )
    assert waste_reject_rate > steady_reject_rate

    bottleneck_code = bottleneck["summary"]["bottleneck_station_code"]
    assert bottleneck_code in {"ST-01", "ST-02"}
    totals_by_station: dict[str, list[int]] = {"ST-01": [], "ST-02": []}
    machine_station = {"MC-01": "ST-01", "MC-02": "ST-02"}
    for row in bottleneck["production_records"]:
        totals_by_station[machine_station[row["machine_code"]]].append(row["total_count"])
    bottleneck_average = sum(totals_by_station[bottleneck_code]) / len(totals_by_station[bottleneck_code])
    other_code = "ST-02" if bottleneck_code == "ST-01" else "ST-01"
    other_average = sum(totals_by_station[other_code]) / len(totals_by_station[other_code])
    assert bottleneck_average < other_average


def test_bottleneck_station_uses_only_machine_product_pairs_with_active_parameters():
    snapshot, products, parameters = _inputs()
    dataset = generate_synthetic_preview(
        snapshot=snapshot,
        products=products,
        parameters=parameters[:1],
        config=_config("bottleneck_station"),
    )

    assert dataset["summary"]["bottleneck_station_code"] == "ST-01"
    assert dataset["summary"]["eligible_machine_product_pairs"] == 1
    assert dataset["production_records"]
    assert {row["machine_code"] for row in dataset["production_records"]} == {"MC-01"}
    assert all(12 <= row["total_count"] <= 25 for row in dataset["production_records"])


def test_generator_requires_demo_factory_current_snapshot_and_active_machine_pair():
    snapshot, products, parameters = _inputs()
    snapshot["is_demo"] = False
    with pytest.raises(SyntheticDataError) as error:
        generate_synthetic_preview(
            snapshot=snapshot,
            products=products,
            parameters=parameters,
            config=_config(),
        )
    assert error.value.code == "DEMO_FACTORY_REQUIRED"

    snapshot, products, parameters = _inputs()
    snapshot["schema_version"] = 1
    with pytest.raises(SyntheticDataError) as error:
        generate_synthetic_preview(
            snapshot=snapshot,
            products=products,
            parameters=parameters,
            config=_config(),
        )
    assert error.value.code == "UNSUPPORTED_MODEL_SNAPSHOT"

    snapshot, products, _parameters = _inputs()
    with pytest.raises(SyntheticDataError) as error:
        generate_synthetic_preview(
            snapshot=snapshot,
            products=products,
            parameters=[],
            config=_config(),
        )
    assert error.value.code == "NO_ELIGIBLE_MACHINE_PRODUCTS"


def test_parameter_effective_window_gates_complete_slots_without_splitting():
    snapshot, products, parameters = _inputs()
    parameters[0]["effective_from"] = (START + timedelta(hours=2)).isoformat()
    parameters[0]["effective_to"] = (START + timedelta(hours=4)).isoformat()
    dataset = generate_synthetic_preview(
        snapshot=snapshot,
        products=products,
        parameters=parameters,
        config=_config(days=1),
    )
    machine_a_rows = [row for row in dataset["production_records"] if row["machine_code"] == "MC-01"]
    assert len(machine_a_rows) <= 2
    assert all(
        datetime.fromisoformat(row["period_start"]) >= START + timedelta(hours=2)
        and datetime.fromisoformat(row["period_end"]) <= START + timedelta(hours=4)
        for row in machine_a_rows
    )


def test_generator_rejects_overlapping_parameters_and_unbounded_preview():
    snapshot, products, parameters = _inputs()
    overlapping = dict(parameters[0])
    overlapping["effective_from"] = (START + timedelta(hours=1)).isoformat()
    parameters.append(overlapping)
    with pytest.raises(SyntheticDataError) as error:
        generate_synthetic_preview(
            snapshot=snapshot,
            products=products,
            parameters=parameters,
            config=_config(),
        )
    assert error.value.code == "PARAMETER_PERIOD_OVERLAP"

    snapshot, products, parameters = _inputs()
    with pytest.raises(SyntheticDataError) as error:
        generate_synthetic_preview(
            snapshot=snapshot,
            products=products,
            parameters=parameters,
            config=SyntheticGenerationConfig(
                profile="steady",
                seed=1,
                period_start=START,
                period_end=START + timedelta(days=32),
            ),
        )
    assert error.value.code == "PERIOD_TOO_LARGE"


def test_generator_has_no_simulation_or_database_dependencies():
    source_path = Path(__file__).parents[1] / "app" / "domain" / "synthetic_data.py"
    tree = ast.parse(source_path.read_text(encoding="utf-8"))
    imported_modules = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported_modules.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported_modules.append(node.module or "")

    assert not any("simulation" in name for name in imported_modules)
    assert not any(name.startswith(("sqlalchemy", "app.models", "app.services")) for name in imported_modules)
