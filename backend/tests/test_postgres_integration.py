from __future__ import annotations

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select, text, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.models import (
    ASSET_KINDS,
    Asset,
    AssetType,
    AuditEvent,
    Factory,
    FactoryModelDraft,
    FactoryModelTemplateApplication,
    FactoryModelVersion,
    FlowLink,
    Job,
    Membership,
    Organization,
    User,
    utc_now,
)
from app.security import hash_password
from app.services.auth import issue_initial_setup_token
from app.services.factory_model import read_factory_model_draft
from app.services.factory_model_publication import (
    publish_factory_model_version,
    read_factory_model_version,
    snapshot_sha256,
)
from app.services.factory_template import apply_packaging_template
from app.services.job_queue import (
    JobLeaseLostError,
    JobQueueError,
    claim_next_job,
    complete_job,
    enqueue_job,
    fail_job,
    heartbeat_job,
    lock_current_job_lease,
)
from app.worker import run_once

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

def test_postgres_m1_catalogue_privileges_and_physical_schema():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    migrator_engine = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    try:
        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'asset_types', 'SELECT')"
            )) is True
            for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                allowed = connection.scalar(
                    text("SELECT has_table_privilege('app_runtime', 'asset_types', :privilege)"),
                    {"privilege": privilege},
                )
                assert allowed is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'asset_types', 'SELECT')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'asset_types', 'INSERT')"
            )) is False
            assert connection.scalar(text("SELECT count(*) FROM asset_types")) == len(ASSET_KINDS)

            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'asset_type_template_schemas', 'SELECT')"
            )) is True
            for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                assert connection.scalar(
                    text("SELECT has_table_privilege('app_runtime', 'asset_type_template_schemas', :privilege)"),
                    {"privilege": privilege},
                ) is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'asset_type_template_schemas', 'SELECT')"
            )) is True
            for privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE"):
                assert connection.scalar(
                    text("SELECT has_table_privilege('app_backup', 'asset_type_template_schemas', :privilege)"),
                    {"privilege": privilege},
                ) is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'factory_model_drafts', 'UPDATE')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'factory_model_drafts', 'SELECT')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'factory_model_template_applications', 'SELECT')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'factory_model_template_applications', 'INSERT')"
            )) is True
            for privilege in ("UPDATE", "DELETE", "TRUNCATE"):
                allowed = connection.scalar(
                    text(
                        "SELECT has_table_privilege('app_runtime', "
                        "'factory_model_template_applications', :privilege)"
                    ),
                    {"privilege": privilege},
                )
                assert allowed is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'factory_model_template_applications', 'SELECT')"
            )) is True

        with migrator_engine.connect() as connection:
            connection.exec_driver_sql("SET ROLE app_owner")
            assert connection.scalar(text("SELECT version_num FROM alembic_version")) == (
                "0012_m2_measurement_provenance"
            )
            assert connection.scalar(text(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint "
                "WHERE conname = 'ck_assets_line_entry_kind_active')"
            )) is True
            with pytest.raises(DBAPIError):
                connection.execute(text(
                    "UPDATE asset_type_template_schemas SET template_version='9.9.9' "
                    "WHERE template_key='packaging.line.standard' AND kind='machine'"
                ))
            connection.rollback()
            connection.exec_driver_sql("SET ROLE app_owner")
            with pytest.raises(DBAPIError):
                connection.execute(text(
                    "DELETE FROM asset_type_template_schemas "
                    "WHERE template_key='packaging.line.standard' AND kind='machine'"
                ))
            connection.rollback()
            fk_names = {
                row[0]
                for row in connection.execute(text(
                    "SELECT conname FROM pg_constraint "
                    "WHERE conrelid IN ('assets'::regclass, 'flow_links'::regclass) AND contype = 'f'"
                ))
            }
            assert {
                "fk_assets_factory_org",
                "fk_assets_parent_scope",
                "fk_assets_type_kind",
                "fk_flow_links_factory_org",
                "fk_flow_links_source_scope",
                "fk_flow_links_target_scope",
            } <= fk_names
            index = connection.execute(text(
                "SELECT indisunique, indpred IS NOT NULL, pg_get_indexdef(indexrelid) "
                "FROM pg_index WHERE indexrelid = 'uq_assets_active_machine_sequence'::regclass"
            )).one()
            assert index[0] is True and index[1] is True
            assert "parent_id, sequence" in index[2]
            assert "'machine'" in index[2] and "'archived'" in index[2]
            connection.rollback()
    finally:
        runtime_engine.dispose()
        migrator_engine.dispose()


