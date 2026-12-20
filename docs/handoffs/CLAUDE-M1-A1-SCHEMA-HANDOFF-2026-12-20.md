# Claude Engineering Handoff: M1-A1 Core Model Schema and Migration

## 1. Access and execution constraints

You do **not** have GitHub access and do **not** have access to the owner's local repository. Work exclusively from the exact source contents embedded below.

Do not claim you edited the real repository, ran Docker, executed migrations, ran tests, inspected a built image, or verified GitHub Actions. Return a proposed patch only. The owner/ChatGPT will apply and validate it.

## 2. Repository checkpoint

Repository: `kmdxl/industrial-digital-twin-platform`  
Target branch: `feature/mvp-demo-slice`  
Exact source snapshot commit: `43532f92fbe5601c23d7dbc9f93779450cbf98f7`

The branch contains the M1 implementation breakdown at:
`docs/roadmap/M1-IMPLEMENTATION-BREAKDOWN.md`

The handoff bundle embeds the current source for all relevant files. Blob SHAs:
- `backend/app/models.py` (full): `aca0a497aa432463e2a3d2004e5cfb073a2ead14`
- `backend/app/database.py` (full): `23a66d784b0a69af2bc05c1aeaf064f5fe92a78c`
- `backend/migrations/env.py` (full): `dc719225f1691b651784420e0f480e85a22ac8c2`
- `backend/migrations/versions/0001_m0a_identity_security.py` (full): `729fb667c7c2e8deae80c0eb3ee7767a740ae00b`
- `backend/tests/conftest.py` (full): `d825f220f8573486d4307b20ad40fd969491732b`
- `backend/tests/test_postgres_integration.py` (full): `85faba4f071d678865692054d5a9e13b2d8a4d33`
- `backend/pyproject.toml` (full): `dfa4ffcf087010d86db1b37ba9681637c748260a`
- `deploy/postgres-init/001-roles.sql` (full): `bab691c9c45cf4440a8cba4fb6b59dbbf109aa7b`
- `.github/workflows/ci.yml` (full): `764a00432fb6e275e1eb1b1a0f75bfab04c20e55`
- `docs/decisions/ADR-0004-typed-columns-plus-jsonb-attributes.md` (full): `4ceb3aa7a031859dbfa3bdbf412047de96cd629b`
- `docs/roadmap/M1-IMPLEMENTATION-BREAKDOWN.md` (full): `f0703f7b5891bc1448c4cec27063e011b10a2173`
- `docs/requirements.md` (87-100): `2a6b5dadb45644f9105ea71744e3bcc6cbd32714`
- `docs/architecture.md` (114-135): `d1b3d58cd44a2a97eba81ae47a676fdf035ec21e`
- `docs/security-and-permissions.md` (23-80): `015faf96544d49f4e2cd01f9c5d1db34cdb2636d`
- `docs/traceability.md` (17-30): `b50df33ca172445b918772e5b32f43f790ce68cb`

## 3. Task scope

Implement **M1-A1 only: core ORM schema and migration foundation**.

Files you may modify:
1. `backend/app/models.py`
2. Add `backend/migrations/versions/0002_m1_factory_model_core.py`
3. Add `backend/tests/test_factory_model_schema.py`
4. Modify `backend/tests/test_postgres_integration.py`
5. Modify `.github/workflows/ci.yml` only to include the new schema test file in the existing Python quality/security pytest command.

Do not modify any other application, UI, deployment, or architecture files. Do not create API endpoints or domain services in this increment.

## 4. Domain requirements for the schema

The architecture specifies generic `asset_type`, `asset`, and `flow_link` concepts. Use these or a functionally equivalent normalized schema, and explain the choice.

### Asset types
- An asset-type catalogue is system-owned reference data, not customer data. It may be global and therefore need not contain `organization_id`.
- It must support asset kind/category and a JSON/JSONB attribute schema, consistent with ADR-0004.
- Seed the base kinds required for the hierarchy: `department`, `production_line`, `station`, `machine`, and `buffer`.
- `app_runtime` may read the system catalogue but must not insert/update/delete/truncate it. Default privileges in the current role setup grant broad DML to runtime by default, so the migration must explicitly narrow this table's grants.
- Do not add per-customer custom asset types in this task.

### Assets
Represent:
Factory → Department → Production Line → Station → Machine, with Buffers between stations.

Each asset must include:
- primary ID;
- `organization_id` and `factory_id`;
- parent asset reference (nullable only where the hierarchy needs a root);
- asset-type reference and a consistent machine-readable kind;
- `code`, display name, status (active/archived);
- JSON/JSONB extension attributes;
- typed machine `sequence`;
- typed station `parallel_policy`;
- typed buffer capacity;
- optional layout coordinates as presentation-only fields;
- timestamps.

Database constraints:
- Every customer-owned asset must be scoped to an organization and factory.
- Use a composite FK to `factories(id, organization_id)`.
- Use a composite self-FK for parent asset so a parent cannot be from another organization or factory.
- Add a composite unique key on asset identity + factory + organization to support safe references.
- `code` must be unique within its factory, including archived assets.
- Machine `sequence` must be an integer >= 1 and mandatory for machine assets.
- The same `sequence` may exist in different stations.
- Among non-archived machines in the same station, `sequence` must be unique. Use a portable partial unique index where supported by both PostgreSQL and SQLite.
- Archived machines are excluded from the partial unique index. A conflicting reactivation will be rejected later by the domain/API layer; no automatic renumbering will be implemented in this schema-only task.
- Do not enforce factory-wide sequence uniqueness.
- Station parallel policy must be stored explicitly when provided. It is acceptable to store NULL or an unsupported policy so downstream capability checks can report that the model is unsupported. Do not silently default missing or unknown policy to `shared_queue`.
- Buffer capacity is a typed field. Reject non-positive values when present; document how missing capacity is handled in drafts and defer lifecycle validation to M1-A2 if required.
- Enforce valid kind/status values with database checks.

### Flow links
- Add directed links between asset nodes with kind `material_flow`.
- Every link has `organization_id` and `factory_id`.
- Composite FKs for source and target must ensure the referenced assets belong to the same organization and factory as the link.
- Exact duplicate links may be prevented with a unique constraint.
- **Cycles and self-loops must be allowed** in the database. Drafts are allowed to contain any graph at this stage; do not add DAG or acyclicity triggers/checks.

### Explicit exclusions
Do NOT add:
- model versions or published snapshots;
- snapshot hashing or publish logic;
- calendar, shifts, or DST conversion;
- product/cycle-time parameters;
- draft APIs, routers, or services;
- Packaging template generation;
- frontend/UI changes;
- queue/worker behavior;
- React, Vite, n8n, or new runtime dependencies.

These are later M1 increments.

## 5. Critical migration requirement: fresh install and upgrade from old 0001

The current historical migration `0001_m0a_identity_security.py` imports `app.models` and calls:

`Base.metadata.create_all(bind=bind)`

Adding M1 ORM classes to the current metadata means a **fresh install** executing 0001 may create the new M1 tables before migration 0002 runs.

However, an existing deployment that already reached `0001_m0a_identity` under the previous code will not rerun 0001; it needs migration 0002 to create the M1 tables.

A naïve unconditional `op.create_table` can fail on fresh installs with “table already exists”. Skipping table creation entirely fails for existing databases.

Requirements:
1. Leave historical migration 0001 unchanged.
2. Make 0002 idempotently handle tables that may already exist from the dynamic 0001 metadata create, while still creating them if missing.
3. Ensure indexes, catalogue seeds, and database grants are present in either case.
4. Prefer an explicit, narrowly scoped `checkfirst`/inspection strategy for only the M1 tables. Do not call `Base.metadata.create_all()` for the whole schema from migration 0002.
5. Add tests for both scenarios:
   - Fresh simulation: create the full current metadata as 0001 would, then run 0002. It must not fail or duplicate schema objects.
   - Upgrade simulation: create only the old M0a tables as they existed before M1, then run 0002. The M1 tables and indexes must be created.
6. Keep downgrade order safe and limited to M1 objects.

If a clean solution requires rewriting historical migration 0001 or changing the existing migration policy, do not do that silently. Explain the issue in your report and ask for review.

## 6. PostgreSQL grants

Migrations run as `app_migrator` with `SET ROLE app_owner`. Runtime API/Worker use `app_runtime`; backup uses `app_backup`.

- Normal customer-owned draft tables (`assets`, `flow_links`) may inherit the default runtime DML privileges.
- The global system catalogue `asset_types` should be read-only for `app_runtime`; explicitly revoke write privileges and grant SELECT.
- `app_backup` should have SELECT according to existing default privileges.
- Do not alter the global database role architecture.
- Extend PostgreSQL integration assertions for the catalogue grants and the new composite FKs/partial unique index.

## 7. Testing requirements

Add SQLite schema tests covering:
- schema creation and seeded asset types;
- code uniqueness within a factory, including archived assets;
- same code in another factory does not collide;
- machine sequence missing / zero / negative is rejected;
- same sequence in another station is accepted;
- duplicate active sequence in one station is rejected;
- archived machine sequence can coexist with active machine sequence;
- directed links with valid references;
- cross-factory/organization parent/source/target references are rejected;
- cycle and self-loop flow links are accepted;
- buffer capacity rejects non-positive values when present;
- both migration paths described above.

Extend PostgreSQL integration checks for:
- asset-type catalogue grants (runtime read-only, backup read-only);
- asset/link tables created by migration;
- composite tenant/factory FK protection;
- active-machine partial unique index semantics;
- cycle and self-loop acceptance.

Keep tests deterministic and isolated. Do not weaken or skip existing tests to make the patch pass.

## 8. Code quality

- Python 3.13, SQLAlchemy 2.x typed ORM style, Alembic.
- Maintain naming conventions and Ruff style already used.
- Use portable SQLAlchemy constructs for checks/indexes where possible, with PostgreSQL/SQLite partial-index predicates.
- No new dependency unless essential; justify and identify any licensing/runtime impact.
- Keep current M0a tables and behavior unchanged.
- Do not mark M1 or any requirement complete; this is the first schema increment only.

## 9. Required response from you

Return:
1. A complete unified Git diff for the five allowed files.
2. Short schema explanation and relationship diagram in text.
3. Exact migration strategy for fresh versus existing 0001 databases.
4. Test cases added and exact commands the owner should run.
5. Any unimplemented requirements or decisions requiring owner review.
6. Any concern about the written requirements or contradictions you detected.

Do not claim execution or success of tests, Docker, or GitHub Actions. You only return the proposed patch. Wait for review before any further M1 task.

---

# Embedded source files


## SOURCE: backend/app/models.py (full)

```
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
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
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str] = mapped_column(String(80), nullable=False)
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

```

## SOURCE: backend/app/database.py (full)

```
from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sqlalchemy.pool import StaticPool


class Base(DeclarativeBase):
    pass


def build_engine(database_url: str, *, echo: bool = False) -> Engine:
    if database_url.startswith("sqlite"):
        kwargs: dict = {"connect_args": {"check_same_thread": False}, "echo": echo}
        if database_url in {"sqlite://", "sqlite:///:memory:"}:
            kwargs["poolclass"] = StaticPool
        engine = create_engine(database_url, **kwargs)

        @event.listens_for(engine, "connect")
        def enable_sqlite_foreign_keys(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return engine

    return create_engine(database_url, pool_pre_ping=True, pool_size=10, max_overflow=20, echo=echo)


def build_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, class_=Session)


def get_db_from_request(request) -> Generator[Session, None, None]:
    factory = request.app.state.session_factory
    db = factory()
    try:
        yield db
    finally:
        db.close()

```

## SOURCE: backend/migrations/env.py (full)

```
from __future__ import annotations

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app import models  # noqa: F401 - register all mapped tables
from app.database import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

migration_url = os.getenv("IDTP_MIGRATION_DATABASE_URL") or os.getenv("IDTP_DATABASE_URL")
if migration_url:
    config.set_main_option("sqlalchemy.url", migration_url.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        if connection.dialect.name == "postgresql":
            # The login role app_migrator is explicitly allowed to SET ROLE app_owner.
            connection.exec_driver_sql("SET ROLE app_owner")
            connection.commit()
        context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
        with context.begin_transaction():
            context.run_migrations()
    connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

```

## SOURCE: backend/migrations/versions/0001_m0a_identity_security.py (full)

