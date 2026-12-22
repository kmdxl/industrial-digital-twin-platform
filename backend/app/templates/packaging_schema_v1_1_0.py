"""Immutable Packaging template attribute schemas, version 1.1.0.

This module is versioned with the template. Do not edit it after migration 0009
ships; add a new module and template version for future schema changes.
"""
from __future__ import annotations

from uuid import NAMESPACE_URL, uuid5

TEMPLATE_KEY = "packaging.line.standard"
TEMPLATE_VERSION = "1.1.0"
JSON_SCHEMA_DRAFT = "https://json-schema.org/draft/2020-12/schema"


def _object_schema(properties: dict) -> dict:
    return {
        "$schema": JSON_SCHEMA_DRAFT,
        "type": "object",
        "properties": properties,
        "additionalProperties": False,
        "maxProperties": 12,
    }


SCHEMAS_BY_KIND = {
    "department": _object_schema({
        "description": {"type": "string", "maxLength": 500},
    }),
    "production_line": _object_schema({
        "description": {"type": "string", "maxLength": 500},
        "product_family": {"type": "string", "maxLength": 120},
    }),
    "station": _object_schema({
        "description": {"type": "string", "maxLength": 500},
        "process_label": {"type": "string", "maxLength": 120},
    }),
    "machine": _object_schema({
        "manufacturer": {"type": "string", "maxLength": 120},
        "model": {"type": "string", "maxLength": 120},
        "serial_number": {"type": "string", "maxLength": 120},
        "rated_power": {
            "type": "object",
            "properties": {
                "value": {
                    "type": "string",
                    "pattern": r"^(?:[1-9][0-9]*(?:\.[0-9]+)?|0\.[0-9]*[1-9][0-9]*)$",
                    "maxLength": 24,
                },
                "unit": {"type": "string", "enum": ["kW", "hp"]},
            },
            "required": ["value", "unit"],
            "additionalProperties": False,
        },
    }),
    "buffer": _object_schema({
        "description": {"type": "string", "maxLength": 500},
        "capacity_unit": {"type": "string", "enum": ["items", "cases", "pallets"]},
    }),
}


def schema_record_id(kind: str) -> str:
    return str(uuid5(
        NAMESPACE_URL,
        f"idtp:asset-type-template-schema:{TEMPLATE_KEY}:{TEMPLATE_VERSION}:{kind}",
    ))