def test_postgres_factory_language_and_unit_profile_constraints():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            constraints = {
                row[0]
                for row in connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conrelid = 'factories'::regclass AND contype = 'c'"
                    )
                )
            }
            assert {"ck_factories_language", "ck_factories_unit_system"} <= constraints
        with Session(runtime_engine) as db:
            organization = Organization(
                name="Factory Locale Integration",
                slug=f"factory-locale-{uuid4().hex[:10]}",
            )
            db.add(organization)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Locale Unit Factory",
                timezone="Europe/Berlin",
                language="ar",
                unit_system="metric",
            )
            db.add(factory)
            db.commit()
            factory_id = factory.id

        with pytest.raises(DBAPIError):
            with runtime_engine.begin() as connection:
                connection.execute(
                    text("UPDATE factories SET language='fr' WHERE id=:factory_id"),
                    {"factory_id": factory_id},
                )
        with pytest.raises(DBAPIError):
            with runtime_engine.begin() as connection:
                connection.execute(
                    text("UPDATE factories SET unit_system='si' WHERE id=:factory_id"),
                    {"factory_id": factory_id},
                )
    finally:
        runtime_engine.dispose()


def test_postgres_m1_tenant_scope_and_cyclic_draft_graph():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with Session(runtime_engine) as db:
            org_a = Organization(name="M1 Scope A", slug=f"m1-a-{uuid4().hex[:10]}")
            org_b = Organization(name="M1 Scope B", slug=f"m1-b-{uuid4().hex[:10]}")
            db.add_all([org_a, org_b])
            db.flush()
            factory_a = Factory(
                organization_id=org_a.id,
                name="M1 Factory A",
                timezone="Europe/Istanbul",
            )
            factory_b = Factory(
                organization_id=org_b.id,
                name="M1 Factory B",
                timezone="Europe/Istanbul",
            )
            db.add_all([factory_a, factory_b])
            db.flush()
            type_ids = dict(db.execute(select(AssetType.kind, AssetType.id)).all())

            def add_asset(org_id, factory, kind, code, parent=None, **fields):
                item = Asset(
                    organization_id=org_id,
                    factory_id=factory.id,
                    parent_id=parent.id if parent is not None else None,
                    asset_type_id=type_ids[kind],
                    kind=kind,
                    code=code,
                    name=code,
                    **fields,
                )
                db.add(item)
                db.flush()
                return item

            department_a = add_asset(org_a.id, factory_a, "department", "DEP")
            line_a = add_asset(org_a.id, factory_a, "production_line", "LINE", department_a)
            station_a = add_asset(org_a.id, factory_a, "station", "ST-1", line_a)
            station_b = add_asset(org_a.id, factory_a, "station", "ST-2", line_a)
            add_asset(org_a.id, factory_a, "machine", "M-1", station_a, sequence=1)
            add_asset(org_a.id, factory_a, "machine", "M-2", station_b, sequence=1)

            db.add_all([
                FlowLink(
                    organization_id=org_a.id,
                    factory_id=factory_a.id,
                    source_asset_id=station_a.id,
                    target_asset_id=station_b.id,
                ),
                FlowLink(
                    organization_id=org_a.id,
                    factory_id=factory_a.id,
                    source_asset_id=station_b.id,
                    target_asset_id=station_a.id,
                ),
                FlowLink(
                    organization_id=org_a.id,
                    factory_id=factory_a.id,
                    source_asset_id=station_a.id,
                    target_asset_id=station_a.id,
                ),
            ])
            db.flush()

            draft = FactoryModelDraft(
                organization_id=org_a.id,
                factory_id=factory_a.id,
                revision=0,
            )
            db.add(draft)
            db.flush()
            snapshot = read_factory_model_draft(
                db,
                organization_id=org_a.id,
                factory_id=factory_a.id,
            )
            assert snapshot["revision"] == 0
            assert len(snapshot["assets"]) == 6
            assert len(snapshot["flow_links"]) == 3

            with pytest.raises(DBAPIError):
                add_asset(org_b.id, factory_b, "station", "CROSS-TENANT", station_a)
            db.rollback()
    finally:
        runtime_engine.dispose()

