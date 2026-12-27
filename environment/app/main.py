# SPDX-License-Identifier: MIT
"""ASGI entrypoint for saas_entitlement_maint_harbor."""

from __future__ import annotations

from app.authorize_api import app, create_app

__all__ = ["app", "create_app"]
