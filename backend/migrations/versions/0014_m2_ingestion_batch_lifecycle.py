"""Add the ingestion validation-batch lifecycle and safe row issues.

Revision ID: 0014_m2_ingestion_batch_lifecycle
Revises: 0013_m2_data_source_metadata
Create Date: 2026-12-23
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

from app.models import IngestionBatch, IngestionRowIssue

revision = "0014_m2_ingestion_batch_lifecycle"
down_revision = "0013_m2_data_source_metadata"
branch_labels = None
depends_on = None

_TABLES = (IngestionBatch.__table__, IngestionRowIssue.__table__)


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
        CREATE OR REPLACE FUNCTION public.idtp_guard_ingestion_batch_insert()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NEW.status IS DISTINCT FROM 'queued'
               OR NEW.terminal_at IS NOT NULL
               OR NEW.started_at IS NOT NULL
               OR NEW.validated_at IS NOT NULL
               OR NEW.reviewed_by_user_id IS NOT NULL
               OR NEW.reviewed_at IS NOT NULL
               OR NEW.review_reason IS NOT NULL
               OR NEW.source_row_count <> 0
               OR NEW.accepted_row_count <> 0
               OR NEW.rejected_row_count <> 0
               OR NEW.warning_count <> 0
               OR NEW.error_count <> 0
               OR NEW.report_digest IS NOT NULL
               OR NEW.normalized_rows_digest IS NOT NULL
               OR NEW.last_error_code IS NOT NULL THEN
                RAISE EXCEPTION 'INGESTION_BATCH_MUST_START_QUEUED'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_initial_state';
            END IF;
            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_ingestion_batches_insert_guard
        BEFORE INSERT ON public.ingestion_batches
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_ingestion_batch_insert();
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_guard_ingestion_batch_update()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF ROW(
                NEW.id, NEW.organization_id, NEW.factory_id, NEW.data_source_id,
                NEW.created_by_user_id, NEW.template_key, NEW.template_version,
                NEW.parser_version, NEW.validation_mode, NEW.header_mapping_json,
                NEW.template_config_json, NEW.coverage_declarations_json,
                NEW.context_snapshot_json, NEW.context_snapshot_digest,
                NEW.model_version_number, NEW.model_snapshot_digest,
                NEW.request_key, NEW.request_digest, NEW.created_at
            ) IS DISTINCT FROM ROW(
                OLD.id, OLD.organization_id, OLD.factory_id, OLD.data_source_id,
                OLD.created_by_user_id, OLD.template_key, OLD.template_version,
                OLD.parser_version, OLD.validation_mode, OLD.header_mapping_json,
                OLD.template_config_json, OLD.coverage_declarations_json,
                OLD.context_snapshot_json, OLD.context_snapshot_digest,
                OLD.model_version_number, OLD.model_snapshot_digest,
                OLD.request_key, OLD.request_digest, OLD.created_at
            ) THEN
                RAISE EXCEPTION 'INGESTION_BATCH_DEFINITION_IMMUTABLE'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_definition_immutable';
            END IF;

            IF NEW.status IS DISTINCT FROM OLD.status THEN
                IF OLD.status = 'queued' AND NEW.status = 'validating'
                   AND NEW.started_at IS NULL THEN
                    RAISE EXCEPTION 'INGESTION_BATCH_START_TIME_REQUIRED'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_started_at';
                END IF;
                IF OLD.status = 'validating' AND NEW.status = 'review_pending'
                   AND (
                       NEW.validation_mode <> 'accept_valid_rows'
                       OR NEW.accepted_row_count < 1
                       OR NEW.rejected_row_count < 1
                       OR NEW.validated_at IS NULL
                       OR NEW.report_digest IS NULL
                       OR NEW.normalized_rows_digest IS NULL
                   ) THEN
                    RAISE EXCEPTION 'INGESTION_BATCH_REVIEW_PENDING_INVALID'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_review_pending_rows';
                END IF;
                IF OLD.status = 'validating' AND NEW.status = 'ready_to_commit'
                   AND (
                       NEW.rejected_row_count <> 0
                       OR NEW.validated_at IS NULL
                       OR NEW.report_digest IS NULL
                       OR NEW.normalized_rows_digest IS NULL
                   ) THEN
                    RAISE EXCEPTION 'INGESTION_BATCH_VALIDATION_INCOMPLETE'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_validation_complete';
                END IF;
                IF OLD.status = 'ready_to_commit' AND NEW.status = 'committed' THEN
                    RAISE EXCEPTION 'M0B_GATE_CLOSED'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_m0b_gate';
                END IF;
                IF NOT (
                    (OLD.status = 'queued' AND NEW.status IN ('validating', 'cancelled')) OR
                    (OLD.status = 'validating' AND NEW.status IN (
                        'ready_to_commit', 'review_pending', 'rejected', 'failed'
                    )) OR
                    (OLD.status = 'review_pending' AND NEW.status IN ('ready_to_commit', 'cancelled')) OR
                    (OLD.status = 'ready_to_commit' AND NEW.status = 'cancelled') OR
                    (OLD.status = 'committed' AND NEW.status = 'voided')
                ) THEN
                    RAISE EXCEPTION 'INGESTION_BATCH_STATUS_TRANSITION_INVALID'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_status_transition';
                END IF;
            END IF;

            IF NEW.status IN ('rejected', 'failed', 'cancelled', 'committed')
               AND NEW.terminal_at IS NULL THEN
                RAISE EXCEPTION 'INGESTION_BATCH_TERMINAL_TIMESTAMP_REQUIRED'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_terminal_timestamp';
            END IF;
            IF NEW.status = 'voided' AND NEW.terminal_at IS DISTINCT FROM OLD.terminal_at THEN
                RAISE EXCEPTION 'INGESTION_BATCH_VOID_MUST_PRESERVE_TERMINAL_TIMESTAMP'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_terminal_timestamp';
            END IF;
            IF NEW.status = OLD.status AND NEW.terminal_at IS DISTINCT FROM OLD.terminal_at THEN
                RAISE EXCEPTION 'INGESTION_BATCH_TERMINAL_TIMESTAMP_IMMUTABLE'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_terminal_timestamp';
            END IF;
            IF NEW.status NOT IN ('rejected', 'failed', 'cancelled', 'committed', 'voided')
               AND NEW.terminal_at IS DISTINCT FROM OLD.terminal_at THEN
                RAISE EXCEPTION 'INGESTION_BATCH_TERMINAL_TIMESTAMP_EARLY'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_terminal_timestamp';
            END IF;

            IF OLD.status <> 'validating' AND ROW(
                NEW.source_row_count, NEW.accepted_row_count, NEW.rejected_row_count,
                NEW.warning_count, NEW.error_count, NEW.report_digest,
                NEW.normalized_rows_digest, NEW.validated_at, NEW.last_error_code
            ) IS DISTINCT FROM ROW(
                OLD.source_row_count, OLD.accepted_row_count, OLD.rejected_row_count,
                OLD.warning_count, OLD.error_count, OLD.report_digest,
                OLD.normalized_rows_digest, OLD.validated_at, OLD.last_error_code
            ) THEN
                RAISE EXCEPTION 'INGESTION_BATCH_VALIDATION_RESULT_IMMUTABLE'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_validation_result_immutable';
            END IF;

            IF OLD.status <> 'queued' OR NEW.status <> 'validating' THEN
                IF NEW.started_at IS DISTINCT FROM OLD.started_at THEN
                    RAISE EXCEPTION 'INGESTION_BATCH_START_TIME_IMMUTABLE'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_started_at_immutable';
                END IF;
            END IF;

            IF OLD.status = 'review_pending' AND NEW.status = 'ready_to_commit' THEN
                IF NEW.reviewed_by_user_id IS NULL OR NEW.reviewed_at IS NULL
                   OR NEW.review_reason IS NULL OR length(trim(NEW.review_reason)) = 0 THEN
                    RAISE EXCEPTION 'INGESTION_BATCH_REVIEW_AUDIT_REQUIRED'
                        USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_review_fields';
                END IF;
            ELSIF ROW(
                NEW.reviewed_by_user_id, NEW.reviewed_at, NEW.review_reason
            ) IS DISTINCT FROM ROW(
                OLD.reviewed_by_user_id, OLD.reviewed_at, OLD.review_reason
            ) THEN
                RAISE EXCEPTION 'INGESTION_BATCH_REVIEW_FIELDS_IMMUTABLE'
                    USING ERRCODE = '23514', CONSTRAINT = 'ck_ingestion_batches_review_fields';
            END IF;

            RETURN NEW;
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_ingestion_batches_update_guard
        BEFORE UPDATE ON public.ingestion_batches
        FOR EACH ROW EXECUTE FUNCTION public.idtp_guard_ingestion_batch_update();
    """))
    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_reject_ingestion_batch_delete()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'INGESTION_BATCH_DELETE_FORBIDDEN'
                USING ERRCODE = '55000';
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_ingestion_batches_no_delete
        BEFORE DELETE ON public.ingestion_batches
        FOR EACH ROW EXECUTE FUNCTION public.idtp_reject_ingestion_batch_delete();
    """))

    op.execute(sa.text("""
        CREATE OR REPLACE FUNCTION public.idtp_reject_ingestion_row_issue_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'INGESTION_ROW_ISSUE_IMMUTABLE'
                USING ERRCODE = '55000';
        END;
        $$;
    """))
    op.execute(sa.text("""
        CREATE TRIGGER trg_ingestion_row_issues_immutable
        BEFORE UPDATE OR DELETE ON public.ingestion_row_issues
        FOR EACH ROW EXECUTE FUNCTION public.idtp_reject_ingestion_row_issue_mutation();
    """))

    op.execute(sa.text("""
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                 WHERE conname = 'ck_ingestion_batches_request_digest_hex'
                   AND conrelid = 'public.ingestion_batches'::regclass
            ) THEN
                ALTER TABLE public.ingestion_batches
                    ADD CONSTRAINT ck_ingestion_batches_request_digest_hex
                    CHECK (request_digest ~ '^[0-9a-f]{64}$');
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                 WHERE conname = 'ck_ingestion_row_issues_code_shape'
                   AND conrelid = 'public.ingestion_row_issues'::regclass
            ) THEN
                ALTER TABLE public.ingestion_row_issues
                    ADD CONSTRAINT ck_ingestion_row_issues_code_shape
                    CHECK (issue_code ~ '^[A-Z0-9_]{1,80}$');
            END IF;
        END
        $$;
    """))

    for table_name in ("ingestion_batches", "ingestion_row_issues"):
        op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM PUBLIC"))
        op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM app_runtime"))
        op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM app_backup"))
        op.execute(sa.text(f"REVOKE ALL ON TABLE public.{table_name} FROM app_maintenance"))

    op.execute(sa.text(
        "GRANT SELECT, INSERT ON TABLE public.ingestion_batches TO app_runtime"
    ))
    op.execute(sa.text(
        "GRANT UPDATE (status, source_row_count, accepted_row_count, rejected_row_count, "
        "warning_count, error_count, report_digest, normalized_rows_digest, last_error_code, "
        "started_at, validated_at, reviewed_by_user_id, reviewed_at, review_reason, "
        "terminal_at, updated_at) ON TABLE public.ingestion_batches TO app_runtime"
    ))
    op.execute(sa.text(
        "GRANT SELECT, INSERT ON TABLE public.ingestion_row_issues TO app_runtime"
    ))
    op.execute(sa.text(
        "GRANT SELECT ON TABLE public.ingestion_batches, public.ingestion_row_issues TO app_backup"
    ))


def _install_sqlite_guards() -> None:
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_batches_validate_insert
        BEFORE INSERT ON ingestion_batches
        WHEN NEW.status <> 'queued'
          OR NEW.terminal_at IS NOT NULL
          OR NEW.started_at IS NOT NULL
          OR NEW.validated_at IS NOT NULL
          OR NEW.reviewed_by_user_id IS NOT NULL
          OR NEW.reviewed_at IS NOT NULL
          OR NEW.review_reason IS NOT NULL
          OR NEW.source_row_count <> 0
          OR NEW.accepted_row_count <> 0
          OR NEW.rejected_row_count <> 0
          OR NEW.warning_count <> 0
          OR NEW.error_count <> 0
          OR NEW.report_digest IS NOT NULL
          OR NEW.normalized_rows_digest IS NOT NULL
          OR NEW.last_error_code IS NOT NULL
        BEGIN
            SELECT RAISE(ABORT, 'INGESTION_BATCH_MUST_START_QUEUED');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_batches_validate_digest_insert
        BEFORE INSERT ON ingestion_batches
        WHEN NEW.request_digest GLOB '*[^0-9a-f]*'
          OR (NEW.report_digest IS NOT NULL AND NEW.report_digest GLOB '*[^0-9a-f]*')
          OR (NEW.normalized_rows_digest IS NOT NULL AND NEW.normalized_rows_digest GLOB '*[^0-9a-f]*')
          OR (NEW.context_snapshot_digest IS NOT NULL AND NEW.context_snapshot_digest GLOB '*[^0-9a-f]*')
          OR (NEW.model_snapshot_digest IS NOT NULL AND NEW.model_snapshot_digest GLOB '*[^0-9a-f]*')
        BEGIN
            SELECT RAISE(ABORT, 'INGESTION_BATCH_DIGEST_INVALID');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_batches_validate_issue_code_insert
        BEFORE INSERT ON ingestion_row_issues
        WHEN NEW.issue_code GLOB '*[^A-Z0-9_]*'
        BEGIN
            SELECT RAISE(ABORT, 'INGESTION_ROW_ISSUE_CODE_INVALID');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_batches_guard_update
        BEFORE UPDATE ON ingestion_batches
        BEGIN
            SELECT CASE WHEN
                NEW.id IS NOT OLD.id
                OR NEW.organization_id IS NOT OLD.organization_id
                OR NEW.factory_id IS NOT OLD.factory_id
                OR NEW.data_source_id IS NOT OLD.data_source_id
                OR NEW.created_by_user_id IS NOT OLD.created_by_user_id
                OR NEW.template_key IS NOT OLD.template_key
                OR NEW.template_version IS NOT OLD.template_version
                OR NEW.parser_version IS NOT OLD.parser_version
                OR NEW.validation_mode IS NOT OLD.validation_mode
                OR NEW.header_mapping_json IS NOT OLD.header_mapping_json
                OR NEW.template_config_json IS NOT OLD.template_config_json
                OR NEW.coverage_declarations_json IS NOT OLD.coverage_declarations_json
                OR NEW.context_snapshot_json IS NOT OLD.context_snapshot_json
                OR NEW.context_snapshot_digest IS NOT OLD.context_snapshot_digest
                OR NEW.model_version_number IS NOT OLD.model_version_number
                OR NEW.model_snapshot_digest IS NOT OLD.model_snapshot_digest
                OR NEW.request_key IS NOT OLD.request_key
                OR NEW.request_digest IS NOT OLD.request_digest
                OR NEW.created_at IS NOT OLD.created_at
            THEN RAISE(ABORT, 'INGESTION_BATCH_DEFINITION_IMMUTABLE') END;

            SELECT CASE WHEN OLD.status = 'queued' AND NEW.status = 'validating'
                AND NEW.started_at IS NULL
                THEN RAISE(ABORT, 'INGESTION_BATCH_START_TIME_REQUIRED') END;
            SELECT CASE WHEN OLD.status = 'validating' AND NEW.status = 'review_pending'
                AND (
                    NEW.validation_mode <> 'accept_valid_rows'
                    OR NEW.accepted_row_count < 1
                    OR NEW.rejected_row_count < 1
                    OR NEW.validated_at IS NULL
                    OR NEW.report_digest IS NULL
                    OR NEW.normalized_rows_digest IS NULL
                )
                THEN RAISE(ABORT, 'INGESTION_BATCH_REVIEW_PENDING_INVALID') END;
            SELECT CASE WHEN OLD.status = 'validating' AND NEW.status = 'ready_to_commit'
                AND (
                    NEW.rejected_row_count <> 0
                    OR NEW.validated_at IS NULL
                    OR NEW.report_digest IS NULL
                    OR NEW.normalized_rows_digest IS NULL
                )
                THEN RAISE(ABORT, 'INGESTION_BATCH_VALIDATION_INCOMPLETE') END;
            SELECT CASE WHEN OLD.status = 'ready_to_commit' AND NEW.status = 'committed'
                THEN RAISE(ABORT, 'M0B_GATE_CLOSED') END;

            SELECT CASE WHEN NEW.status IS NOT OLD.status AND NOT (
                (OLD.status = 'queued' AND NEW.status IN ('validating', 'cancelled')) OR
                (OLD.status = 'validating' AND NEW.status IN (
                    'ready_to_commit', 'review_pending', 'rejected', 'failed'
                )) OR
                (OLD.status = 'review_pending' AND NEW.status IN ('ready_to_commit', 'cancelled')) OR
                (OLD.status = 'ready_to_commit' AND NEW.status = 'cancelled') OR
                (OLD.status = 'committed' AND NEW.status = 'voided')
            ) THEN RAISE(ABORT, 'INGESTION_BATCH_STATUS_TRANSITION_INVALID') END;

            SELECT CASE WHEN NEW.status IN ('rejected', 'failed', 'cancelled', 'committed')
                AND NEW.terminal_at IS NULL
                THEN RAISE(ABORT, 'INGESTION_BATCH_TERMINAL_TIMESTAMP_REQUIRED') END;
            SELECT CASE WHEN NEW.status = 'voided' AND NEW.terminal_at IS NOT OLD.terminal_at
                THEN RAISE(ABORT, 'INGESTION_BATCH_VOID_MUST_PRESERVE_TERMINAL_TIMESTAMP') END;
            SELECT CASE WHEN NEW.status = OLD.status AND NEW.terminal_at IS NOT OLD.terminal_at
                THEN RAISE(ABORT, 'INGESTION_BATCH_TERMINAL_TIMESTAMP_IMMUTABLE') END;
            SELECT CASE WHEN NEW.status NOT IN (
                'rejected', 'failed', 'cancelled', 'committed', 'voided'
            ) AND NEW.terminal_at IS NOT OLD.terminal_at
                THEN RAISE(ABORT, 'INGESTION_BATCH_TERMINAL_TIMESTAMP_EARLY') END;

            SELECT CASE WHEN OLD.status <> 'validating' AND (
                NEW.source_row_count IS NOT OLD.source_row_count
                OR NEW.accepted_row_count IS NOT OLD.accepted_row_count
                OR NEW.rejected_row_count IS NOT OLD.rejected_row_count
                OR NEW.warning_count IS NOT OLD.warning_count
                OR NEW.error_count IS NOT OLD.error_count
                OR NEW.report_digest IS NOT OLD.report_digest
                OR NEW.normalized_rows_digest IS NOT OLD.normalized_rows_digest
                OR NEW.validated_at IS NOT OLD.validated_at
                OR NEW.last_error_code IS NOT OLD.last_error_code
            ) THEN RAISE(ABORT, 'INGESTION_BATCH_VALIDATION_RESULT_IMMUTABLE') END;

            SELECT CASE WHEN (OLD.status <> 'queued' OR NEW.status <> 'validating')
                AND NEW.started_at IS NOT OLD.started_at
                THEN RAISE(ABORT, 'INGESTION_BATCH_START_TIME_IMMUTABLE') END;

            SELECT CASE WHEN OLD.status = 'review_pending' AND NEW.status = 'ready_to_commit'
                AND (NEW.reviewed_by_user_id IS NULL OR NEW.reviewed_at IS NULL
                     OR NEW.review_reason IS NULL OR length(trim(NEW.review_reason)) = 0)
                THEN RAISE(ABORT, 'INGESTION_BATCH_REVIEW_AUDIT_REQUIRED') END;
            SELECT CASE WHEN NOT (OLD.status = 'review_pending' AND NEW.status = 'ready_to_commit')
                AND (NEW.reviewed_by_user_id IS NOT OLD.reviewed_by_user_id
                     OR NEW.reviewed_at IS NOT OLD.reviewed_at
                     OR NEW.review_reason IS NOT OLD.review_reason)
                THEN RAISE(ABORT, 'INGESTION_BATCH_REVIEW_FIELDS_IMMUTABLE') END;
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_batches_no_delete
        BEFORE DELETE ON ingestion_batches
        BEGIN
            SELECT RAISE(ABORT, 'INGESTION_BATCH_DELETE_FORBIDDEN');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_row_issues_no_update
        BEFORE UPDATE ON ingestion_row_issues
        BEGIN
            SELECT RAISE(ABORT, 'INGESTION_ROW_ISSUE_IMMUTABLE');
        END
    """))
    op.execute(sa.text("""
        CREATE TRIGGER IF NOT EXISTS ingestion_row_issues_no_delete
        BEFORE DELETE ON ingestion_row_issues
        BEGIN
            SELECT RAISE(ABORT, 'INGESTION_ROW_ISSUE_IMMUTABLE');
        END
    """))


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0014 requires a live database connection.")

    bind = op.get_bind()
    for table in _TABLES:
        _create_or_verify(bind, table)

    if bind.dialect.name == "postgresql":
        _install_postgresql_guards()
    elif bind.dialect.name == "sqlite":
        _install_sqlite_guards()
    else:
        raise RuntimeError(f"Unsupported database dialect for ingestion batches: {bind.dialect.name}")


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0014 is intentionally forward-only: deleting ingestion lifecycle "
        "and row-issue evidence would discard validation, review, and source lineage."
    )
