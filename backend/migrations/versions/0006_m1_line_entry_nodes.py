"""Add explicit production-line entry-node markers.

Revision ID: 0006_m1_line_entry_nodes
Revises: 0005_m1_factory_model_versions
Create Date: 2026-12-21
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_m1_line_entry_nodes"
down_revision = "0005_m1_factory_model_versions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_context().as_sql:
        raise RuntimeError("Revision 0006 requires a live database connection.")

    op.add_column(
        "assets",
        sa.Column(
            "is_line_entry",
            sa.Boolean(),
            sa.CheckConstraint(
                "is_line_entry = false OR "
                "(kind IN ('station', 'buffer') AND status = 'active')",
                name="ck_assets_line_entry_kind_active",
            ),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    raise RuntimeError(
        "Revision 0006 is intentionally forward-only: dropping entry markers would "
        "discard the production-line topology contract."
    )