```
"""Create M0a identity, organization scope, sessions, throttling and audit tables.

Revision ID: 0001_m0a_identity
Revises:
Create Date: 2026-11-23
"""
from alembic import op
from sqlalchemy import text

from app import models  # noqa: F401
from app.database import Base

revision = "0001_m0a_identity"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)
    if bind.dialect.name == "postgresql":
        op.execute(text("""
            CREATE OR REPLACE FUNCTION prevent_audit_log_mutation()
            RETURNS trigger
            LANGUAGE plpgsql
            AS $$
            BEGIN
                RAISE EXCEPTION 'audit_log is append-only';
            END;
            $$;
        """))
        op.execute(text("""
            CREATE TRIGGER trg_audit_log_no_update_delete
            BEFORE UPDATE OR DELETE ON audit_log
            FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation();
        """))
        op.execute(text("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM PUBLIC"))
        op.execute(text("GRANT SELECT, INSERT ON TABLE audit_log TO app_runtime"))
        op.execute(text("REVOKE UPDATE, DELETE, TRUNCATE ON TABLE audit_log FROM app_runtime"))
        op.execute(text("GRANT SELECT ON TABLE audit_log TO app_backup"))
        op.execute(text("REVOKE ALL ON TABLE alembic_version FROM app_runtime"))
        op.execute(text("REVOKE ALL ON TABLE alembic_version FROM app_backup"))
    elif bind.dialect.name == "sqlite":
        op.execute(
            text(
                "CREATE TRIGGER IF NOT EXISTS audit_log_no_update "
                "BEFORE UPDATE ON audit_log BEGIN "
                "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
            )
        )
        op.execute(
            text(
                "CREATE TRIGGER IF NOT EXISTS audit_log_no_delete "
                "BEFORE DELETE ON audit_log BEGIN "
                "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
            )
        )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute(text("DROP TRIGGER IF EXISTS trg_audit_log_no_update_delete ON audit_log"))
        op.execute(text("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()"))
    elif bind.dialect.name == "sqlite":
        op.execute(text("DROP TRIGGER IF EXISTS audit_log_no_update"))
        op.execute(text("DROP TRIGGER IF EXISTS audit_log_no_delete"))
    Base.metadata.drop_all(bind=bind)

```

## SOURCE: backend/tests/conftest.py (full)

```
from __future__ import annotations

from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.database import Base, build_engine, build_session_factory
from app.main import create_app
from app.models import User
from app.security import hash_password
from app.services.auth import issue_initial_setup_token


@dataclass
class TestSystem:
    client: TestClient
    engine: Engine
    session_factory: sessionmaker[Session]
    settings: Settings
    setup_token: str
    admin_id: str | None = None
    organization_id: str | None = None


@pytest.fixture

def system() -> TestSystem:
    engine = build_engine("sqlite://")
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TRIGGER audit_log_no_update "
            "BEFORE UPDATE ON audit_log BEGIN "
            "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )
        connection.exec_driver_sql(
            "CREATE TRIGGER audit_log_no_delete "
            "BEFORE DELETE ON audit_log BEGIN "
            "SELECT RAISE(ABORT, 'audit_log is append-only'); END"
        )
    factory = build_session_factory(engine)
    settings = Settings(
        environment="test",
        database_url="sqlite://",
        security_pepper="test-pepper-material-that-is-at-least-32-bytes",
        cookie_secure=False,
        login_failure_limit=3,
        login_failure_window_minutes=15,
        login_lock_minutes=15,
    )
    app = create_app(settings, engine_override=engine)
    client = TestClient(app)
    with factory() as db:
        setup_token = issue_initial_setup_token(db)
    test_system = TestSystem(client, engine, factory, settings, setup_token)
    try:
        yield test_system
    finally:
        client.close()
        engine.dispose()


def bootstrap_admin(system: TestSystem, *, password: str = "A-Strong-Admin-Pass-2026") -> dict:
    response = system.client.post(
        "/api/v1/setup/initial-admin",
        headers={"X-Setup-Token": system.setup_token},
        json={
            "organization_name": "North Plant Group",
            "organization_slug": "north-plant",
            "admin_name": "Initial Admin",
            "admin_email": "admin@example.test",
            "password": password,
        },
    )
    assert response.status_code == 201, response.text
    payload = response.json()
    system.admin_id = payload["admin"]["id"]
    system.organization_id = payload["organization_id"]
    return payload


def sign_in(
    system: TestSystem,
    *,
    email: str = "admin@example.test",
    password: str = "A-Strong-Admin-Pass-2026",
) -> str:
    response = system.client.post(
        "/api/v1/auth/login",
        json={"organization_slug": "north-plant", "email": email, "password": password},
    )
    assert response.status_code == 200, response.text
    csrf = response.json()["csrf_token"]
    return csrf


def csrf_headers(token: str) -> dict[str, str]:
    return {"X-CSRF-Token": token}


def create_factory(system: TestSystem, token: str, *, name: str = "Packaging Factory") -> str:
    response = system.client.post(
        "/api/v1/admin/factories",
        headers=csrf_headers(token),
        json={"name": name, "timezone": "Europe/Istanbul"},
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def insert_user(system: TestSystem, *, org_id: str, email: str, name: str) -> User:
    with system.session_factory() as db:
        user = User(
            organization_id=org_id,
            email=email,
            full_name=name,
            password_hash=hash_password("Temporary-Password-2026"),
            must_change_password=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

```

## SOURCE: backend/tests/test_postgres_integration.py (full)

```
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models import AuditEvent, Membership, Organization, User
from app.security import hash_password
from app.services.auth import issue_initial_setup_token

RUNTIME_URL = os.getenv("IDTP_POSTGRES_TEST_URL")
MIGRATOR_URL = os.getenv("IDTP_MIGRATION_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not RUNTIME_URL or not MIGRATOR_URL,
    reason="PostgreSQL integration requires IDTP_POSTGRES_TEST_URL and IDTP_MIGRATION_DATABASE_URL.",
)


def test_postgres_roles_migrations_and_concurrent_admin_governance():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    migrator_engine = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    settings = Settings(
        environment="production",
        database_url=RUNTIME_URL,
        security_pepper="postgres-integration-pepper-material-32-bytes-min",
        cookie_secure=True,
        trusted_proxy_header=False,
    )
    app = create_app(settings, engine_override=runtime_engine)

    try:
        # The login role is the only identity used by API-style DB sessions.
        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            role_rows = connection.execute(text("""
                SELECT
                    has_table_privilege('app_runtime', 'organizations', 'SELECT'),
                    has_table_privilege('app_runtime', 'organizations', 'INSERT'),
                    has_table_privilege('app_runtime', 'audit_log', 'SELECT'),
                    has_table_privilege('app_runtime', 'audit_log', 'INSERT'),
                    has_table_privilege('app_runtime', 'audit_log', 'UPDATE'),
                    has_table_privilege('app_runtime', 'audit_log', 'DELETE'),
                    has_table_privilege('app_runtime', 'audit_log', 'TRUNCATE'),
                    has_table_privilege('app_backup', 'audit_log', 'SELECT'),
                    has_table_privilege('app_backup', 'audit_log', 'INSERT'),
                    has_table_privilege('app_maintenance', 'audit_log', 'SELECT'),
                    has_table_privilege('app_maintenance', 'audit_log', 'DELETE'),
                    has_schema_privilege('app_runtime', 'public', 'CREATE'),
                    has_table_privilege('app_runtime', 'alembic_version', 'SELECT')
            """)).one()
            assert role_rows == (True, True, True, True, False, False, False, True, False, False, False, False, False)
            role_flags = connection.execute(
                text(
                    "SELECT rolcanlogin, rolsuper "
                    "FROM pg_roles WHERE rolname='app_owner'"
                )
            ).one()
            assert role_flags == (False, False)
            assert connection.scalar(text("SELECT pg_has_role('app_migrator', 'app_owner', 'SET')")) is True
            assert connection.scalar(text("""
                SELECT EXISTS (
                    SELECT 1 FROM pg_trigger
                    WHERE tgname = 'trg_audit_log_no_update_delete' AND NOT tgisinternal
                )
            """)) is True

        # First-admin setup is serialized by the singleton setup row.
        with Session(runtime_engine) as db:
            setup_token = issue_initial_setup_token(db)

        setup_payloads = [
            {
                "organization_name": f"First Install {index}",
                "organization_slug": f"first-install-{index}",
                "admin_name": f"First Admin {index}",
                "admin_email": f"first-admin-{index}@example.test",
                "password": "First-Admin-Password-2026",
            }
            for index in (1, 2)
        ]

        def perform_setup(payload: dict) -> int:
            with TestClient(app, base_url="https://localhost") as client:
                response = client.post(
                    "/api/v1/setup/initial-admin",
                    headers={"X-Setup-Token": setup_token},
                    json=payload,
                )
                return response.status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            setup_statuses = list(pool.map(perform_setup, setup_payloads))
        assert sorted(setup_statuses) == [201, 410]

        with Session(runtime_engine) as db:
            organization = db.scalar(select(Organization))
            first_admin = db.scalar(select(User).where(User.organization_id == organization.id))
            second_admin = User(
                organization_id=organization.id,
                email="second-admin@example.test",
                full_name="Second Admin",
                password_hash=hash_password("Second-Admin-Password-2026"),
                must_change_password=False,
            )
            db.add(second_admin)
            db.flush()
            db.add(Membership(
                organization_id=organization.id,
                user_id=second_admin.id,
                factory_id=None,
                scope_key="__organization__",
                role="Admin",
            ))
            db.commit()
            first_admin_id = first_admin.id
            second_admin_id = second_admin.id
            organization_id = organization.id

        first_client = TestClient(app, base_url="https://localhost")
        second_client = TestClient(app, base_url="https://localhost")
        try:
            first_login = first_client.post(
                "/api/v1/auth/login",
                json={
                    "organization_slug": setup_payloads[0]["organization_slug"],
                    "email": "first-admin-1@example.test",
                    "password": "First-Admin-Password-2026",
                },
            )
            # Exactly one of the two first-setup payloads won. Discover the resulting slug.
            if first_login.status_code != 200:
                first_client.close()
                first_client = TestClient(app, base_url="https://localhost")
                first_login = first_client.post(
                    "/api/v1/auth/login",
                    json={
                        "organization_slug": setup_payloads[1]["organization_slug"],
                        "email": "first-admin-2@example.test",
                        "password": "First-Admin-Password-2026",
                    },
                )
            assert first_login.status_code == 200
            with Session(runtime_engine) as db:
                org_slug = db.get(Organization, organization_id).slug
            second_login = second_client.post(
                "/api/v1/auth/login",
                json={
                    "organization_slug": org_slug,
                    "email": "second-admin@example.test",
                    "password": "Second-Admin-Password-2026",
                },
            )
            assert second_login.status_code == 200
            first_csrf = first_login.json()["csrf_token"]
            second_csrf = second_login.json()["csrf_token"]

            def demote_other(client: TestClient, csrf_token: str, target_user_id: str) -> int:
                response = client.delete(
                    f"/api/v1/admin/users/{target_user_id}/admin-membership",
                    headers={"X-CSRF-Token": csrf_token},
                )
                return response.status_code

            with ThreadPoolExecutor(max_workers=2) as pool:
                results = list(pool.map(
                    lambda args: demote_other(*args),
                    [
                        (first_client, first_csrf, second_admin_id),
                        (second_client, second_csrf, first_admin_id),
                    ],
                ))
            assert results.count(204) == 1
            assert sorted(results) in ([204, 403], [204, 409])
            with Session(runtime_engine) as db:
                remaining_admins = db.scalar(
                    select(User.id)
                    .join(Membership, Membership.user_id == User.id)
                    .where(
                        Membership.organization_id == organization_id,
                        Membership.factory_id.is_(None),
                        Membership.role == "Admin",
                        User.is_active.is_(True),
                    )
                )
                admin_count = db.scalar(
                    select(func.count(Membership.id))
                    .join(User, User.id == Membership.user_id)
                    .where(
                        Membership.organization_id == organization_id,
                        Membership.factory_id.is_(None),
                        Membership.role == "Admin",
                        User.is_active.is_(True),
                    )
                )
                assert remaining_admins is not None
                assert admin_count == 1
        finally:
            first_client.close()
            second_client.close()

        # Audit append-only is also protected by a database trigger, not only API permissions.
        audit_id = None
        with Session(runtime_engine) as db:
            org = db.get(Organization, organization_id)
            audit = AuditEvent(
                organization_id=org.id,
                actor_user_id=None,
                event_type="ci.append_only_probe",
                outcome="success",
                metadata_json={"probe": True},
            )
            db.add(audit)
            db.commit()
            audit_id = audit.id

        with migrator_engine.connect() as connection:
            connection.exec_driver_sql("SET ROLE app_owner")
            with pytest.raises(DBAPIError):
                connection.execute(text("UPDATE audit_log SET outcome='tampered' WHERE id=:id"), {"id": audit_id})
            connection.rollback()

    finally:
        app.state.engine.dispose()
        runtime_engine.dispose()
        migrator_engine.dispose()

```

## SOURCE: backend/pyproject.toml (full)

```
[project]
name = "industrial-digital-twin-platform"
version = "0.1.0"
description = "Industrial Digital Twin Platform - M0a foundation"
requires-python = ">=3.13,<3.14"
license = { text = "Proprietary application; dependencies retain their respective licenses" }

[tool.pytest.ini_options]
addopts = "-ra --strict-markers"
testpaths = ["tests"]

[tool.ruff]
line-length = 120
target-version = "py313"

[tool.ruff.lint]
select = ["E", "F", "I", "B"]

```

## SOURCE: deploy/postgres-init/001-roles.sql (full)

