# SPDX-License-Identifier: MIT
"""Pydantic schemas for frozen V1 authorization and V2 maintenance waves."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class AuthorizeRequest(BaseModel):
    org_id: str = Field(min_length=1, max_length=32)
    workspace_id: str = Field(min_length=1, max_length=32)
    principal_id: str = Field(min_length=1, max_length=32)
    feature: str = Field(min_length=1, max_length=64)
    action: str = Field(min_length=1, max_length=32)


class AuthorizeResponse(BaseModel):
    """Frozen V1 response contract: keys and types must remain unchanged."""

    allowed: bool
    decision_id: str
    org_id: str
    workspace_id: str
    principal_id: str
    feature: str
    action: str
    reason: str
    effective_limit: int
    api_version: Literal["v1"] = "v1"


class OverrideUpsertRequest(BaseModel):
    org_id: str = Field(min_length=1, max_length=32)
    workspace_id: str | None = Field(default=None, max_length=32)
    feature: str = Field(min_length=1, max_length=64)
    effect: Literal["allow", "deny", "hard_deny"]
    limit_value: int | None = None
    cap_enforced: bool = False
    effective_from: str | None = None
    expires_at: str | None = None


class EffectiveEntitlementResponse(BaseModel):
    org_id: str
    workspace_id: str
    feature: str
    allowed: bool
    effective_limit: int
    winning_scope: str
    reason: str
    layers: list[dict[str, Any]]


class ClockAdvanceRequest(BaseModel):
    seconds: float


class ProrationPreviewRequest(BaseModel):
    org_id: str = Field(min_length=1, max_length=32)
    new_plan_id: str = Field(min_length=1, max_length=32)
    new_seats: int
    effective_at: str | None = None


class ProrationApplyRequest(ProrationPreviewRequest):
    idempotency_key: str = Field(min_length=1, max_length=128)


class ProrationResponse(BaseModel):
    adjustment_id: str | None = None
    idempotency_key: str | None = None
    org_id: str
    old_plan_id: str
    new_plan_id: str
    old_seats: int
    new_seats: int
    period_start: str
    period_end: str
    effective_at: str
    remaining_seconds: int
    total_seconds: int
    unused_credit_usd: str
    new_charge_usd: str
    net_delta_usd: str
    replayed: bool = False


class RbacBindingUpsertRequest(BaseModel):
    org_id: str = Field(min_length=1, max_length=32)
    workspace_id: str = Field(min_length=1, max_length=32)
    principal_id: str = Field(min_length=1, max_length=32)
    role_v2: Literal[
        "org_owner",
        "workspace_admin",
        "workspace_operator",
        "finance_viewer",
        "security_auditor",
        "restricted_guest",
    ]


class RbacCutoverRequest(BaseModel):
    min_samples: int = 10


class ContactUpdateRequest(BaseModel):
    contact_name: str = Field(min_length=1, max_length=128)
    contact_email: str = Field(min_length=3, max_length=160)
    billing_address: str = Field(min_length=1, max_length=256)
