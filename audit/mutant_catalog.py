# SPDX-License-Identifier: MIT
"""Catalog of 24 fast domain/AST mutants spanning Waves 1-4 of saas_entitlement_maint_harbor."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class MutantSpec:
    mutant_id: str
    module: str
    rel_path: str
    description: str
    old_snippet: str
    new_snippet: str
    pytest_expr: str


MUTANTS: tuple[MutantSpec, ...] = (
    MutantSpec(
        "M01", "audit_chain", "app/audit_chain.py",
        "Disable prev_hash chain continuity check in verify_audit_chain.",
        "if prev_hash != expected_prev:",
        "if False:",
        "test_m1_seed_frozen_v1_authorize_and_audit_chain",
    ),
    MutantSpec(
        "M02", "audit_chain", "app/audit_chain.py",
        "Omit prev_hash from SHA-256 entry_hash computation.",
        'f"{seq}|{prev_hash}|{org_id}|{event_type}|{decision_id}|{payload_digest}|{ts_iso}"',
        'f"{seq}|0|{org_id}|{event_type}|{decision_id}|{payload_digest}|{ts_iso}"',
        "test_m1_seed_frozen_v1_authorize_and_audit_chain",
    ),
    MutantSpec(
        "M03", "clock", "app/clock.py",
        "Allow negative backward VirtualClock.advance without raising ValueError.",
        "if seconds < 0:",
        "if seconds < -999999:",
        "test_m1_seed_frozen_v1_authorize_and_audit_chain",
    ),
    MutantSpec(
        "M04", "authorize_api", "app/authorize_api.py",
        "Return non-zero effective_limit on denied frozen V1 /v1/authorize response.",
        "eff_limit = res.effective_limit if allowed else 0",
        "eff_limit = res.effective_limit if allowed else 1",
        "test_m1_seed_frozen_v1_authorize_and_audit_chain",
    ),
    MutantSpec(
        "M05", "entitlement_tree", "app/entitlement_tree.py",
        "Bypass tenant_erased guard in resolve_entitlement.",
        'if org_status == "erased":',
        "if False:",
        "test_m4_gdpr_dek_erasure_aead_and_unbroken_v1_audit_chain",
    ),
    MutantSpec(
        "M06", "entitlement_tree", "app/entitlement_tree.py",
        "Skip cross-tenant workspace ownership check in resolve_entitlement.",
        "if ws_row is None or str(ws_row[0]) != org_id:",
        "if ws_row is None:",
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M07", "entitlement_tree", "app/entitlement_tree.py",
        "Allow workspace allow override to bypass org hard_deny guardrail.",
        'if org_hard_deny:\n'
        '            return EntitlementResolution(False, 0, "org", "org_hard_deny", layers)',
        'if False:\n'
        '            return EntitlementResolution(False, 0, "org", "org_hard_deny", layers)',
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M08", "entitlement_tree", "app/entitlement_tree.py",
        "Skip org cap_enforced limit clamping for workspace overrides.",
        "if org_cap is not None:\n                candidate = min(candidate, org_cap)",
        "if False:\n                candidate = min(candidate, org_cap)",
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M09", "entitlement_tree", "app/entitlement_tree.py",
        "Ignore effective_from future start window on entitlement overrides.",
        "if effective_from is not None and parse_utc(effective_from) > now:",
        "if False:",
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M10", "entitlement_tree", "app/entitlement_tree.py",
        "Ignore expires_at expiration cutoff on entitlement overrides.",
        "if expires_at is not None and parse_utc(expires_at) <= now:",
        "if False:",
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M11", "entitlement_tree", "app/entitlement_tree.py",
        "Skip cross-tenant workspace ownership validation in upsert_override.",
        "if ws is None or str(ws[0]) != org_id:",
        "if ws is None:",
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M12", "entitlement_tree", "app/entitlement_tree.py",
        "Leave workspace deny override allowed=True instead of denying.",
        'if effect in ("deny", "hard_deny"):\n            eff_allowed, eff_limit = False, 0',
        'if effect in ("deny", "hard_deny"):\n            eff_allowed, eff_limit = True, 0',
        "test_m2_hierarchical_overrides_hard_deny_caps_expiry_and_isolation",
    ),
    MutantSpec(
        "M13", "proration_math", "app/proration_math.py",
        "Replace ROUND_HALF_EVEN with ROUND_HALF_UP in quantize_usd.",
        "q = amount.quantize(CENT, rounding=ROUND_HALF_EVEN)",
        'q = amount.quantize(CENT, rounding="ROUND_HALF_UP")',
        "test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    MutantSpec(
        "M14", "proration_math", "app/proration_math.py",
        "Use binary float division instead of exact Decimal ratio in proration.",
        "unused_credit = quantize_usd(-(old_rate * rem_dec / total_dec))\n"
        "    new_charge = quantize_usd(new_rate * rem_dec / total_dec)",
        'unused_credit = Decimal(\n'
        '        f"{-round(float(old_rate) * (remaining_seconds / total_seconds), 2):.2f}"\n'
        '    )\n'
        '    new_charge = Decimal(\n'
        '        f"{round(float(new_rate) * (remaining_seconds / total_seconds), 2):.2f}"\n'
        '    )',
        "test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    MutantSpec(
        "M15", "proration_math", "app/proration_math.py",
        "Truncate remaining period to whole days instead of exact UTC seconds.",
        "remaining_seconds = int((period_end - effective_at).total_seconds())",
        "remaining_seconds = (period_end - effective_at).days * 86400",
        "test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    MutantSpec(
        "M16", "proration_calc", "app/proration_calc.py",
        "Skip idempotency_key deduplication replay check in apply_proration.",
        "if existing is not None:",
        "if False:",
        "test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    MutantSpec(
        "M17", "proration_calc", "app/proration_calc.py",
        "Skip updating organizations.plan_id on proration apply (breaks Wave 2 coupling).",
        'text("UPDATE organizations SET plan_id = :p WHERE org_id = :org_id")',
        'text("UPDATE organizations SET plan_id = plan_id WHERE org_id = :org_id")',
        "test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    MutantSpec(
        "M18", "proration_calc", "app/proration_calc.py",
        "Skip updating open invoice proration_delta_usd on proration apply.",
        "if inv is not None:",
        "if False:",
        "test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    MutantSpec(
        "M19", "rbac_shadow", "app/rbac_shadow.py",
        "Mutate live V1 decision using V2 result while organization is in shadow mode.",
        "        return v1_allowed, v1_reason\n    return v2_allowed, v2_reason",
        "        return v2_allowed, v2_reason\n    return v2_allowed, v2_reason",
        "test_m3_rbac_shadow_non_mutating_cutover_and_rollback",
    ),
    MutantSpec(
        "M20", "rbac_shadow", "app/rbac_shadow.py",
        "Allow RBAC cutover when shadow mismatch_count > 0.",
        'if report["total_evaluations"] < min_samples or report["mismatch_count"] > 0:',
        'if report["total_evaluations"] < min_samples:',
        "test_m3_rbac_shadow_non_mutating_cutover_and_rollback",
    ),
    MutantSpec(
        "M21", "rbac_shadow", "app/rbac_shadow.py",
        "Allow RBAC cutover before min_samples threshold is reached.",
        'if report["total_evaluations"] < min_samples or report["mismatch_count"] > 0:',
        'if report["mismatch_count"] > 0:',
        "test_m3_rbac_shadow_non_mutating_cutover_and_rollback",
    ),
    MutantSpec(
        "M22", "rbac_shadow", "app/rbac_shadow.py",
        "Fail to revert rbac_mode to shadow during rollback_org_rbac.",
        'text("UPDATE organizations SET rbac_mode = \'shadow\' WHERE org_id = :org_id")',
        'text("UPDATE organizations SET rbac_mode = \'enforced\' WHERE org_id = :org_id")',
        "test_m3_rbac_shadow_non_mutating_cutover_and_rollback",
    ),
    MutantSpec(
        "M23", "vault_crypto", "app/vault_crypto.py",
        "Omit tenant/record AEAD associated data binding in AES-256-GCM vault.",
        'return f"{org_id}:{record_type}:{record_id}".encode()',
        "return None",
        "test_m4_gdpr_dek_erasure_aead_and_unbroken_v1_audit_chain",
    ),
    MutantSpec(
        "M24", "tenant_vault", "app/tenant_vault.py",
        "Retain wrapped DEK in tenant_deks during GDPR crypto-erasure.",
        '"UPDATE tenant_deks SET dek_wrapped = NULL, wrap_nonce = NULL, "',
        '"UPDATE tenant_deks SET wrap_nonce = wrap_nonce, "',
        "test_m4_gdpr_dek_erasure_aead_and_unbroken_v1_audit_chain",
    ),
)
