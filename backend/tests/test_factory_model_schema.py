"""M1-A1 factory-model schema constraints and migration compatibility tests."""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import JSON, BigInteger, Float, Integer, create_engine, inspect, select, text
from sqlalchemy.dialects.postgresql import DOUBLE_PRECISION, JSONB, REAL
from sqlalchemy.dialects.postgresql.base import PGDialect
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, build_engine
from app.models import ASSET_KINDS, Asset, AssetType, Factory, FlowLink, Organization

BACKEND_DIR = Path(__file__).resolve().parents[1]
OLD_REVISION = "0001_m0a_identity"
HEAD_REVISION = "0002_m1_factory_model_core"
M1_TABLES = {"asset_types", "assets", "flow_links", "factory_model_drafts"}
M0A_TABLES = [table for table in Base.metadata.sorted_tables if table.name not in M1_TABLES]


def _url(path: Path) -> str:
    return f"sqlite:///{path.as_posix()}"


def _config(monkeypatch: pytest.MonkeyPatch, url: str) -> Config:
    monkeypatch.setenv("IDTP_MIGRATION_DATABASE_URL", url)
    monkeypatch.delenv("IDTP_DATABASE_URL", raising=False)
    config = Config()
    config.set_main_option("script_location", str(BACKEND_DIR / "migrations"))
    return config


def _stamp_old_schema(config: Config, url: str) -> None:
    engine = create_engine(url)
    try:
        Base.metadata.create_all(engine, tables=M0A_TABLES)
    finally:
        engine.dispose()
    command.stamp(config, OLD_REVISION)


def _table_names(url: str) -> set[str]:
    engine = create_engine(url)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def _scalar(url: str, sql: str):
    engine = create_engine(url)
    try:
        with engine.connect() as connection:
            return connection.scalar(text(sql))
    finally:
        engine.dispose()


def _run_revision_again(url: str, config: Config) -> None:
    module = ScriptDirectory.from_config(config).get_revision(HEAD_REVISION).module
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            with Operations.context(MigrationContext.configure(connection)):
                module.upgrade()
    finally:
        engine.dispose()


@pytest.fixture(params=["fresh_install", "upgrade_from_old_0001"])
def migrated(
    request: pytest.FixtureRequest,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[Engine, str]]:
    url = _url(tmp_path / "idtp.db")
    config = _config(monkeypatch, url)
    if request.param == "fresh_install":
        command.upgrade(config, OLD_REVISION)
    else:
        _stamp_old_schema(config, url)
    command.upgrade(config, "head")
    engine = build_engine(url)
    try:
        yield engine, url
    finally:
        engine.dispose()


def _new_plant(db: Session, suffix: str) -> tuple[str, str, dict[str, str]]:
    organization = Organization(
        name=f"Organization {suffix}",
        slug=f"org-{uuid4().hex[:12]}",
    )
    db.add(organization)
    db.flush()
    factory = Factory(
        organization_id=organization.id,
        name=f"Factory {suffix}",
        timezone="Europe/Istanbul",
    )
    db.add(factory)
    db.flush()
    types = dict(db.execute(select(AssetType.kind, AssetType.id)).all())
    return organization.id, factory.id, types


def _asset(
    db: Session,
    scope: tuple[str, str, dict[str, str]],
    kind: str,
    code: str,
    parent_id: str | None = None,
    **fields,
) -> Asset:
    organization_id, factory_id, types = scope
    item = Asset(
        organization_id=organization_id,
        factory_id=factory_id,
        parent_id=parent_id,
        asset_type_id=types[kind],
        kind=kind,
        code=code,
        name=code,
        **fields,
    )
    db.add(item)
    db.flush()
    return item


def _rejected(db: Session, callback) -> None:
    with pytest.raises(IntegrityError):
        with db.begin_nested():
            callback()



