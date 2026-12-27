# SPDX-License-Identifier: MIT
"""V1 baseline RBAC evaluator (legacy roles only; Wave 3 adds zero-downtime shadow diffing)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text

LEGACY_ROLE_ACTIONS: dict[str, frozenset[str]] = {
    "owner": frozenset({"read", "write", "admin", "billing", "export"}),
    "admin": frozenset({"read", "write", "admin", "export"}),
    "member": frozenset({"read", "write"}),
    "billing_viewer": frozenset({"read", "billing"}),
    "auditor": frozenset({"read", "export"}),
}

V2_ROLE_ACTIONS: dict[str, frozenset[str]] = {
    "org_owner": frozenset({"read", "write", "admin", "billing", "export"}),
    "workspace_admin": frozenset({"read", "write", "admin", "export"}),
    "workspace_operator": frozenset({"read", "write"}),
    "finance_viewer": frozenset({"read", "billing"}),
    "security_auditor": frozenset({"read", "export"}),
    "restricted_guest": frozenset({"read"}),
}


@dataclass(frozen=True)
class RbacDecision:
    allowed: bool
    reason: str
    mode: str


def evaluate_legacy_rbac(
    conn: Connection,
    *,
    org_id: str,
    workspace_id: str,
    principal_id: str,
    action: str,
) -> RbacDecision:
    """Evaluate legacy V1 principal role permissions."""
    row = conn.execute(
        text(
            """
            SELECT legacy_role
            FROM principals
            WHERE principal_id = :pid AND org_id = :org_id AND workspace_id = :ws_id
            """
        ),
        {"pid": principal_id, "org_id": org_id, "ws_id": workspace_id},
    ).first()
    if row is None:
        return RbacDecision(allowed=False, reason="principal_not_in_workspace", mode="legacy")
    role = str(row[0])
    if action in LEGACY_ROLE_ACTIONS.get(role, frozenset()):
        return RbacDecision(allowed=True, reason=f"rbac_v1_{role}", mode="legacy")
    return RbacDecision(allowed=False, reason="rbac_v1_denied", mode="legacy")


def evaluate_with_shadow(
    conn: Connection,
    *,
    org_id: str,
    workspace_id: str,
    principal_id: str,
    feature: str,
    action: str,
    entitlement_allowed: bool,
    entitlement_reason: str,
    now: datetime,
) -> tuple[bool, str]:
    """V1 baseline simply intersects entitlement and legacy V1 RBAC without shadow diffing."""
    _ = (feature, now)
    if not entitlement_allowed:
        return False, entitlement_reason
    rbac = evaluate_legacy_rbac(
        conn,
        org_id=org_id,
        workspace_id=workspace_id,
        principal_id=principal_id,
        action=action,
    )
    if not rbac.allowed:
        return False, rbac.reason
    return True, entitlement_reason


def upsert_v2_binding(
    conn: Connection,
    *,
    org_id: str,
    workspace_id: str,
    principal_id: str,
    role_v2: str,
    now: datetime,
) -> dict[str, Any]:
    _ = (conn, org_id, workspace_id, principal_id, role_v2, now)
    raise NotImplementedError("Wave 3 RBAC V2 bindings are not implemented in V1 baseline")


def get_shadow_report(conn: Connection, *, org_id: str) -> dict[str, Any]:
    _ = (conn, org_id)
    raise NotImplementedError("Wave 3 RBAC shadow report is not implemented in V1 baseline")


def cutover_org_rbac(
    conn: Connection, *, org_id: str, min_samples: int, now: datetime
) -> dict[str, Any]:
    _ = (conn, org_id, min_samples, now)
    raise NotImplementedError("Wave 3 RBAC cutover is not implemented in V1 baseline")


def rollback_org_rbac(conn: Connection, *, org_id: str, now: datetime) -> dict[str, Any]:
    _ = (conn, org_id, now)
    raise NotImplementedError("Wave 3 RBAC rollback is not implemented in V1 baseline")
