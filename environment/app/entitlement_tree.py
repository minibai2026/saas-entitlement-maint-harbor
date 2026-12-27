# SPDX-License-Identifier: MIT
"""V1 baseline entitlement resolver (flat plan defaults only; Wave 2 upgrades this module)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text


@dataclass(frozen=True)
class EntitlementResolution:
    allowed: bool
    effective_limit: int
    winning_scope: str
    reason: str
    layers: list[dict[str, Any]]


def resolve_entitlement(
    conn: Connection,
    *,
    org_id: str,
    workspace_id: str,
    feature: str,
    now: datetime,
) -> EntitlementResolution:
    """V1 baseline: checks only the organization's plan default (no overrides or guards)."""
    _ = (workspace_id, now)
    org_row = conn.execute(
        text("SELECT plan_id, status FROM organizations WHERE org_id = :org_id"),
        {"org_id": org_id},
    ).first()
    if org_row is None:
        return EntitlementResolution(
            allowed=False,
            effective_limit=0,
            winning_scope="tenant_guard",
            reason="org_not_found",
            layers=[],
        )
    plan_id = str(org_row[0])
    pf = conn.execute(
        text(
            """
            SELECT allowed, default_limit
            FROM plan_features
            WHERE plan_id = :plan_id AND feature = :feature
            """
        ),
        {"plan_id": plan_id, "feature": feature},
    ).first()
    if pf is None:
        return EntitlementResolution(
            allowed=False,
            effective_limit=0,
            winning_scope="plan",
            reason="feature_not_in_plan",
            layers=[],
        )
    allowed = bool(pf[0])
    limit = int(pf[1]) if allowed else 0
    reason = "plan_entitled" if allowed else "plan_denied"
    return EntitlementResolution(
        allowed=allowed,
        effective_limit=limit,
        winning_scope="plan",
        reason=reason,
        layers=[{"scope": "plan", "plan_id": plan_id, "allowed": allowed, "limit": limit}],
    )


def upsert_override(
    conn: Connection,
    *,
    org_id: str,
    workspace_id: str | None,
    feature: str,
    effect: str,
    limit_value: int | None,
    cap_enforced: bool,
    effective_from: datetime | None,
    expires_at: datetime | None,
    now: datetime,
) -> dict[str, Any]:
    """V1 baseline does not support hierarchical overrides."""
    _ = (
        conn,
        org_id,
        workspace_id,
        feature,
        effect,
        limit_value,
        cap_enforced,
        effective_from,
        expires_at,
        now,
    )
    raise NotImplementedError("Wave 2 hierarchical overrides are not implemented in V1 baseline")