```
\set ON_ERROR_STOP on
\getenv MIGRATOR_PASSWORD APP_MIGRATOR_PASSWORD
\getenv RUNTIME_PASSWORD APP_RUNTIME_PASSWORD
\getenv BACKUP_PASSWORD APP_BACKUP_PASSWORD
\getenv MAINTENANCE_PASSWORD APP_MAINTENANCE_PASSWORD

-- The bootstrap superuser is used only by the PostgreSQL container entrypoint.
-- app_owner is a NOLOGIN owner role; runtime components never authenticate as it.
SELECT 'CREATE ROLE app_owner NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT'
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_owner') \gexec
SELECT format('CREATE ROLE app_migrator LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'MIGRATOR_PASSWORD')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_migrator') \gexec
SELECT format('CREATE ROLE app_runtime LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'RUNTIME_PASSWORD')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_runtime') \gexec
SELECT format('CREATE ROLE app_backup LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'BACKUP_PASSWORD')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_backup') \gexec
SELECT format('CREATE ROLE app_maintenance LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT', :'MAINTENANCE_PASSWORD')
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'app_maintenance') \gexec

ALTER ROLE app_migrator NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE app_runtime NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE app_backup NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
ALTER ROLE app_maintenance NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT;
GRANT app_owner TO app_migrator WITH ADMIN FALSE, INHERIT FALSE, SET TRUE;

GRANT CREATE ON DATABASE idtp TO app_owner;
ALTER SCHEMA public OWNER TO app_owner;
REVOKE CREATE ON DATABASE idtp FROM app_owner;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO app_migrator, app_runtime, app_backup, app_maintenance;
GRANT CONNECT ON DATABASE idtp TO app_migrator, app_runtime, app_backup, app_maintenance;

ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public
    GRANT SELECT ON TABLES TO app_backup;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO app_runtime;
ALTER DEFAULT PRIVILEGES FOR ROLE app_owner IN SCHEMA public
    GRANT SELECT ON SEQUENCES TO app_backup;

-- app_maintenance has no table rights in M0a. Its narrowly-scoped retention
-- rights may be added only after DEC-SEC-02 is decided in M0b.

```

## SOURCE: .github/workflows/ci.yml (full)

