# SPDX-License-Identifier: MIT
"""V2 maintenance wave HTTP routers (entitlements, proration, RBAC shadow, GDPR vault)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from sqlalchemy import Engine

from app.audit_chain import verify_audit_chain
from app.clock import VirtualClock, parse_utc
from app.entitlement_tree import resolve_entitlement, upsert_override
from app.proration_calc import apply_proration, preview_proration, reconcile_org_invoice
from app.rbac_shadow import (
    cutover_org_rbac,
    get_shadow_report,
    rollback_org_rbac,
    upsert_v2_binding,
)
from app.schemas import (
    ClockAdvanceRequest,
    ContactUpdateRequest,
    EffectiveEntitlementResponse,
    OverrideUpsertRequest,
    ProrationApplyRequest,
    ProrationPreviewRequest,
    RbacBindingUpsertRequest,
    RbacCutoverRequest,
)
from app.tenant_vault import (
    TenantErasedError,
    erase_tenant_crypto,
    read_tenant_contact,
    update_tenant_contact,
)


def _call_service(fn: Callable[[], Any], *, erased_status: int = 409, org_id: str = "") -> Any:
    try:
        return fn()
    except TenantErasedError as exc:
        if erased_status == 410:
            return JSONResponse(status_code=410, content={"erased": True, "org_id": org_id})
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except NotImplementedError as exc:
        raise HTTPException(status_code=501, detail=str(exc)) from exc


def build_v2_router(engine: Engine, clock: VirtualClock) -> APIRouter:
    router = APIRouter(prefix="/v2")

    @router.post("/clock/advance")
    def clock_advance(req: ClockAdvanceRequest) -> dict[str, Any]:
        if req.seconds <= 0:
            raise HTTPException(status_code=422, detail="seconds must be positive")
        return {"clock_iso": clock.advance(req.seconds).isoformat()}

    @router.put("/entitlements/overrides")
    def put_override(req: OverrideUpsertRequest) -> dict[str, Any]:
        if req.limit_value is not None and req.limit_value < 0:
            raise HTTPException(status_code=422, detail="limit_value must be non-negative")
        eff_from = parse_utc(req.effective_from) if req.effective_from else None
        exp_at = parse_utc(req.expires_at) if req.expires_at else None

        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return upsert_override(
                    conn,
                    org_id=req.org_id,
                    workspace_id=req.workspace_id,
                    feature=req.feature,
                    effect=req.effect,
                    limit_value=req.limit_value,
                    cap_enforced=req.cap_enforced,
                    effective_from=eff_from,
                    expires_at=exp_at,
                    now=clock.now(),
                )

        return _call_service(_run)

    @router.get("/entitlements/effective", response_model=EffectiveEntitlementResponse)
    def get_effective(
        org_id: str = Query(...),
        workspace_id: str = Query(...),
        feature: str = Query(...),
    ) -> EffectiveEntitlementResponse:
        with engine.connect() as conn:
            res = resolve_entitlement(
                conn, org_id=org_id, workspace_id=workspace_id, feature=feature, now=clock.now()
            )
        return EffectiveEntitlementResponse(
            org_id=org_id,
            workspace_id=workspace_id,
            feature=feature,
            allowed=res.allowed,
            effective_limit=res.effective_limit,
            winning_scope=res.winning_scope,
            reason=res.reason,
            layers=res.layers,
        )

    @router.post("/billing/proration/preview")
    def post_proration_preview(req: ProrationPreviewRequest) -> dict[str, Any]:
        eff_at = parse_utc(req.effective_at) if req.effective_at else clock.now()

        def _run() -> dict[str, Any]:
            with engine.connect() as conn:
                return preview_proration(
                    conn,
                    org_id=req.org_id,
                    new_plan_id=req.new_plan_id,
                    new_seats=req.new_seats,
                    effective_at=eff_at,
                )

        return _call_service(_run)

    @router.post("/billing/proration/apply")
    def post_proration_apply(req: ProrationApplyRequest) -> dict[str, Any]:
        eff_at = parse_utc(req.effective_at) if req.effective_at else clock.now()

        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return apply_proration(
                    conn,
                    org_id=req.org_id,
                    new_plan_id=req.new_plan_id,
                    new_seats=req.new_seats,
                    effective_at=eff_at,
                    idempotency_key=req.idempotency_key,
                    now=clock.now(),
                )

        return _call_service(_run)

    @router.get("/billing/invoices/{org_id}/reconcile")
    def get_invoice_reconcile(org_id: str) -> dict[str, Any]:
        return _call_service(lambda: _read_reconcile(engine, org_id))

    @router.put("/rbac/bindings")
    def put_rbac_binding(req: RbacBindingUpsertRequest) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return upsert_v2_binding(
                    conn,
                    org_id=req.org_id,
                    workspace_id=req.workspace_id,
                    principal_id=req.principal_id,
                    role_v2=req.role_v2,
                    now=clock.now(),
                )

        return _call_service(_run)

    @router.get("/rbac/orgs/{org_id}/shadow-report")
    def get_rbac_shadow(org_id: str) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with engine.connect() as conn:
                return get_shadow_report(conn, org_id=org_id)

        return _call_service(_run)

    @router.post("/rbac/orgs/{org_id}/cutover")
    def post_rbac_cutover(org_id: str, req: RbacCutoverRequest) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return cutover_org_rbac(
                    conn, org_id=org_id, min_samples=req.min_samples, now=clock.now()
                )

        return _call_service(_run)

    @router.post("/rbac/orgs/{org_id}/rollback")
    def post_rbac_rollback(org_id: str) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return rollback_org_rbac(conn, org_id=org_id, now=clock.now())

        return _call_service(_run)

    @router.get("/vault/orgs/{org_id}/contact")
    def get_org_contact(org_id: str) -> Any:
        def _run() -> dict[str, Any]:
            with engine.connect() as conn:
                return read_tenant_contact(conn, org_id=org_id)

        return _call_service(_run, erased_status=410, org_id=org_id)

    @router.put("/vault/orgs/{org_id}/contact")
    def put_org_contact(org_id: str, req: ContactUpdateRequest) -> Any:
        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return update_tenant_contact(
                    conn,
                    org_id=org_id,
                    contact_name=req.contact_name,
                    contact_email=req.contact_email,
                    billing_address=req.billing_address,
                    now=clock.now(),
                )

        return _call_service(_run, erased_status=410, org_id=org_id)

    @router.post("/vault/orgs/{org_id}/erase")
    def post_org_erase(org_id: str) -> dict[str, Any]:
        def _run() -> dict[str, Any]:
            with engine.begin() as conn:
                return erase_tenant_crypto(conn, org_id=org_id, now=clock.now())

        return _call_service(_run)

    @router.get("/audit/verify-chain")
    def get_verify_chain() -> dict[str, Any]:
        with engine.connect() as conn:
            return verify_audit_chain(conn)

    return router


def _read_reconcile(engine: Engine, org_id: str) -> dict[str, Any]:
    with engine.connect() as conn:
        return reconcile_org_invoice(conn, org_id=org_id)
