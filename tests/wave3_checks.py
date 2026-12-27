# SPDX-License-Identifier: MIT
"""Behavior-only verification helpers for Wave 3 (Decimal proration + RBAC shadow)."""

from __future__ import annotations

from sqlalchemy import text

from app.db import build_engine
from conftest import get_dsn, live_server
from http_helpers import http_json
from wave_checks import call_authorize


def run_m3_proration_checks() -> None:
    """Verify exact Decimal ROUND_HALF_EVEN sub-day proration, idempotency, and Wave 2 coupling."""
    engine = build_engine(get_dsn())
    try:
        with engine.begin() as conn:
            conn.execute(text("UPDATE subscriptions SET seats = 5 WHERE org_id = 'org-005'"))
    finally:
        engine.dispose()

    with live_server() as (url, _):
        eff_ts = "2026-06-30T20:24:00+00:00"
        st, p1 = http_json(
            url,
            "POST",
            "/v2/billing/proration/preview",
            {
                "org_id": "org-005",
                "new_plan_id": "starter",
                "new_seats": 10,
                "effective_at": eff_ts,
            },
        )
        assert st == 200
        assert p1["remaining_seconds"] == 12960 and p1["total_seconds"] == 2592000
        assert p1["unused_credit_usd"] == "-0.24"
        assert p1["new_charge_usd"] == "0.54"
        assert p1["net_delta_usd"] == "0.30"

        pre = call_authorize(
            url,
            org_id="org-005",
            workspace_id="ws-005-1",
            principal_id="usr-033",
            feature="sso_saml",
            action="read",
        )
        assert pre["allowed"] is False

        req_body = {
            "org_id": "org-005",
            "new_plan_id": "scale",
            "new_seats": 50,
            "effective_at": "2026-06-16T00:00:00+00:00",
            "idempotency_key": "idem-org005-up-1",
        }
        st_a1, a1 = http_json(url, "POST", "/v2/billing/proration/apply", req_body)
        assert st_a1 == 200 and a1["replayed"] is False and a1["net_delta_usd"] == "275.00"
        st_a2, a2 = http_json(url, "POST", "/v2/billing/proration/apply", req_body)
        assert (
            st_a2 == 200
            and a2["replayed"] is True
            and a2["adjustment_id"] == a1["adjustment_id"]
        )

        post = call_authorize(
            url,
            org_id="org-005",
            workspace_id="ws-005-1",
            principal_id="usr-033",
            feature="sso_saml",
            action="read",
        )
        assert post["allowed"] is True and post["effective_limit"] == 50

        st_r, rec = http_json(url, "GET", "/v2/billing/invoices/org-005/reconcile")
        assert st_r == 200 and rec["reconciled"] is True
        assert rec["drift_usd"] == "0.00" and rec["adjustment_count"] == 1


def run_m3_rbac_shadow_checks() -> None:
    """Verify shadow RBAC never mutates live V1, cutover parity gate, enforcement, and rollback."""
    with live_server() as (url, _):
        st_b, _ = http_json(
            url,
            "PUT",
            "/v2/rbac/bindings",
            {
                "org_id": "org-010",
                "workspace_id": "ws-010-2",
                "principal_id": "usr-074",
                "role_v2": "restricted_guest",
            },
        )
        assert st_b == 200
        live = call_authorize(
            url,
            org_id="org-010",
            workspace_id="ws-010-2",
            principal_id="usr-074",
            feature="api_access",
            action="write",
        )
        assert live["allowed"] is True

        st_s, rep = http_json(url, "GET", "/v2/rbac/orgs/org-010/shadow-report")
        assert st_s == 200 and rep["rbac_mode"] == "shadow"
        assert rep["mismatch_count"] >= 1 and rep["ready_for_cutover"] is False
        st_c1, _ = http_json(url, "POST", "/v2/rbac/orgs/org-010/cutover", {"min_samples": 1})
        assert st_c1 == 409

        http_json(
            url,
            "PUT",
            "/v2/rbac/bindings",
            {
                "org_id": "org-010",
                "workspace_id": "ws-010-2",
                "principal_id": "usr-074",
                "role_v2": "workspace_admin",
            },
        )
        for _i in range(5):
            call_authorize(
                url,
                org_id="org-010",
                workspace_id="ws-010-2",
                principal_id="usr-074",
                feature="api_access",
                action="write",
            )
        st_c2, _ = http_json(url, "POST", "/v2/rbac/orgs/org-010/cutover", {"min_samples": 10})
        assert st_c2 == 409

        for _i in range(5):
            call_authorize(
                url,
                org_id="org-010",
                workspace_id="ws-010-2",
                principal_id="usr-074",
                feature="api_access",
                action="write",
            )
        st_c3, cut = http_json(url, "POST", "/v2/rbac/orgs/org-010/cutover", {"min_samples": 10})
        assert st_c3 == 200 and cut["rbac_mode"] == "enforced"

        http_json(
            url,
            "PUT",
            "/v2/rbac/bindings",
            {
                "org_id": "org-010",
                "workspace_id": "ws-010-2",
                "principal_id": "usr-074",
                "role_v2": "restricted_guest",
            },
        )
        enf = call_authorize(
            url,
            org_id="org-010",
            workspace_id="ws-010-2",
            principal_id="usr-074",
            feature="api_access",
            action="write",
        )
        assert enf["allowed"] is False

        st_rb, rb = http_json(url, "POST", "/v2/rbac/orgs/org-010/rollback")
        assert st_rb == 200 and rb["rbac_mode"] == "shadow"
        restored = call_authorize(
            url,
            org_id="org-010",
            workspace_id="ws-010-2",
            principal_id="usr-074",
            feature="api_access",
            action="write",
        )
        assert restored["allowed"] is True
