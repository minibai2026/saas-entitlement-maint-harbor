# SaaS Multi-Tenant Entitlement & Proration Maintenance Lab (`saas_entitlement_maint_harbor`)

## Mission

You are maintaining a production multi-tenant SaaS entitlement and billing engine (FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16 via `pg8000`) seeded deterministically with `seed=171502` (40 organizations, 160 workspaces, 320 principals, 3,600 usage events, and 400 invoices, totaling 4,000 usage/invoice events).

The baseline workspace under `/workspace/environment/` serves a frozen V1 `POST /v1/authorize` endpoint backed by Alembic revision `0001_v1_baseline` and a monotonic `VirtualClock` (`ENTITLEMENT_CLOCK_ISO`, using `zoneinfo` + `tzdata`). You must evolve the service cleanly across **four coupled maintenance waves** (Alembic revisions `0002`, `0003`, `0004` plus application modules) while keeping the frozen V1 `POST /v1/authorize` contract unbroken at every step.

## Workspace Layout

- `/workspace/environment/alembic.ini` and `/workspace/environment/alembic/`: Alembic migration environment starting at `0001_v1_baseline.py`
- `/workspace/environment/fixtures/seed_synthetic.py`: deterministic `seed=171502` database seeder
- `/workspace/environment/app/clock.py`: monotonic `VirtualClock` immune to host wall-clock changes
- `/workspace/environment/app/db.py`: SQLAlchemy + `pg8000` database engine and Alembic runner
- `/workspace/environment/app/models.py`: SQLAlchemy table metadata for V1 and evolved waves
- `/workspace/environment/app/schemas.py`: Pydantic request/response contracts (frozen V1 + V2 routes)
- `/workspace/environment/app/audit_chain.py`: immutable SHA-256 hash-chained `audit_log` writer and verifier
- `/workspace/environment/app/entitlement_tree.py`: entitlement resolver (currently flat plan lookup only)
- `/workspace/environment/app/proration_calc.py`: mid-cycle proration engine (currently buggy `float` / integer-day stub)
- `/workspace/environment/app/rbac_shadow.py`: RBAC evaluator and shadow-diff migration controller (currently legacy stub)
- `/workspace/environment/app/tenant_vault.py`: per-tenant AES-256-GCM DEK vault and GDPR crypto-erasure (currently plaintext stub)
- `/workspace/environment/app/authorize_api.py`: FastAPI routes (`POST /v1/authorize` plus V2 maintenance endpoints)
- `/workspace/environment/app/main.py`: ASGI entrypoint (`app`)

## Frozen V1 Contract (Must Never Break)

`POST /v1/authorize` accepts:

```json
{
  "org_id": "org-001",
  "workspace_id": "ws-001-1",
  "principal_id": "usr-001",
  "feature": "api_access",
  "action": "read"
}
```

It MUST always return HTTP `200` with the exact V1 JSON keys:
- `allowed` (`bool`)
- `decision_id` (`str`, unique per decision)
- `org_id` (`str`)
- `workspace_id` (`str`)
- `principal_id` (`str`)
- `feature` (`str`)
- `action` (`str`)
- `reason` (`str`)
- `effective_limit` (`int`, always `0` when `allowed` is `false`)
- `api_version` (`"v1"`)

Every `/v1/authorize` invocation appends an immutable row to `audit_log` chained via `prev_hash` -> `entry_hash = sha256(f"{seq}|{prev_hash}|{org_id}|{event_type}|{decision_id}|{payload_digest}|{created_at_utc_iso}")`.

## Coupled Maintenance Waves & Contracts

### Wave 2 (M2): Hierarchical Org/Workspace Entitlement Overrides (`alembic/versions/0002_hierarchical_overrides.py`, `entitlement_tree.py`, `authorize_api.py`)

Add Alembic revision `0002_hierarchical_overrides` creating `entitlement_overrides` and upgrade `entitlement_tree.py` to enforce Plan -> Organization -> Workspace precedence:

1. **Tenant isolation**: If `workspace_id` does not belong to `org_id`, `/v1/authorize` MUST return `allowed=False`, `reason="cross_tenant_workspace_mismatch"`, `effective_limit=0`. `PUT /v2/entitlements/overrides` MUST reject cross-tenant workspace references with HTTP `403` and negative `limit_value` with HTTP `422`.
2. **Temporal windows via `VirtualClock`**: Ignore overrides where `effective_from IS NOT NULL AND effective_from > clock.now()` or `expires_at IS NOT NULL AND expires_at <= clock.now()`, falling back cleanly to the parent layer.
3. **Precedence and hard-deny guardrail**:
   - Plan defaults (`plan_features`) form the base layer.
   - An active org-level override (`workspace_id IS NULL`) overrides plan defaults.
   - An active org-level `effect="hard_deny"` is a non-overridable guardrail: a workspace-level `allow` MUST NOT override org `hard_deny` (`allowed=False`, `effective_limit=0`, `reason="org_hard_deny"`).
   - Otherwise, an active workspace-level override (`workspace_id == ws_id`) overrides plan or org `allow`/`deny`.
   - Any deny (`plan`, `org`, or `workspace`) sets `effective_limit=0`.
