# SPDX-License-Identifier: MIT
"""Deterministic seed=171502 fixture seeder (40 orgs, 160 workspaces, 4,000 events)."""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import Connection, text

from app.audit_chain import append_audit_event
from app.clock import DEFAULT_CLOCK_ISO, format_utc_iso, parse_utc
from app.db import DEFAULT_DATABASE_URL, build_engine, run_alembic_upgrade
from app.models import (
    invoices,
    organizations,
    plan_features,
    plans,
    principals,
    subscriptions,
    usage_events,
    workspaces,
)
from fixtures.catalog import (
    DATASET_HASH_QUERIES,
    FEATURES,
    PLAN_FEATURE_ROWS,
    PLAN_ROWS,
    ROLES,
    SEED,
    TIMEZONES,
)

BASE_CLOCK = parse_utc(DEFAULT_CLOCK_ISO)


def _generate_rows(seed: int = SEED) -> dict[str, list[dict[str, Any]]]:
    rng = random.Random(seed)
    plan_ids = [p["plan_id"] for p in PLAN_ROWS]
    plan_map = {p["plan_id"]: p for p in PLAN_ROWS}
    cycle_start = parse_utc("2026-06-01T00:00:00+00:00")
    cycle_end = parse_utc("2026-07-01T00:00:00+00:00")

    org_rows: list[dict[str, Any]] = []
    ws_rows: list[dict[str, Any]] = []
    principal_rows: list[dict[str, Any]] = []
    sub_rows: list[dict[str, Any]] = []
    invoice_rows: list[dict[str, Any]] = []
    usage_rows: list[dict[str, Any]] = []

    p_counter = 1
    inv_counter = 1
    for i in range(1, 41):
        org_id = f"org-{i:03d}"
        plan_id = plan_ids[(i - 1) % len(plan_ids)]
        tz = TIMEZONES[(i - 1) % len(TIMEZONES)]
        created = BASE_CLOCK - timedelta(days=180 + i)
        org_rows.append(
            {
                "org_id": org_id,
                "org_name": f"Synthetic Tenant {i:03d}",
                "plan_id": plan_id,
                "timezone": tz,
                "status": "active",
                "contact_name": f"Billing Contact Org{i:03d}",
                "contact_email": f"billing-org{i:03d}@synthetic.example",
                "billing_address": f"{100 + i} Meridian Way Suite {i}, Synthetic City",
                "created_at": created,
            }
        )
        org_ws_ids: list[str] = []
        for w in range(1, 5):
            ws_id = f"ws-{i:03d}-{w}"
            org_ws_ids.append(ws_id)
            ws_rows.append(
                {
                    "workspace_id": ws_id,
                    "org_id": org_id,
                    "workspace_name": f"Workspace {i:03d}-{w}",
                    "status": "active",
                    "created_at": created + timedelta(hours=w),
                }
            )
        for u_idx, role in enumerate(ROLES):
            pid = f"usr-{p_counter:03d}"
            p_counter += 1
            ws_id = org_ws_ids[u_idx % len(org_ws_ids)]
            principal_rows.append(
                {
                    "principal_id": pid,
                    "org_id": org_id,
                    "workspace_id": ws_id,
                    "display_name": f"Synthetic Principal {pid}",
                    "email": f"{pid}@org{i:03d}.synthetic.example",
                    "legacy_role": role,
                    "created_at": created + timedelta(hours=10 + u_idx),
                }
            )
        plan = plan_map[plan_id]
        seats = int(plan["included_seats"]) + rng.randint(0, 12)
        sub_rows.append(
            {
                "subscription_id": f"sub-{i:03d}",
                "org_id": org_id,
                "plan_id": plan_id,
                "seats": seats,
                "period_start": cycle_start,
                "period_end": cycle_end,
                "status": "active",
                "updated_at": cycle_start,
            }
        )
        extra_seats = max(0, seats - int(plan["included_seats"]))
        monthly_total = (
            plan["monthly_price"] + Decimal(extra_seats) * plan["seat_price"]
        ).quantize(Decimal("0.01"))
        for m_off in range(9, -1, -1):
            p_start = cycle_start - timedelta(days=30 * m_off)
            p_end = cycle_end if m_off == 0 else p_start + timedelta(days=30)
            invoice_rows.append(
                {
                    "invoice_id": f"inv-{inv_counter:04d}",
                    "org_id": org_id,
                    "period_start": p_start,
                    "period_end": p_end,
                    "subtotal_usd": monthly_total,
                    "proration_delta_usd": Decimal("0.00"),
                    "total_usd": monthly_total,
                    "status": "open" if m_off == 0 else "paid",
                    "issued_at": p_start,
                }
            )
            inv_counter += 1

    for ev_idx in range(1, 3601):
        ws = ws_rows[rng.randrange(len(ws_rows))]
        feat = FEATURES[rng.randrange(len(FEATURES))]
        units = rng.randint(1, 250)
        ts = cycle_start + timedelta(seconds=rng.randint(0, 14 * 86400))
        usage_rows.append(
            {
                "event_id": f"use-{ev_idx:05d}",
                "org_id": ws["org_id"],
                "workspace_id": ws["workspace_id"],
                "feature": feat,
                "units": units,
                "recorded_at": ts,
            }
        )

    return {
        "plans": PLAN_ROWS,
        "plan_features": [
            {"plan_id": r[0], "feature": r[1], "allowed": r[2], "default_limit": r[3]}
            for r in PLAN_FEATURE_ROWS
        ],
        "organizations": org_rows,
        "workspaces": ws_rows,
        "principals": principal_rows,
        "subscriptions": sub_rows,
        "invoices": invoice_rows,
        "usage_events": usage_rows,
    }


