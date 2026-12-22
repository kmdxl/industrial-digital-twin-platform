"""Add source-scoped measurement batches and immutable production/downtime rows.

Revision ID: 0012_m2_measurement_provenance
Revises: 0011_m2_products_parameters
Create Date: 2026-12-22
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.models import DowntimeEvent, ImportBatch, ProductionRecord

revision = "0012_m2_measurement_provenance"
down_revision = "0011_m2_products_parameters"
branch_labels = None
depends_on = None

_TABLES = (ImportBatch.__table__, ProductionRecord.__table__, DowntimeEvent.__table__)


def _verify_table(bind: sa.engine.Connection, table: sa.Table) -> None:
    inspector = sa.inspect(bind)
    actual_columns = {item["name"]: item for item in inspector.get_columns(table.name)}
    if set(actual_columns) != {column.name for column in table.columns}:
        raise RuntimeError(f"{table.name} has an incomplete or unexpected column set.")

    for column in table.columns:
        actual = actual_columns[column.name]
        expected_type = column.type.compile(dialect=bind.dialect)
        actual_type = actual["type"].compile(dialect=bind.dialect)
        if " ".join(str(expected_type).upper().split()) != " ".join(str(actual_type).upper().split()):
            raise RuntimeError(f"{table.name}.{column.name} has an incompatible physical type.")
        if bool(actual["nullable"]) != bool(column.nullable):
            raise RuntimeError(f"{table.name}.{column.name} has incompatible nullability.")

    expected_pk = tuple(column.name for column in table.primary_key.columns)
    actual_pk = tuple(inspector.get_pk_constraint(table.name).get("constrained_columns") or ())
    if actual_pk != expected_pk:
        raise RuntimeError(f"{table.name} has an incompatible primary key.")

    expected_unique = {
        constraint.name: tuple(column.name for column in constraint.columns)
        for constraint in table.constraints
        if isinstance(constraint, sa.UniqueConstraint) and constraint.name
    }
    actual_unique = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_unique_constraints(table.name)
        if item.get("name")
    }
    for name, columns in expected_unique.items():
        if actual_unique.get(name) != columns:
            raise RuntimeError(f"{table.name} is missing or has an incompatible unique constraint {name}.")

    expected_fks = {
        constraint.name: (
            tuple(element.parent.name for element in constraint.elements),
            constraint.elements[0].column.table.name,
            tuple(element.column.name for element in constraint.elements),
            (constraint.ondelete or "").upper(),
        )
        for constraint in table.foreign_key_constraints
        if constraint.name
    }
    actual_fks = {}
    for item in inspector.get_foreign_keys(table.name):
        if item.get("name"):
            options = item.get("options") or {}
            actual_fks[item["name"]] = (
                tuple(item.get("constrained_columns") or ()),
                item.get("referred_table"),
                tuple(item.get("referred_columns") or ()),
                (options.get("ondelete") or "").upper(),
            )
    for name, definition in expected_fks.items():
        if actual_fks.get(name) != definition:
            raise RuntimeError(f"{table.name} is missing or has an incompatible foreign key {name}.")

    expected_checks = {
        constraint.name
        for constraint in table.constraints
        if isinstance(constraint, sa.CheckConstraint) and constraint.name
    }
    actual_checks = {
        item.get("name")
        for item in inspector.get_check_constraints(table.name)
        if item.get("name")
    }
    if not expected_checks <= actual_checks:
        raise RuntimeError(f"{table.name} is missing one or more required CHECK constraints.")

    expected_indexes = {
        index.name: tuple(column.name for column in index.columns)
        for index in table.indexes
        if index.name
    }
    actual_indexes = {
        item.get("name"): tuple(item.get("column_names") or ())
        for item in inspector.get_indexes(table.name)
        if item.get("name")
    }
    for name, columns in expected_indexes.items():
        if actual_indexes.get(name) != columns:
            raise RuntimeError(f"{table.name} is missing or has an incompatible index {name}.")


def _create_or_verify(bind: sa.engine.Connection, table: sa.Table) -> None:
    if sa.inspect(bind).has_table(table.name):
        _verify_table(bind, table)
    else:
        table.create(bind=bind, checkfirst=False)


def _install_postgresql_guards() -> None:
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_assert_measurement_source(
            p_organization_id varchar(36),
            p_factory_id varchar(36),
            p_source_kind varchar(32),
            p_batch_id varchar(36)
        )
        RETURNS void
        LANGUAGE plpgsql
        AS $$
        DECLARE
            factory_is_demo boolean;
            batch_source_kind varchar(32);
            batch_status varchar(16);
            batch_type varchar(32);
        BEGIN
            SELECT f.is_demo
              INTO factory_is_demo
              FROM public.factories AS f
             WHERE f.id = p_factory_id
               AND f.organization_id = p_organization_id
             FOR UPDATE;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'FACTORY_NOT_FOUND'
                    USING ERRCODE = '23503', CONSTRAINT = 'fk_measurement_factory_scope';
            END IF;

            IF p_source_kind = 'synthetic' AND factory_is_demo IS DISTINCT FROM true THEN
                RAISE EXCEPTION 'SYNTHETIC_REQUIRES_DEMO_FACTORY'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_demo_source';
            END IF;

            IF p_source_kind = 'imported_historical' THEN
                IF factory_is_demo IS DISTINCT FROM false THEN
                    RAISE EXCEPTION 'HISTORICAL_REQUIRES_NON_DEMO_FACTORY'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_historical_source';
                END IF;
                RAISE EXCEPTION 'M0B_GATE_CLOSED'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_m0b_gate';
            END IF;

            IF p_source_kind <> 'synthetic' THEN
                RAISE EXCEPTION 'SOURCE_KIND_NOT_ALLOWED'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_source_kind';
            END IF;

            IF EXISTS (
                SELECT 1 FROM public.production_records AS p
                 WHERE p.organization_id = p_organization_id
                   AND p.factory_id = p_factory_id
                   AND p.source_kind <> p_source_kind
            ) OR EXISTS (
                SELECT 1 FROM public.downtime_events AS d
                 WHERE d.organization_id = p_organization_id
                   AND d.factory_id = p_factory_id
                   AND d.source_kind <> p_source_kind
            ) OR EXISTS (
                SELECT 1 FROM public.import_batches AS b
                 WHERE b.organization_id = p_organization_id
                   AND b.factory_id = p_factory_id
                   AND b.source_kind <> p_source_kind
            ) THEN
                RAISE EXCEPTION 'FACTORY_SOURCE_MIXING_FORBIDDEN'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_factory_single_measurement_source';
            END IF;

            IF p_batch_id IS NOT NULL THEN
                SELECT b.source_kind, b.status, b.batch_type
                  INTO batch_source_kind, batch_status, batch_type
                  FROM public.import_batches AS b
                 WHERE b.id = p_batch_id
                   AND b.organization_id = p_organization_id
                   AND b.factory_id = p_factory_id;

                IF NOT FOUND OR batch_source_kind IS DISTINCT FROM p_source_kind THEN
                    RAISE EXCEPTION 'MEASUREMENT_BATCH_SOURCE_MISMATCH'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_batch_source';
                END IF;
                IF batch_type IS DISTINCT FROM 'synthetic_generation' THEN
                    RAISE EXCEPTION 'MEASUREMENT_BATCH_TYPE_INVALID'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_batch_type';
                END IF;
                IF batch_status IS DISTINCT FROM 'queued' THEN
                    RAISE EXCEPTION 'MEASUREMENT_BATCH_NOT_QUEUED'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_measurement_batch_open';
                END IF;
            END IF;
        END;
        $$;
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_guard_import_batch_insert()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            PERFORM public.idtp_assert_measurement_source(
                NEW.organization_id, NEW.factory_id, NEW.source_kind, NULL
            );
            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_import_batches_source_guard
        BEFORE INSERT ON public.import_batches
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_import_batch_insert();
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_guard_import_batch_update()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF ROW(
                NEW.id, NEW.organization_id, NEW.factory_id, NEW.batch_type, NEW.source_kind,
                NEW.request_key, NEW.request_digest, NEW.profile, NEW.seed, NEW.period_start,
                NEW.period_end, NEW.slot_minutes, NEW.model_version_number, NEW.model_snapshot_digest,
                NEW.catalog_digest, NEW.generator_name, NEW.generator_version, NEW.created_by_user_id, NEW.created_at
            ) IS DISTINCT FROM ROW(
                OLD.id, OLD.organization_id, OLD.factory_id, OLD.batch_type, OLD.source_kind,
                OLD.request_key, OLD.request_digest, OLD.profile, OLD.seed, OLD.period_start,
                OLD.period_end, OLD.slot_minutes, OLD.model_version_number, OLD.model_snapshot_digest,
                OLD.catalog_digest, OLD.generator_name, OLD.generator_version, OLD.created_by_user_id, OLD.created_at
            ) THEN
                RAISE EXCEPTION 'IMPORT_BATCH_PROVENANCE_IMMUTABLE'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_import_batches_provenance_immutable';
            END IF;

            IF NEW.status IS DISTINCT FROM OLD.status AND NOT (
                (OLD.status = 'queued' AND NEW.status IN ('succeeded', 'failed')) OR
                (OLD.status = 'failed' AND NEW.status = 'queued') OR
                (OLD.status = 'succeeded' AND NEW.status = 'voided')
            ) THEN
                RAISE EXCEPTION 'IMPORT_BATCH_STATUS_TRANSITION_INVALID'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_import_batches_status_transition';
            END IF;
            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_import_batches_update_guard
        BEFORE UPDATE ON public.import_batches
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_import_batch_update();
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_guard_production_record_insert()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            line_kind varchar(32);
            line_status varchar(16);
            machine_kind varchar(32);
            machine_status varchar(16);
            station_status varchar(16);
            machine_line_id varchar(36);
            machine_line_status varchar(16);
        BEGIN
            PERFORM public.idtp_assert_measurement_source(
                NEW.organization_id, NEW.factory_id, NEW.source_kind, NEW.import_batch_id
            );

            SELECT a.kind, a.status INTO line_kind, line_status
              FROM public.assets AS a
             WHERE a.id = NEW.line_asset_id
               AND a.factory_id = NEW.factory_id
               AND a.organization_id = NEW.organization_id;
            SELECT a.kind, a.status, station.status, line_parent.id, line_parent.status
              INTO machine_kind, machine_status, station_status, machine_line_id, machine_line_status
              FROM public.assets AS a
              JOIN public.assets AS station
                ON station.id = a.parent_id
               AND station.factory_id = a.factory_id
               AND station.organization_id = a.organization_id
              JOIN public.assets AS line_parent
                ON line_parent.id = station.parent_id
               AND line_parent.factory_id = station.factory_id
               AND line_parent.organization_id = station.organization_id
             WHERE a.id = NEW.machine_asset_id
               AND a.factory_id = NEW.factory_id
               AND a.organization_id = NEW.organization_id;

            IF line_kind IS DISTINCT FROM 'production_line'
               OR line_status IS DISTINCT FROM 'active'
               OR machine_kind IS DISTINCT FROM 'machine'
               OR machine_status IS DISTINCT FROM 'active'
               OR station_status IS DISTINCT FROM 'active'
               OR machine_line_status IS DISTINCT FROM 'active'
               OR machine_line_id IS DISTINCT FROM NEW.line_asset_id THEN
                RAISE EXCEPTION 'PRODUCTION_MEASUREMENT_ASSET_SCOPE_INVALID'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_production_records_asset_kinds';
            END IF;
            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_production_records_source_guard
        BEFORE INSERT ON public.production_records
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_production_record_insert();
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_guard_downtime_event_insert()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            machine_kind varchar(32);
            machine_status varchar(16);
        BEGIN
            PERFORM public.idtp_assert_measurement_source(
                NEW.organization_id, NEW.factory_id, NEW.source_kind, NEW.import_batch_id
            );
            SELECT a.kind, a.status INTO machine_kind, machine_status
              FROM public.assets AS a
             WHERE a.id = NEW.machine_asset_id
               AND a.factory_id = NEW.factory_id
               AND a.organization_id = NEW.organization_id;
            IF machine_kind IS DISTINCT FROM 'machine' OR machine_status IS DISTINCT FROM 'active' THEN
                RAISE EXCEPTION 'DOWNTIME_MEASUREMENT_MACHINE_INVALID'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_downtime_events_machine_kind';
            END IF;
            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_downtime_events_source_guard
        BEFORE INSERT ON public.downtime_events
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_downtime_event_insert();
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_guard_factory_demo_mode_update()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NEW.is_demo IS DISTINCT FROM OLD.is_demo AND (
                EXISTS (
                    SELECT 1 FROM public.import_batches AS b
                     WHERE b.organization_id = OLD.organization_id
                       AND b.factory_id = OLD.id
                ) OR EXISTS (
                    SELECT 1 FROM public.production_records AS p
                     WHERE p.organization_id = OLD.organization_id
                       AND p.factory_id = OLD.id
                ) OR EXISTS (
                    SELECT 1 FROM public.downtime_events AS d
                     WHERE d.organization_id = OLD.organization_id
                       AND d.factory_id = OLD.id
                )
            ) THEN
                RAISE EXCEPTION 'FACTORY_DEMO_MODE_IMMUTABLE_AFTER_BATCH_OR_MEASUREMENTS'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_factory_demo_mode_measurement_lock';
            END IF;
            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_factories_demo_mode_guard
        BEFORE UPDATE OF is_demo ON public.factories
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_factory_demo_mode_update();
    """))


