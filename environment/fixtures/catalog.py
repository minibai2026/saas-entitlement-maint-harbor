# SPDX-License-Identifier: MIT
"""Static plan catalog and constants for deterministic seed=171502 fixtures."""

from __future__ import annotations

from decimal import Decimal

SEED = 171502
TIMEZONES = ("UTC", "America/New_York", "Europe/London", "Asia/Tokyo")
ROLES = ("owner", "admin", "member", "member", "member", "billing_viewer", "auditor", "admin")
FEATURES = (
    "api_access",
    "sso_saml",
    "audit_export",
    "custom_roles",
    "webhook_fanout",
    "dedicated_vault",
)

PLAN_ROWS = [
    {
        "plan_id": "starter",
        "monthly_price": Decimal("49.00"),
        "included_seats": 5,
        "seat_price": Decimal("12.00"),
    },
    {
        "plan_id": "growth",
        "monthly_price": Decimal("199.00"),
        "included_seats": 15,
        "seat_price": Decimal("15.00"),
    },
    {
        "plan_id": "scale",
        "monthly_price": Decimal("599.00"),
        "included_seats": 50,
        "seat_price": Decimal("18.00"),
    },
    {
        "plan_id": "enterprise",
        "monthly_price": Decimal("1499.00"),
        "included_seats": 150,
        "seat_price": Decimal("22.00"),
    },
]

PLAN_FEATURE_ROWS = [
    ("starter", "api_access", True, 1000),
    ("starter", "sso_saml", False, 0),
    ("starter", "audit_export", False, 0),
    ("starter", "custom_roles", False, 0),
    ("starter", "webhook_fanout", True, 5),
    ("starter", "dedicated_vault", False, 0),
    ("growth", "api_access", True, 10000),
    ("growth", "sso_saml", False, 0),
    ("growth", "audit_export", True, 30),
    ("growth", "custom_roles", True, 5),
    ("growth", "webhook_fanout", True, 25),
    ("growth", "dedicated_vault", False, 0),
    ("scale", "api_access", True, 100000),
    ("scale", "sso_saml", True, 50),
    ("scale", "audit_export", True, 365),
    ("scale", "custom_roles", True, 25),
    ("scale", "webhook_fanout", True, 100),
    ("scale", "dedicated_vault", False, 0),
    ("enterprise", "api_access", True, 1000000),
    ("enterprise", "sso_saml", True, 500),
    ("enterprise", "audit_export", True, 2555),
    ("enterprise", "custom_roles", True, 200),
    ("enterprise", "webhook_fanout", True, 1000),
    ("enterprise", "dedicated_vault", True, 10),
]

DATASET_HASH_QUERIES = (
    "SELECT plan_id, monthly_price::text, included_seats, seat_price::text "
    "FROM plans ORDER BY plan_id",
    "SELECT plan_id, feature, allowed, default_limit "
    "FROM plan_features ORDER BY plan_id, feature",
    "SELECT org_id, org_name, plan_id, timezone, status, contact_name, "
    "contact_email, billing_address, created_at FROM organizations ORDER BY org_id",
    "SELECT workspace_id, org_id, workspace_name, status, created_at "
    "FROM workspaces ORDER BY workspace_id",
    "SELECT principal_id, org_id, workspace_id, display_name, email, legacy_role, "
    "created_at FROM principals ORDER BY principal_id",
    "SELECT subscription_id, org_id, plan_id, seats, period_start, period_end, status "
    "FROM subscriptions ORDER BY subscription_id",
    "SELECT invoice_id, org_id, period_start, period_end, subtotal_usd::text, "
    "proration_delta_usd::text, total_usd::text, status FROM invoices ORDER BY invoice_id",
    "SELECT event_id, org_id, workspace_id, feature, units, recorded_at "
    "FROM usage_events ORDER BY event_id",
)