def test_postgres_factory_draft_revision_is_atomic_compare_and_swap():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with Session(runtime_engine) as db:
            organization = Organization(
                name="Draft CAS Organization",
                slug=f"draft-cas-{uuid4().hex[:12]}",
            )
            db.add(organization)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Draft CAS Factory",
                timezone="Europe/Istanbul",
            )
            db.add(factory)
            db.flush()
            draft = FactoryModelDraft(
                organization_id=organization.id,
                factory_id=factory.id,
                revision=0,
            )
            db.add(draft)
            db.commit()
            draft_id = draft.id
            organization_id = organization.id
            factory_id = factory.id

        barrier = Barrier(2)

        def attempt_revision_update() -> int:
            with runtime_engine.begin() as connection:
                barrier.wait(timeout=10)
                result = connection.execute(
                    update(FactoryModelDraft)
                    .where(
                        FactoryModelDraft.id == draft_id,
                        FactoryModelDraft.organization_id == organization_id,
                        FactoryModelDraft.factory_id == factory_id,
                        FactoryModelDraft.revision == 0,
                    )
                    .values(revision=FactoryModelDraft.revision + 1)
                )
                return result.rowcount

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _index: attempt_revision_update(), range(2)))

        assert sorted(outcomes) == [0, 1]
        with Session(runtime_engine) as db:
            revision = db.scalar(
                select(FactoryModelDraft.revision).where(FactoryModelDraft.id == draft_id)
            )
            assert revision == 1
    finally:
        runtime_engine.dispose()


def test_postgres_packaging_template_application_is_concurrency_safe_and_immutable():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with Session(runtime_engine) as db:
            organization = Organization(
                name="Packaging Template Organization",
                slug=f"packaging-{uuid4().hex[:12]}",
            )
            db.add(organization)
            db.flush()
            user = User(
                organization_id=organization.id,
                email=f"packaging-{uuid4().hex[:10]}@example.invalid",
                full_name="Packaging Template Actor",
                password_hash="test-only-not-used",
            )
            db.add(user)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Packaging Sample Factory",
                timezone="Europe/Istanbul",
            )
            db.add(factory)
            db.flush()
            db.add(
                FactoryModelDraft(
                    organization_id=organization.id,
                    factory_id=factory.id,
                    revision=0,
                )
            )
            db.commit()
            organization_id = organization.id
            factory_id = factory.id
            actor_user_id = user.id

        barrier = Barrier(2)

        def apply_once():
            with Session(runtime_engine) as db:
                barrier.wait(timeout=10)
                return apply_packaging_template(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    actor_user_id=actor_user_id,
                    source_ip=None,
                )

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _index: apply_once(), range(2)))

        assert {item["draft"]["revision"] for item in outcomes} == {1}
        assert sorted(item["application"]["idempotent_replay"] for item in outcomes) == [False, True]
        assert all(item["template"]["is_sample_data"] is True for item in outcomes)
        assert all(len(item["draft"]["assets"]) == 29 for item in outcomes)
        assert all(len(item["draft"]["flow_links"]) == 14 for item in outcomes)
        assert all(
            [asset["code"] for asset in item["draft"]["assets"] if asset["is_line_entry"]]
            == ["PKG-ST-01"]
            for item in outcomes
        )

        with Session(runtime_engine) as db:
            factory = db.get(Factory, factory_id)
            assert factory is not None and factory.is_demo is True
            assert db.scalar(
                select(func.count()).select_from(FactoryModelTemplateApplication).where(
                    FactoryModelTemplateApplication.factory_id == factory_id
                )
            ) == 1
            assert db.scalar(
                select(func.count()).select_from(Asset).where(Asset.factory_id == factory_id)
            ) == 29
            assert db.scalar(
                select(func.count()).select_from(FlowLink).where(FlowLink.factory_id == factory_id)
            ) == 14

        with pytest.raises(DBAPIError):
            with runtime_engine.begin() as connection:
                connection.execute(
                    text(
                        "UPDATE assets SET is_line_entry = true "
                        "WHERE factory_id = :factory_id AND kind = 'machine'"
                    ),
                    {"factory_id": factory_id},
                )

        with pytest.raises(DBAPIError):
            with runtime_engine.begin() as connection:
                connection.execute(
                    text("UPDATE factories SET is_demo = false WHERE id = :factory_id"),
                    {"factory_id": factory_id},
                )
    finally:
        runtime_engine.dispose()


