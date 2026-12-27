# SPDX-License-Identifier: MIT
"""Monotonic VirtualClock anchored to ENTITLEMENT_CLOCK_ISO using zoneinfo + tzdata."""

from __future__ import annotations

import os
import threading
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

UTC = ZoneInfo("UTC")
DEFAULT_CLOCK_ISO = "2026-06-15T12:00:00+00:00"


def parse_utc(value: str | datetime) -> datetime:
    """Parse an ISO-8601 string or datetime into a timezone-aware UTC datetime."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
    raw = value.strip()
    if raw.endswith("Z"):
        raw = raw[:-1] + "+00:00"
    parsed = datetime.fromisoformat(raw)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def format_utc_iso(dt: datetime) -> str:
    """Render a datetime deterministically as UTC ISO-8601 with +00:00 suffix."""
    return parse_utc(dt).isoformat()


class VirtualClock:
    """Thread-safe monotonic virtual clock immune to host wall-clock spoofing."""

    def __init__(self, initial_iso: str | None = None) -> None:
        raw = initial_iso or os.environ.get("ENTITLEMENT_CLOCK_ISO", DEFAULT_CLOCK_ISO)
        self._current: datetime = parse_utc(raw)
        self._lock = threading.Lock()

    def now(self) -> datetime:
        """Return current virtual UTC timestamp without reading host time.time()."""
        with self._lock:
            return self._current

    def now_in_tz(self, tz_name: str) -> datetime:
        """Return current virtual timestamp converted into an IANA timezone."""
        return self.now().astimezone(ZoneInfo(tz_name))

    def set(self, target: str | datetime) -> datetime:
        """Move virtual clock forward to target; rejects any backward rewind."""
        next_dt = parse_utc(target)
        with self._lock:
            if next_dt < self._current:
                raise ValueError(
                    f"VirtualClock cannot rewind from {self._current.isoformat()} "
                    f"to {next_dt.isoformat()}"
                )
            self._current = next_dt
            return self._current

    def advance(self, seconds: float) -> datetime:
        """Advance virtual clock forward by a non-negative number of seconds."""
        if seconds < 0:
            raise ValueError(f"VirtualClock cannot advance by negative seconds: {seconds}")
        with self._lock:
            self._current = self._current + timedelta(seconds=seconds)
            return self._current