```
name: M0a validation

on:
  push:
  pull_request:
  workflow_dispatch:

permissions:
  contents: read

jobs:
  python-quality-security:
    runs-on: ubuntu-latest
    env:
      PIP_DISABLE_PIP_VERSION_CHECK: "1"
      PYTHONDONTWRITEBYTECODE: "1"
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13.18"
          cache: pip
          cache-dependency-path: backend/requirements*.txt
      - name: Install pinned Python dependencies
        working-directory: backend
        run: python -m pip install --requirement requirements-dev.txt
      - name: Compile Python source
        run: python -m compileall -q backend/app backend/migrations backend/tests scripts
      - name: Run SQLite application and deployment-contract tests
        working-directory: backend
        run: python -m pytest -q tests/test_identity_security.py tests/test_deployment_contract.py
      - name: Enforce minimum patched FastAPI security version
        run: python scripts/check_fastapi_security_floor.py
      - name: Audit runtime dependencies against the PyPA advisory database
        run: pip-audit --strict --vulnerability-service pypi --requirement backend/requirements.txt
      - name: Audit runtime dependencies against OSV
        run: pip-audit --strict --vulnerability-service osv --requirement backend/requirements.txt
      - name: Lint Python source
        working-directory: backend
        run: ruff check app migrations tests ../scripts/check_fastapi_security_floor.py

  postgres-integration:
    runs-on: ubuntu-latest
    env:
      APP_MIGRATOR_PASSWORD: ci-migrator-password-not-for-production
      APP_RUNTIME_PASSWORD: ci-runtime-password-not-for-production
      APP_BACKUP_PASSWORD: ci-backup-password-not-for-production
      APP_MAINTENANCE_PASSWORD: ci-maintenance-password-not-for-production
      PIP_DISABLE_PIP_VERSION_CHECK: "1"
      PYTHONDONTWRITEBYTECODE: "1"
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13.18"
          cache: pip
          cache-dependency-path: backend/requirements*.txt
      - name: Install pinned Python dependencies
        working-directory: backend
        run: python -m pip install --requirement requirements-dev.txt
      - name: Configure Google Artifact Registry Docker Hub cache
        run: bash scripts/configure-ci-docker-mirror.sh
      - name: Validate Docker mirror helper shell syntax
        run: bash -n scripts/configure-ci-docker-mirror.sh
      - name: Start PostgreSQL service container
        shell: bash
        run: |
          docker pull postgres:18.7-bookworm
          docker run --detach --name idtp-postgres \
            --env POSTGRES_DB=idtp \
            --env POSTGRES_USER=idtp_bootstrap \
            --env POSTGRES_PASSWORD=bootstrap-ci-password-only \
            --publish 5432:5432 \
            --health-cmd "pg_isready -U idtp_bootstrap -d idtp" \
            --health-interval 5s \
            --health-timeout 3s \
            --health-retries 20 \
            postgres:18.7-bookworm

          ready=0
          for attempt in $(seq 1 60); do
            health="$(docker inspect --format '{{.State.Health.Status}}' idtp-postgres 2>/dev/null || true)"
            if [ "$health" = "healthy" ]; then
              ready=1
              break
            fi
            if [ "$health" = "unhealthy" ]; then
              docker logs idtp-postgres
              exit 1
            fi
            sleep 2
          done
          if [ "$ready" -ne 1 ]; then
            docker logs idtp-postgres || true
            echo "PostgreSQL did not become healthy within 120 seconds."
            exit 1
          fi
      - name: Initialize PostgreSQL role separation
        shell: bash
        run: |
          container_id="$(docker inspect --format '{{.Id}}' idtp-postgres)"
          test -n "$container_id"
          docker exec -i \
            -e APP_MIGRATOR_PASSWORD="$APP_MIGRATOR_PASSWORD" \
            -e APP_RUNTIME_PASSWORD="$APP_RUNTIME_PASSWORD" \
            -e APP_BACKUP_PASSWORD="$APP_BACKUP_PASSWORD" \
            -e APP_MAINTENANCE_PASSWORD="$APP_MAINTENANCE_PASSWORD" \
            "$container_id" \
            psql -v ON_ERROR_STOP=1 -U idtp_bootstrap -d idtp < deploy/postgres-init/001-roles.sql
      - name: Apply production Alembic migration as app_migrator
        env:
          IDTP_MIGRATION_DATABASE_URL: postgresql+psycopg://app_migrator:ci-migrator-password-not-for-production@127.0.0.1:5432/idtp
        working-directory: backend
        run: alembic -c alembic.ini upgrade head
      - name: Diagnose PostgreSQL migration schema and role context
        env:
          PGPASSWORD: ${{ env.APP_MIGRATOR_PASSWORD }}
        run: |
          psql -h 127.0.0.1 -U app_migrator -d idtp -v ON_ERROR_STOP=1 <<'SQL'
          SELECT session_user, current_user, current_schema(), current_setting('search_path');
          SELECT schemaname, tablename
          FROM pg_tables
          ORDER BY schemaname, tablename;
          SQL
      - name: Run PostgreSQL role, concurrency, and audit integration tests
        env:
          IDTP_POSTGRES_TEST_URL: postgresql+psycopg://app_runtime:ci-runtime-password-not-for-production@127.0.0.1:5432/idtp
          IDTP_MIGRATION_DATABASE_URL: postgresql+psycopg://app_migrator:ci-migrator-password-not-for-production@127.0.0.1:5432/idtp
        working-directory: backend
        run: python -m pytest -q tests/test_postgres_integration.py
      - name: Remove PostgreSQL service container
        if: always()
        run: docker rm --force idtp-postgres 2>/dev/null || true

  compose-smoke:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v6
      - uses: actions/setup-python@v6
        with:
          python-version: "3.13.18"
      - name: Configure Google Artifact Registry Docker Hub cache
        run: bash scripts/configure-ci-docker-mirror.sh
      - name: Validate Docker mirror helper shell syntax
        run: bash -n scripts/configure-ci-docker-mirror.sh
      - name: Prepare random local credentials and TLS certificate
        run: |
          python scripts/init-env.py
          sh scripts/create-local-tls.sh
      - name: Validate Compose configuration
        run: docker compose --env-file .env config --quiet
      - name: Build and start all M0a services
        run: docker compose --env-file .env up --build --detach
      - name: Verify backend images do not ship a setuid /usr/bin/mount
        shell: bash
        run: |
          set -Eeuo pipefail

          # Inspect each service image directly (a fresh container started from the image ID),
          # not the service container, so the exited migrate job is checked the same way.
          for service in api worker migrate; do
            image_id="$(docker compose --env-file .env images --quiet "$service" | sed -n '1p')"
            if [ -z "$image_id" ]; then
              echo "$service: could not resolve the backend image ID from Docker Compose." >&2
              docker compose --env-file .env images "$service" >&2 || true
              exit 1
            fi

            echo "=== $service ($image_id): /usr/bin/mount must be absent or not setuid ==="
            if ! result="$(docker run --rm --pull never --network none --entrypoint sh "$image_id" -eu -c '
              if [ ! -e /usr/bin/mount ]; then
                echo "/usr/bin/mount: absent (nothing to harden)"
                exit 0
              fi
              stat -L -c "/usr/bin/mount: present mode=%A (octal %a) owner=%U:%G" /usr/bin/mount
              if [ -u /usr/bin/mount ]; then
                echo "ERROR: /usr/bin/mount is present and still has the setuid bit." >&2
                exit 1
              fi
              echo "/usr/bin/mount: setuid bit is not set"
            ' 2>&1)"; then
              printf '%s: setuid assertion FAILED for /usr/bin/mount in image %s\n%s\n' "$service" "$image_id" "$result" >&2
              exit 1
            fi
            printf '%s\n' "$result"
          done
      - name: Verify SQLite is not used by production API or Worker for CVE-2025-7458
        shell: bash
        run: |
          set -Eeuo pipefail

          for service in api worker; do
            docker compose --env-file .env exec --no-TTY "$service" python -c 'import sqlite3; from sqlalchemy.engine import make_url; from app.config import get_settings; settings = get_settings(); url = make_url(settings.database_url); assert settings.environment == "production"; assert url.drivername == "postgresql+psycopg" and url.username == "app_runtime"; print("environment=" + settings.environment + "; driver=" + url.drivername + "; role=" + url.username + "; bundled_sqlite_version=" + sqlite3.sqlite_version)'
          done

      - name: Verify Perl Module::Load exposure boundary for CVE-2026-151128 and CVE-2026-151129
        shell: bash
        run: |
          set -Eeuo pipefail

          echo "=== PostgreSQL image: Module::Load version and file presence ==="
          module_load_version="$(docker compose --env-file .env exec --no-TTY db perl -MModule::Load -e 'print "$Module::Load::VERSION\n"')"
          printf 'postgres_module_load_version=%s\n' "$module_load_version"
          test -n "$module_load_version"
          docker compose --env-file .env exec --no-TTY db test -f /usr/share/perl/5.36.0/Module/Load.pm

          echo "=== PostgreSQL image: PL/Perl extensions are unavailable ==="
          available_plperl="$(
            docker compose --env-file .env exec --no-TTY db sh -ec 'export PGPASSWORD="$POSTGRES_PASSWORD"; exec psql --host 127.0.0.1 --username idtp_bootstrap --dbname idtp --no-psqlrc --tuples-only --no-align' <<'SQL'
          SELECT count(*)
          FROM pg_available_extensions
          WHERE name IN ('plperl', 'plperlu');
          SQL
          )"
          available_plperl="$(printf '%s' "$available_plperl" | tr -d '[:space:]')"
          printf 'available_plperl_extensions=%s\n' "$available_plperl"
          test "$available_plperl" = "0"

          echo "=== Backend images: Module::Load is not importable ==="
          for service in api migrate worker; do
            image_id="$(docker compose --env-file .env images --quiet "$service" | head -n 1)"
            test -n "$image_id"
            docker run --rm --entrypoint sh "$image_id" -ec '
              command -v perl >/dev/null 2>&1
              if perl -MModule::Load -e 1 >/dev/null 2>&1; then
                echo "Module::Load is unexpectedly importable in this backend image." >&2
                exit 1
              fi
              test ! -f /usr/share/perl/5.36.0/Module/Load.pm
            '
            printf '%s: Module::Load unavailable\n' "$service"
          done

          echo "=== Python application source: no Module::Load call sites ==="
          if grep -R -n -E 'Module::Load|load_remote|autoload_remote' backend --include='*.py'; then
            echo "Unexpected Module::Load integration found in backend Python source." >&2
            exit 1
          fi
          echo "backend_python_module_load_references=none"

      - name: Diagnose PostgreSQL XML parser exposure for CVE-2026-6653
        shell: bash
        run: |
          set -Eeuo pipefail

          echo "=== PostgreSQL XML function availability and runtime-role privilege ==="
          docker compose --env-file .env exec --no-TTY db sh -ec 'export PGPASSWORD="$APP_RUNTIME_PASSWORD"; exec psql --host 127.0.0.1 --username app_runtime --dbname idtp --no-psqlrc --set ON_ERROR_STOP=1' <<'SQL'
          SELECT current_user AS database_role,
                 has_function_privilege(
                     current_user,
                     'pg_catalog.xml_is_well_formed_document(text)',
                     'EXECUTE'
                 ) AS can_execute_xml_helper
          \gset
          \echo database_role=app_runtime
          \echo can_execute_xml_helper=:can_execute_xml_helper
          \if :can_execute_xml_helper
          SELECT pg_catalog.xml_is_well_formed_document('<root/>') AS benign_xml_function_probe;
          SELECT XMLPARSE(DOCUMENT '<root/>') IS NOT NULL AS benign_xmlparse_expression_probe;
          SELECT '<root/>'::pg_catalog.xml IS NOT NULL AS benign_xml_cast_probe;
          \else
          \echo "The runtime role cannot execute the XML helper function; parser-expression probes skipped."
          \endif
          SQL
      - name: Verify proxy edge publication and backend isolation
        shell: bash
        run: |
          proxy_id="$(docker compose --env-file .env ps -q proxy)"
          test -n "$proxy_id"
          proxy_networks="$(docker inspect "$proxy_id" --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}')"
          case "$proxy_networks" in
            *idtp-private*) ;;
            *) echo "Proxy is missing idtp-private network"; exit 1 ;;
          esac
          case "$proxy_networks" in
            *idtp-edge*) ;;
            *) echo "Proxy is missing idtp-edge network"; exit 1 ;;
          esac

          for service in api db worker migrate; do
            service_id="$(docker compose --env-file .env ps --all --quiet "$service")"
            test -n "$service_id"
            networks="$(docker inspect "$service_id" --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}')"
            case "$networks" in
              *idtp-private*) ;;
              *) echo "$service is missing idtp-private network"; exit 1 ;;
            esac
            case "$networks" in
              *idtp-edge*) echo "$service unexpectedly joined idtp-edge"; exit 1 ;;
            esac
          done

          published_port="$(docker compose --env-file .env port proxy 8443)"
          printf 'Published HTTPS endpoint(s):\n%s\n' "$published_port"
          test -n "$published_port"
      - name: Smoke-test HTTPS, API readiness, and first-run setup
        shell: bash
        run: |
          ready=0
          for attempt in $(seq 1 60); do
            if curl --silent --insecure --fail https://127.0.0.1:8443/health/ready >/dev/null; then
              ready=1
              break
            fi
            sleep 2
          done
          if [ "$ready" -ne 1 ]; then
            docker compose --env-file .env ps
            echo "=== Host TCP check for HTTPS port 8443 ==="
            timeout 5 bash -c '</dev/tcp/127.0.0.1/8443' && echo "TCP connection succeeded" || echo "TCP connection failed"
            echo "=== HTTPS/TLS diagnostic ==="
            curl --verbose --insecure --max-time 10 https://127.0.0.1:8443/health/ready || true
            echo "=== Effective Nginx configuration ==="
            docker compose --env-file .env exec --no-TTY proxy nginx -T 2>&1 || true
            echo "=== Proxy, API, and database logs ==="
            docker compose --env-file .env logs --no-color proxy api db || true
            exit 1
          fi
          curl --silent --show-error --insecure --fail --max-time 15 https://127.0.0.1:8443/health/ready

          root_body="$RUNNER_TEMP/idtp-root-response.txt"
          root_status="$(curl --silent --show-error --insecure --output "$root_body" --write-out '%{http_code}' --max-time 15 https://127.0.0.1:8443/)"
          echo "Root endpoint HTTP status: $root_status"
          head -c 1000 "$root_body" || true
          test "$root_status" = "200"
          grep -q 'Industrial Digital Twin Platform' "$root_body"

          setup_token="$(docker compose --env-file .env exec --no-TTY api python -m app.cli issue-setup-token | tail -n 1)"
          test -n "$setup_token"
          setup_body="$RUNNER_TEMP/idtp-setup-response.json"
          setup_status="$(curl --silent --show-error --insecure --output "$setup_body" --write-out '%{http_code}' --max-time 30 \
            -H 'Content-Type: application/json' \
            -H "X-Setup-Token: $setup_token" \
            -d '{"organization_name":"CI Org","organization_slug":"ci-org","admin_name":"CI Admin","admin_email":"admin@ci.example","password":"CI-Admin-Strong-Password-2026"}' \
            https://127.0.0.1:8443/api/v1/setup/initial-admin)"
          echo "Initial-admin endpoint HTTP status: $setup_status"
          cat "$setup_body"
          test "$setup_status" = "201"
          python -c 'import json,sys; assert json.load(open(sys.argv[1]))["organization_slug"] == "ci-org"' "$setup_body"
      - name: Export, reload, and install from offline image bundle
        shell: bash
        run: |
          set -euo pipefail
          offline_dir="$RUNNER_TEMP/idtp-offline-images"
          sh scripts/export-offline-images.sh "$offline_dir"

          (
            cd "$offline_dir"
            sha256sum --check idtp-images.tar.sha256
            tar -tf idtp-images.tar >/dev/null
            test -s images.txt
          )

          echo "=== Stop the connected deployment and remove its persistent data ==="
          docker compose --env-file .env down --volumes --remove-orphans

          echo "=== Remove every exported image reference from the Docker daemon ==="
          while IFS= read -r image; do
            [ -n "$image" ] || continue
            docker image rm --force "$image"
          done < "$offline_dir/images.txt"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            if docker image inspect "$image" >/dev/null 2>&1; then
              echo "Image was not removed before offline reload: $image" >&2
              exit 1
            fi
          done < "$offline_dir/images.txt"

          echo "=== Load the deployment images only from the transferred archive ==="
          docker load --input "$offline_dir/idtp-images.tar"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            docker image inspect "$image" >/dev/null
          done < "$offline_dir/images.txt"

          echo "=== Reinstall without image pulls or Dockerfile builds ==="
          docker compose --env-file .env up --detach --pull never --no-build

          ready=0
          for attempt in $(seq 1 60); do
            if curl --silent --insecure --fail https://127.0.0.1:8443/health/ready >/dev/null; then
              ready=1
              break
            fi
            sleep 2
          done
          if [ "$ready" -ne 1 ]; then
            docker compose --env-file .env ps
            docker compose --env-file .env logs --no-color proxy api db || true
            echo "Offline image-bundle deployment did not become ready." >&2
            exit 1
          fi

          curl --silent --show-error --insecure --fail --max-time 15 \
            https://127.0.0.1:8443/health/ready
          root_body="$RUNNER_TEMP/idtp-offline-root-response.txt"
          root_status="$(curl --silent --show-error --insecure --output "$root_body" \
            --write-out '%{http_code}' --max-time 15 https://127.0.0.1:8443/)"
          test "$root_status" = "200"
          grep -q 'Industrial Digital Twin Platform' "$root_body"

          setup_token="$(docker compose --env-file .env exec --no-TTY api \
            python -m app.cli issue-setup-token | tail -n 1)"
          test -n "$setup_token"
          setup_body="$RUNNER_TEMP/idtp-offline-setup-response.json"
          setup_status="$(curl --silent --show-error --insecure --output "$setup_body" \
            --write-out '%{http_code}' --max-time 30 \
            -H 'Content-Type: application/json' \
            -H "X-Setup-Token: $setup_token" \
            -d '{"organization_name":"Offline CI Org","organization_slug":"offline-ci-org","admin_name":"Offline CI Admin","admin_email":"offline-admin@ci.example","password":"Offline-CI-Strong-Password-2026"}' \
            https://127.0.0.1:8443/api/v1/setup/initial-admin)"
          echo "Offline first-admin endpoint HTTP status: $setup_status"
          test "$setup_status" = "201"
          python -c 'import json,sys; assert json.load(open(sys.argv[1]))["organization_slug"] == "offline-ci-org"' "$setup_body"
      - name: Download pinned Syft
        id: syft
        uses: anchore/sbom-action/download-syft@dfcb83b97731532d72be422cbc51ee64adb6fd56
        with:
          syft-version: v1.57.2
      - name: Generate and validate SPDX and native Syft SBOMs
        shell: bash
        env:
          SYFT_CMD: ${{ steps.syft.outputs.cmd }}
          SYFT_VERSION: v1.57.2
          SYFT_GOLANG_CAPTURE_SYMBOLS: all
          IMAGE_LIST: ${{ runner.temp }}/idtp-offline-images/images.txt
          SBOM_DIR: ${{ runner.temp }}/idtp-sbom
          GIT_COMMIT: ${{ github.sha }}
        run: |
          set -Eeuo pipefail
          test -s "$IMAGE_LIST"
          mkdir -p "$SBOM_DIR"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            safe_name="$(printf '%s' "$image" | sed 's/[^A-Za-z0-9._-]/_/g')"
            sbom_file="$SBOM_DIR/$safe_name.spdx.json"
            syft_json_file="$SBOM_DIR/$safe_name.syft.json"
            echo "Generating SPDX and native Syft JSON SBOMs for $image"
            "$SYFT_CMD" "$image" --scope squashed \
              --output "spdx-json=$sbom_file" \
              --output "json=$syft_json_file"
            test -s "$sbom_file"
            test -s "$syft_json_file"
          done < "$IMAGE_LIST"

          python - <<'PY'
          import hashlib
          import json
          import os
          import re
          import subprocess
          from pathlib import Path

          image_list = Path(os.environ["IMAGE_LIST"])
          sbom_dir = Path(os.environ["SBOM_DIR"])
          commit = os.environ["GIT_COMMIT"]
          syft_version = os.environ["SYFT_VERSION"]

          images = [
              line.strip()
              for line in image_list.read_text(encoding="utf-8").splitlines()
              if line.strip()
          ]
          if not images:
              raise SystemExit("No deployment images were provided for SBOM generation.")
          if len(images) != len(set(images)):
              raise SystemExit("The deployment image list contains duplicate references.")

          records = []
          for image in images:
              safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", image)
              sbom_path = sbom_dir / f"{safe_name}.spdx.json"
              if not sbom_path.is_file():
                  raise SystemExit(f"Missing SBOM for image: {image}")

              document = json.loads(sbom_path.read_text(encoding="utf-8"))
              packages = document.get("packages")
              if not document.get("spdxVersion", "").startswith("SPDX-"):
                  raise SystemExit(f"Invalid SPDX document version for {image}")
              if not isinstance(packages, list) or not packages:
                  raise SystemExit(f"SBOM contains no packages for {image}")

              syft_json_path = sbom_dir / f"{safe_name}.syft.json"
              if not syft_json_path.is_file():
                  raise SystemExit(f"Missing native Syft JSON for image: {image}")
              syft_document = json.loads(syft_json_path.read_text(encoding="utf-8"))
              syft_artifacts = syft_document.get("artifacts")
              if not isinstance(syft_artifacts, list) or not syft_artifacts:
                  raise SystemExit(f"Native Syft JSON contains no artifacts for {image}")

              go_binary_artifacts = []
              go_symbol_artifacts = []
              go_symbol_count = 0
              for artifact in syft_artifacts:
                  metadata = artifact.get("metadata") or {}
                  if metadata.get("goCompiledVersion"):
                      go_binary_artifacts.append(artifact)
                      symbols = metadata.get("symbols") or {}
                      if isinstance(symbols, dict) and symbols:
                          go_symbol_artifacts.append(artifact)
                          go_symbol_count += sum(
                              len(symbol_names)
                              for symbol_names in symbols.values()
                              if isinstance(symbol_names, list)
                          )

              inspect = subprocess.run(
                  ["docker", "image", "inspect", image],
                  check=True,
                  capture_output=True,
                  text=True,
              )
              image_metadata = json.loads(inspect.stdout)[0]
              license_metadata_packages = sum(
                  1
                  for package in packages
                  if (
                      package.get("licenseDeclared") not in (None, "", "NOASSERTION", "NONE")
                      or package.get("licenseConcluded") not in (None, "", "NOASSERTION", "NONE")
                      or package.get("licenseInfoInFiles")
                  )
              )
              records.append(
                  {
                      "image_reference": image,
                      "image_id": image_metadata["Id"],
                      "repository_digests": image_metadata.get("RepoDigests") or [],
                      "sbom_file": sbom_path.name,
                      "sbom_sha256": hashlib.sha256(sbom_path.read_bytes()).hexdigest(),
                      "syft_json_file": syft_json_path.name,
                      "syft_json_sha256": hashlib.sha256(syft_json_path.read_bytes()).hexdigest(),
                      "syft_json_artifact_count": len(syft_artifacts),
                      "go_binary_package_count": len(go_binary_artifacts),
                      "go_symbol_package_count": len(go_symbol_artifacts),
                      "go_symbol_count": go_symbol_count,
                      "spdx_version": document["spdxVersion"],
                      "package_count": len(packages),
                      "packages_with_license_metadata": license_metadata_packages,
                  }
              )

          manifest = {
              "schema_version": 1,
              "git_commit": commit,
              "sbom_tool": "Anchore Syft",
              "sbom_tool_version": syft_version,
              "format": "SPDX JSON",
              "vulnerability_scan_format": "native Syft JSON",
              "scope": "squashed final image filesystem",
              "golang_symbol_capture": os.environ.get("SYFT_GOLANG_CAPTURE_SYMBOLS", "none"),
              "images": records,
          }
          manifest_path = sbom_dir / "sbom-manifest.json"
          manifest_path.write_text(
              json.dumps(manifest, indent=2, sort_keys=True) + "\n",
              encoding="utf-8",
          )
          print(f"Validated {len(records)} SPDX and native Syft JSON SBOM pairs for commit {commit}.")
          for record in records:
              print(
                  f"{record['image_reference']}: "
                  f"{record['package_count']} SPDX packages; "
                  f"{record['packages_with_license_metadata']} with license metadata; "
                  f"{record['go_binary_package_count']} Go binaries; "
                  f"{record['go_symbol_package_count']} with captured symbols "
                  f"({record['go_symbol_count']} symbols)"
              )
          PY
      - name: Upload container SBOM artifacts
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        with:
          name: m0a-container-sboms-${{ github.sha }}
          path: ${{ runner.temp }}/idtp-sbom/
          if-no-files-found: error
          retention-days: 90
      - name: Download pinned Grype
        id: grype
        # Anchore scan-action v7.4.3, pinned to its verified commit; Grype binary version is pinned separately.
        uses: anchore/scan-action/download-grype@11983a512817154c80a9db660c1a184be7513ed6
        with:
          grype-version: v0.122.1
      - name: Scan deployment SBOMs for known vulnerabilities
        shell: bash
        env:
          GRYPE_CMD: ${{ steps.grype.outputs.cmd }}
          GRYPE_VERSION: v0.122.1
          GRYPE_DB_AUTO_UPDATE: "true"
          GRYPE_CHECK_FOR_APP_UPDATE: "false"
          IMAGE_LIST: ${{ runner.temp }}/idtp-offline-images/images.txt
          SBOM_DIR: ${{ runner.temp }}/idtp-sbom
          VULNERABILITY_DIR: ${{ runner.temp }}/idtp-vulnerability-reports
          GIT_COMMIT: ${{ github.sha }}
        run: |
          set -Eeuo pipefail
          test -x "$GRYPE_CMD"
          test -s "$IMAGE_LIST"
          test -s "$SBOM_DIR/sbom-manifest.json"
          mkdir -p "$VULNERABILITY_DIR"

          "$GRYPE_CMD" version --output json > "$VULNERABILITY_DIR/grype-version.json"

          while IFS= read -r image; do
            [ -n "$image" ] || continue
            safe_name="$(printf '%s' "$image" | sed 's/[^A-Za-z0-9._-]/_/g')"
            syft_json_file="$SBOM_DIR/$safe_name.syft.json"
            report_file="$VULNERABILITY_DIR/$safe_name.grype.json"
            test -s "$syft_json_file"
            echo "Scanning native Syft JSON SBOM for $image"
            "$GRYPE_CMD" --output json "sbom:$syft_json_file" > "$report_file"
            test -s "$report_file"
          done < "$IMAGE_LIST"

          "$GRYPE_CMD" db status --output json > "$VULNERABILITY_DIR/grype-db-status.json"

          python - <<'PY'
          import hashlib
          import json
          import os
          import re
          from collections import Counter
          from pathlib import Path

          sbom_dir = Path(os.environ["SBOM_DIR"])
          report_dir = Path(os.environ["VULNERABILITY_DIR"])
          commit = os.environ["GIT_COMMIT"]
          grype_version = os.environ["GRYPE_VERSION"]

          manifest = json.loads((sbom_dir / "sbom-manifest.json").read_text(encoding="utf-8"))
          image_records = manifest.get("images")
          if not isinstance(image_records, list) or not image_records:
              raise SystemExit("SBOM manifest has no image records.")

          expected_images = [
              line.strip()
              for line in Path(os.environ["IMAGE_LIST"]).read_text(encoding="utf-8").splitlines()
              if line.strip()
          ]
          manifest_images = [record.get("image_reference") for record in image_records]
          if len(expected_images) != len(set(expected_images)) or set(expected_images) != set(manifest_images):
              raise SystemExit("The exported image list and SBOM manifest do not match.")

          severity_names = ("critical", "high", "medium", "low", "negligible", "unknown")
          severity_rank = {name: rank for rank, name in enumerate(reversed(severity_names))}
          total_severities = {name: 0 for name in severity_names}
          unique_vulnerabilities = {}
          unique_package_findings = set()
          match_detail_types = Counter()
          matches_with_cpe_fallback = 0
          go_module_match_count = 0
          reports = []

          for image_record in image_records:
              image = image_record["image_reference"]
              safe_name = re.sub(r"[^A-Za-z0-9._-]", "_", image)
              sbom_path = sbom_dir / image_record["sbom_file"]
              syft_json_path = sbom_dir / image_record["syft_json_file"]
              report_path = report_dir / f"{safe_name}.grype.json"
              if not sbom_path.is_file() or not syft_json_path.is_file() or not report_path.is_file():
                  raise SystemExit(f"Missing SPDX SBOM, native Syft JSON, or Grype report for {image}.")
              sbom_sha256 = hashlib.sha256(sbom_path.read_bytes()).hexdigest()
              if sbom_sha256 != image_record.get("sbom_sha256"):
                  raise SystemExit(f"SPDX SBOM checksum mismatch for {image}.")
              syft_json_sha256 = hashlib.sha256(syft_json_path.read_bytes()).hexdigest()
              if syft_json_sha256 != image_record.get("syft_json_sha256"):
                  raise SystemExit(f"Native Syft JSON checksum mismatch for {image}.")

              report = json.loads(report_path.read_text(encoding="utf-8"))
              matches = report.get("matches")
              ignored_matches = report.get("ignoredMatches") or []
              if not isinstance(matches, list) or not isinstance(ignored_matches, list):
                  raise SystemExit(f"Grype report has an invalid match structure for {image}.")

              severities = {name: 0 for name in severity_names}
              image_vulnerability_ids = set()
              for match in matches:
                  vulnerability = match.get("vulnerability") or {}
                  artifact = match.get("artifact") or {}
                  vulnerability_id = str(vulnerability.get("id") or "").strip()
                  if not vulnerability_id or not artifact.get("name") or not artifact.get("version"):
                      raise SystemExit(f"Grype match is missing a vulnerability ID or package identity for {image}.")

                  severity = str(vulnerability.get("severity") or "unknown").strip().lower()
                  if severity not in severities:
                      severity = "unknown"
                  severities[severity] += 1
                  total_severities[severity] += 1
                  image_vulnerability_ids.add(vulnerability_id)

                  current = unique_vulnerabilities.get(vulnerability_id)
                  if current is None or severity_rank[severity] > severity_rank[current]:
                      unique_vulnerabilities[vulnerability_id] = severity

                  unique_package_findings.add(
                      (
                          str(vulnerability.get("namespace") or ""),
                          vulnerability_id,
                          str(artifact.get("type") or ""),
                          str(artifact.get("name") or ""),
                          str(artifact.get("version") or ""),
                      )
                  )

                  if artifact.get("type") == "go-module":
                      go_module_match_count += 1

                  match_details = match.get("matchDetails") or []
                  for detail in match_details:
                      detail_type = str(detail.get("type") or "unknown")
                      match_detail_types[detail_type] += 1
                  if any(detail.get("type") == "cpe-match" for detail in match_details):
                      matches_with_cpe_fallback += 1

              target = (report.get("source") or {}).get("target") or {}
              reports.append(
                  {
                      "image_reference": image,
                      "image_manifest_digest": target.get("manifestDigest"),
                      "sbom_file": sbom_path.name,
                      "sbom_sha256": sbom_sha256,
                      "scan_input_format": "native Syft JSON",
                      "scan_input_file": syft_json_path.name,
                      "scan_input_sha256": syft_json_sha256,
                      "go_binary_package_count": image_record.get("go_binary_package_count", 0),
                      "go_symbol_package_count": image_record.get("go_symbol_package_count", 0),
                      "go_symbol_count": image_record.get("go_symbol_count", 0),
                      "report_file": report_path.name,
                      "report_sha256": hashlib.sha256(report_path.read_bytes()).hexdigest(),
                      "match_count": len(matches),
                      "unique_vulnerability_count": len(image_vulnerability_ids),
                      "matches_by_severity": severities,
                      "ignored_match_count": len(ignored_matches),
                  }
              )

          unique_severities = {name: 0 for name in severity_names}
          for severity in unique_vulnerabilities.values():
              unique_severities[severity] += 1

          unique_ids = list(unique_vulnerabilities)
          unique_cve_count = sum(identifier.startswith("CVE-") for identifier in unique_ids)
          unique_go_advisory_count = sum(identifier.startswith("GO-") for identifier in unique_ids)

          db_status_path = report_dir / "grype-db-status.json"
          version_path = report_dir / "grype-version.json"
          db_status = json.loads(db_status_path.read_text(encoding="utf-8"))
          version_info = json.loads(version_path.read_text(encoding="utf-8"))

          summary = {
              "schema_version": 1,
              "git_commit": commit,
              "scanner": "Anchore Grype",
              "scanner_version": grype_version,
              "source_format": "native Syft JSON",
              "compliance_sbom_format": "SPDX JSON",
              "scan_policy": "report-only; no vulnerability severity threshold is configured",
              "vulnerability_database_status_file": db_status_path.name,
              "vulnerability_database_status": db_status,
              "scanner_version_file": version_path.name,
              "scanner_version_info": version_info,
              "image_count": len(reports),
              "total_match_count": sum(record["match_count"] for record in reports),
              "total_ignored_match_count": sum(record["ignored_match_count"] for record in reports),
              "total_matches_by_severity": total_severities,
              "unique_vulnerability_count": len(unique_vulnerabilities),
              "unique_cve_count": unique_cve_count,
              "unique_go_advisory_count": unique_go_advisory_count,
              "unique_vulnerabilities_by_severity": unique_severities,
              "unique_package_vulnerability_finding_count": len(unique_package_findings),
              "match_detail_observations_by_type": dict(sorted(match_detail_types.items())),
              "matches_with_cpe_fallback_count": matches_with_cpe_fallback,
              "go_module_match_count": go_module_match_count,
              "golang_symbol_capture": manifest.get("golang_symbol_capture", "not-recorded"),
              "images": reports,
          }
          summary_path = report_dir / "grype-summary.json"
          summary_path.write_text(
              json.dumps(summary, indent=2, sort_keys=True) + "\n",
              encoding="utf-8",
          )
          print(f"Validated {len(reports)} Grype JSON reports for commit {commit}.")
          for record in reports:
              print(
                  f"{record['image_reference']}: {record['match_count']} matches; "
                  f"{record['matches_by_severity']}"
              )
          print(f"Total package/advisory matches across image reports: {summary['total_match_count']}")
          print(
              f"Unique vulnerability IDs: {summary['unique_vulnerability_count']} "
              f"(CVE: {unique_cve_count}; Go advisories: {unique_go_advisory_count}); "
              f"unique package findings: {summary['unique_package_vulnerability_finding_count']}"
          )
          print(f"Unique vulnerabilities by severity: {unique_severities}")
          print(
              f"Matches using CPE fallback: {matches_with_cpe_fallback}; "
              f"Go-module match records: {go_module_match_count}; "
              f"Go symbol capture: {summary['golang_symbol_capture']}"
          )
          print(
              "Captured Go symbols by image: "
              + json.dumps(
                  {
                      record["image_reference"]: {
                          "go_binaries": record["go_binary_package_count"],
                          "symbol_packages": record["go_symbol_package_count"],
                          "symbols": record["go_symbol_count"],
                      }
                      for record in reports
                  },
                  sort_keys=True,
              )
          )
          PY
      - name: Upload container vulnerability reports
        uses: actions/upload-artifact@cf430e030ddbb5b0abf93d22962f4752f3646cd9
        with:
          name: m0a-container-vulnerability-reports-${{ github.sha }}
          path: ${{ runner.temp }}/idtp-vulnerability-reports/
          if-no-files-found: error
          retention-days: 90
      - name: Clean containers, volumes, and generated credentials
        if: always()
        run: |
          docker compose --env-file .env down --volumes --remove-orphans || true
          rm -rf .env deploy/tls "$RUNNER_TEMP/idtp-offline-images"

```

