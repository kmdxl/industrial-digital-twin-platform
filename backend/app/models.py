from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def new_id() -> str:
    return str(uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"
    __table_args__ = (UniqueConstraint("slug", name="uq_organizations_slug"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("organization_id", "email", name="uq_users_org_email"),
        UniqueConstraint("id", "organization_id", name="uq_users_id_org"),
        CheckConstraint("length(email) > 3", name="ck_users_email_nonempty"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    email: Mapped[str] = mapped_column(String(254), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Factory(Base):
    __tablename__ = "factories"
    __table_args__ = (
        UniqueConstraint("id", "organization_id", name="uq_factories_id_org"),
        UniqueConstraint("organization_id", "name", name="uq_factories_org_name"),
        CheckConstraint("status IN ('active', 'archived')", name="ck_factories_status"),
        CheckConstraint("language IN ('ar', 'en')", name="ck_factories_language"),
        CheckConstraint("unit_system IN ('metric', 'imperial')", name="ck_factories_unit_system"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False)
    language: Mapped[str] = mapped_column(
        String(2), nullable=False, default="ar", server_default=text("'ar'")
    )
    unit_system: Mapped[str] = mapped_column(
        String(16), nullable=False, default="metric", server_default=text("'metric'")
    )
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class Membership(Base):
    __tablename__ = "memberships"
    __table_args__ = (
        UniqueConstraint("organization_id", "user_id", "scope_key", name="uq_membership_user_scope"),
        ForeignKeyConstraint(
            ["user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_membership_user_org",
        ),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_membership_factory_org",
        ),
        CheckConstraint(
            "(role = 'Admin' AND factory_id IS NULL AND scope_key = '__organization__') OR "
            "(role <> 'Admin' AND factory_id IS NOT NULL AND scope_key = factory_id)",
            name="ck_membership_role_scope",
        ),
        CheckConstraint(
            "role IN ('Admin', 'Factory Manager', 'Process Engineer / Analyst', 'Data Entry', 'Viewer')",
            name="ck_membership_role",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    factory_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    scope_key: Mapped[str] = mapped_column(String(36), nullable=False)
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    __table_args__ = (
        UniqueConstraint("token_digest", name="uq_auth_sessions_token_digest"),
        ForeignKeyConstraint(
            ["user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_auth_session_user_org",
        ),
        Index("ix_auth_sessions_user_active", "organization_id", "user_id", "revoked_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    csrf_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SetupState(Base):
    __tablename__ = "setup_state"

    singleton_id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    token_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LoginRateLimit(Base):
    __tablename__ = "login_rate_limits"
    __table_args__ = (UniqueConstraint("scope", "key_digest", name="uq_login_rate_scope_key"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    scope: Mapped[str] = mapped_column(String(16), nullable=False)
    key_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    window_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    failed_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    lockout_level: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class AuditEvent(Base):
    __tablename__ = "audit_log"
    __table_args__ = (
        Index("ix_audit_org_time", "organization_id", "occurred_at"),
        Index("ix_audit_factory_time", "organization_id", "factory_id", "occurred_at"),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_audit_factory_org",
        ),
        ForeignKeyConstraint(
            ["actor_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_audit_actor_org",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    factory_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    event_type: Mapped[str] = mapped_column(String(100), nullable=False)
    outcome: Mapped[str] = mapped_column(String(24), nullable=False)
    source_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now, index=True)
    metadata_json: Mapped[dict] = mapped_column("metadata", JSON, nullable=False, default=dict)

ASSET_KINDS = ("department", "production_line", "station", "machine", "buffer")
ASSET_STATUSES = ("active", "archived")
FLOW_LINK_KINDS = ("material_flow",)
_JSON_DOCUMENT = JSON().with_variant(JSONB(), "postgresql")
_JOB_JSON = JSON().with_variant(JSONB(), "postgresql")
JOB_TASK_TYPES = ("synthetic.generate", "ingestion.validate", "ingestion.commit")
JOB_STATUSES = ("queued", "running", "succeeded", "failed", "cancelled")


class Job(Base):
    """Tenant- and factory-scoped background work with database-enforced lease state."""

    __tablename__ = "jobs"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_jobs_factory_org",
        ),
        UniqueConstraint(
            "organization_id",
            "factory_id",
            "task_type",
            "unique_key",
            name="uq_jobs_scope_task_unique_key",
        ),
        CheckConstraint(
            f"task_type IN ({', '.join(repr(value) for value in JOB_TASK_TYPES)})",
            name="ck_jobs_task_type",
        ),
        CheckConstraint(
            f"status IN ({', '.join(repr(value) for value in JOB_STATUSES)})",
            name="ck_jobs_status",
        ),
        CheckConstraint(
            "attempts >= 0 AND attempts <= max_attempts",
            name="ck_jobs_attempts",
        ),
        CheckConstraint("max_attempts BETWEEN 1 AND 10", name="ck_jobs_max_attempts"),
        CheckConstraint(
            "unique_key IS NULL OR length(unique_key) BETWEEN 1 AND 128",
            name="ck_jobs_unique_key",
        ),
        CheckConstraint(
            "last_error_code IS NULL OR length(last_error_code) BETWEEN 1 AND 80",
            name="ck_jobs_error_code",
        ),
        CheckConstraint(
            "(status = 'running' AND locked_by IS NOT NULL AND locked_at IS NOT NULL "
            "AND heartbeat_at IS NOT NULL AND lease_token IS NOT NULL) OR "
            "(status <> 'running' AND locked_by IS NULL AND locked_at IS NULL "
            "AND heartbeat_at IS NULL AND lease_token IS NULL)",
            name="ck_jobs_lease_state",
        ),
        Index("ix_jobs_queue_ready", "status", "run_after", "created_at"),
        Index("ix_jobs_lease_expiry", "status", "heartbeat_at"),
        Index("ix_jobs_scope_created", "organization_id", "factory_id", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload: Mapped[dict] = mapped_column(_JOB_JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default="queued", server_default=text("'queued'")
    )
    attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=5, server_default=text("5"))
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    locked_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    lease_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    unique_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    result_json: Mapped[dict | None] = mapped_column(_JOB_JSON, nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


_ACTIVE_MACHINE_PREDICATE = text("kind = 'machine' AND status <> 'archived'")

def _sql_in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"

class AssetType(Base):
    __tablename__ = "asset_types"
    __table_args__ = (
        UniqueConstraint("kind", name="uq_asset_types_kind"),
        UniqueConstraint("id", "kind", name="uq_asset_types_id_kind"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    attribute_schema: Mapped[dict] = mapped_column(_JSON_DOCUMENT, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class AssetTypeTemplateSchema(Base):
    """System-owned, immutable attribute schema for one exact template version."""

    __tablename__ = "asset_type_template_schemas"
    __table_args__ = (
        UniqueConstraint(
            "template_key",
            "template_version",
            "kind",
            name="uq_asset_template_schema_version_kind",
        ),
        ForeignKeyConstraint(
            ["asset_type_id", "kind"],
            ["asset_types.id", "asset_types.kind"],
            ondelete="RESTRICT",
            name="fk_asset_template_schema_type_kind",
        ),
        CheckConstraint("length(trim(template_key)) > 0", name="ck_asset_template_schema_key"),
        CheckConstraint("length(trim(template_version)) > 0", name="ck_asset_template_schema_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    asset_type_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    template_key: Mapped[str] = mapped_column(String(100), nullable=False)
    template_version: Mapped[str] = mapped_column(String(40), nullable=False)
    attribute_schema: Mapped[dict] = mapped_column(_JSON_DOCUMENT, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

class Asset(Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("id", "factory_id", "organization_id", name="uq_assets_id_factory_org"),
        UniqueConstraint("factory_id", "code", name="uq_assets_factory_code"),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_assets_factory_org",
        ),
        ForeignKeyConstraint(
            ["parent_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_assets_parent_scope",
        ),
        ForeignKeyConstraint(
            ["asset_type_id", "kind"],
            ["asset_types.id", "asset_types.kind"],
            ondelete="RESTRICT",
            name="fk_assets_type_kind",
        ),
        CheckConstraint(_sql_in("kind", ASSET_KINDS), name="ck_assets_kind"),
        CheckConstraint(_sql_in("status", ASSET_STATUSES), name="ck_assets_status"),
        CheckConstraint("length(trim(code)) > 0", name="ck_assets_code_nonempty"),
        CheckConstraint("length(trim(name)) > 0", name="ck_assets_name_nonempty"),
        CheckConstraint(
            "(kind = 'department' AND parent_id IS NULL) OR "
            "(kind <> 'department' AND parent_id IS NOT NULL)",
            name="ck_assets_parent_by_kind",
        ),
        CheckConstraint(
            "(kind = 'machine' AND sequence IS NOT NULL AND sequence >= 1 "
            "AND sequence = CAST(sequence AS INTEGER)) OR "
            "(kind <> 'machine' AND sequence IS NULL)",
            name="ck_assets_machine_sequence",
        ),
        CheckConstraint("parallel_policy IS NULL OR kind = 'station'", name="ck_assets_parallel_policy_station"),
        CheckConstraint(
            "buffer_capacity IS NULL OR (kind = 'buffer' AND buffer_capacity >= 1 "
            "AND buffer_capacity = CAST(buffer_capacity AS INTEGER))",
            name="ck_assets_buffer_capacity",
        ),
        CheckConstraint(
            "is_line_entry = false OR "
            "(kind IN ('station', 'buffer') AND status = 'active')",
            name="ck_assets_line_entry_kind_active",
        ),
        CheckConstraint(
            "(layout_x IS NULL AND layout_y IS NULL) OR "
            "(layout_x IS NOT NULL AND layout_y IS NOT NULL)",
            name="ck_assets_layout_pair",
        ),
        Index("ix_assets_parent_id", "parent_id"),
        Index(
            "uq_assets_active_machine_sequence",
            "parent_id",
            "sequence",
            unique=True,
            sqlite_where=_ACTIVE_MACHINE_PREDICATE,
            postgresql_where=_ACTIVE_MACHINE_PREDICATE,
        ),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    parent_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    asset_type_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active", server_default="active")
    attributes: Mapped[dict] = mapped_column(_JSON_DOCUMENT, nullable=False, default=dict, server_default=text("'{}'"))
    sequence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parallel_policy: Mapped[str | None] = mapped_column(String(40), nullable=True)
    buffer_capacity: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_line_entry: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    layout_x: Mapped[float | None] = mapped_column(Float, nullable=True)
    layout_y: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class Product(Base):
    """Factory-scoped product catalogue entry used by production measurements."""

    __tablename__ = "products"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_products_factory_org",
        ),
        UniqueConstraint("factory_id", "code", name="uq_products_factory_code"),
        UniqueConstraint("id", "factory_id", "organization_id", name="uq_products_id_factory_org"),
        CheckConstraint("length(trim(code)) BETWEEN 1 AND 64", name="ck_products_code_nonempty"),
        CheckConstraint("length(trim(name)) BETWEEN 1 AND 160", name="ck_products_name_nonempty"),
        CheckConstraint("length(trim(unit)) BETWEEN 1 AND 32", name="ck_products_unit_nonempty"),
        Index("ix_products_factory_name", "factory_id", "name", "id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    code: Mapped[str] = mapped_column(String(64), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class MachineProductParameter(Base):
    """Typed, time-effective ideal cycle-time parameter for one machine/product pair."""

    __tablename__ = "machine_product_parameters"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_machine_product_parameters_factory_org",
        ),
        ForeignKeyConstraint(
            ["machine_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_machine_product_parameters_machine_scope",
        ),
        ForeignKeyConstraint(
            ["product_id", "factory_id", "organization_id"],
            ["products.id", "products.factory_id", "products.organization_id"],
            ondelete="RESTRICT",
            name="fk_machine_product_parameters_product_scope",
        ),
        UniqueConstraint(
            "machine_asset_id",
            "product_id",
            "effective_from",
            name="uq_machine_product_parameters_natural_start",
        ),
        CheckConstraint("ideal_cycle_time_ms >= 1", name="ck_machine_product_parameters_cycle_positive"),
        CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name="ck_machine_product_parameters_period_order",
        ),
        Index(
            "ix_machine_product_parameters_lookup",
            "factory_id",
            "machine_asset_id",
            "product_id",
            "effective_from",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    machine_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False)
    ideal_cycle_time_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


SOURCE_KINDS = ("synthetic", "imported_historical")
MEASUREMENT_BATCH_TYPES = ("synthetic_generation", "historical_import")
MEASUREMENT_BATCH_STATUSES = ("queued", "succeeded", "failed", "voided")


class ImportBatch(Base):
    """Immutable source/provenance identity for one measurement-generation or import batch."""

    __tablename__ = "import_batches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_import_batches_factory_org",
        ),
        ForeignKeyConstraint(
            ["factory_id", "organization_id", "model_version_number"],
            [
                "factory_model_versions.factory_id",
                "factory_model_versions.organization_id",
                "factory_model_versions.version_number",
            ],
            ondelete="RESTRICT",
            name="fk_import_batches_model_version_scope",
        ),
        ForeignKeyConstraint(
            ["created_by_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_import_batches_actor_org",
        ),
        UniqueConstraint(
            "id", "factory_id", "organization_id", "source_kind",
            name="uq_import_batches_measurement_scope",
        ),
        UniqueConstraint(
            "factory_id", "organization_id", "request_key",
            name="uq_import_batches_request_key",
        ),
        CheckConstraint(
            _sql_in("source_kind", SOURCE_KINDS),
            name="ck_import_batches_source_kind",
        ),
        CheckConstraint(
            _sql_in("batch_type", MEASUREMENT_BATCH_TYPES),
            name="ck_import_batches_type",
        ),
        CheckConstraint(
            "profile IN ('steady', 'frequent_downtime', 'high_waste', 'bottleneck_station')",
            name="ck_import_batches_profile",
        ),
        CheckConstraint(
            "(batch_type = 'synthetic_generation' AND source_kind = 'synthetic') OR "
            "(batch_type = 'historical_import' AND source_kind = 'imported_historical')",
            name="ck_import_batches_type_source",
        ),
        CheckConstraint(
            _sql_in("status", MEASUREMENT_BATCH_STATUSES),
            name="ck_import_batches_status",
        ),
        CheckConstraint("length(request_key) BETWEEN 1 AND 128", name="ck_import_batches_request_key"),
        CheckConstraint("length(request_digest) = 64", name="ck_import_batches_request_digest"),
        CheckConstraint("length(model_snapshot_digest) = 64", name="ck_import_batches_snapshot_digest"),
        CheckConstraint("length(catalog_digest) = 64", name="ck_import_batches_catalog_digest"),
        CheckConstraint("model_version_number >= 1", name="ck_import_batches_model_version"),
        CheckConstraint("seed BETWEEN 0 AND 18446744073709551615", name="ck_import_batches_seed_range"),
        CheckConstraint("slot_minutes BETWEEN 5 AND 1440", name="ck_import_batches_slot_minutes"),
        CheckConstraint("period_end > period_start", name="ck_import_batches_period"),
        CheckConstraint(
            "production_record_count >= 0 AND measurement_gap_count >= 0 AND downtime_event_count >= 0",
            name="ck_import_batches_counts",
        ),
        CheckConstraint(
            "configuration_digest IS NULL OR length(configuration_digest) = 64",
            name="ck_import_batches_configuration_digest",
        ),
        Index("ix_import_batches_factory_created", "organization_id", "factory_id", "created_at"),
        Index("ix_import_batches_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    batch_type: Mapped[str] = mapped_column(String(32), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="queued", server_default=text("'queued'"))
    request_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    profile: Mapped[str] = mapped_column(String(40), nullable=False)
    seed: Mapped[Decimal] = mapped_column(Numeric(20, 0), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    slot_minutes: Mapped[int] = mapped_column(Integer, nullable=False)
    model_version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    model_snapshot_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    catalog_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    generator_name: Mapped[str] = mapped_column(String(100), nullable=False)
    generator_version: Mapped[str] = mapped_column(String(40), nullable=False)
    configuration_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    production_record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    measurement_gap_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    downtime_event_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


DATA_SOURCE_FORMATS = ("csv", "xlsx")


class DataSource(Base):
    """Immutable metadata for one privately stored original source file."""

    __tablename__ = "data_sources"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_data_sources_factory_org",
        ),
        ForeignKeyConstraint(
            ["uploaded_by_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_data_sources_uploader_org",
        ),
        UniqueConstraint("storage_key", name="uq_data_sources_storage_key"),
        UniqueConstraint(
            "id",
            "factory_id",
            "organization_id",
            name="uq_data_sources_scope",
        ),
        CheckConstraint(
            "length(storage_key) = 32 AND storage_key = lower(storage_key)",
            name="ck_data_sources_storage_key_shape",
        ),
        CheckConstraint(
            "length(sha256) = 64 AND sha256 = lower(sha256)",
            name="ck_data_sources_sha256_shape",
        ),
        CheckConstraint("size_bytes > 0", name="ck_data_sources_size_positive"),
        CheckConstraint(
            _sql_in("file_format", DATA_SOURCE_FORMATS),
            name="ck_data_sources_file_format",
        ),
        Index(
            "ix_data_sources_scope_uploaded",
            "organization_id",
            "factory_id",
            "uploaded_at",
        ),
        Index(
            "ix_data_sources_scope_digest",
            "organization_id",
            "factory_id",
            "sha256",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    uploaded_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    storage_key: Mapped[str] = mapped_column(String(32), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_format: Mapped[str] = mapped_column(String(8), nullable=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


INGESTION_TEMPLATE_KEYS = (
    "production_records",
    "downtime_events",
    "machine_parameters",
    "shift_calendar",
)
INGESTION_VALIDATION_MODES = ("strict", "accept_valid_rows")
INGESTION_BATCH_STATUSES = (
    "queued",
    "validating",
    "review_pending",
    "ready_to_commit",
    "rejected",
    "failed",
    "cancelled",
    "committed",
    "voided",
)
INGESTION_TERMINAL_STATUSES = ("rejected", "failed", "cancelled", "committed", "voided")


class IngestionBatch(Base):
    """One immutable, reproducible attempt to validate a private DataSource."""

    __tablename__ = "ingestion_batches"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_ingestion_batches_factory_org",
        ),
        ForeignKeyConstraint(
            ["data_source_id", "factory_id", "organization_id"],
            ["data_sources.id", "data_sources.factory_id", "data_sources.organization_id"],
            ondelete="RESTRICT",
            name="fk_ingestion_batches_source_scope",
        ),
        ForeignKeyConstraint(
            ["created_by_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_ingestion_batches_creator_org",
        ),
        ForeignKeyConstraint(
            ["reviewed_by_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_ingestion_batches_reviewer_org",
        ),
        ForeignKeyConstraint(
            ["factory_id", "organization_id", "model_version_number"],
            [
                "factory_model_versions.factory_id",
                "factory_model_versions.organization_id",
                "factory_model_versions.version_number",
            ],
            ondelete="RESTRICT",
            name="fk_ingestion_batches_model_version_scope",
        ),
        UniqueConstraint(
            "id",
            "factory_id",
            "organization_id",
            name="uq_ingestion_batches_scope",
        ),
        UniqueConstraint(
            "factory_id",
            "organization_id",
            "request_key",
            name="uq_ingestion_batches_request_key",
        ),
        CheckConstraint(
            _sql_in("template_key", INGESTION_TEMPLATE_KEYS),
            name="ck_ingestion_batches_template_key",
        ),
        CheckConstraint(
            _sql_in("validation_mode", INGESTION_VALIDATION_MODES),
            name="ck_ingestion_batches_validation_mode",
        ),
        CheckConstraint(
            _sql_in("status", INGESTION_BATCH_STATUSES),
            name="ck_ingestion_batches_status",
        ),
        CheckConstraint(
            "length(trim(template_version)) BETWEEN 1 AND 40",
            name="ck_ingestion_batches_template_version",
        ),
        CheckConstraint(
            "length(trim(parser_version)) BETWEEN 1 AND 40",
            name="ck_ingestion_batches_parser_version",
        ),
        CheckConstraint(
            "length(request_key) BETWEEN 1 AND 128",
            name="ck_ingestion_batches_request_key",
        ),
        CheckConstraint(
            "length(request_digest) = 64 AND request_digest = lower(request_digest)",
            name="ck_ingestion_batches_request_digest",
        ),
        CheckConstraint(
            "source_row_count >= 0 AND accepted_row_count >= 0 AND rejected_row_count >= 0 "
            "AND warning_count >= 0 AND error_count >= 0 "
            "AND accepted_row_count + rejected_row_count <= source_row_count",
            name="ck_ingestion_batches_counts",
        ),
        CheckConstraint(
            "status <> 'validating' OR started_at IS NOT NULL",
            name="ck_ingestion_batches_started_at",
        ),
        CheckConstraint(
            "status NOT IN ('review_pending', 'ready_to_commit') OR "
            "(validated_at IS NOT NULL AND report_digest IS NOT NULL AND normalized_rows_digest IS NOT NULL)",
            name="ck_ingestion_batches_validation_complete",
        ),
        CheckConstraint(
            "status <> 'review_pending' OR "
            "(validation_mode = 'accept_valid_rows' AND accepted_row_count > 0 AND rejected_row_count > 0)",
            name="ck_ingestion_batches_review_pending_rows",
        ),
        CheckConstraint(
            "status <> 'ready_to_commit' OR rejected_row_count = 0 OR "
            "(reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL AND review_reason IS NOT NULL)",
            name="ck_ingestion_batches_ready_reviewed",
        ),
        CheckConstraint(
            "report_digest IS NULL OR (length(report_digest) = 64 AND report_digest = lower(report_digest))",
            name="ck_ingestion_batches_report_digest",
        ),
        CheckConstraint(
            "normalized_rows_digest IS NULL OR "
            "(length(normalized_rows_digest) = 64 AND normalized_rows_digest = lower(normalized_rows_digest))",
            name="ck_ingestion_batches_normalized_digest",
        ),
        CheckConstraint(
            "(model_version_number IS NULL AND model_snapshot_digest IS NULL) OR "
            "(model_version_number >= 1 AND length(model_snapshot_digest) = 64 "
            "AND model_snapshot_digest = lower(model_snapshot_digest))",
            name="ck_ingestion_batches_model_snapshot",
        ),
        CheckConstraint(
            "(context_snapshot_json IS NULL AND context_snapshot_digest IS NULL) OR "
            "(context_snapshot_json IS NOT NULL AND length(context_snapshot_digest) = 64 "
            "AND context_snapshot_digest = lower(context_snapshot_digest))",
            name="ck_ingestion_batches_context_snapshot",
        ),
        CheckConstraint(
            "last_error_code IS NULL OR length(trim(last_error_code)) BETWEEN 1 AND 80",
            name="ck_ingestion_batches_error_code",
        ),
        CheckConstraint(
            "(reviewed_by_user_id IS NULL AND reviewed_at IS NULL AND review_reason IS NULL) OR "
            "(reviewed_by_user_id IS NOT NULL AND reviewed_at IS NOT NULL "
            "AND review_reason IS NOT NULL AND length(trim(review_reason)) BETWEEN 1 AND 500)",
            name="ck_ingestion_batches_review_fields",
        ),
        CheckConstraint(
            "(status IN ('rejected', 'failed', 'cancelled', 'committed', 'voided') AND terminal_at IS NOT NULL) OR "
            "(status IN ('queued', 'validating', 'review_pending', 'ready_to_commit') AND terminal_at IS NULL)",
            name="ck_ingestion_batches_terminal_timestamp",
        ),
        Index(
            "ix_ingestion_batches_factory_created",
            "organization_id",
            "factory_id",
            "created_at",
        ),
        Index(
            "ix_ingestion_batches_status_created",
            "organization_id",
            "factory_id",
            "status",
            "created_at",
        ),
        Index(
            "ix_ingestion_batches_source",
            "organization_id",
            "factory_id",
            "data_source_id",
            "created_at",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    data_source_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    template_key: Mapped[str] = mapped_column(String(40), nullable=False)
    template_version: Mapped[str] = mapped_column(String(40), nullable=False)
    parser_version: Mapped[str] = mapped_column(String(40), nullable=False)
    validation_mode: Mapped[str] = mapped_column(
        String(24), nullable=False, default="strict", server_default=text("'strict'")
    )
    header_mapping_json: Mapped[dict] = mapped_column(
        _JSON_DOCUMENT, nullable=False, default=dict, server_default=text("'{}'")
    )
    template_config_json: Mapped[dict] = mapped_column(
        _JSON_DOCUMENT, nullable=False, default=dict, server_default=text("'{}'")
    )
    coverage_declarations_json: Mapped[list] = mapped_column(
        _JSON_DOCUMENT, nullable=False, default=list, server_default=text("'[]'")
    )
    context_snapshot_json: Mapped[dict | None] = mapped_column(_JSON_DOCUMENT, nullable=True)
    context_snapshot_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    model_version_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model_snapshot_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    request_key: Mapped[str] = mapped_column(String(128), nullable=False)
    request_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), nullable=False, default="queued", server_default=text("'queued'")
    )
    source_row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    accepted_row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    rejected_row_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    warning_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    error_count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0, server_default=text("0"))
    report_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    normalized_rows_digest: Mapped[str | None] = mapped_column(String(64), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    validated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reviewed_by_user_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    terminal_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class IngestionRowIssue(Base):
    """Structured, paginatable validation issue without source-cell values."""

    __tablename__ = "ingestion_row_issues"
    __table_args__ = (
        ForeignKeyConstraint(
            ["ingestion_batch_id", "factory_id", "organization_id"],
            ["ingestion_batches.id", "ingestion_batches.factory_id", "ingestion_batches.organization_id"],
            ondelete="RESTRICT",
            name="fk_ingestion_row_issues_batch_scope",
        ),
        CheckConstraint(
            "row_number IS NULL OR row_number >= 1",
            name="ck_ingestion_row_issues_row_number",
        ),
        CheckConstraint(
            "column_key IS NULL OR length(trim(column_key)) BETWEEN 1 AND 128",
            name="ck_ingestion_row_issues_column_key",
        ),
        CheckConstraint(
            "length(trim(issue_code)) BETWEEN 1 AND 80 AND issue_code = upper(issue_code)",
            name="ck_ingestion_row_issues_issue_code",
        ),
        CheckConstraint(
            "length(trim(message_key)) BETWEEN 1 AND 160",
            name="ck_ingestion_row_issues_message_key",
        ),
        CheckConstraint(
            "severity IN ('warning', 'error')",
            name="ck_ingestion_row_issues_severity",
        ),
        Index(
            "ix_ingestion_row_issues_batch_page",
            "organization_id",
            "factory_id",
            "ingestion_batch_id",
            "id",
        ),
        Index(
            "ix_ingestion_row_issues_batch_severity",
            "ingestion_batch_id",
            "severity",
            "id",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    ingestion_batch_id: Mapped[str] = mapped_column(String(36), nullable=False)
    row_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    column_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    issue_code: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    message_key: Mapped[str] = mapped_column(String(160), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ProductionRecord(Base):
    """Append-only production measurement with factory-scoped source provenance."""

    __tablename__ = "production_records"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_production_records_factory_org",
        ),
        ForeignKeyConstraint(
            ["import_batch_id", "factory_id", "organization_id", "source_kind"],
            [
                "import_batches.id",
                "import_batches.factory_id",
                "import_batches.organization_id",
                "import_batches.source_kind",
            ],
            ondelete="RESTRICT",
            name="fk_production_records_batch_source_scope",
        ),
        ForeignKeyConstraint(
            ["line_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_production_records_line_scope",
        ),
        ForeignKeyConstraint(
            ["machine_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_production_records_machine_scope",
        ),
        ForeignKeyConstraint(
            ["product_id", "factory_id", "organization_id"],
            ["products.id", "products.factory_id", "products.organization_id"],
            ondelete="RESTRICT",
            name="fk_production_records_product_scope",
        ),
        CheckConstraint(_sql_in("source_kind", SOURCE_KINDS), name="ck_production_records_source_kind"),
        CheckConstraint("period_end > period_start", name="ck_production_records_period"),
        CheckConstraint(
            "total_count >= 0 AND good_count >= 0 AND reject_count >= 0 "
            "AND total_count = good_count + reject_count",
            name="ck_production_records_counts",
        ),
        CheckConstraint("length(trim(unit)) BETWEEN 1 AND 32", name="ck_production_records_unit"),
        UniqueConstraint(
            "factory_id", "machine_asset_id", "product_id", "period_start", "period_end",
            name="uq_production_records_natural_period",
        ),
        Index("ix_production_records_factory_period", "organization_id", "factory_id", "period_start", "period_end"),
        Index("ix_production_records_batch", "import_batch_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    import_batch_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    line_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    machine_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    product_id: Mapped[str] = mapped_column(String(36), nullable=False)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    total_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    good_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    reject_count: Mapped[int] = mapped_column(BigInteger, nullable=False)
    unit: Mapped[str] = mapped_column(String(32), nullable=False)


class DowntimeEvent(Base):
    """Append-only downtime measurement with factory-scoped source provenance."""

    __tablename__ = "downtime_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_downtime_events_factory_org",
        ),
        ForeignKeyConstraint(
            ["import_batch_id", "factory_id", "organization_id", "source_kind"],
            [
                "import_batches.id",
                "import_batches.factory_id",
                "import_batches.organization_id",
                "import_batches.source_kind",
            ],
            ondelete="RESTRICT",
            name="fk_downtime_events_batch_source_scope",
        ),
        ForeignKeyConstraint(
            ["machine_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_downtime_events_machine_scope",
        ),
        CheckConstraint(_sql_in("source_kind", SOURCE_KINDS), name="ck_downtime_events_source_kind"),
        CheckConstraint("end_time > start_time", name="ck_downtime_events_period"),
        CheckConstraint("category IN ('planned', 'unplanned')", name="ck_downtime_events_category"),
        CheckConstraint(
            "reason_code IS NULL OR length(trim(reason_code)) BETWEEN 1 AND 64",
            name="ck_downtime_events_reason_code",
        ),
        CheckConstraint(
            "reason_text IS NULL OR length(trim(reason_text)) BETWEEN 1 AND 500",
            name="ck_downtime_events_reason_text",
        ),
        UniqueConstraint(
            "factory_id", "machine_asset_id", "start_time", "end_time", "category",
            name="uq_downtime_events_natural_period",
        ),
        Index("ix_downtime_events_factory_period", "organization_id", "factory_id", "start_time", "end_time"),
        Index("ix_downtime_events_batch", "import_batch_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    import_batch_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_kind: Mapped[str] = mapped_column(String(32), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    machine_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    category: Mapped[str] = mapped_column(String(16), nullable=False)
    reason_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    reason_text: Mapped[str | None] = mapped_column(String(500), nullable=True)


class FlowLink(Base):
    __tablename__ = "flow_links"
    __table_args__ = (
        UniqueConstraint("source_asset_id", "target_asset_id", "kind", name="uq_flow_links_edge"),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_flow_links_factory_org",
        ),
        ForeignKeyConstraint(
            ["source_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_flow_links_source_scope",
        ),
        ForeignKeyConstraint(
            ["target_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_flow_links_target_scope",
        ),
        CheckConstraint(_sql_in("kind", FLOW_LINK_KINDS), name="ck_flow_links_kind"),
        Index("ix_flow_links_factory_org", "factory_id", "organization_id"),
        Index("ix_flow_links_target_asset_id", "target_asset_id"),
    )
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    source_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    kind: Mapped[str] = mapped_column(
        String(24), nullable=False, default="material_flow", server_default="material_flow"
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)

class FactoryModelDraft(Base):
    """Single editable, revisioned draft aggregate for each factory."""

    __tablename__ = "factory_model_drafts"
    __table_args__ = (
        UniqueConstraint("factory_id", "organization_id", name="uq_factory_model_drafts_factory_org"),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_factory_model_drafts_factory_org",
        ),
        CheckConstraint("revision >= 0", name="ck_factory_model_drafts_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )

class FactoryModelTemplateApplication(Base):
    """Immutable provenance marker for a versioned factory-model template application."""

    __tablename__ = "factory_model_template_applications"
    __table_args__ = (
        UniqueConstraint(
            "factory_id",
            "organization_id",
            "template_key",
            "template_version",
            name="uq_factory_template_application_version",
        ),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_factory_template_application_factory_org",
        ),
        ForeignKeyConstraint(
            ["applied_by_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_factory_template_application_actor_org",
        ),
        CheckConstraint("length(trim(template_key)) > 0", name="ck_factory_template_application_key"),
        CheckConstraint("length(trim(template_version)) > 0", name="ck_factory_template_application_version"),
        CheckConstraint("applied_revision >= 1", name="ck_factory_template_application_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    template_key: Mapped[str] = mapped_column(String(100), nullable=False)
    template_version: Mapped[str] = mapped_column(String(40), nullable=False)
    applied_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    applied_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)



class FactoryModelVersion(Base):
    """Immutable, factory-scoped computational snapshot created by publication."""

    __tablename__ = "factory_model_versions"
    __table_args__ = (
        UniqueConstraint(
            "factory_id",
            "organization_id",
            "version_number",
            name="uq_factory_model_version_number",
        ),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_factory_model_version_factory_org",
        ),
        ForeignKeyConstraint(
            ["published_by_user_id", "organization_id"],
            ["users.id", "users.organization_id"],
            ondelete="RESTRICT",
            name="fk_factory_model_version_publisher_org",
        ),
        CheckConstraint("version_number >= 1", name="ck_factory_model_version_number"),
        CheckConstraint(
            "source_draft_revision >= 1",
            name="ck_factory_model_version_source_revision",
        ),
        CheckConstraint(
            "snapshot_schema_version >= 1",
            name="ck_factory_model_version_schema_version",
        ),
        CheckConstraint(
            "length(trim(snapshot_digest)) = 64",
            name="ck_factory_model_version_digest_length",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    source_draft_revision: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_schema_version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_digest: Mapped[str] = mapped_column(String(64), nullable=False)
    snapshot: Mapped[dict] = mapped_column(_JSON_DOCUMENT, nullable=False)
    capability_report: Mapped[dict] = mapped_column(_JSON_DOCUMENT, nullable=False)
    published_by_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=utc_now)


class ProductionLineCalendar(Base):
    """Single revisioned calendar aggregate for one production line."""

    __tablename__ = "production_line_calendars"
    __table_args__ = (
        UniqueConstraint(
            "factory_id",
            "organization_id",
            "line_asset_id",
            name="uq_production_line_calendar_line",
        ),
        UniqueConstraint(
            "id",
            "organization_id",
            "factory_id",
            name="uq_production_line_calendar_scope",
        ),
        ForeignKeyConstraint(
            ["factory_id", "organization_id"],
            ["factories.id", "factories.organization_id"],
            ondelete="RESTRICT",
            name="fk_production_line_calendar_factory_org",
        ),
        ForeignKeyConstraint(
            ["line_asset_id", "factory_id", "organization_id"],
            ["assets.id", "assets.factory_id", "assets.organization_id"],
            ondelete="RESTRICT",
            name="fk_production_line_calendar_line_scope",
        ),
        CheckConstraint("revision >= 1", name="ck_production_line_calendar_revision"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    line_asset_id: Mapped[str] = mapped_column(String(36), nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utc_now, onupdate=utc_now
    )


class ProductionLineCalendarRow(Base):
    """Typed calendar definition row belonging to a revisioned line calendar."""

    __tablename__ = "production_line_calendar_rows"
    __table_args__ = (
        UniqueConstraint("calendar_id", "position", name="uq_production_line_calendar_row_position"),
        ForeignKeyConstraint(
            ["calendar_id", "organization_id", "factory_id"],
            [
                "production_line_calendars.id",
                "production_line_calendars.organization_id",
                "production_line_calendars.factory_id",
            ],
            ondelete="CASCADE",
            name="fk_production_line_calendar_row_scope",
        ),
        CheckConstraint(
            "row_type IN ('shift', 'exception', 'planned_stop')",
            name="ck_production_line_calendar_row_type",
        ),
        CheckConstraint(
            "weekday IS NULL OR weekday BETWEEN 1 AND 7",
            name="ck_production_line_calendar_row_weekday",
        ),
        CheckConstraint("position >= 0", name="ck_production_line_calendar_row_position"),
        CheckConstraint(
            "(start_utc_offset IS NULL OR start_utc_offset <> '-00:00') AND "
            "(end_utc_offset IS NULL OR end_utc_offset <> '-00:00')",
            name="ck_production_line_calendar_row_known_offsets",
        ),
        Index("ix_production_line_calendar_rows_scope", "organization_id", "factory_id", "calendar_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(String(36), nullable=False)
    factory_id: Mapped[str] = mapped_column(String(36), nullable=False)
    calendar_id: Mapped[str] = mapped_column(String(36), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    row_type: Mapped[str] = mapped_column(String(16), nullable=False)
    shift_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    weekday: Mapped[int | None] = mapped_column(Integer, nullable=True)
    date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    start_local_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    end_local_time: Mapped[str | None] = mapped_column(String(5), nullable=True)
    exception_kind: Mapped[str | None] = mapped_column(String(20), nullable=True)
    valid_from: Mapped[str | None] = mapped_column(String(10), nullable=True)
    valid_to: Mapped[str | None] = mapped_column(String(10), nullable=True)
    start_utc_offset: Mapped[str | None] = mapped_column(String(6), nullable=True)
    end_utc_offset: Mapped[str | None] = mapped_column(String(6), nullable=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