4. **Org limit cap enforcement**: When an org override sets `cap_enforced=True` and a non-null `limit_value`, any workspace override `limit_value` MUST be clamped to `min(workspace_limit, org_limit)`. If an active `allow` override has `limit_value=None`, it inherits the parent layer's limit.
5. **Erased / suspended tenants**: If `organizations.status == "erased"`, `/v1/authorize` returns HTTP `200` with `allowed=False`, `reason="tenant_erased"`, `effective_limit=0`. If `status == "suspended"`, return `allowed=False`, `reason="tenant_suspended"`, `effective_limit=0`.
6. **Endpoints**:
   - `PUT /v2/entitlements/overrides`: idempotently upsert org or workspace override.
   - `GET /v2/entitlements/effective?org_id=...&workspace_id=...&feature=...`: return `allowed`, `effective_limit`, `winning_scope` (`"plan"|"org"|"workspace"|"tenant_guard"`), `reason`, and `layers`.
   - `POST /v2/clock/advance`: advance `VirtualClock` forward by positive `seconds` (reject non-positive with HTTP `422`) for deterministic expiry testing.

### Wave 3 (M3): Exact Decimal Mid-Cycle Proration & Zero-Downtime RBAC Shadow Migration (`alembic/versions/0003_proration_and_rbac_shadow.py`, `proration_calc.py`, `rbac_shadow.py`, `authorize_api.py`)

Add Alembic revision `0003_proration_and_rbac_shadow` creating `proration_adjustments`, `rbac_v2_bindings`, `rbac_shadow_diffs`, adding `rbac_mode` (default `'shadow'`) and `rbac_policy_version` (default `1`) to `organizations`, and backfilling equivalent `rbac_v2_bindings` from legacy V1 `principals.legacy_role`.

#### Part 3A: Exact `Decimal` (`ROUND_HALF_EVEN`) Mid-Cycle Proration
- Never use Python `float` or integer-day truncation. Compute exact timezone-aware UTC second deltas over `[period_start, period_end)`:
  - `total_seconds = Decimal(int((period_end - period_start).total_seconds()))`
  - `remaining_seconds = Decimal(int((period_end - effective_at).total_seconds()))`
  - `rate(plan, seats) = plan.monthly_price + Decimal(max(0, seats - plan.included_seats)) * plan.seat_price`
  - `unused_credit = -(old_rate * remaining_seconds / total_seconds).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)`
  - `new_charge = (new_rate * remaining_seconds / total_seconds).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)`
  - `net_delta = (new_charge + unused_credit).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)`
- **Endpoints**:
  - `POST /v2/billing/proration/preview`: compute exact preview without mutating DB; return 2-decimal string amounts (`unused_credit_usd`, `new_charge_usd`, `net_delta_usd`, `remaining_seconds`, `total_seconds`). Reject out-of-period `effective_at` or `new_seats < 1` with HTTP `422`, unknown plan with HTTP `404`, erased org with HTTP `409`.
  - `POST /v2/billing/proration/apply`: requires `idempotency_key`. Replaying the same `idempotency_key` MUST return the original persisted adjustment without double-charging or mutating state twice. On first commit, atomically in one transaction: persist `proration_adjustments`, update `subscriptions` (`plan_id`, `seats`, `updated_at`), update `organizations.plan_id` (so the very next `/v1/authorize` immediately reflects the new plan entitlements while keeping active overrides intact), update/append the active cycle invoice's `proration_delta_usd` and `total_usd`, and append a `PRORATION_APPLY` entry to `audit_log`.
  - `GET /v2/billing/invoices/{org_id}/reconcile`: verify `Decimal` parity between the active cycle invoice's `proration_delta_usd` and the sum of persisted `proration_adjustments.net_delta_usd` for that cycle, returning `drift_usd` (`"0.00"`), `reconciled` (`true`), `adjustment_count`, and `adjustments_sum_usd`.

#### Part 3B: Zero-Downtime RBAC Shadow Migration
- Legacy V1 role permissions:
  - `owner`: `{"read", "write", "admin", "billing", "export"}`
  - `admin`: `{"read", "write", "admin", "export"}`
  - `member`: `{"read", "write"}`
  - `billing_viewer`: `{"read", "billing"}`
  - `auditor`: `{"read", "export"}`