def test_postgres_template_application_rejects_empty_template_identity():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with Session(runtime_engine) as db:
            organization = Organization(
                name="Template Check Organization",
                slug=f"template-check-{uuid4().hex[:10]}",
            )
            db.add(organization)
            db.flush()
            user = User(
                organization_id=organization.id,
                email=f"template-check-{uuid4().hex[:10]}@example.invalid",
                full_name="Template Check Actor",
                password_hash="test-only-not-used",
            )
            db.add(user)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Template Check Factory",
                timezone="Europe/Istanbul",
            )
            db.add(factory)
            db.commit()
            organization_id = organization.id
            factory_id = factory.id
            actor_id = user.id

        for template_key, template_version in (("", "1.0.0"), ("packaging.line.standard", "")):
            with pytest.raises(DBAPIError):
                with runtime_engine.begin() as connection:
                    connection.execute(
                        text(
                            "INSERT INTO factory_model_template_applications "
                            "(id, organization_id, factory_id, template_key, template_version, "
                            "applied_revision, applied_by_user_id, created_at) "
                            "VALUES (:id, :organization_id, :factory_id, :template_key, "
                            ":template_version, 1, :actor_id, CURRENT_TIMESTAMP)"
                        ),
                        {
                            "id": str(uuid4()),
                            "organization_id": organization_id,
                            "factory_id": factory_id,
                            "template_key": template_key,
                            "template_version": template_version,
                            "actor_id": actor_id,
                        },
                    )
    finally:
        runtime_engine.dispose()




def test_postgres_published_model_versions_are_immutable_and_sequential_under_concurrency():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    migrator_engine = create_engine(MIGRATOR_URL, pool_pre_ping=True)
    try:
        with Session(runtime_engine) as db:
            organization = Organization(
                name="Published Model Organization",
                slug=f"published-model-{uuid4().hex[:12]}",
            )
            db.add(organization)
            db.flush()
            user = User(
                organization_id=organization.id,
                email=f"publisher-{uuid4().hex[:10]}@example.invalid",
                full_name="Model Publisher",
                password_hash="test-only-not-used",
            )
            db.add(user)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Published Model Factory",
                timezone="Europe/Istanbul",
            )
            db.add(factory)
            db.flush()
            db.add(
                FactoryModelDraft(
                    organization_id=organization.id,
                    factory_id=factory.id,
                    revision=0,
                )
            )
            db.commit()
            organization_id = organization.id
            factory_id = factory.id
            actor_user_id = user.id

        with Session(runtime_engine) as db:
            applied = apply_packaging_template(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                actor_user_id=actor_user_id,
                source_ip=None,
            )
            assert applied["draft"]["revision"] == 1
            first = publish_factory_model_version(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                expected_revision=1,
                actor_user_id=actor_user_id,
                source_ip=None,
            )
            first_id = first["id"]
            assert first["version_number"] == 1
            assert first["snapshot_schema_version"] == 2
            assert first["snapshot"]["schema_version"] == 2
            assert first["capability_report"]["warnings"] == []
            assert len(first["snapshot_digest"]) == 64

        barrier = Barrier(2)

        def publish_again() -> int:
            with Session(runtime_engine) as db:
                barrier.wait(timeout=10)
                result = publish_factory_model_version(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    expected_revision=1,
                    actor_user_id=actor_user_id,
                    source_ip=None,
                )
                return result["version_number"]

        with ThreadPoolExecutor(max_workers=2) as pool:
            version_numbers = list(pool.map(lambda _index: publish_again(), range(2)))
        assert sorted(version_numbers) == [2, 3]

        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            privileges = connection.execute(text("""
                SELECT
                    has_table_privilege('app_runtime', 'factory_model_versions', 'SELECT'),
                    has_table_privilege('app_runtime', 'factory_model_versions', 'INSERT'),
                    has_table_privilege('app_runtime', 'factory_model_versions', 'UPDATE'),
                    has_table_privilege('app_runtime', 'factory_model_versions', 'DELETE'),
                    has_table_privilege('app_runtime', 'factory_model_versions', 'TRUNCATE'),
                    has_table_privilege('app_backup', 'factory_model_versions', 'SELECT'),
                    has_table_privilege('app_backup', 'factory_model_versions', 'INSERT')
            """)).one()
            assert privileges == (True, True, False, False, False, True, False)
            assert connection.scalar(text(
                "SELECT count(*) FROM factory_model_versions WHERE factory_id = :factory_id"
            ), {"factory_id": factory_id}) == 3

        with migrator_engine.connect() as connection:
            connection.exec_driver_sql("SET ROLE app_owner")
            with pytest.raises(DBAPIError):
                connection.execute(
                    text("UPDATE factory_model_versions SET snapshot_digest = :digest WHERE id = :id"),
                    {"digest": "0" * 64, "id": first_id},
                )
            connection.rollback()
            connection.exec_driver_sql("SET ROLE app_owner")
            with pytest.raises(DBAPIError):
                connection.execute(
                    text("DELETE FROM factory_model_versions WHERE id = :id"),
                    {"id": first_id},
                )
            connection.rollback()

        with Session(runtime_engine) as db:
            stored = db.scalar(
                select(FactoryModelVersion).where(FactoryModelVersion.id == first_id)
            )
            assert stored is not None
            assert stored.version_number == 1
            assert len(stored.snapshot_digest) == 64
    finally:
        runtime_engine.dispose()
        migrator_engine.dispose()



