# SPDX-License-Identifier: MIT
"""SQLAlchemy Core table definitions for baseline V1 and evolved maintenance waves."""

from __future__ import annotations

import sqlalchemy as sa

metadata = sa.MetaData()

plans = sa.Table(
    "plans",
    metadata,
    sa.Column("plan_id", sa.String(32), primary_key=True),
    sa.Column("monthly_price", sa.Numeric(12, 2), nullable=False),
    sa.Column("included_seats", sa.Integer(), nullable=False),
    sa.Column("seat_price", sa.Numeric(12, 2), nullable=False),
)

plan_features = sa.Table(
    "plan_features",
    metadata,
    sa.Column("plan_id", sa.String(32), sa.ForeignKey("plans.plan_id"), primary_key=True),
    sa.Column("feature", sa.String(64), primary_key=True),
    sa.Column("allowed", sa.Boolean(), nullable=False),
    sa.Column("default_limit", sa.Integer(), nullable=False),
)

organizations = sa.Table(
    "organizations",
    metadata,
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

workspaces = sa.Table(
    "workspaces",
    metadata,
    sa.Column("workspace_id", sa.String(32), primary_key=True),
    sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
    sa.Column("workspace_name", sa.String(128), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

principals = sa.Table(
    "principals",
    metadata,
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

subscriptions = sa.Table(
    "subscriptions",
    metadata,
    sa.Column("subscription_id", sa.String(32), primary_key=True),
    sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
    sa.Column("plan_id", sa.String(32), sa.ForeignKey("plans.plan_id"), nullable=False),
    sa.Column("seats", sa.Integer(), nullable=False),
    sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
    sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
    sa.Column("status", sa.String(32), nullable=False, server_default="active"),
    sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
)

usage_events = sa.Table(
    "usage_events",
    metadata,
    sa.Column("event_id", sa.String(32), primary_key=True),
    sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
    sa.Column(
        "workspace_id", sa.String(32), sa.ForeignKey("workspaces.workspace_id"), nullable=False
    ),
    sa.Column("feature", sa.String(64), nullable=False),
    sa.Column("units", sa.Integer(), nullable=False),
    sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
)

invoices = sa.Table(
    "invoices",
    metadata,
    sa.Column("invoice_id", sa.String(32), primary_key=True),
    sa.Column("org_id", sa.String(32), sa.ForeignKey("organizations.org_id"), nullable=False),
    sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
    sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
    sa.Column("subtotal_usd", sa.Numeric(12, 2), nullable=False),
    sa.Column("proration_delta_usd", sa.Numeric(12, 2), nullable=False, server_default="0.00"),
    sa.Column("total_usd", sa.Numeric(12, 2), nullable=False),
    sa.Column("status", sa.String(32), nullable=False),
    sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
)

audit_log = sa.Table(
    "audit_log",
    metadata,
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
