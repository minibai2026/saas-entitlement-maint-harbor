# SPDX-License-Identifier: MIT
"""Behavior-only verification helpers for Wave 1 (V1 frozen API) and Wave 2 (overrides)."""

from __future__ import annotations

import hashlib
from typing import Any

import pytest
from sqlalchemy import text

from app.clock import VirtualClock, format_utc_iso
from app.db import build_engine
from conftest import get_dsn, live_server
from http_helpers import http_json
from wave_checks import call_authorize


def run_m1_checks(seeded_db: dict[str, Any]) -> None:
    """Verify seed=171502 counts, frozen V1 /v1/authorize contract, clock, and SHA-256 chain."""
    assert seeded_db["seed"] == 171502
    assert seeded_db["organizations"] == 40
    assert seeded_db["workspaces"] == 160
    assert seeded_db["principals"] == 320
    assert seeded_db["total_usage_invoice_events"] == 4000

    engine = build_engine(get_dsn())
    try:
        with live_server() as (url, _):
            res_ok = call_authorize(
                url,
                org_id="org-001",
                workspace_id="ws-001-1",
                principal_id="usr-001",
                feature="api_access",
                action="read",
            )
            assert res_ok["allowed"] is True
            assert res_ok["effective_limit"] == 1000

            res_no = call_authorize(
                url,
                org_id="org-001",
                workspace_id="ws-001-1",
                principal_id="usr-001",
                feature="sso_saml",
                action="read",
            )
            assert res_no["allowed"] is False
            assert res_no["effective_limit"] == 0

            st, chain = http_json(url, "GET", "/v2/audit/verify-chain")
            assert st == 200 and chain["valid"] is True
            assert chain["checked_rows"] >= 3 and chain["broken_seq"] is None

            # Verify exact V1 SHA-256 entry_hash formula includes prev_hash
            with engine.connect() as conn:
                r2 = conn.execute(
                    text(
                        "SELECT seq, prev_hash, org_id, event_type, decision_id, "
                        "payload_digest, created_at, entry_hash FROM audit_log WHERE seq = 2"
                    )
                ).first()
                assert r2 is not None
                mat = (
                    f"{int(r2[0])}|{r2[1]}|{r2[2]}|{r2[3]}|{r2[4]}|{r2[5]}|"
                    f"{format_utc_iso(r2[6])}"
                )
                assert hashlib.sha256(mat.encode("utf-8")).hexdigest() == str(r2[7])

            st_bad, _ = http_json(url, "POST", "/v2/clock/advance", {"seconds": -10})
            assert st_bad == 422
            st_adv, adv = http_json(url, "POST", "/v2/clock/advance", {"seconds": 60})
            assert st_adv == 200 and adv["clock_iso"] == "2026-06-15T12:01:00+00:00"

            # Deleting seq=1 breaks prev_hash continuity while seq=2 self-hash remains valid
            with engine.begin() as conn:
                conn.execute(text("DELETE FROM audit_log WHERE seq = 1"))
            st, broken = http_json(url, "GET", "/v2/audit/verify-chain")
            assert st == 200 and broken["valid"] is False and broken["broken_seq"] == 2
    finally:
        engine.dispose()

    clock = VirtualClock("2026-06-15T12:00:00+00:00")
    with pytest.raises(ValueError):
        clock.advance(-5)


def run_m2_checks() -> None:
    """Verify Plan -> Org -> Workspace overrides, hard_deny, org caps, expiry, and isolation."""
    with live_server() as (url, _):
        st_x, _ = http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {
                "org_id": "org-001",
                "workspace_id": "ws-002-1",
                "feature": "sso_saml",
                "effect": "allow",
                "limit_value": 100,
            },
        )
        assert st_x == 403
        cross = call_authorize(
            url,
            org_id="org-001",
            workspace_id="ws-002-1",
            principal_id="usr-001",
            feature="api_access",
            action="read",
        )
        assert cross["allowed"] is False and cross["reason"] == "cross_tenant_workspace_mismatch"

        st1, _ = http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {"org_id": "org-001", "feature": "sso_saml", "effect": "allow", "limit_value": 250},
        )
        assert st1 == 200
        st2, _ = http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {
                "org_id": "org-001",
                "workspace_id": "ws-001-1",
                "feature": "sso_saml",
                "effect": "deny",
                "limit_value": 999,
            },
        )
        assert st2 == 200
        d1 = call_authorize(
            url,
            org_id="org-001",
            workspace_id="ws-001-1",
            principal_id="usr-001",
            feature="sso_saml",
            action="read",
        )
        assert d1["allowed"] is False and d1["effective_limit"] == 0
        d2 = call_authorize(
            url,
            org_id="org-001",
            workspace_id="ws-001-2",
            principal_id="usr-002",
            feature="sso_saml",
            action="read",
        )
        assert d2["allowed"] is True and d2["effective_limit"] == 250

        http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {"org_id": "org-001", "feature": "webhook_fanout", "effect": "hard_deny"},
        )
        http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {
                "org_id": "org-001",
                "workspace_id": "ws-001-1",
                "feature": "webhook_fanout",
                "effect": "allow",
                "limit_value": 50,
            },
        )
        hd = call_authorize(
            url,
            org_id="org-001",
            workspace_id="ws-001-1",
            principal_id="usr-001",
            feature="webhook_fanout",
            action="read",
        )
        assert hd["allowed"] is False and hd["reason"] == "org_hard_deny"

        http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {
                "org_id": "org-001",
                "feature": "api_access",
                "effect": "allow",
                "limit_value": 500,
                "cap_enforced": True,
            },
        )
        http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {
                "org_id": "org-001",
                "workspace_id": "ws-001-1",
                "feature": "api_access",
                "effect": "allow",
                "limit_value": 9000,
            },
        )
        capped = call_authorize(
            url,
            org_id="org-001",
            workspace_id="ws-001-1",
            principal_id="usr-001",
            feature="api_access",
            action="read",
        )
        assert capped["allowed"] is True and capped["effective_limit"] == 500

        http_json(
            url,
            "PUT",
            "/v2/entitlements/overrides",
            {
                "org_id": "org-001",
                "feature": "dedicated_vault",
                "effect": "allow",
                "limit_value": 7,
                "effective_from": "2026-06-15T13:00:00+00:00",
                "expires_at": "2026-06-15T14:00:00+00:00",
            },
        )
        q = (
            "/v2/entitlements/effective?"
            "org_id=org-001&workspace_id=ws-001-1&feature=dedicated_vault"
        )
        st_b, before = http_json(url, "GET", q)
        assert st_b == 200 and before["allowed"] is False
        http_json(url, "POST", "/v2/clock/advance", {"seconds": 3600})
        st_d, during = http_json(url, "GET", q)
        assert st_d == 200 and during["allowed"] is True and during["effective_limit"] == 7
        http_json(url, "POST", "/v2/clock/advance", {"seconds": 3600})
        st_a, after = http_json(url, "GET", q)
        assert st_a == 200 and after["allowed"] is False