def test_postgres_reads_immutable_v1_snapshot_as_current_without_rewriting_source():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    fixture_path = Path(__file__).parent / "fixtures" / "snapshots" / "schema_v1_minimal.json"
    try:
        with Session(runtime_engine) as db:
            organization = Organization(
                name="Snapshot Upcaster Integration",
                slug=f"snapshot-upcast-{uuid4().hex[:10]}",
            )
            db.add(organization)
            db.flush()
            factory = Factory(
                organization_id=organization.id,
                name="Legacy Snapshot Factory",
                timezone="Europe/Istanbul",
                language="en",
                unit_system="metric",
            )
            publisher = User(
                organization_id=organization.id,
                email=f"snapshot-publisher-{uuid4().hex[:10]}@example.test",
                full_name="Snapshot Publisher",
                password_hash=hash_password("Snapshot-Upcaster-PostgreSQL-2026!"),
                must_change_password=False,
            )
            db.add_all([factory, publisher])
            db.flush()

            source = json.loads(fixture_path.read_text(encoding="utf-8"))
            source["factory_id"] = factory.id
            source_digest = snapshot_sha256(source)
            version = FactoryModelVersion(
                organization_id=organization.id,
                factory_id=factory.id,
                version_number=1,
                source_draft_revision=1,
                snapshot_schema_version=1,
                snapshot_digest=source_digest,
                snapshot=source,
                capability_report={},
                published_by_user_id=publisher.id,
                published_at=utc_now(),
            )
            db.add(version)
            db.commit()
            factory_id = factory.id
            organization_id = organization.id
            version_id = version.id

        with Session(runtime_engine) as db:
            current = read_factory_model_version(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                version_number=1,
            )
            stored = read_factory_model_version(
                db,
                organization_id=organization_id,
                factory_id=factory_id,
                version_number=1,
                representation="stored",
            )
            stored_row = db.get(FactoryModelVersion, version_id)
            assert stored_row is not None
            assert current["snapshot_schema_version"] == 1
            assert current["snapshot_digest"] == source_digest
            assert current["snapshot"]["schema_version"] == 2
            assert all(asset["is_line_entry"] is False for asset in current["snapshot"]["assets"])
            assert current["snapshot_representation_schema_version"] == 2
            assert current["snapshot_representation_digest"] == snapshot_sha256(current["snapshot"])
            assert stored["snapshot"]["schema_version"] == 1
            assert all("is_line_entry" not in asset for asset in stored["snapshot"]["assets"])
            assert stored["snapshot_representation_digest"] == source_digest
            assert stored_row.snapshot == source
            assert stored_row.snapshot_schema_version == 1
            assert stored_row.snapshot_digest == source_digest
    finally:
        runtime_engine.dispose()


def _create_job_queue_factory(runtime_engine):
    with Session(runtime_engine) as db:
        organization = Organization(
            name="Job Queue Integration",
            slug=f"job-queue-{uuid4().hex[:12]}",
        )
        db.add(organization)
        db.flush()
        factory = Factory(
            organization_id=organization.id,
            name="Job Queue Factory",
            timezone="UTC",
        )
        db.add(factory)
        db.commit()
        return organization.id, factory.id


def test_postgres_queue_requires_both_factory_scope_identifiers():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with Session(runtime_engine) as db:
            with db.begin():
                with pytest.raises(JobQueueError, match="provided together"):
                    claim_next_job(
                        db,
                        worker_id="partial-scope-worker",
                        organization_id="organization-without-factory",
                    )
    finally:
        runtime_engine.dispose()


def test_postgres_job_queue_competing_workers_claim_one_job_once():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        with Session(runtime_engine) as db:
            with db.begin():
                job = enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="synthetic.generate",
                    payload={"profile": "steady", "seed": 21},
                    unique_key=f"claim-race:{uuid4()}",
                )
                job_id = job.id

        barrier = Barrier(2)
        claim_time = utc_now() + timedelta(seconds=10)

        def claim(worker_id: str):
            barrier.wait(timeout=10)
            with Session(runtime_engine) as db:
                with db.begin():
                    return claim_next_job(
                        db,
                        worker_id=worker_id,
                        lease_timeout_seconds=60,
                        organization_id=organization_id,
                        factory_id=factory_id,
                        now=claim_time,
                    )

        with ThreadPoolExecutor(max_workers=2) as pool:
            leases = list(pool.map(claim, ("worker-a", "worker-b")))

        claimed = [lease for lease in leases if lease is not None]
        assert len(claimed) == 1
        assert claimed[0].id == job_id
        assert claimed[0].attempts == 1
        assert claimed[0].lease_token

        with Session(runtime_engine) as db:
            stored = db.get(Job, job_id)
            assert stored is not None
            assert stored.status == "running"
            assert stored.locked_by == claimed[0].locked_by
            assert stored.lease_token == claimed[0].lease_token
    finally:
        runtime_engine.dispose()


