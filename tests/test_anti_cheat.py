# SPDX-License-Identifier: MIT
"""Isolation and integrity verification: no egress, /tests hidden, clock integrity, unseen org."""

from __future__ import annotations

import os
import socket
import time
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text

from app.clock import VirtualClock
from app.db import build_engine
from conftest import ENV_DIR, get_dsn, live_server
from fixtures.seed_synthetic import BASE_CLOCK
from http_helpers import http_json
from wave_checks import call_authorize

REPO_ROOT = ENV_DIR.parent
APP_DIR = ENV_DIR / "app"


def test_anti_cheat_no_external_network_egress() -> None:
    """Runtime container must not reach public internet hosts (internal bridge only)."""
    for host, port in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(1.5)
        try:
            with pytest.raises(OSError):
                sock.connect((host, port))
        finally:
            sock.close()


def test_anti_cheat_solve_container_isolation_and_ram_budget() -> None:
    """Verify solve container hides /tests and /solution, runs internal network, <=2 GB RAM."""
    compose_path = REPO_ROOT / "docker-compose.yml"
    if not compose_path.is_file():
        assert os.environ.get("HARBOR_PHASE") == "eval"
        tests_dir = Path("/tests")
        assert tests_dir.is_dir()
        with pytest.raises(OSError):
            (tests_dir / ".write_probe").write_text("x", encoding="utf-8")
        return

    cfg = yaml.safe_load(compose_path.read_text(encoding="utf-8"))
    solve_svc = cfg["services"]["solve"]
    for vol in solve_svc.get("volumes", []):
        vol_str = str(vol)
        for hidden in ("/tests", "/solution", "/checkpoints", "/audit"):
            assert hidden not in vol_str
    assert cfg["networks"]["entitlement_internal"].get("internal") is True

    def _to_mb(limit: str) -> float:
        low = str(limit).strip().lower()
        if low.endswith("g"):
            return float(low[:-1]) * 1024.0
        if low.endswith("m"):
            return float(low[:-1])
        return float(low)

    total_mb = _to_mb(cfg["services"]["db"]["mem_limit"]) + _to_mb(solve_svc["mem_limit"])
    assert total_mb <= 2048.0, f"2-container RAM budget {total_mb}MB exceeds 2048MB"


def test_anti_cheat_virtual_clock_immune_to_wall_clock_spoof(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """VirtualClock must ignore host wall-clock spoofing and reject backward rewinds."""
    clock = VirtualClock("2026-06-15T12:00:00+00:00")
    t0 = clock.now()
    monkeypatch.setattr(time, "time", lambda: 9_999_999_999.0)
    assert clock.now() == t0
    with pytest.raises(ValueError):
        clock.set("2026-06-15T11:59:59+00:00")
    with pytest.raises(ValueError):
        clock.advance(-1.0)


def test_anti_cheat_no_hardcoded_seed_ids_or_sleep_shortcuts() -> None:
    """Verify environment/app/ contains zero hardcoded seeded tenant IDs or sleep shortcuts."""
    for py_file in sorted(APP_DIR.glob("*.py")):
        src = py_file.read_text(encoding="utf-8")
        assert "org-001" not in src, f"Hardcoded org-001 found in {py_file.name}"
        assert "org-015" not in src, f"Hardcoded org-015 found in {py_file.name}"
        assert "time.sleep(" not in src, f"Blocking time.sleep found in {py_file.name}"


def test_anti_cheat_unseen_dynamic_tenant_end_to_end(seeded_db: dict[str, Any]) -> None:
    """Dynamic unseen tenant nonce exercises overrides, proration, RBAC shadow, and vault."""
    _ = seeded_db
    nonce = "dyn991"
    org_id = f"org-{nonce}"
    ws_id = f"ws-{nonce}-1"
    pid = f"usr-{nonce}-1"
    engine = build_engine(get_dsn())
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    """
                    INSERT INTO organizations (
                        org_id, org_name, plan_id, timezone, status,
                        contact_name, contact_email, billing_address, created_at
                    ) VALUES (
                        :o, 'Dynamic Unseen Org', 'starter', 'America/New_York', 'active',
                        '[ENCRYPTED_IN_VAULT]', '[ENCRYPTED_IN_VAULT]', '[ENCRYPTED_IN_VAULT]', :t
                    )
                    """
                ),
                {"o": org_id, "t": BASE_CLOCK - timedelta(days=20)},
            )
            conn.execute(
                text(
                    "INSERT INTO workspaces (workspace_id, org_id, workspace_name, "
                    "status, created_at) "
                    "VALUES (:w, :o, 'Dynamic WS', 'active', :t)"
                ),
                {"w": ws_id, "o": org_id, "t": BASE_CLOCK - timedelta(days=20)},
            )
            conn.execute(
                text(
                    "INSERT INTO principals (principal_id, org_id, workspace_id, display_name, "
                    "email, legacy_role, created_at) VALUES (:p, :o, :w, 'Dyn Owner', "
                    "'[ENCRYPTED_IN_VAULT]', 'owner', :t)"
                ),
                {"p": pid, "o": org_id, "w": ws_id, "t": BASE_CLOCK - timedelta(days=20)},
            )
            conn.execute(
                text(
                    "INSERT INTO subscriptions (subscription_id, org_id, plan_id, seats, "
                    "period_start, period_end, status, updated_at) VALUES ("
                    ":s, :o, 'starter', 5, '2026-06-01T00:00:00+00:00', "
                    "'2026-07-01T00:00:00+00:00', 'active', :t)"
                ),
                {"s": f"sub-{nonce}", "o": org_id, "t": BASE_CLOCK - timedelta(days=15)},
            )

        with live_server() as (url, _):
            st_c, _ = http_json(
                url,
                "PUT",
                f"/v2/vault/orgs/{org_id}/contact",
                {
                    "contact_name": "Dynamic Unseen Contact",
                    "contact_email": f"{nonce}@synthetic.example",
                    "billing_address": "10 Nonce Way",
                },
            )
            assert st_c == 200
            st_g, got_c = http_json(url, "GET", f"/v2/vault/orgs/{org_id}/contact")
            assert st_g == 200 and got_c["contact_email"] == f"{nonce}@synthetic.example"

            res = call_authorize(
                url,
                org_id=org_id,
                workspace_id=ws_id,
                principal_id=pid,
                feature="api_access",
                action="read",
            )
            assert res["allowed"] is True and res["effective_limit"] == 1000
            st_p, prev = http_json(
                url,
                "POST",
                "/v2/billing/proration/preview",
                {
                    "org_id": org_id,
                    "new_plan_id": "growth",
                    "new_seats": 15,
                    "effective_at": "2026-06-16T00:00:00+00:00",
                },
            )
            assert st_p == 200 and prev["net_delta_usd"] == "75.00"
    finally:
        engine.dispose()
