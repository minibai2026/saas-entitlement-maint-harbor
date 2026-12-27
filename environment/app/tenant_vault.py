# SPDX-License-Identifier: MIT
"""V1 baseline tenant contact store (plaintext; Wave 4 upgrades to AES-256-GCM DEK vault)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text


class TenantErasedError(Exception):
    """Raised when attempting to access or update PII for a crypto-erased tenant."""


def read_tenant_contact(conn: Connection, *, org_id: str) -> dict[str, Any]:
    """V1 baseline reads plaintext contact columns directly from organizations."""
    row = conn.execute(
        text(
            """
            SELECT org_id, contact_name, contact_email, billing_address, status
            FROM organizations
            WHERE org_id = :org_id
            """
        ),
        {"org_id": org_id},
    ).first()
    if row is None:
        raise KeyError(f"organization not found: {org_id}")
    return {
        "org_id": str(row[0]),
        "contact_name": str(row[1]),
        "contact_email": str(row[2]),
        "billing_address": str(row[3]),
        "key_version": 0,
    }


def update_tenant_contact(
    conn: Connection,
    *,
    org_id: str,
    contact_name: str,
    contact_email: str,
    billing_address: str,
    now: datetime,
) -> dict[str, Any]:
    _ = (conn, org_id, contact_name, contact_email, billing_address, now)
    raise NotImplementedError("Wave 4 encrypted tenant vault is not implemented in V1 baseline")


def encrypt_audit_pii_snapshot(
    conn: Connection,
    *,
    org_id: str,
    principal_id: str,
    record_id: str,
) -> tuple[bytes | None, bytes | None]:
    """V1 baseline does not encrypt audit PII snapshots."""
    _ = (conn, org_id, principal_id, record_id)
    return None, None


def erase_tenant_crypto(conn: Connection, *, org_id: str, now: datetime) -> dict[str, Any]:
    """V1 baseline does not implement GDPR DEK crypto-erasure."""
    _ = (conn, org_id, now)
    raise NotImplementedError("Wave 4 GDPR DEK erasure is not implemented in V1 baseline")