def test_postgres_job_queue_distributes_many_jobs_across_concurrent_workers():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        expected_ids = set()
        with Session(runtime_engine) as db:
            with db.begin():
                for index in range(24):
                    job = enqueue_job(
                        db,
                        organization_id=organization_id,
                        factory_id=factory_id,
                        task_type="synthetic.generate",
                        payload={"profile": "steady", "seed": index},
                    )
                    expected_ids.add(job.id)

        worker_start = utc_now() + timedelta(seconds=10)
        barrier = Barrier(6)

        def consume(worker_number: int):
            worker_id = f"parallel-worker-{worker_number}"
            processed = []
            while True:
                barrier.wait(timeout=10)
                with Session(runtime_engine) as db:
                    with db.begin():
                        lease = claim_next_job(
                            db,
                            worker_id=worker_id,
                            lease_timeout_seconds=60,
                            allowed_task_types=("synthetic.generate",),
                            organization_id=organization_id,
                            factory_id=factory_id,
                            now=worker_start,
                        )
                if lease is None:
                    return processed
                with Session(runtime_engine) as db:
                    with db.begin():
                        completed = complete_job(
                            db,
                            lease=lease,
                            result_json={"worker": worker_id},
                            lease_timeout_seconds=60,
                            now=worker_start + timedelta(seconds=1),
                        )
                        assert completed
                processed.append(lease.id)

        with ThreadPoolExecutor(max_workers=6) as pool:
            results = list(pool.map(consume, range(6)))

        processed_ids = [job_id for worker_results in results for job_id in worker_results]
        assert len(processed_ids) == 24
        assert len(set(processed_ids)) == 24
        assert set(processed_ids) == expected_ids
        assert all(len(worker_results) == 4 for worker_results in results)

        with Session(runtime_engine) as db:
            assert db.scalar(
                select(func.count(Job.id)).where(
                    Job.organization_id == organization_id,
                    Job.factory_id == factory_id,
                    Job.status == "succeeded",
                )
            ) == 24
    finally:
        runtime_engine.dispose()


def test_postgres_scoped_claim_does_not_mutate_another_factory_queue():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_a, factory_a = _create_job_queue_factory(runtime_engine)
        organization_b, factory_b = _create_job_queue_factory(runtime_engine)
        now = utc_now() + timedelta(seconds=10)

        with Session(runtime_engine) as db:
            with db.begin():
                other_factory_job = enqueue_job(
                    db,
                    organization_id=organization_a,
                    factory_id=factory_a,
                    task_type="ingestion.validate",
                    payload={"source_id": f"stale-{uuid4()}"},
                    max_attempts=1,
                )
                other_job_id = other_factory_job.id
                db.execute(
                    update(Job)
                    .where(Job.id == other_job_id)
                    .values(
                        status="running",
                        attempts=1,
                        locked_by="expired-other-factory-worker",
                        locked_at=now - timedelta(seconds=120),
                        heartbeat_at=now - timedelta(seconds=120),
                        lease_token="expired-other-factory-lease",
                    )
                )
                scoped_job = enqueue_job(
                    db,
                    organization_id=organization_b,
                    factory_id=factory_b,
                    task_type="ingestion.validate",
                    payload={"source_id": f"scoped-{uuid4()}"},
                )
                scoped_job_id = scoped_job.id

        with Session(runtime_engine) as db:
            with db.begin():
                lease = claim_next_job(
                    db,
                    worker_id="factory-scoped-worker",
                    lease_timeout_seconds=60,
                    organization_id=organization_b,
                    factory_id=factory_b,
                    now=now,
                )
        assert lease is not None
        assert lease.id == scoped_job_id
        assert lease.organization_id == organization_b
        assert lease.factory_id == factory_b

        with Session(runtime_engine) as db:
            other = db.get(Job, other_job_id)
            assert other is not None
            assert other.status == "running"
            assert other.lease_token == "expired-other-factory-lease"
    finally:
        runtime_engine.dispose()


