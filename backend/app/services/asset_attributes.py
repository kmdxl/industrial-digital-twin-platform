"""Validation for system-owned, versioned factory-model attribute schemas."""
from __future__ import annotations

import json
from functools import lru_cache
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    ASSET_KINDS,
    AssetType,
    AssetTypeTemplateSchema,
    FactoryModelTemplateApplication,
)


class AssetAttributesValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


@lru_cache(maxsize=64)
def _compiled_validator(schema_json: str) -> Draft202012Validator:
    schema = json.loads(schema_json)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def _attribute_path(parts: list[Any]) -> str:
    path = "attributes"
    for part in parts:
        path += f"[{part}]" if isinstance(part, int) else f".{part}"
    return path


def _safe_reason(error: Any) -> str:
    reasons = {
        "type": "has an invalid type",
        "enum": "contains a value not allowed by the template",
        "const": "contains a value not allowed by the template",
        "additionalProperties": "contains an unsupported field",
        "required": "is missing a required field",
        "minimum": "is below the allowed minimum",
        "exclusiveMinimum": "does not exceed the required minimum",
        "maximum": "exceeds the allowed maximum",
        "maxLength": "exceeds the allowed text length",
        "maxProperties": "contains too many fields",
    }
    return reasons.get(error.validator, "does not satisfy the template schema")


def validate_asset_attributes(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    assets: list[dict[str, Any]] | Any,
) -> None:
    """Select schemas only from the factory's immutable template-application marker."""
    asset_types = db.scalars(select(AssetType)).all()
    base_schemas = {item.kind: item.attribute_schema for item in asset_types}
    if set(base_schemas) != set(ASSET_KINDS):
        raise AssetAttributesValidationError(
            "ASSET_TYPE_CATALOGUE_INCOMPLETE",
            "The system asset-type catalogue is incomplete; attribute validation is unavailable.",
        )

    applications = db.scalars(
        select(FactoryModelTemplateApplication).where(
            FactoryModelTemplateApplication.organization_id == organization_id,
            FactoryModelTemplateApplication.factory_id == factory_id,
        )
    ).all()
    if len(applications) > 1:
        raise AssetAttributesValidationError(
            "TEMPLATE_APPLICATION_STATE_INVALID",
            "The factory has more than one template-application marker; refusing to guess an attribute schema.",
        )

    schemas = base_schemas
    if applications:
        application = applications[0]
        rows = db.scalars(
            select(AssetTypeTemplateSchema).where(
                AssetTypeTemplateSchema.template_key == application.template_key,
                AssetTypeTemplateSchema.template_version == application.template_version,
            )
        ).all()
        template_schemas = {item.kind: item.attribute_schema for item in rows}
        if set(template_schemas) != set(ASSET_KINDS):
            raise AssetAttributesValidationError(
                "ASSET_TYPE_TEMPLATE_SCHEMA_MISSING",
                "The system schema for the applied template version is incomplete; refusing to save or publish.",
            )
        schemas = template_schemas

    validators: dict[str, Draft202012Validator] = {}
    for kind, schema in schemas.items():
        try:
            schema_json = json.dumps(
                schema,
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
                allow_nan=False,
            )
            validators[kind] = _compiled_validator(schema_json)
        except (TypeError, ValueError, SchemaError) as exc:
            raise AssetAttributesValidationError(
                "ASSET_TYPE_SCHEMA_INVALID",
                f"The system attribute schema for {kind} is invalid; refusing to save or publish.",
            ) from exc

    for asset in assets:
        kind = asset.get("kind")
        attributes = asset.get("attributes") or {}
        validator = validators.get(kind)
        if validator is None:
            raise AssetAttributesValidationError(
                "ASSET_TYPE_SCHEMA_MISSING",
                "An asset kind has no system-owned attribute schema.",
            )
        errors = sorted(
            validator.iter_errors(attributes),
            key=lambda error: (repr(tuple(error.absolute_path)), str(error.validator)),
        )
        if errors:
            error = errors[0]
            raise AssetAttributesValidationError(
                "INVALID_ASSET_ATTRIBUTES",
                f"{kind} attributes {_attribute_path(list(error.absolute_path))}: {_safe_reason(error)}.",
            )
