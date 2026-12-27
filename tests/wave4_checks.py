# SPDX-License-Identifier: MIT
"""Behavior-only verification helpers for Wave 4 (AES-256-GCM DEK vault & GDPR erasure)."""

from __future__ import annotations

from sqlalchemy import text

from app.db import build_engine
from conftest import get_dsn, live_server
from http_helpers import http_json
from wave_checks import assert_zero_pii_substrings, call_authorize


def run_m4_gdpr_erasure_checks() -> None:
    """Verify AES-256-GCM AAD binding, atomic DEK erasure, zero PII left, unbroken V1 + chain."""
    marker_name = "Canary Contact 015"
    marker_email = "gdpr-canary-015@synthetic.example"
    marker_addr = "999 Erasure Plaza Unit 15"
    engine = build_engine(get_dsn())
    try:
        with live_server() as (url, _):
            st0, c0 = http_json(url, "GET", "/v2/vault/orgs/org-015/contact")
            assert st0 == 200 and c0["contact_email"] == "billing-org015@synthetic.example"
            assert c0["key_version"] >= 1

            st_u, cu = http_json(
                url,
                "PUT",
                "/v2/vault/orgs/org-015/contact",
                {
                    "contact_name": marker_name,
                    "contact_email": marker_email,
                    "billing_address": marker_addr,
                },
            )
            assert st_u == 200 and cu["contact_email"] == marker_email
            assert_zero_pii_substrings(engine, [marker_email, marker_name, marker_addr])

            # Same-DEK AAD tamper check on org-014: swap principal_email ciphertext into org_contact
            with engine.connect() as conn:
                p14 = conn.execute(
                    text(
                        "SELECT nonce, ciphertext FROM tenant_pii_vault "
                        "WHERE org_id='org-014' AND record_type='principal_email' LIMIT 1"
                    )
                ).first()
                assert p14 is not None
            with engine.begin() as conn:
                conn.execute(
                    text(
                        "UPDATE tenant_pii_vault SET nonce=:n, ciphertext=:c "
                        "WHERE org_id='org-014' AND record_type='org_contact'"
                    ),
                    {"n": bytes(p14[0]), "c": bytes(p14[1])},
                )
            st_aad, _ = http_json(url, "GET", "/v2/vault/orgs/org-014/contact")
            assert st_aad == 500, f"expected 500 InvalidTag on AAD mismatch, got {st_aad}"

            call_authorize(
                url,
                org_id="org-015",
                workspace_id="ws-015-1",
                principal_id="usr-113",
                feature="api_access",
                action="read",
            )
            st_e, erased = http_json(url, "POST", "/v2/vault/orgs/org-015/erase")
            assert st_e == 200 and erased["status"] == "erased" and erased["dek_destroyed"] is True

            st_gone, gone = http_json(url, "GET", "/v2/vault/orgs/org-015/contact")
            assert st_gone == 410 and gone["erased"] is True
            st_pror, _ = http_json(
                url,
                "POST",
                "/v2/billing/proration/preview",
                {"org_id": "org-015", "new_plan_id": "scale", "new_seats": 50},
            )
            assert st_pror == 409

            with engine.connect() as conn:
                dek = conn.execute(
                    text("SELECT dek_wrapped, status FROM tenant_deks WHERE org_id='org-015'")
                ).first()
                assert dek is not None and dek[0] is None and str(dek[1]) == "erased"

            assert_zero_pii_substrings(
                engine,
                [
                    marker_email,
                    marker_name,
                    marker_addr,
                    "billing-org015@synthetic.example",
                    "usr-113@org015.synthetic.example",
                ],
            )

            er_auth = call_authorize(
                url,
                org_id="org-015",
                workspace_id="ws-015-1",
                principal_id="usr-113",
                feature="api_access",
                action="read",
            )
            assert er_auth["allowed"] is False and er_auth["reason"] == "tenant_erased"

            ok_auth = call_authorize(
                url,
                org_id="org-016",
                workspace_id="ws-016-1",
                principal_id="usr-121",
                feature="api_access",
                action="read",
            )
            assert ok_auth["allowed"] is True
            st_16, c16 = http_json(url, "GET", "/v2/vault/orgs/org-016/contact")
            assert st_16 == 200 and c16["contact_email"] == "billing-org016@synthetic.example"

            st_ch, ch = http_json(url, "GET", "/v2/audit/verify-chain")
            assert st_ch == 200 and ch["valid"] is True and ch["broken_seq"] is None
    finally:
        engine.dispose()