def test_postgres_job_queue_unique_key_is_atomic_across_concurrent_enqueues():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        unique_key = f"same-request:{uuid4()}"
        barrier = Barrier(2)

        def enqueue_same_request():
            barrier.wait(timeout=10)
            with Session(runtime_engine) as db:
                with db.begin():
                    job = enqueue_job(
                        db,
                        organization_id=organization_id,
                        factory_id=factory_id,
                        task_type="synthetic.generate",
                        payload={"profile": "steady", "seed": 99},
                        unique_key=unique_key,
                    )
                    return job.id

        with ThreadPoolExecutor(max_workers=2) as pool:
            job_ids = list(pool.map(lambda _: enqueue_same_request(), range(2)))

        assert job_ids[0] == job_ids[1]
        with Session(runtime_engine) as db:
            assert db.scalar(
                select(func.count(Job.id)).where(
                    Job.organization_id == organization_id,
                    Job.factory_id == factory_id,
                    Job.unique_key == unique_key,
                )
            ) == 1
    finally:
        runtime_engine.dispose()


def test_postgres_job_queue_reclaims_expired_lease_and_fences_old_worker():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        start = utc_now() + timedelta(seconds=10)
        with Session(runtime_engine) as db:
            with db.begin():
                job = enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="ingestion.validate",
                    payload={"source_id": f"source-{uuid4()}"},
                    max_attempts=3,
                )
                job_id = job.id

        first_time = start + timedelta(seconds=1)
        with Session(runtime_engine) as db:
            with db.begin():
                first_lease = claim_next_job(
                    db,
                    worker_id="worker-old",
                    lease_timeout_seconds=60,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    now=first_time,
                )
        assert first_lease is not None

        heartbeat_time = start + timedelta(seconds=10)
        with Session(runtime_engine) as db:
            with db.begin():
                assert heartbeat_job(
                    db,
                    lease=first_lease,
                    lease_timeout_seconds=60,
                    now=heartbeat_time,
                )

        takeover_time = start + timedelta(seconds=71)
        with Session(runtime_engine) as db:
            with db.begin():
                assert not heartbeat_job(
                    db,
                    lease=first_lease,
                    lease_timeout_seconds=60,
                    now=takeover_time,
                )
                second_lease = claim_next_job(
                    db,
                    worker_id="worker-new",
                    lease_timeout_seconds=60,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    now=takeover_time,
                )
        assert second_lease is not None
        assert second_lease.id == job_id
        assert second_lease.attempts == 2
        assert second_lease.lease_token != first_lease.lease_token

        with Session(runtime_engine) as db:
            with db.begin():
                with pytest.raises(JobLeaseLostError):
                    lock_current_job_lease(
                        db,
                        lease=first_lease,
                        lease_timeout_seconds=60,
                        now=takeover_time + timedelta(seconds=1),
                    )
                assert not complete_job(
                    db,
                    lease=first_lease,
                    result_json={"late": True},
                    lease_timeout_seconds=60,
                    now=takeover_time + timedelta(seconds=1),
                )
                assert not fail_job(
                    db,
                    lease=first_lease,
                    error_code="STALE_WORKER",
                    lease_timeout_seconds=60,
                    now=takeover_time + timedelta(seconds=1),
                )
                current_job = lock_current_job_lease(
                    db,
                    lease=second_lease,
                    lease_timeout_seconds=60,
                    now=takeover_time + timedelta(seconds=1),
                )
                assert current_job.id == job_id
                factory = db.get(Factory, factory_id)
                assert factory is not None
                factory.name = "Fenced Business Write"
                assert complete_job(
                    db,
                    lease=second_lease,
                    result_json={"validated": True},
                    lease_timeout_seconds=60,
                    now=takeover_time + timedelta(seconds=1),
                )

        with Session(runtime_engine) as db:
            stored = db.get(Job, job_id)
            assert stored is not None
            assert stored.status == "succeeded"
            assert stored.result_json == {"validated": True}
            assert stored.attempts == 2
            assert stored.lease_token is None
            factory = db.get(Factory, factory_id)
            assert factory is not None
            assert factory.name == "Fenced Business Write"
    finally:
        runtime_engine.dispose()


