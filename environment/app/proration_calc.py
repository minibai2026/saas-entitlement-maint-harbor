# SPDX-License-Identifier: MIT
"""V1 baseline proration stub (buggy float/day math; Wave 3 upgrades to exact Decimal)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, text


def preview_proration(
    conn: Connection,
    *,
    org_id: str,
    new_plan_id: str,
    new_seats: int,
    effective_at: datetime,
) -> dict[str, Any]:
    """V1 baseline uses naive float and whole-day truncation (produces penny drift)."""
    sub = conn.execute(
        text(
            """
            SELECT plan_id, seats, period_start, period_end
            FROM subscriptions
            WHERE org_id = :org_id
            """
        ),
        {"org_id": org_id},
    ).first()
    if sub is None:
        raise KeyError(f"subscription not found for {org_id}")
    old_plan = conn.execute(
        text("SELECT monthly_price, included_seats, seat_price FROM plans WHERE plan_id = :p"),
        {"p": str(sub[0])},
    ).first()
    new_plan = conn.execute(
        text("SELECT monthly_price, included_seats, seat_price FROM plans WHERE plan_id = :p"),
        {"p": new_plan_id},
    ).first()
    if old_plan is None or new_plan is None:
        raise KeyError("plan not found")

    period_start, period_end = sub[2], sub[3]
    total_days = max(1, (period_end - period_start).days)
    rem_days = max(0, (period_end - effective_at).days)
    ratio = float(rem_days) / float(total_days)

    old_rate = float(old_plan[0]) + max(0, int(sub[1]) - int(old_plan[1])) * float(old_plan[2])
    new_rate = float(new_plan[0]) + max(0, int(new_seats) - int(new_plan[1])) * float(new_plan[2])
    credit = -round(old_rate * ratio, 2)
    charge = round(new_rate * ratio, 2)
    net = round(charge + credit, 2)
    return {
        "org_id": org_id,
        "old_plan_id": str(sub[0]),
        "new_plan_id": new_plan_id,
        "old_seats": int(sub[1]),
        "new_seats": int(new_seats),
        "period_start": period_start.isoformat(),
        "period_end": period_end.isoformat(),
        "effective_at": effective_at.isoformat(),
        "remaining_seconds": int((period_end - effective_at).total_seconds()),
        "total_seconds": int((period_end - period_start).total_seconds()),
        "unused_credit_usd": f"{credit:.2f}",
        "new_charge_usd": f"{charge:.2f}",
        "net_delta_usd": f"{net:.2f}",
        "replayed": False,
    }


def apply_proration(
    conn: Connection,
    *,
    org_id: str,
    new_plan_id: str,
    new_seats: int,
    effective_at: datetime,
    idempotency_key: str,
    now: datetime,
) -> dict[str, Any]:
    """V1 baseline does not implement atomic idempotent proration apply."""
    _ = (conn, org_id, new_plan_id, new_seats, effective_at, idempotency_key, now)
    raise NotImplementedError("Wave 3 proration apply is not implemented in V1 baseline")


def reconcile_org_invoice(conn: Connection, *, org_id: str) -> dict[str, Any]:
    """V1 baseline does not implement invoice proration reconciliation."""
    _ = (conn, org_id)
    raise NotImplementedError("Wave 3 invoice reconciliation is not implemented in V1 baseline")