def _install_sqlite_guards() -> None:
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS import_batches_source_guard_insert
        BEFORE INSERT ON import_batches
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM factories
                 WHERE id = NEW.factory_id AND organization_id = NEW.organization_id
                   AND is_demo = 1
            ) THEN RAISE(ABORT, 'SYNTHETIC_REQUIRES_DEMO_FACTORY') END
            WHERE NEW.source_kind = 'synthetic';
            SELECT CASE WHEN NEW.source_kind = 'imported_historical'
                THEN RAISE(ABORT, 'M0B_GATE_CLOSED') END;
            SELECT CASE WHEN EXISTS (
                SELECT 1 FROM production_records
                 WHERE organization_id = NEW.organization_id
                   AND factory_id = NEW.factory_id
                   AND source_kind <> NEW.source_kind
            ) OR EXISTS (
                SELECT 1 FROM downtime_events
                 WHERE organization_id = NEW.organization_id
                   AND factory_id = NEW.factory_id
                   AND source_kind <> NEW.source_kind
            ) OR EXISTS (
                SELECT 1 FROM import_batches
                 WHERE organization_id = NEW.organization_id
                   AND factory_id = NEW.factory_id
                   AND source_kind <> NEW.source_kind
            ) THEN RAISE(ABORT, 'FACTORY_SOURCE_MIXING_FORBIDDEN') END;
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS import_batches_source_guard_update
        BEFORE UPDATE ON import_batches
        WHEN NEW.id IS NOT OLD.id
          OR NEW.organization_id IS NOT OLD.organization_id
          OR NEW.factory_id IS NOT OLD.factory_id
          OR NEW.batch_type IS NOT OLD.batch_type
          OR NEW.source_kind IS NOT OLD.source_kind
          OR NEW.request_key IS NOT OLD.request_key
          OR NEW.request_digest IS NOT OLD.request_digest
          OR NEW.profile IS NOT OLD.profile
          OR NEW.seed IS NOT OLD.seed
          OR NEW.period_start IS NOT OLD.period_start
          OR NEW.period_end IS NOT OLD.period_end
          OR NEW.slot_minutes IS NOT OLD.slot_minutes
          OR NEW.model_version_number IS NOT OLD.model_version_number
          OR NEW.model_snapshot_digest IS NOT OLD.model_snapshot_digest
          OR NEW.catalog_digest IS NOT OLD.catalog_digest
          OR NEW.generator_name IS NOT OLD.generator_name
          OR NEW.generator_version IS NOT OLD.generator_version
          OR NEW.created_by_user_id IS NOT OLD.created_by_user_id
          OR NEW.created_at IS NOT OLD.created_at
        BEGIN
            SELECT RAISE(ABORT, 'IMPORT_BATCH_PROVENANCE_IMMUTABLE');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS import_batches_status_guard
        BEFORE UPDATE OF status ON import_batches
        WHEN NEW.status IS NOT OLD.status
          AND NOT (
            (OLD.status = 'queued' AND NEW.status IN ('succeeded', 'failed'))
            OR (OLD.status = 'failed' AND NEW.status = 'queued')
            OR (OLD.status = 'succeeded' AND NEW.status = 'voided')
          )
        BEGIN
            SELECT RAISE(ABORT, 'IMPORT_BATCH_STATUS_TRANSITION_INVALID');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS production_records_source_guard
        BEFORE INSERT ON production_records
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM import_batches AS b
                JOIN factories AS f
                  ON f.id = b.factory_id AND f.organization_id = b.organization_id
                WHERE b.id = NEW.import_batch_id
                  AND b.factory_id = NEW.factory_id
                  AND b.organization_id = NEW.organization_id
                  AND b.source_kind = NEW.source_kind
                  AND b.batch_type = 'synthetic_generation'
                  AND b.status = 'queued'
                  AND f.is_demo = 1
            ) THEN RAISE(ABORT, 'MEASUREMENT_BATCH_NOT_OPEN_OR_SOURCE_MISMATCH') END;
            SELECT CASE WHEN EXISTS (
                SELECT 1 FROM production_records AS p
                 WHERE p.organization_id = NEW.organization_id
                   AND p.factory_id = NEW.factory_id
                   AND p.source_kind <> NEW.source_kind
            ) OR EXISTS (
                SELECT 1 FROM downtime_events AS d
                 WHERE d.organization_id = NEW.organization_id
                   AND d.factory_id = NEW.factory_id
                   AND d.source_kind <> NEW.source_kind
            ) THEN RAISE(ABORT, 'FACTORY_SOURCE_MIXING_FORBIDDEN') END;
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1
                  FROM assets AS line
                  JOIN assets AS machine ON machine.id = NEW.machine_asset_id
                  JOIN assets AS station ON station.id = machine.parent_id
                 WHERE line.id = NEW.line_asset_id
                   AND line.kind = 'production_line'
                   AND line.status = 'active'
                   AND machine.kind = 'machine'
                   AND machine.status = 'active'
                   AND station.kind = 'station'
                   AND station.status = 'active'
                   AND station.parent_id = line.id
                   AND line.factory_id = NEW.factory_id
                   AND machine.factory_id = NEW.factory_id
                   AND station.factory_id = NEW.factory_id
                   AND line.organization_id = NEW.organization_id
                   AND machine.organization_id = NEW.organization_id
                   AND station.organization_id = NEW.organization_id
            ) THEN RAISE(ABORT, 'PRODUCTION_MEASUREMENT_ASSET_SCOPE_INVALID') END;
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS downtime_events_source_guard
        BEFORE INSERT ON downtime_events
        BEGIN
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM import_batches AS b
                JOIN factories AS f
                  ON f.id = b.factory_id AND f.organization_id = b.organization_id
                WHERE b.id = NEW.import_batch_id
                  AND b.factory_id = NEW.factory_id
                  AND b.organization_id = NEW.organization_id
                  AND b.source_kind = NEW.source_kind
                  AND b.batch_type = 'synthetic_generation'
                  AND b.status = 'queued'
                  AND f.is_demo = 1
            ) THEN RAISE(ABORT, 'MEASUREMENT_BATCH_NOT_OPEN_OR_SOURCE_MISMATCH') END;
            SELECT CASE WHEN EXISTS (
                SELECT 1 FROM production_records AS p
                 WHERE p.organization_id = NEW.organization_id
                   AND p.factory_id = NEW.factory_id
                   AND p.source_kind <> NEW.source_kind
            ) OR EXISTS (
                SELECT 1 FROM downtime_events AS d
                 WHERE d.organization_id = NEW.organization_id
                   AND d.factory_id = NEW.factory_id
                   AND d.source_kind <> NEW.source_kind
            ) THEN RAISE(ABORT, 'FACTORY_SOURCE_MIXING_FORBIDDEN') END;
            SELECT CASE WHEN NOT EXISTS (
                SELECT 1 FROM assets
                 WHERE id = NEW.machine_asset_id
                   AND factory_id = NEW.factory_id
                   AND organization_id = NEW.organization_id
                   AND kind = 'machine'
                   AND status = 'active'
            ) THEN RAISE(ABORT, 'DOWNTIME_MEASUREMENT_MACHINE_INVALID') END;
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS factories_demo_mode_guard
        BEFORE UPDATE OF is_demo ON factories
        WHEN NEW.is_demo IS NOT OLD.is_demo
          AND (
            EXISTS (
                SELECT 1 FROM import_batches
                 WHERE organization_id = OLD.organization_id AND factory_id = OLD.id
            ) OR EXISTS (
                SELECT 1 FROM production_records
                 WHERE organization_id = OLD.organization_id AND factory_id = OLD.id
            ) OR EXISTS (
                SELECT 1 FROM downtime_events
                 WHERE organization_id = OLD.organization_id AND factory_id = OLD.id
            )
          )
        BEGIN
            SELECT RAISE(ABORT, 'FACTORY_DEMO_MODE_IMMUTABLE_AFTER_BATCH_OR_MEASUREMENTS');
        END
    """))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0012 requires a live database connection.")

    bind = op.get_bind()
    for table in _TABLES:
        _create_or_verify(bind, table)

    if bind.dialect.name == "postgresql":
        _install_postgresql_guards()
        for table_name in ("import_batches", "production_records", "downtime_events"):
            op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM PUBLIC"))
            op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM app_runtime"))
            op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM app_backup"))
            op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM app_maintenance"))
        op.execute(sa.text(
            "GRANT SELECT, INSERT ON TABLE public.import_batches TO app_runtime"
        ))
        op.execute(sa.text(
            "GRANT UPDATE (status, configuration_digest, production_record_count, "
            "measurement_gap_count, downtime_event_count, last_error_code, completed_at) "
            "ON TABLE public.import_batches TO app_runtime"
        ))
        op.execute(sa.text(
            "GRANT SELECT, INSERT ON TABLE public.production_records, public.downtime_events TO app_runtime"
        ))
        op.execute(sa.text(
            "GRANT SELECT ON TABLE public.import_batches, public.production_records, "
            "public.downtime_events TO app_backup"
        ))
    elif bind.dialect.name == "sqlite":
        _install_sqlite_guards()
    else:
        raise RuntimeError(f"Unsupported database dialect for measurement provenance: {bind.dialect.name}")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0012 is intentionally forward-only: deleting provenance batches or "
        "production measurements would discard source lineage and audit evidence."
    )
