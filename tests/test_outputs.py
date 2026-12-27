# SPDX-License-Identifier: MIT
"""Behavior-only multi-wave pytest verifier for saas_entitlement_maint_harbor (M1-M4)."""

from __future__ import annotations

from typing import Any

from wave3_checks import run_m3_proration_checks, run_m3_rbac_shadow_checks
from wave4_checks import run_m4_gdpr_erasure_checks
from wave12_checks import run_m1_checks, run_m2_checks


def test_m1_seed_frozen_v1_authorize_and_audit_chain(seeded_db: dict[str, Any]) -> None:
    """M1: Seed=171502 counts, frozen V1 /v1/authorize contract, clock, and SHA-256 chain."""
    run_m1_checks(seeded_db)


def test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation(
    seeded_db: dict[str, Any],
) -> None:
    """M2: Plan -> Org -> Workspace overrides, hard_deny, org caps, expiry, and isolation."""
    _ = seeded_db
    run_m2_checks()


def test_m3_exact_decimal_proration_coupling_and_reconciliation(
    seeded_db: dict[str, Any],
) -> None:
    """M3a: Exact Decimal ROUND_HALF_EVEN sub-day proration, idempotency, Wave 2 coupling."""
    _ = seeded_db
    run_m3_proration_checks()


def test_m3_rbac_shadow_non_mutating_cutover_and_rollback(seeded_db: dict[str, Any]) -> None:
    """M3b: Shadow RBAC never mutates live V1, cutover parity gate, enforcement, and rollback."""
    _ = seeded_db
    run_m3_rbac_shadow_checks()


def test_m4_gdpr_dek_erasure_aead_and_unbroken_v1_audit_chain(
    seeded_db: dict[str, Any],
) -> None:
    """M4: AES-256-GCM AAD vault, atomic DEK erasure, zero PII left, unbroken V1 + audit chain."""
    _ = seeded_db
    run_m4_gdpr_erasure_checks()
