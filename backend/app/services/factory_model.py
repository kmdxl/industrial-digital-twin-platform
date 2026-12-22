"""Transactional factory-model draft operations and domain validation."""
from __future__ import annotations

from uuid import uuid4

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.api.factory_model_schemas import FactoryModelDraftPut
from app.models import Asset, AssetType, FactoryModelDraft, FlowLink, utc_now
from app.services.audit import record_event
from app.services.asset_attributes import AssetAttributesValidationError, validate_asset_attributes


class DraftValidationError(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


class DraftRevisionConflict(Exception):
    pass


class DraftStateMissing(Exception):
    pass


_PARENT_KIND = {
    "production_line": "department",
    "station": "production_line",
    "machine": "station",
    "buffer": "production_line",
}


def _asset_dict(asset: Asset) -> dict:
    return {
        "id": asset.id,
        "kind": asset.kind,
        "code": asset.code,
        "name": asset.name,
        "parent_id": asset.parent_id,
        "status": asset.status,
        "is_line_entry": asset.is_line_entry,
        "attributes": asset.attributes or {},
        "sequence": asset.sequence,
        "parallel_policy": asset.parallel_policy,
        "buffer_capacity": asset.buffer_capacity,
        "layout_x": asset.layout_x,
        "layout_y": asset.layout_y,
    }


def read_factory_model_draft(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
) -> dict:
    draft = db.scalar(
        select(FactoryModelDraft)
        .where(
            FactoryModelDraft.organization_id == organization_id,
            FactoryModelDraft.factory_id == factory_id,
        )
        .with_for_update(read=True)
    )
    if draft is None:
        raise DraftStateMissing("The factory draft state has not been provisioned.")

    assets = db.scalars(
        select(Asset).where(
            Asset.organization_id == organization_id,
            Asset.factory_id == factory_id,
        )
    ).all()
    links = db.scalars(
        select(FlowLink).where(
            FlowLink.organization_id == organization_id,
            FlowLink.factory_id == factory_id,
        )
    ).all()

    return {
        "factory_id": factory_id,
        "revision": draft.revision,
        "assets": [_asset_dict(item) for item in sorted(assets, key=lambda row: (row.kind, row.code, row.id))],
        "flow_links": [
            {
                "source_asset_id": item.source_asset_id,
                "target_asset_id": item.target_asset_id,
                "kind": item.kind,
            }
            for item in sorted(links, key=lambda row: (row.source_asset_id, row.target_asset_id, row.kind))
        ],
    }


def _validate_graph(
    incoming: dict[str, dict],
    existing: dict[str, Asset],
    links: list[dict],
) -> dict[str, dict]:
    desired: dict[str, dict] = {}
    for asset_id, asset in existing.items():
        if asset_id in incoming:
            data = incoming[asset_id]
            if data["kind"] != asset.kind:
                raise DraftValidationError(
                    "ASSET_KIND_IMMUTABLE",
                    "An existing asset cannot change kind; archive it and create a new asset.",
                )
            desired[asset_id] = data
        else:
            data = _asset_dict(asset)
            data["status"] = "archived"
            data["is_line_entry"] = False
            desired[asset_id] = data

    for asset_id, data in incoming.items():
        if asset_id not in desired:
            desired[asset_id] = data

    codes: dict[str, str] = {}
    for asset_id, data in desired.items():
        prior = codes.get(data["code"])
        if prior is not None:
            raise DraftValidationError(
                "DUPLICATE_ASSET_CODE",
                "Every asset code must be unique within its factory, including archived assets.",
            )
        codes[data["code"]] = asset_id

    active_sequences: set[tuple[str, int]] = set()
    for _asset_id, data in desired.items():
        if data.get("is_line_entry", False) and (
            data["kind"] not in ("station", "buffer") or data["status"] != "active"
        ):
            raise DraftValidationError(
                "INVALID_LINE_ENTRY_ASSET",
                "Only active station or buffer assets can be production-line entry nodes.",
            )

        expected_parent = _PARENT_KIND.get(data["kind"])
        parent_id = data["parent_id"]
        if expected_parent is None:
            if parent_id is not None:
                raise DraftValidationError(
                    "INVALID_ASSET_PARENT",
                    "Department assets are factory-level roots and must not have a parent asset.",
                )
        else:
            if parent_id is None or parent_id not in desired:
                raise DraftValidationError(
                    "INVALID_ASSET_PARENT",
                    f"{data['kind']} assets require a parent of kind {expected_parent}.",
                )
            parent = desired[parent_id]
            if parent["kind"] != expected_parent:
                raise DraftValidationError(
                    "INVALID_ASSET_PARENT",
                    f"{data['kind']} assets must belong to a {expected_parent} asset.",
                )
            if data["status"] == "active" and parent["status"] != "active":
                raise DraftValidationError(
                    "ARCHIVED_ASSET_PARENT",
                    "An active asset cannot have an archived parent.",
                )

        if data["kind"] == "machine" and data["status"] == "active":
            key = (str(parent_id), int(data["sequence"]))
            if key in active_sequences:
                raise DraftValidationError(
                    "DUPLICATE_MACHINE_SEQUENCE",
                    "Active machine sequence values must be unique within the same station.",
                )
            active_sequences.add(key)

    # The hierarchy is a tree. Material-flow links are a separate graph and may contain cycles.
    visit_state: dict[str, int] = {}

    def visit(asset_id: str) -> None:
        state = visit_state.get(asset_id, 0)
        if state == 1:
            raise DraftValidationError("ASSET_HIERARCHY_CYCLE", "The asset parent hierarchy cannot contain cycles.")
        if state == 2:
            return
        visit_state[asset_id] = 1
        parent_id = desired[asset_id]["parent_id"]
        if parent_id is not None:
            visit(parent_id)
        visit_state[asset_id] = 2

    for asset_id in desired:
        visit(asset_id)

    active_ids = {asset_id for asset_id, data in desired.items() if data["status"] == "active"}
    unique_links: set[tuple[str, str, str]] = set()
    for link in links:
        source_id = link["source_asset_id"]
        target_id = link["target_asset_id"]
        key = (source_id, target_id, link["kind"])
        if key in unique_links:
            raise DraftValidationError("DUPLICATE_FLOW_LINK", "Duplicate material-flow links are not allowed.")
        unique_links.add(key)
        if source_id not in active_ids or target_id not in active_ids:
            raise DraftValidationError(
                "INVALID_FLOW_LINK_REFERENCE",
                "Material-flow links must reference active assets in this factory.",
            )

    return desired


def _depth(asset_id: str, desired: dict[str, dict], memo: dict[str, int]) -> int:
    if asset_id in memo:
        return memo[asset_id]
    parent_id = desired[asset_id]["parent_id"]
    memo[asset_id] = 0 if parent_id is None else _depth(parent_id, desired, memo) + 1
    return memo[asset_id]


def replace_factory_model_draft(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    expected_revision: int,
    payload: FactoryModelDraftPut,
    actor_user_id: str,
    source_ip: str | None,
) -> dict:
    draft = db.scalar(
        select(FactoryModelDraft).where(
            FactoryModelDraft.organization_id == organization_id,
            FactoryModelDraft.factory_id == factory_id,
        )
    )
    if draft is None:
        raise DraftStateMissing("The factory draft state has not been provisioned.")
    if draft.revision != expected_revision:
        raise DraftRevisionConflict

    revision_update = db.execute(
        update(FactoryModelDraft)
        .where(
            FactoryModelDraft.id == draft.id,
            FactoryModelDraft.organization_id == organization_id,
            FactoryModelDraft.factory_id == factory_id,
            FactoryModelDraft.revision == expected_revision,
        )
        .values(revision=FactoryModelDraft.revision + 1, updated_at=utc_now())
    )
    if revision_update.rowcount != 1:
        raise DraftRevisionConflict

    existing_assets = db.scalars(
        select(Asset).where(
            Asset.organization_id == organization_id,
            Asset.factory_id == factory_id,
        )
    ).all()
    existing_by_id = {item.id: item for item in existing_assets}
    incoming: dict[str, dict] = {}
    for item in payload.assets:
        asset_id = str(item.id)
        if asset_id in incoming:
            raise DraftValidationError("DUPLICATE_ASSET_ID", "Asset IDs must be unique within the submitted draft.")
        incoming[asset_id] = {
            "id": asset_id,
            "kind": item.kind,
            "code": item.code,
            "name": item.name,
            "parent_id": str(item.parent_id) if item.parent_id is not None else None,
            "status": item.status,
            "is_line_entry": (
                item.is_line_entry
                if item.is_line_entry is not None
                else existing_by_id[str(item.id)].is_line_entry
                if str(item.id) in existing_by_id
                else False
            ),
            "attributes": item.attributes,
            "sequence": item.sequence,
            "parallel_policy": item.parallel_policy,
            "buffer_capacity": item.buffer_capacity,
            "layout_x": item.layout_x,
            "layout_y": item.layout_y,
        }

    all_ids = set(incoming)
    foreign_ids = set()
    if all_ids:
        foreign_ids = set(
            db.scalars(
                select(Asset.id).where(
                    Asset.id.in_(all_ids),
                    (Asset.organization_id != organization_id) | (Asset.factory_id != factory_id),
                )
            )
        )
    if foreign_ids:
        raise DraftValidationError(
            "ASSET_ID_CONFLICT",
            "One or more submitted asset IDs cannot be used in this factory.",
        )

    links = [
        {
            "source_asset_id": str(item.source_asset_id),
            "target_asset_id": str(item.target_asset_id),
            "kind": item.kind,
        }
        for item in payload.flow_links
    ]
    desired = _validate_graph(incoming, existing_by_id, links)

    archived_ids = sorted(
        asset_id
        for asset_id, asset in existing_by_id.items()
        if asset.status == "active" and desired[asset_id]["status"] == "archived"
    )
    reactivated_ids = sorted(
        asset_id
        for asset_id, asset in existing_by_id.items()
        if asset.status == "archived" and desired[asset_id]["status"] == "active"
    )

    type_ids = dict(db.execute(select(AssetType.kind, AssetType.id)).all())
    if any(data["kind"] not in type_ids for data in desired.values()):
        raise DraftValidationError("ASSET_TYPE_MISSING", "The system asset-type catalogue is incomplete.")
    try:
        validate_asset_attributes(
            db,
            organization_id=organization_id,
            factory_id=factory_id,
            assets=list(desired.values()),
        )
    except AssetAttributesValidationError as exc:
        raise DraftValidationError(exc.code, exc.message) from exc

    # The draft row update above serializes writers for this factory. Stage changing
    # codes and active machine statuses so valid swaps do not trip immediate unique indexes.
    reserved_codes = {data["code"] for data in desired.values()}
    reserved_codes.update(item.code for item in existing_assets)
    staged_codes: set[str] = set()
    for asset in existing_assets:
        if asset.id in incoming:
            candidate = f"__idtp_tmp_{uuid4().hex}"
            while candidate in reserved_codes or candidate in staged_codes:
                candidate = f"__idtp_tmp_{uuid4().hex}"
            asset.code = candidate
            staged_codes.add(candidate)
        if asset.kind == "machine":
            asset.status = "archived"
    db.flush()

    depth_cache: dict[str, int] = {}
    new_ids = [asset_id for asset_id in desired if asset_id not in existing_by_id]
    for asset_id in sorted(new_ids, key=lambda value: (_depth(value, desired, depth_cache), value)):
        data = desired[asset_id]
        db.add(
            Asset(
                id=asset_id,
                organization_id=organization_id,
                factory_id=factory_id,
                parent_id=data["parent_id"],
                asset_type_id=type_ids[data["kind"]],
                kind=data["kind"],
                code=data["code"],
                name=data["name"],
                status=data["status"],
                attributes=data["attributes"],
                sequence=data["sequence"],
                parallel_policy=data["parallel_policy"],
                buffer_capacity=data["buffer_capacity"],
                is_line_entry=data["is_line_entry"],
                layout_x=data["layout_x"],
                layout_y=data["layout_y"],
            )
        )
    db.flush()

    for asset in existing_assets:
        data = desired[asset.id]
        asset.parent_id = data["parent_id"]
        asset.code = data["code"]
        asset.name = data["name"]
        asset.status = data["status"]
        asset.attributes = data["attributes"]
        asset.sequence = data["sequence"]
        asset.parallel_policy = data["parallel_policy"]
        asset.buffer_capacity = data["buffer_capacity"]
        asset.is_line_entry = data["is_line_entry"]
        asset.layout_x = data["layout_x"]
        asset.layout_y = data["layout_y"]

    db.flush()
    db.execute(
        delete(FlowLink).where(
            FlowLink.organization_id == organization_id,
            FlowLink.factory_id == factory_id,
        )
    )
    db.add_all(
        [
            FlowLink(
                organization_id=organization_id,
                factory_id=factory_id,
                source_asset_id=link["source_asset_id"],
                target_asset_id=link["target_asset_id"],
                kind=link["kind"],
            )
            for link in links
        ]
    )
    if archived_ids:
        record_event(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            factory_id=factory_id,
            event_type="factory_model.assets_archived",
            outcome="success",
            source_ip=source_ip,
            metadata={"asset_ids": archived_ids, "count": len(archived_ids)},
        )
    if reactivated_ids:
        record_event(
            db,
            organization_id=organization_id,
            actor_user_id=actor_user_id,
            factory_id=factory_id,
            event_type="factory_model.assets_reactivated",
            outcome="success",
            source_ip=source_ip,
            metadata={"asset_ids": reactivated_ids, "count": len(reactivated_ids)},
        )

    db.commit()
    return read_factory_model_draft(db, organization_id=organization_id, factory_id=factory_id)