def _compute_dataset_sha256(conn: Connection) -> str:
    hasher = hashlib.sha256()
    for sql in DATASET_HASH_QUERIES:
        for row in conn.execute(text(sql)).fetchall():
            norm = [format_utc_iso(v) if isinstance(v, datetime) else v for v in row]
            hasher.update((json.dumps(norm, separators=(",", ":")) + "\n").encode("utf-8"))
    return hasher.hexdigest()


def _bulk_insert(
    conn: Connection, table: Any, rows: list[dict[str, Any]], chunk: int = 400
) -> None:
    """Insert rows in multi-row VALUES batches for fast pg8000 seeding."""
    for start in range(0, len(rows), chunk):
        conn.execute(table.insert().values(rows[start : start + chunk]))


def seed_v1_database(
    dsn: str = DEFAULT_DATABASE_URL, *, reset: bool = True, compute_hash: bool = True
) -> dict[str, Any]:
    """Reset schema to Alembic 0001_v1_baseline and populate deterministic seed=171502 data."""
    engine = build_engine(dsn)
    try:
        if reset:
            with engine.begin() as conn:
                conn.execute(text("DROP SCHEMA public CASCADE"))
                conn.execute(text("CREATE SCHEMA public"))
            run_alembic_upgrade("0001_v1_baseline", database_url=dsn)
        data = _generate_rows(SEED)
        with engine.begin() as conn:
            _bulk_insert(conn, plans, data["plans"])
            _bulk_insert(conn, plan_features, data["plan_features"])
            _bulk_insert(conn, organizations, data["organizations"])
            _bulk_insert(conn, workspaces, data["workspaces"])
            _bulk_insert(conn, principals, data["principals"])
            _bulk_insert(conn, subscriptions, data["subscriptions"])
            _bulk_insert(conn, invoices, data["invoices"])
            _bulk_insert(conn, usage_events, data["usage_events"])
            append_audit_event(
                conn,
                org_id="system",
                event_type="GENESIS",
                reason="seed_171502_initialized",
                created_at=BASE_CLOCK,
                decision_id="dec-genesis-171502",
                payload={"seed": SEED, "orgs": 40, "workspaces": 160, "events": 4000},
            )
            digest = _compute_dataset_sha256(conn) if compute_hash else ""
        return {
            "seed": SEED,
            "organizations": len(data["organizations"]),
            "workspaces": len(data["workspaces"]),
            "principals": len(data["principals"]),
            "usage_events": len(data["usage_events"]),
            "invoices": len(data["invoices"]),
            "total_usage_invoice_events": len(data["usage_events"]) + len(data["invoices"]),
            "dataset_sha256": digest,
        }
    finally:
        engine.dispose()


if __name__ == "__main__":
    print(json.dumps(seed_v1_database(), indent=2, sort_keys=True))
