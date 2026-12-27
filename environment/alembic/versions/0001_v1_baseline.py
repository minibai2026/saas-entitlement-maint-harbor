# SPDX-License-Identifier: MIT
"""V1 baseline schema for multi-tenant SaaS entitlements, billing, and audit chain.

Revision ID: 0001_v1_baseline
Revises:
Create Date: 2026-06-15 00:00:00+00:00
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_v1_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("plan_id", sa.String(32), primary_key=True),
        sa.Column("monthly_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("included_seats", sa.Integer(), nullable=False),
        sa.Column("seat_price", sa.Numeric(12, 2), nullable=False),
    )
    op.create_table(
        "plan_features",
        sa.Column("plan_id", sa.String(32), sa.ForeignKey("plans.plan_id"), primary_key=True),
        sa.Column("feature", sa.String(64), primary_key=True),
        sa.Column("allowed", sa.Boolean(), nullable=False),
        sa.Column("default_limit", sa.Integer(), nullable=False),
    )
    op.create_table(
        "organizations",
        sa.Column("org_id", sa.String(32), primary_key=True),
        sa.Column("org_name", sa.String(128), nullable=False),
        sa.Column("plan_id", sa.String(32), sa.ForeignKey("plans.plan_id"), nullable=False),
        sa.Column("timezone", sa.String(64), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("contact_name", sa.String(128), nullable=False),
        sa.Column("contact_email", sa.String(160), nullable=False),
        sa.Column("billing_address", sa.String(256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "workspaces",
        sa.Column("workspace_id", sa.String(32), primary_key=True),
        sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
        sa.Column("workspace_name", sa.String(128), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_workspaces_org_id", "workspaces", ["org_id"])
    op.create_table(
        "principals",
        sa.Column("principal_id", sa.String(32), primary_key=True),
        sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
        sa.Column(
            "workspace_id", sa.String(32), sa.ForeignKey("workspaces.workspace_id"), nullable=False
        ),
        sa.Column("display_name", sa.String(128), nullable=False),
        sa.Column("email", sa.String(160), nullable=False),
        sa.Column("legacy_role", sa.String(32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_principals_org_ws", "principals", ["org_id", "workspace_id"])
    op.create_table(
        "subscriptions",
        sa.Column("subscription_id", sa.String(32), primary_key=True),
        sa.Column(
            "org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False
        ),
        sa.Column("plan_id", sa.String(32), sa.ForeignKey("plans.plan_id"), nullable=False),
        sa.Column("seats", sa.Integer(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="active"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", name="uq_subscriptions_org_id"),
    )
    op.create_table(
        "usage_events",
        sa.Column("event_id", sa.String(32), primary_key=True),
        sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
        sa.Column(
            "workspace_id", sa.String(32), sa.ForeignKey("workspaces.workspace_id"), nullable=False
        ),
        sa.Column("feature", sa.String(64), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_usage_events_org_ts", "usage_events", ["org_id", "recorded_at"])
    op.create_table(
        "invoices",
        sa.Column("invoice_id", sa.String(32), primary_key=True),
        sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("subtotal_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column(
            "proration_delta_usd", sa.Numeric(12, 2), nullable=False, server_default="0.00"
        ),
        sa.Column("total_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_invoices_org_period", "invoices", ["org_id", "period_start"])
    op.create_table(
        "audit_log",
        sa.Column("seq", sa.BigInteger(), primary_key=True, autoincrement=True),
        sa.Column("decision_id", sa.String(64), nullable=False, unique=True),
        sa.Column("org_id", sa.String(32), nullable=False),
        sa.Column("workspace_id", sa.String(32), nullable=True),
        sa.Column("principal_id", sa.String(32), nullable=True),
        sa.Column("event_type", sa.String(32), nullable=False),
        sa.Column("decision_allowed", sa.Boolean(), nullable=True),
        sa.Column("reason", sa.String(64), nullable=False),
        sa.Column("payload_digest", sa.String(64), nullable=False),
        sa.Column("pii_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("pii_nonce", sa.LargeBinary(), nullable=True),
        sa.Column("prev_hash", sa.String(64), nullable=False),
        sa.Column("entry_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("audit_log")
    op.drop_index("ix_invoices_org_period", table_name="invoices")
    op.drop_table("invoices")
    op.drop_index("ix_usage_events_org_ts", table_name="usage_events")
    op.drop_table("usage_events")
    op.drop_table("subscriptions")
    op.drop_index("ix_principals_org_ws", table_name="principals")
    op.drop_table("principals")
    op.drop_index("ix_workspaces_org_id", table_name="workspaces")
    op.drop_table("workspaces")
    op.drop_table("organizations")
    op.drop_table("plan_features")
    op.drop_table("plans")
