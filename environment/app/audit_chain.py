# SPDX-License-Identifier: MIT
"""Immutable SHA-256 hash-chained audit log writer and verifier."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text

from app.clock import format_utc_iso

GENESIS_PREV_HASH = "0" * 64


def compute_payload_digest(
    payload: dict[str, Any],
    pii_ciphertext: bytes | None = None,
) -> str:
    """Compute canonical SHA-256 digest over non-PII payload and opaque ciphertext."""
    canonical = dict(payload)
    if pii_ciphertext is not None:
        canonical["pii_ciphertext_sha256"] = hashlib.sha256(pii_ciphertext).hexdigest()
    raw = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def compute_entry_hash(
    seq: int,
    prev_hash: str,
    org_id: str,
    event_type: str,
    decision_id: str,
    payload_digest: str,
    created_at: datetime,
) -> str:
    """Compute deterministic SHA-256 chain link for an audit_log entry."""
    ts_iso = format_utc_iso(created_at)
    material = (
        f"{seq}|{prev_hash}|{org_id}|{event_type}|{decision_id}|{payload_digest}|{ts_iso}"
    )
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def append_audit_event(
    conn: Connection,
    *,
    org_id: str,
    event_type: str,
    reason: str,
    created_at: datetime,
    payload: dict[str, Any],
    workspace_id: str | None = None,
    principal_id: str | None = None,
    decision_allowed: bool | None = None,
    decision_id: str | None = None,
    pii_ciphertext: bytes | None = None,
    pii_nonce: bytes | None = None,
) -> tuple[str, str]:
    """Append a serialized, hash-chained row to audit_log inside the active transaction."""
    conn.execute(text("SELECT pg_advisory_xact_lock(17150201)"))
    prev_row = conn.execute(
        text("SELECT seq, entry_hash FROM audit_log ORDER BY seq DESC LIMIT 1")
    ).first()
    next_seq = 1 if prev_row is None else int(prev_row[0]) + 1
    prev_hash = GENESIS_PREV_HASH if prev_row is None else str(prev_row[1])
    dec_id = decision_id or f"dec-{uuid.uuid4().hex[:20]}"
    digest = compute_payload_digest(payload, pii_ciphertext=pii_ciphertext)
    entry_hash = compute_entry_hash(
        next_seq, prev_hash, org_id, event_type, dec_id, digest, created_at
    )
    conn.execute(
        text(
            """
            INSERT INTO audit_log (
                seq, decision_id, org_id, workspace_id, principal_id,
                event_type, decision_allowed, reason, payload_digest,
                pii_ciphertext, pii_nonce, prev_hash, entry_hash, created_at
            ) VALUES (
                :seq, :decision_id, :org_id, :workspace_id, :principal_id,
                :event_type, :decision_allowed, :reason, :payload_digest,
                :pii_ciphertext, :pii_nonce, :prev_hash, :entry_hash, :created_at
            )
            """
        ),
        {
            "seq": next_seq,
            "decision_id": dec_id,
            "org_id": org_id,
            "workspace_id": workspace_id,
            "principal_id": principal_id,
            "event_type": event_type,
            "decision_allowed": decision_allowed,
            "reason": reason,
            "payload_digest": digest,
            "pii_ciphertext": pii_ciphertext,
            "pii_nonce": pii_nonce,
            "prev_hash": prev_hash,
            "entry_hash": entry_hash,
            "created_at": created_at,
        },
    )
    return dec_id, entry_hash


def verify_audit_chain(conn: Connection) -> dict[str, Any]:
    """Replay and verify every SHA-256 hash link across audit_log in sequence order."""
    rows = conn.execute(
        text(
            """
            SELECT seq, decision_id, org_id, event_type, payload_digest,
                   prev_hash, entry_hash, created_at
            FROM audit_log
            ORDER BY seq ASC
            """
        )
    ).fetchall()
    expected_prev = GENESIS_PREV_HASH
    checked = 0
    for row in rows:
        seq = int(row[0])
        decision_id = str(row[1])
        org_id = str(row[2])
        event_type = str(row[3])
        payload_digest = str(row[4])
        prev_hash = str(row[5])
        entry_hash = str(row[6])
        created_at = row[7]
        if prev_hash != expected_prev:
            return {"valid": False, "checked_rows": checked, "broken_seq": seq}
        recomputed = compute_entry_hash(
            seq, prev_hash, org_id, event_type, decision_id, payload_digest, created_at
        )
        if recomputed != entry_hash:
            return {"valid": False, "checked_rows": checked, "broken_seq": seq}
        expected_prev = entry_hash
        checked += 1
    return {
        "valid": True,
        "checked_rows": checked,
        "broken_seq": None,
        "head_hash": expected_prev if checked else GENESIS_PREV_HASH,
    }
