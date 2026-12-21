"""Pydantic contracts for the revisioned factory-model draft API."""
from __future__ import annotations

from typing import Any, Literal
from uuid import UUID

import pydantic

AssetKind = Literal["department", "production_line", "station", "machine", "buffer"]
AssetStatus = Literal["active", "archived"]


class AssetDraftInput(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")

    id: UUID
    kind: AssetKind
    code: str = pydantic.Field(min_length=1, max_length=64)
    name: str = pydantic.Field(min_length=1, max_length=160)
    parent_id: UUID | None = None
    status: AssetStatus = "active"
    is_line_entry: pydantic.StrictBool | None = None
    attributes: dict[str, Any] = pydantic.Field(default_factory=dict)
    sequence: pydantic.StrictInt | None = None
    parallel_policy: str | None = pydantic.Field(default=None, max_length=40)
    buffer_capacity: pydantic.StrictInt | None = None
    layout_x: pydantic.FiniteFloat | None = None
    layout_y: pydantic.FiniteFloat | None = None

    @pydantic.field_validator("code", "name")
    @classmethod
    def trim_required_text(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("must contain non-whitespace characters")
        return value

    @pydantic.field_validator("parallel_policy")
    @classmethod
    def normalize_parallel_policy(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        if not normalized:
            raise ValueError("parallel_policy must be null or a non-empty value")
        return normalized

    @pydantic.model_validator(mode="after")
    def validate_kind_fields(self) -> "AssetDraftInput":
        if self.is_line_entry and (
            self.kind not in ("station", "buffer") or self.status != "active"
        ):
            raise ValueError("is_line_entry is only valid for active station or buffer assets")

        if self.kind == "machine":
            if self.sequence is None or self.sequence < 1:
                raise ValueError("machine sequence must be an integer greater than or equal to 1")
        elif self.sequence is not None:
            raise ValueError("sequence is only valid for machine assets")

        if self.kind == "buffer":
            if self.buffer_capacity is not None and self.buffer_capacity < 1:
                raise ValueError("buffer_capacity must be a positive integer when provided")
        elif self.buffer_capacity is not None:
            raise ValueError("buffer_capacity is only valid for buffer assets")

        if self.kind != "station" and self.parallel_policy is not None:
            raise ValueError("parallel_policy is only valid for station assets")

        if (self.layout_x is None) != (self.layout_y is None):
            raise ValueError("layout_x and layout_y must either both be set or both be null")

        if self.attributes:
            raise ValueError("attributes must be empty until a template-specific schema is defined")
        return self


class FlowLinkDraftInput(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")

    source_asset_id: UUID
    target_asset_id: UUID
    kind: Literal["material_flow"] = "material_flow"


class FactoryModelDraftPut(pydantic.BaseModel):
    model_config = pydantic.ConfigDict(extra="forbid")

    assets: list[AssetDraftInput] = pydantic.Field(max_length=5000)
    flow_links: list[FlowLinkDraftInput] = pydantic.Field(max_length=20000)
