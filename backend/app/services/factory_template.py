"""Transactional application of the versioned Packaging sample template."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Asset,
    AssetType,
    AssetTypeTemplateSchema,
    Factory,
    FactoryModelDraft,
    FactoryModelTemplateApplication,
    FlowLink,
    utc_now,
)
from app.services.audit import record_event
from app.services.factory_model import DraftStateMissing, read_factory_model_draft
from app.templates.packaging import (
    TEMPLATE_KEY,
    TEMPLATE_LABEL_AR,
    TEMPLATE_LABEL_EN,
    TEMPLATE_NOTICE_AR,
    TEMPLATE_NOTICE_EN,
    TEMPLATE_VERSION,
    build_template_graph,
)


class TemplateApplicationConflict(Exception):
    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(message)


def _response(
    *,
    draft: dict,
    application: FactoryModelTemplateApplication,
    idempotent_replay: bool,
) -> dict:
    return {
        "template": {
            "key": application.template_key,
            "version": application.template_version,
            "label": {"en": TEMPLATE_LABEL_EN, "ar": TEMPLATE_LABEL_AR},
            "is_sample_data": True,
            "notice": {"en": TEMPLATE_NOTICE_EN, "ar": TEMPLATE_NOTICE_AR},
        },
        "application": {
            "id": application.id,
            "applied_revision": application.applied_revision,
            "idempotent_replay": idempotent_replay,
        },
        "draft": draft,
    }


def apply_packaging_template(
    db: Session,
    *,
    organization_id: str,
    factory_id: str,
    actor_user_id: str,
    source_ip: str | None,
) -> dict:
    # The draft row is the per-factory serialization point shared with A2 writes.
    draft_row = db.scalar(
        select(FactoryModelDraft)
        .where(
            FactoryModelDraft.organization_id == organization_id,
            FactoryModelDraft.factory_id == factory_id,
        )
        .with_for_update()
    )
    if draft_row is None:
        raise DraftStateMissing("The factory draft state has not been provisioned.")

    factory = db.scalar(
        select(Factory)
        .where(
            Factory.organization_id == organization_id,
            Factory.id == factory_id,
            Factory.status == "active",
        )
        .with_for_update()
    )
    if factory is None:
        raise TemplateApplicationConflict(
            "FACTORY_NOT_FOUND",
            "The factory is not available for template application.",
        )

    existing_application = db.scalar(
        select(FactoryModelTemplateApplication).where(
            FactoryModelTemplateApplication.organization_id == organization_id,
            FactoryModelTemplateApplication.factory_id == factory_id,
            FactoryModelTemplateApplication.template_key == TEMPLATE_KEY,
            FactoryModelTemplateApplication.template_version == TEMPLATE_VERSION,
        )
    )
    if existing_application is not None:
        expected_assets, _expected_links = build_template_graph(organization_id, factory_id)
        expected_ids = {item["id"] for item in expected_assets}
        existing_ids = set(
            db.scalars(
                select(Asset.id).where(
                    Asset.organization_id == organization_id,
                    Asset.factory_id == factory_id,
                )
            )
        )
        if not expected_ids.issubset(existing_ids) or not factory.is_demo:
            raise TemplateApplicationConflict(
                "TEMPLATE_APPLICATION_STATE_INCONSISTENT",
                "The application marker exists but its sample model is incomplete. Refusing to rebuild it.",
            )
        snapshot = read_factory_model_draft(
            db,
            organization_id=organization_id,
            factory_id=factory_id,
        )
        result = _response(
            draft=snapshot,
            application=existing_application,
            idempotent_replay=True,
        )
        db.commit()
        return result

    other_application = db.scalar(
        select(FactoryModelTemplateApplication.id).where(
            FactoryModelTemplateApplication.organization_id == organization_id,
            FactoryModelTemplateApplication.factory_id == factory_id,
        )
    )
    if other_application is not None:
        raise TemplateApplicationConflict(
            "TEMPLATE_VERSION_ALREADY_APPLIED",
            "A different template application already exists for this factory.",
        )

    has_assets = db.scalar(
        select(Asset.id).where(
            Asset.organization_id == organization_id,
            Asset.factory_id == factory_id,
        ).limit(1)
    )
    has_links = db.scalar(
        select(FlowLink.id).where(
            FlowLink.organization_id == organization_id,
            FlowLink.factory_id == factory_id,
        ).limit(1)
    )
    if has_assets is not None or has_links is not None:
        raise TemplateApplicationConflict(
            "TEMPLATE_REQUIRES_EMPTY_DRAFT",
            "The Packaging sample template can only be applied to an empty factory model draft.",
        )

    assets, links = build_template_graph(organization_id, factory_id)
    type_ids = dict(db.execute(select(AssetType.kind, AssetType.id)).all())
    expected_kinds = {"department", "production_line", "station", "machine", "buffer"}
    if set(type_ids) != expected_kinds:
        raise TemplateApplicationConflict(
            "ASSET_TYPE_CATALOGUE_INCOMPLETE",
            "The system asset-type catalogue is incomplete. Template application was not performed.",
        )
    schema_kinds = set(
        db.scalars(
            select(AssetTypeTemplateSchema.kind).where(
                AssetTypeTemplateSchema.template_key == TEMPLATE_KEY,
                AssetTypeTemplateSchema.template_version == TEMPLATE_VERSION,
            )
        )
    )
    if schema_kinds != expected_kinds:
        raise TemplateApplicationConflict(
            "ASSET_TYPE_TEMPLATE_SCHEMA_MISSING",
            "The system attribute schemas for this Packaging template version are incomplete.",
        )

    db.add_all(
        [
            Asset(
                id=item["id"],
                organization_id=organization_id,
                factory_id=factory_id,
                parent_id=item["parent_id"],
                asset_type_id=type_ids[item["kind"]],
                kind=item["kind"],
                code=item["code"],
                name=item["name"],
                status=item["status"],
                attributes=item["attributes"],
                sequence=item["sequence"],
                parallel_policy=item["parallel_policy"],
                buffer_capacity=item["buffer_capacity"],
                is_line_entry=item["is_line_entry"],
                layout_x=item["layout_x"],
                layout_y=item["layout_y"],
            )
            for item in assets
        ]
    )
    db.add_all(
        [
            FlowLink(
                organization_id=organization_id,
                factory_id=factory_id,
                source_asset_id=item["source_asset_id"],
                target_asset_id=item["target_asset_id"],
                kind=item["kind"],
            )
            for item in links
        ]
    )

    factory.is_demo = True
    draft_row.revision += 1
    draft_row.updated_at = utc_now()
    application = FactoryModelTemplateApplication(
        organization_id=organization_id,
        factory_id=factory_id,
        template_key=TEMPLATE_KEY,
        template_version=TEMPLATE_VERSION,
        applied_revision=draft_row.revision,
        applied_by_user_id=actor_user_id,
    )
    db.add(application)
    record_event(
        db,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        factory_id=factory_id,
        event_type="factory_model.template_applied",
        outcome="success",
        source_ip=source_ip,
        metadata={
            "template_key": TEMPLATE_KEY,
            "template_version": TEMPLATE_VERSION,
            "asset_count": len(assets),
            "flow_link_count": len(links),
            "is_sample_data": True,
        },
    )
    db.flush()
    result = _response(
        draft={
            "factory_id": factory_id,
            "revision": draft_row.revision,
            "assets": assets,
            "flow_links": links,
        },
        application=application,
        idempotent_replay=False,
    )
    db.commit()
    return result