## SOURCE: docs/decisions/ADR-0004-typed-columns-plus-jsonb-attributes.md (full)

```
# ADR-0004: أعمدة مكتوبة النوع لما تقرؤه المحركات + JSONB للامتدادات

**الحالة:** Proposed · **التاريخ:** 2026-11-15 · **آخر تحديث:** 2026-11-22 (توحيد نطاق تفرد `sequence` وتسجيل مصدر التفويض)
**المتطلبات:** FR-MOD-01، FR-MOD-03، FR-MOD-04

## السياق
نريد نواة عامة تخدم قطاعات متعددة دون جداول لكل صناعة، ومحركات تقرأ حقولاً موثوقة.

## القرار
حقول تقرؤها المحركات (عدد الوحدات المتوازية، سعة المخزن، **`sequence` للآلة**، أزمنة الدورة عبر `machine_product_parameter`) أعمدة مكتوبة النوع. امتدادات القطاع في عمود JSONB يُتحقق منه من مخطط `asset_type` القادم من القالب.

## البدائل
- **EAV (كيان-خاصية-قيمة):** مرفوض؛ استعلام صعب وتحقق ضعيف واختبار مرهق.
- **كل شيء JSONB:** مرفوض؛ يضعف سلامة ما تعتمد عليه الحسابات.

## النتائج
إضافة قطاع جديد تعني قالباً جديداً، لا تعديلاً للنواة. وأي حقل يبدأ في JSONB ثم تعتمد عليه المحركات يُرقّى إلى عمود بهجرة.

## تعريف `sequence` (توضيح توثيقي، 2026-11-18)

دلالات المحاكاة (`simulation-semantics.md` §2 #3 و§5) تعتمد على `sequence` في كسر التعادل واختيار الآلة وترتيب التفريغ والبدء، فيلزم تعريفه في نموذج الآلة:

- **المعنى:** ترتيب تشغيلي ثابت للآلة داخل محطتها.
- **النوع:** عدد صحيح ≥ 1، إلزامي لكل آلة، عمود مكتوب النوع (لأنه من حقول يقرؤها المحرك).
- **نطاق التفرد:** **فريد بين الآلات غير المؤرشفة داخل المحطة نفسها** (وهذه هي كل آلات أي لقطة منشورة، لأن اللقطة تُبنى من غير المؤرشف). **لا يُفترض تفرد على مستوى المصنع**، فيجوز تكرار القيمة نفسها في محطتين مختلفتين. الآلة المؤرشفة لا تدخل مجموعة الآلات النشطة ولا فحص التفرد، فيجوز أن تحمل قيمة تطابق آلة نشطة ما دامت مؤرشفة.
- **قابلية الحسم:** التفرد داخل المحطة يجعل ترتيب الآلات محسوماً دون تعادل.
- **موضع التحقق:** عند الحفظ، كما يُرفض `code` المكرر (FR-MOD-01).
- **إعادة التفعيل:** إذا أُعيد تفعيل آلة مؤرشفة وتعارضت قيمة `sequence` فيها مع آلة نشطة في المحطة نفسها، **تُرفض إعادة التفعيل برسالة واضحة تطلب تغيير القيمة. لا يُعاد ترقيم الآلات تلقائياً.**
- **ليس مستورداً:** لا يظهر في قوالب الاستيراد الأربعة؛ يُحدَّد في نموذج المصنع.
- **قيد قاعدة البيانات المقترح (غير منفَّذ):** فرادة (`station_id`, `sequence`) **على الآلات غير المؤرشفة**. *هذا تحديث توثيقي لنموذج البيانات بوصفه قراراً مستقبلياً؛ لا مخطط عُدِّل ولا Migration نُفِّذ في هذه المهمة.*
- **تفصيل مفتوح:** طريقة الإسناد الافتراضي للقيمة عند الإنشاء (قرار واجهة لاحق).

**السلطة:** قرار نطاق التفرد (DEC-SEQ-01) توصية هندسية مفوَّضة وافق المستخدم على اعتمادها في تكليف التحديث التوثيقي بتاريخ 2026-11-22. يظل هذا تصنيفاً لتوصية مفوَّضة، ولا يُحوَّل إلى موافقة مالك صريحة على كل تفصيل. حالة هذا الـ ADR ما زالت `Proposed`.

```

