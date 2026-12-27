# SPDX-License-Identifier: MIT
"""FastAPI service hosting frozen V1 /v1/authorize and mounting V2 maintenance routes."""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI

from app.audit_chain import append_audit_event
from app.clock import VirtualClock
from app.db import build_engine, check_db_health
from app.entitlement_tree import resolve_entitlement
from app.rbac_shadow import evaluate_with_shadow
from app.schemas import AuthorizeRequest, AuthorizeResponse
from app.tenant_vault import encrypt_audit_pii_snapshot
from app.v2_routes import build_v2_router


def create_app() -> FastAPI:
    clock = VirtualClock()
    engine = build_engine()

    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        yield
        engine.dispose()

    app = FastAPI(title="SaaS Entitlement & Proration Maintenance Service", lifespan=lifespan)
    app.state.clock = clock
    app.state.engine = engine

    @app.get("/health")
    def health() -> dict[str, Any]:
        ok = check_db_health(engine)
        return {"status": "ok" if ok else "degraded", "clock_iso": clock.now().isoformat()}

    @app.post("/v1/authorize", response_model=AuthorizeResponse)
    def authorize_v1(req: AuthorizeRequest) -> AuthorizeResponse:
        now = clock.now()
        with engine.begin() as conn:
            res = resolve_entitlement(
                conn,
                org_id=req.org_id,
                workspace_id=req.workspace_id,
                feature=req.feature,
                now=now,
            )
            allowed, reason = evaluate_with_shadow(
                conn,
                org_id=req.org_id,
                workspace_id=req.workspace_id,
                principal_id=req.principal_id,
                feature=req.feature,
                action=req.action,
                entitlement_allowed=res.allowed,
                entitlement_reason=res.reason,
                now=now,
            )
            eff_limit = res.effective_limit if allowed else 0
            pii_ct, pii_nonce = encrypt_audit_pii_snapshot(
                conn,
                org_id=req.org_id,
                principal_id=req.principal_id,
                record_id=f"{req.org_id}:{req.workspace_id}:{req.principal_id}",
            )
            decision_id, _ = append_audit_event(
                conn,
                org_id=req.org_id,
                workspace_id=req.workspace_id,
                principal_id=req.principal_id,
                event_type="AUTHORIZE",
                decision_allowed=allowed,
                reason=reason,
                created_at=now,
                payload={
                    "workspace_id": req.workspace_id,
                    "principal_id": req.principal_id,
                    "feature": req.feature,
                    "action": req.action,
                    "allowed": allowed,
                    "effective_limit": eff_limit,
                    "reason": reason,
                },
                pii_ciphertext=pii_ct,
                pii_nonce=pii_nonce,
            )
        return AuthorizeResponse(
            allowed=allowed,
            decision_id=decision_id,
            org_id=req.org_id,
            workspace_id=req.workspace_id,
            principal_id=req.principal_id,
            feature=req.feature,
            action=req.action,
            reason=reason,
            effective_limit=eff_limit,
            api_version="v1",
        )

    app.include_router(build_v2_router(engine, clock))
    return app


app = create_app()
