"""Versioned, system-owned Packaging sample template definition."""
from __future__ import annotations

from dataclasses import dataclass
from uuid import NAMESPACE_URL, uuid5

TEMPLATE_KEY = "packaging.line.standard"
TEMPLATE_VERSION = "1.1.0"
TEMPLATE_LABEL_EN = "Packaging line sample"
TEMPLATE_LABEL_AR = "نموذج خط تعبئة وتغليف"
TEMPLATE_NOTICE_EN = "Illustrative sample data. Not a real or industrially validated factory model."
TEMPLATE_NOTICE_AR = "بيانات توضيحية تجريبية. لا تمثل مصنعاً حقيقياً أو نموذجاً معتمداً صناعياً."


@dataclass(frozen=True, slots=True)
class AssetDefinition:
    key: str
    kind: str
    code: str
    name: str
    parent_key: str | None = None
    sequence: int | None = None
    parallel_policy: str | None = None
    layout_x: float | None = None
    layout_y: float | None = None
    is_line_entry: bool = False


_STATIONS = (
    ("station-01", "PKG-ST-01", "Receiving and inspection", False),
    ("station-02", "PKG-ST-02", "Preparation", True),
    ("station-03", "PKG-ST-03", "Filling", True),
    ("station-04", "PKG-ST-04", "Container sealing", False),
    ("station-05", "PKG-ST-05", "Labelling", True),
    ("station-06", "PKG-ST-06", "Date and batch coding", False),
    ("station-07", "PKG-ST-07", "Case packing", True),
    ("station-08", "PKG-ST-08", "Palletising and dispatch", False),
)


def asset_definitions() -> tuple[AssetDefinition, ...]:
    definitions: list[AssetDefinition] = [
        AssetDefinition(
            key="department",
            kind="department",
            code="PKG-DEP-01",
            name="Packaging Department",
        ),
        AssetDefinition(
            key="production-line",
            kind="production_line",
            code="PKG-LINE-01",
            name="Standard Packaging Line",
            parent_key="department",
        ),
    ]

    for index, (key, code, name, parallel) in enumerate(_STATIONS, start=1):
        x = float(160 + (index - 1) * 220)
        definitions.append(
            AssetDefinition(
                key=key,
                kind="station",
                code=code,
                name=name,
                parent_key="production-line",
                parallel_policy="shared_queue" if parallel else None,
                layout_x=x,
                layout_y=240.0,
                is_line_entry=index == 1,
            )
        )
        machine_count = 2 if parallel else 1
        for sequence in range(1, machine_count + 1):
            suffix = chr(ord("A") + sequence - 1)
            definitions.append(
                AssetDefinition(
                    key=f"{key}-machine-{suffix.lower()}",
                    kind="machine",
                    code=f"PKG-M-{index:02d}-{suffix}",
                    name=f"{name} machine {suffix}",
                    parent_key=key,
                    sequence=sequence,
                )
            )

    for index in range(1, len(_STATIONS)):
        x = float(160 + (index - 1) * 220 + 110)
        definitions.append(
            AssetDefinition(
                key=f"buffer-{index:02d}",
                kind="buffer",
                code=f"PKG-BUF-{index:02d}",
                name=f"Intermediate buffer {index:02d}",
                parent_key="production-line",
                layout_x=x,
                layout_y=240.0,
            )
        )

    return tuple(definitions)


def build_template_graph(organization_id: str, factory_id: str) -> tuple[list[dict], list[dict]]:
    definitions = asset_definitions()
    ids = {
        definition.key: str(
            uuid5(
                NAMESPACE_URL,
                f"idtp:{organization_id}:{factory_id}:{TEMPLATE_KEY}:{TEMPLATE_VERSION}:{definition.key}",
            )
        )
        for definition in definitions
    }

    assets = [
        {
            "id": ids[item.key],
            "kind": item.kind,
            "code": item.code,
            "name": item.name,
            "parent_id": ids[item.parent_key] if item.parent_key else None,
            "status": "active",
            "attributes": {},
            "sequence": item.sequence,
            "parallel_policy": item.parallel_policy,
            "buffer_capacity": None,
            "is_line_entry": item.is_line_entry,
            "layout_x": item.layout_x,
            "layout_y": item.layout_y,
        }
        for item in definitions
    ]

    links: list[dict] = []
    for index in range(1, len(_STATIONS)):
        station_before = f"station-{index:02d}"
        buffer = f"buffer-{index:02d}"
        station_after = f"station-{index + 1:02d}"
        links.extend(
            [
                {
                    "source_asset_id": ids[station_before],
                    "target_asset_id": ids[buffer],
                    "kind": "material_flow",
                },
                {
                    "source_asset_id": ids[buffer],
                    "target_asset_id": ids[station_after],
                    "kind": "material_flow",
                },
            ]
        )

    return assets, links