def test_line_entry_migration_defaults_legacy_assets_and_enforces_kind(tmp_path, monkeypatch):
    url = _url(tmp_path / "line-entry-upgrade.db")
    config = _config(monkeypatch, url)
    command.upgrade(config, "0005_m1_factory_model_versions")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO organizations (id, name, slug, is_active, created_at) "
                    "VALUES ('legacy-org', 'Legacy Org', 'legacy-org', 1, CURRENT_TIMESTAMP)"
                )
            )
            connection.execute(
                text(
                    "INSERT INTO factories (id, organization_id, name, timezone, status, created_at) "
                    "VALUES ('legacy-factory', 'legacy-org', 'Legacy Factory', "
                    "'Europe/Istanbul', 'active', CURRENT_TIMESTAMP)"
                )
            )
            type_ids = dict(
                connection.execute(text("SELECT kind, id FROM asset_types")).all()
            )
            rows = (
                ("legacy-dept", "department", None, "DEP-01", None),
                ("legacy-line", "production_line", "legacy-dept", "LINE-01", None),
                ("legacy-station", "station", "legacy-line", "ST-01", None),
                ("legacy-machine", "machine", "legacy-station", "M-01", 1),
            )
            for asset_id, kind, parent_id, code, sequence in rows:
                connection.execute(
                    text(
                        "INSERT INTO assets (id, organization_id, factory_id, parent_id, "
                        "asset_type_id, kind, code, name, status, attributes, sequence, "
                        "parallel_policy, buffer_capacity, layout_x, layout_y, created_at, updated_at) "
                        "VALUES (:id, 'legacy-org', 'legacy-factory', :parent_id, :asset_type_id, "
                        ":kind, :code, :name, 'active', '{}', :sequence, NULL, NULL, NULL, NULL, "
                        "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    ),
                    {
                        "id": asset_id,
                        "parent_id": parent_id,
                        "asset_type_id": type_ids[kind],
                        "kind": kind,
                        "code": code,
                        "name": code,
                        "sequence": sequence,
                    },
                )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            flags = connection.execute(
                text("SELECT id, is_line_entry FROM assets ORDER BY id")
            ).all()
            assert flags == [
                ("legacy-dept", 0),
                ("legacy-line", 0),
                ("legacy-machine", 0),
                ("legacy-station", 0),
            ]
        with pytest.raises(IntegrityError):
            with engine.begin() as connection:
                connection.execute(
                    text("UPDATE assets SET is_line_entry = 1 WHERE id = 'legacy-machine'")
                )
    finally:
        engine.dispose()



def test_catalogue_contains_the_five_required_asset_kinds(migrated):
    engine, _url = migrated
    with Session(engine) as db:
        assert set(db.scalars(select(AssetType.kind))) == set(ASSET_KINDS)


def test_machine_sequence_is_required_integral_and_unique_per_active_station(migrated):
    engine, _url = migrated
    with Session(engine) as db:
        scope = _new_plant(db, "sequence")
        department = _asset(db, scope, "department", "DEP")
        line = _asset(db, scope, "production_line", "LINE", department.id)
        station_a = _asset(db, scope, "station", "ST-A", line.id)
        station_b = _asset(db, scope, "station", "ST-B", line.id)
        first = _asset(db, scope, "machine", "M-1", station_a.id, sequence=1)
        _asset(db, scope, "machine", "M-2", station_b.id, sequence=1)
        _asset(db, scope, "machine", "M-OLD", station_a.id, sequence=1, status="archived")

        _rejected(db, lambda: _asset(db, scope, "machine", "M-DUP", station_a.id, sequence=1))
        for index, invalid in enumerate((None, 0, -1, 1.5, 2.7)):
            _rejected(
                db,
                lambda index=index, invalid=invalid: _asset(
                    db, scope, "machine", f"M-BAD-{index}", station_a.id, sequence=invalid
                ),
            )

        archived = _asset(
            db, scope, "machine", "M-REACTIVATE", station_a.id, sequence=1, status="archived"
        )
        _rejected(db, lambda: db.execute(
            text("UPDATE assets SET status = 'active' WHERE id = :id"), {"id": archived.id}
        ))
        assert first.sequence == 1


def test_code_is_factory_scoped_and_includes_archived_rows(migrated):
    engine, _url = migrated
    with Session(engine) as db:
        scope_a = _new_plant(db, "code-a")
        scope_b = _new_plant(db, "code-b")
        _asset(db, scope_a, "department", "DEP", status="archived")
        assert _asset(db, scope_b, "department", "DEP").code == "DEP"
        _rejected(db, lambda: _asset(db, scope_a, "department", "DEP"))


def test_buffer_capacity_is_positive_and_integral_when_present(migrated):
    engine, _url = migrated
    with Session(engine) as db:
        scope = _new_plant(db, "capacity")
        department = _asset(db, scope, "department", "DEP")
        line = _asset(db, scope, "production_line", "LINE", department.id)
        assert _asset(db, scope, "buffer", "BUF-NULL", line.id).buffer_capacity is None
        assert _asset(db, scope, "buffer", "BUF-OK", line.id, buffer_capacity=2).buffer_capacity == 2
        for index, invalid in enumerate((0, -1, 1.5, 2.7)):
            _rejected(
                db,
                lambda index=index, invalid=invalid: _asset(
                    db, scope, "buffer", f"BUF-BAD-{index}", line.id, buffer_capacity=invalid
                ),
            )


def test_composite_foreign_keys_block_cross_factory_parent_and_flow_links(migrated):
    engine, _url = migrated
    with Session(engine) as db:
        scope_a = _new_plant(db, "scope-a")
        scope_b = _new_plant(db, "scope-b")
        dept_a = _asset(db, scope_a, "department", "DEP")
        line_a = _asset(db, scope_a, "production_line", "LINE", dept_a.id)
        station_a = _asset(db, scope_a, "station", "ST-A", line_a.id)
        dept_b = _asset(db, scope_b, "department", "DEP")
        line_b = _asset(db, scope_b, "production_line", "LINE", dept_b.id)
        station_b = _asset(db, scope_b, "station", "ST-B", line_b.id)

        _rejected(db, lambda: _asset(db, scope_b, "station", "ST-CROSS", dept_a.id))

        def cross_link():
            db.add(FlowLink(
                organization_id=scope_b[0],
                factory_id=scope_b[1],
                source_asset_id=station_a.id,
                target_asset_id=station_b.id,
            ))
            db.flush()

        _rejected(db, cross_link)


def test_draft_flow_graph_accepts_cycles_and_self_loops(migrated):
    engine, _url = migrated
    with Session(engine) as db:
        scope = _new_plant(db, "graph")
        department = _asset(db, scope, "department", "DEP")
        line = _asset(db, scope, "production_line", "LINE", department.id)
        first = _asset(db, scope, "station", "ST-1", line.id)
        second = _asset(db, scope, "station", "ST-2", line.id)
        third = _asset(db, scope, "station", "ST-3", line.id)
        db.add_all([
            FlowLink(
                organization_id=scope[0], factory_id=scope[1],
                source_asset_id=first.id, target_asset_id=second.id,
            ),
            FlowLink(
                organization_id=scope[0], factory_id=scope[1],
                source_asset_id=second.id, target_asset_id=third.id,
            ),
            FlowLink(
                organization_id=scope[0], factory_id=scope[1],
                source_asset_id=third.id, target_asset_id=first.id,
            ),
            FlowLink(
                organization_id=scope[0], factory_id=scope[1],
                source_asset_id=first.id, target_asset_id=first.id,
            ),
        ])
        db.flush()


def test_migration_is_repeatable_and_preserves_m0a_tables(migrated, monkeypatch):
    engine, url = migrated
    engine.dispose()
    assert M1_TABLES <= _table_names(url)
    assert "organizations" in _table_names(url)
    _run_revision_again(url, _config(monkeypatch, url))
    assert M1_TABLES <= _table_names(url)
    assert _scalar(url, "SELECT count(*) FROM asset_types") == len(ASSET_KINDS)


def test_missing_index_is_recreated_for_a_preexisting_table(tmp_path, monkeypatch):
    url = _url(tmp_path / "missing-index.db")
    config = _config(monkeypatch, url)
    command.upgrade(config, OLD_REVISION)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP INDEX uq_assets_active_machine_sequence")
        command.upgrade(config, "head")
        names = {item["name"] for item in inspect(engine).get_indexes("assets")}
        assert "uq_assets_active_machine_sequence" in names
    finally:
        engine.dispose()


def test_same_named_index_with_wrong_definition_aborts_migration(tmp_path, monkeypatch):
    url = _url(tmp_path / "wrong-index.db")
    config = _config(monkeypatch, url)
    command.upgrade(config, OLD_REVISION)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP INDEX uq_assets_active_machine_sequence")
            connection.exec_driver_sql(
                "CREATE UNIQUE INDEX uq_assets_active_machine_sequence ON assets (code)"
            )
        with pytest.raises(RuntimeError, match="index uq_assets_active_machine_sequence has a different definition"):
            command.upgrade(config, "head")
    finally:
        engine.dispose()


def test_same_named_unique_constraint_with_wrong_columns_aborts_migration(tmp_path, monkeypatch):
    url = _url(tmp_path / "wrong-unique.db")
    config = _config(monkeypatch, url)
    _stamp_old_schema(config, url)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE asset_types ("
                "id VARCHAR(36) PRIMARY KEY, kind VARCHAR(32) NOT NULL, "
                "attribute_schema JSON NOT NULL, created_at DATETIME NOT NULL, "
                "CONSTRAINT uq_asset_types_kind UNIQUE (id), "
                "CONSTRAINT uq_asset_types_id_kind UNIQUE (id, kind))"
            )
        with pytest.raises(RuntimeError, match="unique constraint uq_asset_types_kind"):
            command.upgrade(config, "head")
    finally:
        engine.dispose()


def test_wrong_column_type_under_existing_table_name_aborts_migration(tmp_path, monkeypatch):
    url = _url(tmp_path / "wrong-type.db")
    config = _config(monkeypatch, url)
    _stamp_old_schema(config, url)
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "CREATE TABLE asset_types ("
                "id VARCHAR(36) PRIMARY KEY, kind INTEGER NOT NULL, "
                "attribute_schema JSON NOT NULL, created_at DATETIME NOT NULL, "
                "CONSTRAINT uq_asset_types_kind UNIQUE (kind), "
                "CONSTRAINT uq_asset_types_id_kind UNIQUE (id, kind))"
            )
        with pytest.raises(RuntimeError, match="column kind has incompatible type"):
            command.upgrade(config, "head")
    finally:
        engine.dispose()