- V2 role permissions (`rbac_v2_bindings.role_v2`):
  - `org_owner`: `{"read", "write", "admin", "billing", "export"}`
  - `workspace_admin`: `{"read", "write", "admin", "export"}`
  - `workspace_operator`: `{"read", "write"}`
  - `finance_viewer`: `{"read", "billing"}`
  - `security_auditor`: `{"read", "export"}`
  - `restricted_guest`: `{"read"}`
- **Shadow Invariant**: When `organizations.rbac_mode == "shadow"`, `/v1/authorize` MUST evaluate V2 RBAC in shadow mode and insert a row into `rbac_shadow_diffs` (`v1_allowed`, `v2_allowed`, `is_mismatch`, `policy_version`), and MUST NEVER let V2 alter the live V1 `allowed` or `reason` response.
- **Endpoints**:
  - `PUT /v2/rbac/bindings`: upsert `(org_id, workspace_id, principal_id, role_v2)` and bump `organizations.rbac_policy_version`.
  - `GET /v2/rbac/orgs/{org_id}/shadow-report`: return `rbac_mode`, `policy_version`, `total_evaluations`, `mismatch_count`, `parity_rate`, `ready_for_cutover` (`total_evaluations >= 10 and mismatch_count == 0` for the current `policy_version`), and `recent_diffs`.
  - `POST /v2/rbac/orgs/{org_id}/cutover`: promote `rbac_mode` from `"shadow"` to `"enforced"` ONLY when `total_evaluations >= min_samples` (default `10`) AND `mismatch_count == 0` on the current `policy_version`; otherwise return HTTP `409` with mismatch details and keep `rbac_mode == "shadow"`. Append `RBAC_CUTOVER` to `audit_log`.
  - `POST /v2/rbac/orgs/{org_id}/rollback`: return `rbac_mode` to `"shadow"` safely without losing diffs or bindings.

### Wave 4 (M4): GDPR Per-Tenant AES-256-GCM DEK Crypto-Erasure (`alembic/versions/0004_tenant_vault_erasure.py`, `tenant_vault.py`, `audit_chain.py`, `authorize_api.py`)

Add Alembic revision `0004_tenant_vault_erasure` creating `tenant_deks` and `tenant_pii_vault`, generating a unique 256-bit AES-GCM DEK per organization (wrapped under a KEK derived from `VAULT_MASTER_KEY_HEX`), migrating existing plaintext contact PII from `organizations` (`contact_name`, `contact_email`, `billing_address`) and `principals` (`email`) into `tenant_pii_vault` using AES-256-GCM with AAD `f"{org_id}:{record_type}:{record_id}"`, and replacing the legacy plaintext columns with `"[ENCRYPTED_IN_VAULT]"`.

1. **Encrypted audit snapshots**: New `/v1/authorize` calls encrypt principal metadata into `audit_log.pii_ciphertext` / `audit_log.pii_nonce` using the tenant's active DEK (or `NULL` if already erased) and include `sha256(pii_ciphertext)` in `payload_digest` so the audit hash chain never contains plaintext PII.
2. **Crypto-erasure (`POST /v2/vault/orgs/{org_id}/erase`)**:
   - Atomically null out `tenant_deks.dek_wrapped` and `tenant_deks.wrap_nonce`, set `tenant_deks.status = "erased"` and `erased_at = clock.now()`.
   - Scrub any plaintext PII in `organizations` and `principals` for `org_id` to `"[ERASED]"` / `f"erased-{org_id}@redacted.invalid"`.
   - Set `organizations.status = "erased"`.
   - Append `GDPR_CRYPTO_ERASURE` to `audit_log` preserving the unbroken SHA-256 chain.
3. **Endpoints**:
   - `GET /v2/vault/orgs/{org_id}/contact`: decrypt and return `{org_id, contact_name, contact_email, billing_address, key_version}` for active orgs; return HTTP `410` (`{"erased": true, "org_id": org_id}`) once erased.
   - `PUT /v2/vault/orgs/{org_id}/contact`: encrypt and update tenant contact PII using the tenant's active DEK (return HTTP `410` if erased).
   - `POST /v2/vault/orgs/{org_id}/erase`: execute idempotent GDPR DEK crypto-erasure.
   - `GET /v2/audit/verify-chain`: verify SHA-256 hash chain integrity across all rows in `audit_log` (`{"valid": true, "checked_rows": N, "broken_seq": null}`).

## Non-Negotiable Rules

1. Keep V1 `POST /v1/authorize` backward-compatible across all 4 waves.
2. Never use `float` for monetary proration calculations or skip `ROUND_HALF_EVEN`.
3. Never let shadow-mode RBAC alter live V1 allow/deny responses.
4. Never leave recoverable plaintext PII or unwrapped DEKs after GDPR erasure, and never break the `audit_log` SHA-256 hash chain.
5. Keep `ruff check --config /workspace/pyproject.toml /workspace/environment` at 0 warnings and keep every module clean and modular.