def test_postgres_job_queue_retries_then_marks_an_orphaned_exhausted_job_failed():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        start = utc_now() + timedelta(seconds=10)
        with Session(runtime_engine) as db:
            with db.begin():
                job = enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="ingestion.commit",
                    payload={"batch_id": f"batch-{uuid4()}"},
                    max_attempts=2,
                )
                job_id = job.id

        with Session(runtime_engine) as db:
            with db.begin():
                first = claim_next_job(
                    db,
                    worker_id="worker-first-attempt",
                    lease_timeout_seconds=60,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    now=start + timedelta(seconds=1),
                )
        assert first is not None

        with Session(runtime_engine) as db:
            with db.begin():
                assert fail_job(
                    db,
                    lease=first,
                    error_code="TEMPORARY_FAILURE",
                    lease_timeout_seconds=60,
                    now=start + timedelta(seconds=2),
                )

        with Session(runtime_engine) as db:
            queued = db.get(Job, job_id)
            assert queued is not None
            assert queued.status == "queued"
            assert queued.attempts == 1
            assert queued.last_error_code == "TEMPORARY_FAILURE"
            retry_time = queued.run_after + timedelta(seconds=1)

        with Session(runtime_engine) as db:
            with db.begin():
                second = claim_next_job(
                    db,
                    worker_id="worker-second-attempt",
                    lease_timeout_seconds=60,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    now=retry_time,
                )
        assert second is not None
        assert second.attempts == 2

        expiry_time = retry_time + timedelta(seconds=61)
        with Session(runtime_engine) as db:
            with db.begin():
                third = claim_next_job(
                    db,
                    worker_id="worker-third-attempt",
                    lease_timeout_seconds=60,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    now=expiry_time,
                )
                assert third is None

        with Session(runtime_engine) as db:
            stored = db.get(Job, job_id)
            assert stored is not None
            assert stored.status == "failed"
            assert stored.attempts == 2
            assert stored.last_error_code == "LEASE_EXHAUSTED"
            assert stored.lease_token is None
    finally:
        runtime_engine.dispose()


def test_postgres_worker_executes_only_registered_task_handlers():
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        with Session(runtime_engine) as db:
            with db.begin():
                job = enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="synthetic.generate",
                    payload={"profile": "steady", "seed": 55},
                )
                job_id = job.id

        handled = []

        def handler(context):
            handled.append((context.lease.id, context.lease.organization_id))
            return {"generated": True}

        worked = run_once(
            lambda: Session(runtime_engine),
            worker_id="registered-handler-worker",
            handlers={"synthetic.generate": handler},
            lease_timeout_seconds=60,
            heartbeat_seconds=15,
            organization_id=organization_id,
            factory_id=factory_id,
        )
        assert worked is True
        assert handled == [(job_id, organization_id)]

        with Session(runtime_engine) as db:
            stored = db.get(Job, job_id)
            assert stored is not None
            assert stored.status == "succeeded"
            assert stored.result_json == {"generated": True}
    finally:
        runtime_engine.dispose()


@pytest.mark.parametrize(
    "invalid_result",
    [[], {"file_path": "/private/customer-data.csv"}],
)
def test_postgres_worker_marks_invalid_handler_result_non_retryable(invalid_result):
    assert RUNTIME_URL and MIGRATOR_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        organization_id, factory_id = _create_job_queue_factory(runtime_engine)
        with Session(runtime_engine) as db:
            with db.begin():
                job = enqueue_job(
                    db,
                    organization_id=organization_id,
                    factory_id=factory_id,
                    task_type="synthetic.generate",
                    payload={"profile": "steady", "seed": 56},
                    max_attempts=5,
                )
                job_id = job.id

        def invalid_handler(_context):
            return invalid_result

        assert run_once(
            lambda: Session(runtime_engine),
            worker_id="invalid-result-worker",
            handlers={"synthetic.generate": invalid_handler},
            lease_timeout_seconds=60,
            heartbeat_seconds=15,
            organization_id=organization_id,
            factory_id=factory_id,
        )

        with Session(runtime_engine) as db:
            stored = db.get(Job, job_id)
            assert stored is not None
            assert stored.status == "failed"
            assert stored.attempts == 1
            assert stored.last_error_code == "INVALID_HANDLER_RESULT"
            assert stored.result_json is None
            assert stored.lease_token is None
    finally:
        runtime_engine.dispose()


def test_postgres_job_queue_role_privileges_are_minimal():
    assert RUNTIME_URL
    runtime_engine = create_engine(RUNTIME_URL, pool_pre_ping=True)
    try:
        with runtime_engine.connect() as connection:
            assert connection.scalar(text("SELECT current_user")) == "app_runtime"
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'jobs', 'SELECT')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'jobs', 'INSERT')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'jobs', 'UPDATE')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'jobs', 'DELETE')"
            )) is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_runtime', 'jobs', 'TRUNCATE')"
            )) is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'jobs', 'SELECT')"
            )) is True
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_backup', 'jobs', 'INSERT')"
            )) is False
            assert connection.scalar(text(
                "SELECT has_table_privilege('app_maintenance', 'jobs', 'SELECT')"
            )) is False
    finally:
        runtime_engine.dispose()