## SOURCE: docs/roadmap/M1-IMPLEMENTATION-BREAKDOWN.md (full)

```
# M1 Implementation Breakdown and Engineering Gates

**Project:** Industrial Digital Twin Platform  
**Updated:** 2026-12-20  
**Status:** Planning complete in principle; first implementation handoff is being prepared. No M1 application code has started.  
**Working branch:** `feature/mvp-demo-slice`  
**Continuity parent:** `a35d468212341e61cbc17eb3464a36d337dd6a8a`

This document translates the existing requirements and architecture into reviewable M1 implementation increments. It does not replace the approved requirements, permission matrix, ADRs, or simulation semantics. An implementation is not considered complete until its acceptance tests and CI checks pass.

---

## 1. M1 boundary

The architecture defines M1 as: organization/factory foundations, factory model and versions, diagram board, Packaging template, and calendar.

M1 requirements:
- `FR-ORG-01`: explicit valid IANA timezone per factory, plus factory language/units/demo identity.
- `FR-MOD-01` through `FR-MOD-04`: typed factory hierarchy, material-flow graph, typed properties, and Packaging template.
- `FR-MOD-06`: immutable published snapshots, canonical SHA-256 digest, schema version, and snapshot history.
- `FR-MOD-07`: structural validation and Capability Profile warnings/violations at the correct lifecycle stage.
- `FR-MOD-08`: 2D board whose source of truth is persisted model data; presentation coordinates are optional and excluded from computational snapshot hashing.
- `FR-MOD-09`: explicit `shared_queue` policy only; unsupported or missing policy makes downstream KPI/simulation capability unavailable with a clear reason.
- `FR-CAL-01`: one production-line calendar with weekly shifts, exceptions, planned stops, IANA timezone conversion, and explicit DST ambiguity behavior.
- `FR-I18N-01`: Arabic/English acceptance paths and correct RTL/LTR behavior.

`FR-MOD-05` (products and machine/product cycle-time parameters) is mapped by traceability to M2/M3, not part of the first M1 model-builder increment. Do not silently pull it into M1.

M1 is still a Digital Model. It must not be marketed in the UI as a validated industrial Digital Twin or be connected to controller actuation.

---

## 2. Existing repository facts

At the planning checkpoint:
- Backend is FastAPI + SQLAlchemy + Alembic + Psycopg; PostgreSQL is production, SQLite is development/test.
- The only domain ORM classes in `backend/app/models.py` are Organization, User, Factory, Membership, AuthSession, SetupState, LoginRateLimit, and AuditEvent. No factory-model tables exist.
- Existing API routes expose setup/auth/admin/factory-read/audit only. There is no factory-model router or model UI.
- `ROLE_PERMISSIONS` already defines `edit_model` and `publish_model`. Do not invent Admin's implicit factory access.
- `require_factory_access(db, context, factory_id, action)` filters factory by authenticated organization, active status, and explicit factory membership; denial is audited and concealed as not-found.
- The current UI is static HTML/CSS/Vanilla JS, Arabic/English language toggle, and has no component board yet.
- Keep the current static frontend for this MVP increment. Do not add React, Vite, n8n, or dependencies unless the owner explicitly changes the architecture decision.
- M0a image hardening was completed and validated by Run #159. Run #160 verified the preceding documentation checkpoint. The Trixie evaluation branch remains independent.

---

## 3. M1 implementation increments

### M1-A: Draft factory-model domain, persistence, and API

Deliver a working backend draft-model workflow.

**Domain and persistence**
- Use the architecture's generic concepts: `asset_type`, `asset`, and `flow_link`, or document a functionally equivalent normalized design before implementation.
- Represent the hierarchy: Factory → Department → Production Line → Station → Machine, with Buffers between stations.
- Keep the hierarchy relationship distinct from the directed material-flow graph. The material graph may have cycles and self-loops while it is a draft.
- Every model asset carries `organization_id` and `factory_id`; use composite foreign keys so parent, source, and target references cannot cross either boundary.
- Entity `code` is unique within a factory, including archived entities unless the owner explicitly changes the written requirement.
- Machine `sequence` is an integer ≥ 1 and unique only among non-archived machines in the same station. The same value is allowed in another station. Archived machines are excluded. Reactivation collisions must be rejected, with no automatic renumbering.
- Keep engine-relevant fields typed in SQL columns; use JSON/JSONB only for schema-validated extensions.
- Station parallel policy must be represented explicitly. `shared_queue` is the only supported policy in the first release; missing/other values must not be silently treated as supported.
- Buffer capacity and node kinds must be validated against the relevant asset type/schema.
- Layout coordinates are optional presentation fields only. They must not alter material-flow semantics or snapshot digest.

**Draft lifecycle**
- Saving a draft accepts arbitrary directed material-flow topology, including cycles and self-loops.
- Structural data validity (IDs, references, entity-kind relationships, required typed fields, uniqueness) is checked; do not reject a draft merely because the graph is cyclic.
- Draft changes are transactionally consistent. No partial graph save.
- Draft can be read after a fresh HTTP request/page reload and reconstructed from stored data.

**API and security**
- Use a separate factory-model router and service/domain module; do not append a large feature directly to the existing identity router.
- Scope every query/mutation by authenticated `organization_id` and requested `factory_id`.
- Use existing permission vocabulary and matrix:
  - draft read/write: `edit_model` for Factory Manager and Process Engineer / Analyst;
  - published-model read (once M1-B exists): `view_analytics` for Manager, Analyst, and Viewer;
  - publish: `publish_model` for Factory Manager only.
- Admin has no implicit factory data access. Admin must hold an explicit factory membership for factory-scoped access.
- Use `record_event` for lifecycle events defined by the audit contract. Do not write a noisy audit event for every draft keystroke/save; the security document says publication and archive events are recorded.
- Add negative tests for cross-organization/factory IDs, missing membership, and every relevant role denial.

**Packaging template**
- Supply a clearly-labelled sample Packaging line containing 6–8 sequential stations, several parallel-machine stations, and buffers between stations.
- It is illustrative demo data only; do not claim it represents a real or industrially validated factory.
- Template creation must be safe against accidental duplicate application or destructive overwrite. Define the conflict behavior explicitly.
- Some parallel stations should have `shared_queue` declared. The UI must show that policy.

**M1-A tests**
- Unique asset code within a factory, same code in another factory/organization as allowed by the contract.
- Machine sequence missing, zero/negative, duplicate within same active station, same sequence in another station, archive exclusion, conflicting reactivation, non-conflicting reactivation.
- Valid and invalid hierarchy parent-kind relationships.
- Flow link reference integrity and same-tenant/factory scope.
- Draft cycle and self-loop save succeeds.
- Atomicity/rollback on invalid batch.
- Packaging template station count, parallel stations, buffer placement, and idempotency/conflict behavior.
- PostgreSQL migration/constraint behavior in addition to SQLite tests.
- Role and IDOR checks.

M1-A does not yet include snapshots/publish, calendar, or frontend canvas. Those remain explicit M1 work, not silently completed by a backend draft API.

### M1-A1: Core ORM schema and migration foundation (first Claude task)

Keep the first coding increment deliberately narrow:
- Extend the ORM with `asset_type`, `asset`, and `flow_link` core tables (or an equivalent normalized schema that is justified against the architecture).
- Add one forward Alembic migration after M0a. Keep historical `0001` unchanged.
- Add SQLite schema/constraint tests and PostgreSQL privilege/FK/partial-index integration tests.
- Ensure the migration handles both a clean install where the current 0001 `Base.metadata.create_all()` may already have created M1 metadata tables, and an existing database already at the old 0001 revision where M1 tables are absent.
- Scope only schema, migration, and tests. No API endpoints, templates, frontend, publish snapshots, or calendar in this subtask.
- Review the schema before progressing to M1-A2 (domain services and draft API).

**Recommended schema constraints for M1-A1:**
- A global, system-owned asset-type catalog may omit `organization_id`; it is reference metadata, not customer data. Runtime may read it but must not mutate it.
- All actual model assets and flow links are tenant-owned and carry `organization_id` and `factory_id`.
- Asset parent, source-asset, and target-asset composite foreign keys must bind to the same organization and factory.
- Asset code uniqueness is per factory and applies to archived assets too.
- Store machine `sequence` in a typed integer column; constrain machine sequence to ≥ 1 and use a partial unique index for active (non-archived) machines within the same parent station. Do not impose factory-wide sequence uniqueness.
- Store station `parallel_policy` as an explicit nullable string; do not silently coerce missing/unknown policy to `shared_queue`. The first-release supported value is `shared_queue`.
- Store buffer capacity in a typed numeric/integer column with positive-value validation when present; extension properties remain JSON/JSONB and are schema-validated in the next service layer.
- Store optional layout coordinates separately from material flow.
- Flow-link kind in this first release is `material_flow`. No database constraint or validator may reject cycles or self-loops in a draft.
- Do not add `model_version` in M1-A1; it is handled in M1-B with its own immutability and runtime privilege controls.

**M1-A1 acceptance:** clean and upgrade migration paths pass, schema constraints are tested on SQLite and PostgreSQL, role grants are verified, and all existing M0a tests still pass.

### M1-B: Structural validation, Capability Profile, and immutable published versions

- Structural validation validates safe references, type schemas, relationships, and required values.
- Capability Profile validation is separate from structural validity. Unsupported topology such as cycles, self-loops, unreachable nodes, and unsupported parallel policy is reported as a warning at publication where required; it must not be silently fixed.
- A published version is an immutable JSON snapshot; edits continue in the draft and later publishing creates a new version.
- Implement the canonical JSON representation exactly as ADR-0003 defines: UTF-8, sorted object keys, no unnecessary whitespace, stable integer representation, fixed decimal string rules, and deterministic array ordering.
- Store SHA-256 and mandatory `snapshot_schema_version`.
- Test known canonical byte strings and known digest values, reordered object keys, repeated publication of equivalent state, and coordinate changes not affecting computational digest.
- Published snapshots cannot be changed or deleted at application or database level.
- PostgreSQL: default privileges grant runtime broad DML, so explicitly revoke UPDATE/DELETE/TRUNCATE from `app_runtime` on the version table; retain SELECT/INSERT; add a trigger to reject UPDATE/DELETE. Add privilege/trigger assertions to PostgreSQL integration tests.
- SQLite: create equivalent immutability triggers for tests.
- Every audit event for publication includes factory, version reference, digest, actor, and outcome without secrets.
- Do not mark ADR-0003 Accepted unless the owner explicitly accepts it. The ADR currently remains Proposed in the decision index.

### M1-C: Bilingual 2D model board

- Use the existing static HTML/CSS/Vanilla JS architecture for this first deliverable.
- Model data is the source of truth; SVG/canvas is a view, not a second database.
- Display material flow as a left-to-right topology even when surrounding UI is RTL.
- Support view/edit according to role. Viewer may view published state only; Manager/Analyst edit drafts; only Manager publishes.
- Rebuild board state after reload from API data; a valid graph without coordinates must still render in a deterministic fallback layout.
- Coordinates are persisted presentation fields but excluded from computational snapshot hash.
- Desktop-first and tablet-responsive behavior per DEC-UX-01. Do not rely on color alone; provide accessible labels and statuses.
- Add explicit loading, empty, error, saved, stale/conflict, unsupported-capability, and read-only states.
- All text must have Arabic and English translations; no hardcoded UI copy.

### M1-D: Factory calendar

Implement `FR-CAL-01` and the relevant rules in `import-templates.md` §3.4:
- One calendar per production line.
- Weekly shifts, `non_working` and `extra_working` exceptions, and `planned_stop` intervals.
- `T_sched = (weekly pattern ∪ extra_working) − non_working`; `T_plan = T_sched − union(planned_stop)`.
- Explicit overlap/identical exception conflict handling.
- IANA timezone for the factory. Do not accept fixed abbreviations or offsets as the timezone.
- A boundary that is locally ambiguous/nonexistent and is required for a specific evaluated period yields `CALENDAR_DST_UNRESOLVED`; do not silently guess, normalize, or reject the entire calendar row.
- An affected evaluation period is unavailable; unrelated periods/rows must remain usable.
- UTC offset fields are allowed only on the exception/planned-stop records where specified, not weekly shifts.
- Test overnight shifts, DST forward/backward transitions, overlapping intervals, duplicate exceptions, conflict cases, explicit offsets, and affected/unaffected ranges.
- Keep all time values unambiguous; no server-local timezone assumptions.

---

## 4. Critical migration hazard to solve before coding

`backend/migrations/versions/0001_m0a_identity_security.py` imports `app.models` and calls `Base.metadata.create_all(bind=bind)`.

When future M1 ORM classes are added to `Base.metadata`, a **fresh** install running 0001 may create M1 tables before the M1 migration executes. A database that already stopped at revision 0001 from the previous code will not rerun 0001 and will need the M1 migration to create those tables.

Therefore a naïve M1 migration with unconditional `op.create_table` can fail on fresh installs as “table already exists”, while skipping DDL entirely can fail on upgrades.

The implementation must support both paths:
1. fresh empty database upgrading directly to head;
2. existing database already at `0001_m0a_identity` upgrading to head.

Do not silently rewrite the historical 0001 migration. Design a safe, explicit `checkfirst`/inspection strategy or another migration design, document the tradeoff, and test both paths. Ensure M1-only database triggers, partial unique indexes, and grants are applied on either path. Ask for review if the solution requires changing 0001 or changing the accepted migration policy.

---

## 5. Important security and persistence guardrails

- All tenant-owned M1 tables need `organization_id`; foreign keys must prevent cross-tenant references at the database level where possible.
- Factory-level resources must also be tied by composite keys to the same factory and organization.
- Database role separation remains unchanged. Migrations run as `app_migrator` with `SET ROLE app_owner`; API/Worker run as `app_runtime`.
- Do not give Admin implicit factory data access.
- Do not rely only on frontend validation.
- Do not put credentials, tokens, full uploaded data, or secrets in audit metadata.
- No hard delete of entities referenced by published snapshots; archive instead.
- Do not rewrite M0a migrations or change the PostgreSQL role model without a separately reviewed reason.
- No SQLite in production.
- No actual industrial control integration, no cloud dependency, no telemetry, no CDN.
- Grype stays report-only; no ignore rules or vulnerability suppression without evidence.
- Preserve the Trixie evaluation branch independently.

---

## 6. Claude collaboration workflow

Claude has no GitHub or local-filesystem access. Every coding task must therefore be handed off as a single self-contained Markdown bundle containing:
- task scope and exact acceptance criteria;
- exact source-file contents needed to understand/modify the task;
- exact source commit and Git blob SHAs;
- explicit file scope;
- required commands/tests and expected behavior;
- a request for a unified Git diff only, with no fabricated execution claims.

Claude returns the proposed diff. ChatGPT reviews it, applies the approved changes through GitHub, runs CI, and updates the continuity/traceability documents. The owner remains the decision-maker.

Before the first M1 code edit, explicitly notify the owner that implementation is beginning and provide the Claude bundle. No code edits should be made by ChatGPT directly.

---

## 7. Current state

- M0a security hardening is closed by Run #159 (all three jobs Success).
- M1-A is the first implementation increment to prepare for Claude.
- No M1 code, migrations, APIs, or frontend have been created yet.
- M1 remains In Progress until M1-A through M1-D acceptance evidence is complete.
- Do not claim the full M1 stage complete after only a draft API or a diagram.

```

