# SPDX-License-Identifier: MIT
"""PostgreSQL 16 engine manager (SQLAlchemy 2.0 + pg8000) and Alembic migration runner."""

from __future__ import annotations

import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, text

DEFAULT_DATABASE_URL = (
    "postgresql+pg8000://entitlement:entitlement_offline_dev@db:5432/entitlement_lab"
)
ENV_ROOT = Path(__file__).resolve().parent.parent


def normalize_database_url(raw_url: str | None = None) -> str:
    """Ensure SQLAlchemy URL uses the pure-Python BSD pg8000 driver."""
    url = (raw_url or os.environ.get("DATABASE_URL") or DEFAULT_DATABASE_URL).strip()
    if url.startswith("postgresql://"):
        return "postgresql+pg8000://" + url[len("postgresql://") :]
    if url.startswith("postgres://"):
        return "postgresql+pg8000://" + url[len("postgres://") :]
    return url


def build_engine(database_url: str | None = None) -> Engine:
    """Create a pooled SQLAlchemy engine backed by pg8000."""
    return create_engine(
        normalize_database_url(database_url),
        pool_size=8,
        max_overflow=8,
        pool_pre_ping=True,
        future=True,
    )


def run_alembic_upgrade(
    revision: str = "head",
    database_url: str | None = None,
    env_dir: Path | None = None,
) -> None:
    """Execute Alembic upgrade programmatically against the target database."""
    root = env_dir or ENV_ROOT
    cfg = Config(str(root / "alembic.ini"))
    cfg.set_main_option("script_location", str(root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", normalize_database_url(database_url))
    old_url = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = normalize_database_url(database_url)
    try:
        command.upgrade(cfg, revision)
    finally:
        if old_url is None:
            os.environ.pop("DATABASE_URL", None)
        else:
            os.environ["DATABASE_URL"] = old_url


def check_db_health(engine: Engine) -> bool:
    """Verify PostgreSQL connectivity via a lightweight SELECT 1 probe."""
    with engine.connect() as conn:
        val = conn.execute(text("SELECT 1")).scalar_one()
    return int(val) == 1
