# SPDX-License-Identifier: MIT
"""Shared pytest fixtures: clean Alembic V1 seed -> upgrade head and live uvicorn launcher."""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

ENV_DIR = Path(os.environ.get("HARBOR_ENV_DIR", "/workspace/environment")).resolve()
TESTS_DIR = Path(__file__).resolve().parent
for p in (str(ENV_DIR), str(TESTS_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.db import DEFAULT_DATABASE_URL, run_alembic_upgrade  # noqa: E402
from fixtures.seed_synthetic import seed_v1_database  # noqa: E402
from http_helpers import http_json  # noqa: E402


def get_dsn() -> str:
    return os.environ.get("DATABASE_URL", DEFAULT_DATABASE_URL)


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def reset_seed_and_upgrade(dsn: str | None = None) -> dict[str, Any]:
    """Reset schema -> Alembic 0001 -> seed=171502 -> Alembic head for active ENV_DIR."""
    target_dsn = dsn or get_dsn()
    summary = seed_v1_database(target_dsn, reset=True, compute_hash=False)
    run_alembic_upgrade("head", database_url=target_dsn, env_dir=ENV_DIR)
    return summary


@pytest.fixture()
def seeded_db() -> dict[str, Any]:
    """Provide a freshly seeded and migrated Postgres 16 database for the active candidate."""
    return reset_seed_and_upgrade(get_dsn())


@contextmanager
def live_server(
    env_overrides: dict[str, str] | None = None,
) -> Iterator[tuple[str, subprocess.Popen[str]]]:
    """Launch uvicorn for active ENV_DIR on an ephemeral localhost port."""
    port = _find_free_port()
    base_url = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env["PYTHONPATH"] = str(ENV_DIR)
    env["DATABASE_URL"] = get_dsn()
    env.setdefault("ENTITLEMENT_CLOCK_ISO", "2026-06-15T12:00:00+00:00")
    if env_overrides:
        env.update(env_overrides)

    cmd = [
        sys.executable,
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]
    log_fh = tempfile.TemporaryFile(mode="w+", encoding="utf-8")
    proc = subprocess.Popen(
        cmd,
        cwd=str(ENV_DIR),
        env=env,
        stdout=log_fh,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.monotonic() + 15.0
    ready = False
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            log_fh.seek(0)
            out = log_fh.read()
            log_fh.close()
            raise RuntimeError(f"uvicorn exited early ({proc.returncode}):\n{out}")
        try:
            status, _ = http_json(base_url, "GET", "/health", timeout=1.0)
            if status == 200:
                ready = True
                break
        except OSError:
            time.sleep(0.1)

    if not ready:
        proc.terminate()
        proc.wait(timeout=5)
        log_fh.seek(0)
        out = log_fh.read()
        log_fh.close()
        raise RuntimeError(f"uvicorn failed health check within 15s:\n{out}")

    try:
        yield base_url, proc
    finally:
        if proc.poll() is None:
            proc.send_signal(signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=5)
        log_fh.close()