## SOURCE: docs/requirements.md (87-100)

```
### 4.3 نموذج المصنع

| المعرّف | المتطلب | معيار القبول | الفئة | المرجع |
|---|---|---|---|---|
| FR-MOD-01 | هرمية: مصنع ← قسم ← خط ← محطة ← آلة، ومخازن مؤقتة، لكل كيان `code` فريد داخل المصنع، **ولكل آلة `sequence` (عدد صحيح ≥ 1 إلزامي، فريد **بين الآلات غير المؤرشفة** داخل المحطة نفسها لا على مستوى المصنع)** | إنشاء وتعديل وإيقاف (Archive) بتحقق من الصحة، ورفض كود مكرر، **ورفض `sequence` مكرر بين الآلات غير المؤرشفة داخل المحطة نفسها مع قبول القيمة نفسها في محطتين مختلفتين، ورفض إعادة تفعيل آلة مؤرشفة قيمتها تتعارض مع آلة نشطة في محطتها برسالة واضحة دون إعادة ترقيم تلقائية** | أساسي | ADR-0004 |
| FR-MOD-02 | روابط تدفق موجَّهة من نوع `material_flow`، ويقبل المسودة أي رسم، وتُحجز أنواع للإعادة والتدفق الراجع | يُحفظ رسم فيه دورة كمسودة دون خطأ | أساسي | ADR-0008 |
| FR-MOD-03 | خصائص مكتوبة النوع من مخطط نوع الكيان (القالب) | قيمة بنوع أو وحدة خاطئة تُرفض برسالة واضحة | أساسي | ADR-0004 |
| FR-MOD-04 | قالب التعبئة والتغليف | إنشاء خط من 6 إلى 8 محطات من القالب، وبعض محطاته فيها آلات متوازية | أساسي | ADR-0004 |
| FR-MOD-05 | منتجات، وزمن دورة مثالي لكل آلة ولكل منتج بفترة سريان بطابع زمني (التاريخ وحده = `00:00` محلي، والنهاية حصرية)، ووجوده يعني الأهلية لمعالجة المنتج | لا حساب مؤشر لمنتج بلا زمن دورة (`PARAMETER_MISSING`)؛ سجل إنتاج تعبر فترته لحظة تغيير المعامل يعطي "غير قابل للحساب" بالسبب `PARAMETER_BOUNDARY_CROSSED` دون تقسيم؛ آلة بلا صف لمنتج لا تدخل معدل محطته | مشروط بالبيانات | import-templates.md §3.3 |
| FR-MOD-06 | مسودة ونسخة منشورة غير قابلة للتعديل ببصمة على JSON قياسي، وحقل إصدار مخطط اللقطة، وسجل تغييرات | تعديل نسخة منشورة مرفوض، وبصمة اللقطة نفسها ثابتة عبر الإعادة، وكل تشغيل يشير إلى نسخة محددة | أساسي | ADR-0003 |
| FR-MOD-07 | التحقق على مرحلتين: صحة بنيوية عند النشر، وفحص Capability Profile عند التشغيل مع تحذير عند النشر | نموذج فيه دورة يُنشَر بتحذير، ويرفض التشغيل بخطأ يسمّي العقدة أو المسار المسبب | مشروط بالمحرك | ADR-0008 |
| FR-MOD-08 | لوحة 2D للمخطط (عرض وتحرير) مصدرها نموذج البيانات، وإحداثيات الرسم بيانات عرض اختيارية لا تدخل مدخلات المحركات | يُعاد بناء اللوحة كاملة من النموذج المحفوظ، ونموذج صالح بلا إحداثيات | أساسي | ADR-0001 |
| FR-MOD-09 | سياسة المحطة المتوازية `shared_queue` وحدها مدعومة، وتُعلن لكل محطة | محطة بسياسة غير معلنة أو أخرى تجعل مؤشر الخط والمحاكاة غير متاحَين بسبب واضح | مشروط بالمحرك | ADR-0017 |
| FR-CAL-01 | تقويم واحد للخط بترتيب تطبيق وأولوية محددين: `T_sched = (النمط ∪ extra_working) − non_working`، و`T_plan = T_sched − اتحاد(planned_stop)`، مع قواعد التعارض `CALENDAR_CONFLICT`، بمنطقة IANA للمصنع؛ **إذا بقي حد زمني مطلوب لتقييم فترة معينة غير محسوم بسبب وقت محلي غير موجود أو متكرر (DST)، يُعلَّم الحد/التاريخ `CALENDAR_DST_UNRESOLVED` بتحذير يسرد التواريخ، ولا يُرفض صف التقويم أو النمط الأسبوعي. يُمنع الحساب والمحاكاة للفترة التي تتطلب الحد غير المحسوم فعلياً فقط، ولا يمتد المنع إلى فترات أو صفوف أو أنواع تقويم غير متأثرة لمجرد وقوعها في التاريخ نفسه. وتُحسم التواريخ باستثناء `non_working` ثم `extra_working` بحدود محددة وإزاحتي UTC صريحتين، وتتاح `start_utc_offset` و`end_utc_offset` اختيارياً في صفوف `exception` و`planned_stop` لا في صف `shift`** | تُحسب مدة الإنتاج المخطط صحيحة عبر وردية تعبر منتصف الليل، ويوم تغيير التوقيت، واستثناءات متداخلة، وتوقف مخطط يعبر منتصف الليل، ولا يُخصم توقف مخطط مرتين؛ **فترة تقييم تتطلب حداً غير محسوم لا تُحسب مؤشراتها ولا تُشغَّل محاكاتها، وفترات أخرى لا تتطلب ذلك الحد تُحسب؛ ووردية تعبر الساعة المتكررة دون وقوع حدها فيها تُحسب مدتها من اللحظات الفعلية** | أساسي | import-templates.md §3.4 |
```

## SOURCE: docs/architecture.md (114-135)

```
## 5. نموذج البيانات (نظرة عامة)

كل جدول يخص عميلاً يحمل `organization_id`. القيم الزمنية UTC. الأزمنة بالميلي ثانية، والكميات وحدات إنتاج.

| المجال | الكيانات | ملاحظات |
|---|---|---|
| الهوية | `organization`، `user`، `membership`، `session` | الدور ونطاق المصانع في `membership` |
| المصنع | `factory` | **`timezone`: اسم IANA صالح إلزامي** (مثل `Asia/Damascus` أو `Europe/Berlin`، أمثلة على شكل الاسم لا قيمة افتراضية)، يُتحقق من صلاحيته مقابل قاعدة IANA المعتمدة، ولا يُقبل اختصار ثابت (`UTC+3`) ولا إزاحة وحدها. ولغة، ووحدات، و`is_demo` |
| النموذج | `asset_type`، `asset`، `flow_link` | `asset` هرمي بـ `code` فريد داخل المصنع. للمحطة `parallel_policy` (المدعوم `shared_queue`). **للآلة `sequence`: عدد صحيح ≥ 1 إلزامي، فريد بين الآلات غير المؤرشفة داخل المحطة نفسها (لا على مستوى المصنع)، وإعادة تفعيل آلة مؤرشفة بقيمة متعارضة تُرفض دون إعادة ترقيم، عمود مكتوب النوع، ويحدد الترتيب التشغيلي لكسر التعادل (`simulation-semantics.md` §2 و§5).** *تحديث توثيقي مقترح لنموذج البيانات؛ لم يُنفَّذ مخطط ولا Migration* (ADR-0004). `flow_link.kind = material_flow`. إحداثيات الرسم بيانات عرض اختيارية خارج مدخلات المحركات |
| النسخ | `model_version` | لقطة JSONB غير قابلة للتعديل، بصمة SHA-256 على JSON قياسي، `snapshot_schema_version` (ADR-0003) |
| التقويم | `shift`، `calendar_exception`، `planned_stop` | تقويم واحد للخط، بترتيب تطبيق وأولوية في `import-templates.md` §3.4 |
| المنتجات | `product`، `machine_product_parameter` | زمن الدورة المثالي لكل آلة ومنتج بتاريخ سريان؛ وجود الصف يعني الأهلية |
| الاستيراد | `data_source`، `import_batch`، `coverage` | بصمة الملف، الحالة (بما فيها Void)، وضع الدفعة، أعداد المقبول والمرفوض، الأخطاء. **`coverage`: `data_type` (`production` أو `downtime`)، النطاق، الفترة، `state` (`valid` أو `invalid_rejected_rows` أو `confirmed_after_review` أو `voided`)، `import_batch_id`، `confirmed_by`/`confirmed_at`.** لا يُعاد حساب تغطية نوع من دفعات نوع آخر (ADR-0018) |
| القياسات | `production_record`، `downtime_event` | `source_kind` بقيد CHECK يسمح بـ `imported_historical` و`synthetic` فقط في الـ MVP (المحجوزتان تُضافان بهجرة)، `import_batch_id`، `received_at`، مفتاح طبيعي ضد التكرار |
| المؤشرات | `kpi_definition` | رمز، إصدار، معاملات. النتائج تُحسب عند القراءة |
| المحاكاة | `scenario`، `simulation_run`، `simulation_result` | **منفصلة تماماً** عن القياسات. `result_kind = simulated` على النتائج، ولا `source_kind` عليها (ADR-0006) |
| التدقيق | `audit_log` | إلحاق فقط |
| المهام | `job` | حالة، محاولات، `lease_token` (Fencing)، `locked_by` و`locked_at` و`heartbeat_at`، مفتاح تفرّد، ونطاق (عميل، مصنع) |

قرارات: أعمدة مكتوبة النوع لما تقرؤه المحركات + JSONB لامتدادات القطاع (ADR-0004). النسخ بلقطات غير قابلة للتعديل (ADR-0003). لا حذف صلب لكيان تشير إليه نسخة منشورة.

---
```

