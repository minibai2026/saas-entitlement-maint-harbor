# SPDX-License-Identifier: MIT
"""Reusable behavior-only assertion helpers for Waves 1-4 verification."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine, text

from http_helpers import http_json

FROZEN_V1_KEYS = frozenset(
    {
        "allowed",
        "decision_id",
        "org_id",
        "workspace_id",
        "principal_id",
        "feature",
        "action",
        "reason",
        "effective_limit",
        "api_version",
    }
)


def assert_v1_shape(body: dict[str, Any]) -> None:
    """Assert strict frozen V1 /v1/authorize JSON schema and denied-limit invariant."""
    assert set(body.keys()) == FROZEN_V1_KEYS
    assert body["api_version"] == "v1"
    assert isinstance(body["allowed"], bool)
    assert isinstance(body["effective_limit"], int)
    if not body["allowed"]:
        assert body["effective_limit"] == 0


def call_authorize(
    url: str,
    *,
    org_id: str,
    workspace_id: str,
    principal_id: str,
    feature: str,
    action: str,
) -> dict[str, Any]:
    st, body = http_json(
        url,
        "POST",
        "/v1/authorize",
        {
            "org_id": org_id,
            "workspace_id": workspace_id,
            "principal_id": principal_id,
            "feature": feature,
            "action": action,
        },
    )
    assert st == 200, f"expected 200 from /v1/authorize, got {st}: {body}"
    assert_v1_shape(body)
    return body


def assert_zero_pii_substrings(engine: Engine, needles: list[str]) -> None:
    """Scan all tenant-facing tables to confirm zero occurrences of erased PII markers."""
    queries = (
        "SELECT contact_name || ' ' || contact_email || ' ' || billing_address FROM organizations",
        "SELECT display_name || ' ' || email FROM principals",
        "SELECT COALESCE(reason, '') || ' ' || COALESCE(payload_digest, '') FROM audit_log",
        "SELECT COALESCE(v1_reason, '') || ' ' || COALESCE(v2_reason, '') FROM rbac_shadow_diffs",
    )
    with engine.connect() as conn:
        for sql in queries:
            for (blob,) in conn.execute(text(sql)).fetchall():
                low = str(blob).lower()
                for needle in needles:
                    assert needle.lower() not in low, f"PII leak {needle!r} found in {sql}"
        for (raw_ct,) in conn.execute(text("SELECT ciphertext FROM tenant_pii_vault")).fetchall():
            raw_bytes = bytes(raw_ct)
            for needle in needles:
                assert needle.encode("utf-8") not in raw_bytes, (
                    f"Plaintext PII {needle!r} leaked inside tenant_pii_vault ciphertext"
                )