def test_draft_state_migration_creates_table_for_existing_0002_database(tmp_path, monkeypatch):
    url = _url(tmp_path / "old-m1-a1.db")
    config = _config(monkeypatch, url)
    command.upgrade(config, "0002_m1_factory_model_core")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE factory_model_drafts")
            connection.exec_driver_sql(
                "INSERT INTO organizations (id, name, slug, is_active, created_at) "
                "VALUES ('org-existing', 'Existing Org', 'org-existing', 1, CURRENT_TIMESTAMP)"
            )
            connection.exec_driver_sql(
                "INSERT INTO factories (id, organization_id, name, timezone, status, created_at) "
                "VALUES ('factory-existing', 'org-existing', 'Existing Factory', "
                "'Europe/Istanbul', 'active', CURRENT_TIMESTAMP)"
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            draft = connection.execute(
                text("SELECT organization_id, factory_id, revision FROM factory_model_drafts")
            ).one()
        assert draft == ("org-existing", "factory-existing", 0)
    finally:
        engine.dispose()


def test_draft_state_migration_accepts_fresh_install_precreated_table(tmp_path, monkeypatch):
    url = _url(tmp_path / "fresh-draft-table.db")
    config = _config(monkeypatch, url)
    command.upgrade(config, "0001_m0a_identity")
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "INSERT INTO organizations (id, name, slug, is_active, created_at) "
                "VALUES ('org-fresh', 'Fresh Org', 'org-fresh', 1, CURRENT_TIMESTAMP)"
            )
            connection.exec_driver_sql(
                "INSERT INTO factories (id, organization_id, name, timezone, status, created_at) "
                "VALUES ('factory-fresh', 'org-fresh', 'Fresh Factory', 'Europe/Istanbul', 'active', CURRENT_TIMESTAMP)"
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            draft = connection.execute(
                text("SELECT organization_id, factory_id, revision FROM factory_model_drafts")
            ).one()
        assert draft == ("org-fresh", "factory-fresh", 0)
    finally:
        engine.dispose()


def test_migration_rejects_a_modified_system_asset_type_schema(migrated, monkeypatch):
    engine, url = migrated
    engine.dispose()
    engine = create_engine(url)
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql(
                "UPDATE asset_types SET attribute_schema = "
                "'{\"type\":\"object\",\"additionalProperties\":true}' WHERE kind = 'machine'"
            )
    finally:
        engine.dispose()

    with pytest.raises(RuntimeError, match="unexpected id or attribute schema"):
        _run_revision_again(url, _config(monkeypatch, url))


def test_migration_type_matcher_rejects_same_affinity_but_different_physical_types(tmp_path, monkeypatch):
    config = _config(monkeypatch, _url(tmp_path / "type-signatures.db"))
    module = ScriptDirectory.from_config(config).get_revision(HEAD_REVISION).module

    postgres_dialect = PGDialect()
    sqlite_dialect = create_engine("sqlite://").dialect

    assert module._type_matches(JSONB(), JSONB(), postgres_dialect)
    assert not module._type_matches(JSONB(), JSON(), postgres_dialect)
    assert module._type_matches(Float(), DOUBLE_PRECISION(), postgres_dialect)
    assert not module._type_matches(Float(), REAL(), postgres_dialect)
    assert module._type_matches(Integer(), Integer(), sqlite_dialect)
    assert not module._type_matches(Integer(), BigInteger(), sqlite_dialect)