## SOURCE: docs/security-and-permissions.md (23-80)

```
## 2. مصفوفة الصلاحيات (معتمدة ضمن DEC-IAM-01 بتاريخ 2026-11-22)

✓ مسموح · — ممنوع. تُفرَض في الخادم، وتُختبر لكل خلية (FR-IAM-03).

| # | الإجراء | النطاق | Admin | Factory Manager | Process Engineer / Analyst | Data Entry | Viewer |
|---|---|---|---|---|---|---|---|
| 1 | إنشاء المستخدمين وتعطيلهم، وتعيين أدوار المصانع لهم (ولنفسه) | منظمة | ✓ | — | — | — | — |
| 1أ | إدارة عضويات المصنع (إضافة مستخدم، إزالته، تغيير دوره) | مصنع | ✓ | — | — | — | — |
| 2 | إنشاء مصنع أو أرشفته | منظمة | ✓ | — | — | — | — |
| 3 | تعديل مسودة النموذج والمنتجات والمعاملات والتقويم | مصنع | — | ✓ | ✓ | — | — |
| 4 | نشر نسخة النموذج | مصنع | — | ✓ | — | — | — |
| 5 | استيراد البيانات | مصنع | — | ✓ | ✓ | ✓ | — |
| 6 | عرض نتائج الاستيراد وأخطائه | مصنع | — | ✓ | ✓ | ✓ | — |
| 7 | إلغاء دفعة استيراد (Void) | مصنع | — | ✓ | — | — | — |
| 8 | إنشاء السيناريوهات وتشغيل المحاكاة | مصنع | — | ✓ | ✓ | — | — |
| 9 | عرض اللوحات والمؤشرات والاختناقات ونتائج المحاكاة | مصنع | — | ✓ | ✓ | — | ✓ |
| 10 | تصدير جداول CSV/Excel | مصنع | — | ✓ | ✓ | — | — |
| 11 | عرض صفحة التقرير المهيأة للطباعة | مصنع | — | ✓ | ✓ | — | ✓ |
| 12 | عرض سجل التدقيق | منظمة / مصنع | ✓ (كله) | ✓ (أحداث مصنعه) | — | — | — |
| 13 | إنشاء مصنع تجريبي وتوليد بيانات اصطناعية | منظمة | ✓ | — | — | — | — |
| 14 | إعدادات التثبيت (الجلسات، الاحتفاظ) | منظمة | ✓ | — | — | — | — |
| 15 | تشغيل نسخة احتياطية يدوية | منظمة | ✓ | — | — | — | — |
| 16 | الاستعادة، الترقية، استعادة حساب المسؤول | خادم | مشغّل الخادم فقط | | | | |

**قواعد:**
- المستخدم قد يحمل أدواراً مختلفة في مصانع مختلفة. الصلاحية دائماً (مستخدم، مصنع) لا (دور) وحده.
- كل طلب يُفحص في الخادم بنطاقه (منظمة ومصنع). لا ثقة بمعرّفات من الواجهة.
- رفض الصلاحية يُسجَّل حدثاً أمنياً.

### 2.1 حوكمة الإدارة

| الحالة | القاعدة |
|---|---|
| من يعيّن أول Factory Manager لمصنع | Admin |
| هل يعيّن Admin نفسه دور مصنع | **نعم.** مطلوب لتثبيت بشخص واحد، ويُسجَّل في التدقيق بعلامة مميزة `self_assignment` |
| هل يدير Factory Manager العضويات | **لا.** لا يضيف ولا يزيل ولا يغيّر أدواراً ولا ينشئ مستخدمين |
| آخر Admin فعّال | أي عملية (تعطيل، حذف، إزالة، خفض دور) تترك **صفر Admin فعّالين** تُرفض، وتُنفَّذ في معاملة بقفل على مجموعة الـ Admins فلا يتجاوزها طلبان متزامنان. الرفض حدث أمني. ولا يعطّل Admin نفسه إن كان الأخير |
| أثر تغيير الدور | يبطل كل جلسات المستخدم المتأثر |
| ضياع كل حسابات Admin | استعادة بأمر على الخادم (§4.2) |

**حد معلن:** السماح لـ Admin بتعيين نفسه يجعل "عدم الوصول الضمني للبيانات" **فصلاً قائماً على الشفافية لا المنع**: من يمنح نفسه وصولاً يترك أثراً في التدقيق، ولا يمنعه التصميم. المنع الفعلي يتطلب موافقة مسؤولَين (Dual Control)، وهو خارج الـ MVP.

---

## 3. حسابات قاعدة البيانات (معتمدة لنطاق M0a بموجب DEC-M0A-01)

| الحساب | من يستخدمه | ما يستطيعه | ما لا يستطيعه |
|---|---|---|---|
| `app_owner` | لا أحد وقت التشغيل | يملك كائنات المخطط | لا يُستخدم من API ولا Worker |
| `app_migrator` | عملية الهجرات عند الترقية فقط | DDL وتعديلات الهجرات | لا يعمل وقت التشغيل |
| `app_runtime` | API وWorker | SELECT وINSERT وUPDATE وDELETE على جداول التطبيق | لا DDL؛ على `audit_log`: INSERT وSELECT فقط؛ على `model_version`: INSERT وSELECT فقط؛ ليس superuser ولا مالكاً |
| `app_backup` | عملية النسخ الاحتياطي | قراءة فقط لكل الجداول والتسلسلات | أي كتابة |
| `app_maintenance` | لا يستخدم في M0a؛ وقد يُخصص لاحقاً لمهمة التنقية إذا اعتمد DEC-SEC-02 | **لا امتيازات على الجداول في M0a**؛ أي صلاحية مستقبلية محصورة بأقسام `audit_log` المنتهية وفق القرار | كل ما عداه؛ لا يُفعّل قبل قرار M0b |

- **API وWorker لا يعملان بحساب المالك ولا superuser** (فحص آلي في الإعدادات).
- عدم قابلية تعديل `audit_log` و`model_version` تُفرَض بصلاحيات القاعدة **وبمحفّزات** (Triggers)، وتُختبر.
- حماية سجل التدقيق لا تمتد إلى من يملك حساباً أعلى في قاعدة البيانات، وهذا حد معلن (ADR-0016).

```

## SOURCE: docs/traceability.md (17-30)

```
| FR-IAM-07 | آخر Admin فعّال: عملية تعطيل أو حذف أو إزالة أو خفض دور تترك صفراً تُرفض، **وطلبان متزامنان** كل منهما يخفض Admin من اثنين لا ينجحان معاً؛ Admin يعيّن دور مصنع لنفسه فيظهر الحدث بعلامة `self_assignment`؛ Factory Manager يُرفض عند محاولة تغيير عضوية أو إنشاء مستخدم؛ تغيير الدور يبطل جلسات المستخدم | S، I | M0a | Implemented؛ Tested تسلسلياً على SQLite (حماية آخر Admin وإبطال الجلسات في مسار العضوية)؛ التزامن على PostgreSQL و`self_assignment` غير متحققين |
| FR-ORG-01 | عرض تواريخ مصنعين بمنطقتين زمنيتين مختلفتين؛ **مصنع بلا منطقة، أو باسم غير صالح، أو باختصار ثابت (`UTC+3`)، أو بإزاحة وحدها يُرفض؛ لا قيمة افتراضية للمنطقة** | I، E | M1 | مخطط |
| FR-ORG-02 | اختبارات سلبية تغطي كل نقطة نهاية ومحاولات تخمين المعرّفات (IDOR)؛ **ومهمة خلفية** تشير إلى مورد مصنع آخر؛ **تقرير وتصدير** عبر نطاق آخر؛ محاكاة بلقطة وسيناريو من مصنع آخر | S | M0a، M6 | Implemented؛ Tested جزئياً على SQLite (قيد FK مركب يمنع عضوية عابرة للمنظمات)؛ تغطية API/Worker/التقارير/التصدير وIDOR الشاملة Not Verified |
| FR-MOD-01 | إنشاء وتعديل وإيقاف كيانات، ورفض كود مكرر داخل المصنع؛ **`sequence` مكرر بين الآلات غير المؤرشفة داخل المحطة نفسها يُرفض؛ القيمة نفسها في محطتين مختلفتين تُقبل؛ المؤرشفة لا تدخل في فحص التفرد؛ إعادة تفعيل مؤرشفة بقيمة تتعارض مع آلة نشطة في المحطة نفسها تُرفض برسالة واضحة ولا تحدث إعادة ترقيم تلقائية؛ إعادة تفعيلها بقيمة غير متعارضة تُقبل؛ `sequence` غائب أو أقل من 1 يُرفض** | U، A | M1 | مخطط |
| FR-MOD-02 | حفظ رسم فيه دورة وحلقة ذاتية كمسودة بنجاح | A | M1 | مخطط |
| FR-MOD-03 | رفض قيمة بنوع أو وحدة خاطئة لكل نوع كيان | U، A | M1 | مخطط |
| FR-MOD-04 | بناء خط 6 إلى 8 محطات من القالب فيه محطات بآلات متوازية | I | M1 | مخطط |
| FR-MOD-05 | مؤشر لمنتج بلا زمن دورة يعيد `PARAMETER_MISSING`؛ آلة بلا صف لمنتج تُستبعد من معدل المحطة؛ فترتا سريان متداخلتان تُرفضان؛ **سجل إنتاج تعبر فترته لحظة تغيير زمن الدورة يعطي `PARAMETER_BOUNDARY_CROSSED` ولا يُقسَّم ولا يُخمَّن**؛ سجل ينتهي بدقة عند لحظة التغيير يُحسب؛ التاريخ وحده يُفسَّر `00:00` محلياً، والنهاية حصرية؛ فجوة بين فترتي سريان | U | M2، M3 | مخطط |
| FR-MOD-06 | رفض تعديل نسخة منشورة؛ البصمة ثابتة عبر الإعادة وعبر ترتيب المفاتيح؛ قيم بصمة معروفة للتمثيل القياسي؛ **لقطات ثابتة لكل إصدار مخطط سابق تُقرأ** بقارئ الترقية؛ مرجع النسخة في التشغيل | U، I | M1 | مخطط |
| FR-MOD-07 | نموذج فيه دورة يُنشَر بتحذير؛ تشغيله يُرفض بخطأ يسمّي العقدة والمسار؛ عقدة غير قابلة للوصول؛ طوبولوجيا خارج المدعوم | U، A | M1، M4 | مخطط |
| FR-MOD-08 | إعادة بناء اللوحة من النموذج المحفوظ بعد إعادة تحميل الصفحة؛ نموذج صالح بلا إحداثيات؛ **عرض لوحة المخطط على دقة مكتبية وعلى جهاز لوحي** (DEC-UX-01) | E | M1 | مخطط |
| FR-MOD-09 | محطة بسياسة غير معلنة أو غير `shared_queue` تجعل مؤشر الخط والمحاكاة غير متاحَين بسبب واضح | U، A | M1، M3 | مخطط |
| FR-CAL-01 | مدة الإنتاج المخطط: وردية تعبر منتصف الليل؛ أسبوع بعطلة؛ **استثناء `non_working` بلا حدود وبحدود**؛ **`extra_working` متداخل مع وردية عادية (اتحاد)**؛ **استثناءان متعارضان `CALENDAR_CONFLICT`**؛ **استثناءان متطابقان يُتخطى أحدهما**؛ **أولوية الاستثناء على النمط**؛ توقف مخطط يعبر منتصف الليل؛ توقفات مخططة متداخلة تُدمج؛ توقف مخطط خارج الجدول يُتجاهل؛ يوم تقديم الساعة ويوم تأخيرها؛ **حد بداية أو نهاية وردية في ساعة متكررة أو غير موجودة يعلّم الحد/التاريخ `CALENDAR_DST_UNRESOLVED` ولا يرفض صف التقويم**؛ **وردية تعبر الساعة المتكررة دون وقوع حدها فيها تُحسب من اللحظات الفعلية**؛ **`non_working` يلغي الوردية الأسبوعية ثم `extra_working` يعرّف بديلاً بإزاحتي UTC صريحتين**؛ **`shift` لا يقبل حقول إزاحة، وحقول الإزاحة في `exception` و`planned_stop` تتحقق من الصيغة والغرض**؛ **فترة تتطلب الحد غير المحسوم لا تُحسب مؤشراتها ولا تُشغَّل محاكاتها، بينما فترة أخرى غير متأثرة تُحسب ويمكن محاكاتها؛ صف آخر من نوع تقويم مختلف في التاريخ نفسه لا يتأثر إن لم تكن حدوده مطلوبة**؛ **توقف مخطط يظهر في التقويم وفي أحداث `planned` يُخصم مرة واحدة**؛ **لا اقتطاع أو تحويل صامت؛ فصل فجوات التقويم عن نوافذ السيناريو**؛ **منطقة IANA للمصنع مرجع تحويل الأوقات المحلية** | U، G | M1 | مخطط |
| FR-ING-01 | استيراد كل قالب من الأربعة بملف سليم (CSV وExcel)؛ ربط أعمدة من رؤوس مخصصة؛ `shift_calendar` بأنواع الصفوف الثلاثة | I | M2 | مخطط |
```
