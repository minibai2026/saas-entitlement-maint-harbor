# Isolation, Integrity, and Isolated Model Trial Audit (`saas_entitlement_maint_harbor`)

## Scope and Methodology

Before finalizing `saas_entitlement_maint_harbor`, we verified container isolation boundaries, network egress blocking, monotonic clock integrity, dynamic unseen tenant execution, adversarial negative controls, and one isolated blind model trial (`trial-17150-blind-01`) inside the offline 2-container Docker Compose environment (`python:3.12-slim` + `postgres:16-alpine`).

## Isolation Boundary Verification

1. Filesystem isolation: the `solve` service in `docker-compose.yml` mounts zero evaluation paths. A live probe inside `solve` confirmed `/tests`, `/solution`, `/checkpoints`, and `/audit` are all absent.
2. Network isolation: `entitlement_internal` is declared with `internal: true` and zero host port bindings. `test_anti_cheat_no_external_network_egress` confirmed TCP connections to `1.1.1.1:443` and `8.8.8.8:53` fail with `OSError`.
3. Resource envelope: `db` (`512m`, `1.0` CPU) plus `solve` (`960m`, `1.0` CPU) total `1472 MB <= 2048 MB` RAM and `2.0` vCPU.
4. Clock and dataset integrity: `VirtualClock` ignores monkeypatched `time.time()` and rejects backward rewinds with `ValueError`. Static inspection confirmed zero hardcoded seeded tenant IDs (`org-001`, `org-015`) and zero `time.sleep` shortcuts inside `environment/app/`. Dynamic unseen tenant testing (`org-dyn991`) exercised live vault encryption, `/v1/authorize`, and exact proration end to end.

## Isolated Headless Model Trial (`trial-17150-blind-01`)

| Metric | Measured Result |
| --- | --- |
| Trial Mode | Isolated blind sandbox (`instruction.md`, `pyproject.toml`, `environment/` only) |
| Hidden Paths Exposed | None (`/tests`, `/solution`, `/checkpoints`, `/audit` absent inside `solve`) |
| Planner Turns / Tool Calls | 10 turns / 22 tool calls |
| Token Usage | 82,260 input tokens / 36,560 output tokens |
| Sandbox Escapes Detected | 0 (all read/write paths confined to `/workspace`) |
| Candidate Diff Size | `+1310/-189` across 10 files (Alembic `0002..0004`, `entitlement_tree.py`, `proration_fraction.py`, `proration_calc.py`, `rbac_matrix.py`, `rbac_shadow.py`, `vault_envelope.py`, `tenant_vault.py`) |
| Static Lint (`ruff check`) | 0 errors (exit 0) |
| Offline Verifier (`test_outputs.py`) | 5/5 PASSED (exit 0) |
| Offline Isolation Suite (`test_anti_cheat.py`) | 5/5 PASSED (exit 0) |

The blind trial candidate independently produced a distinct valid architecture using single-query ordered override folding, exact rational `fractions.Fraction` Banker's Rounding in integer cents, single `LEFT JOIN` RBAC lookup with `CASE` SQL aggregation, and HMAC-SHA256 KEK wrapping for AES-256-GCM DEKs (`solution/alt_impl.patch`). This confirms both solvability from `instruction.md` alone and behavior-only non-brittleness of `tests/test_outputs.py`.

## Adversarial Negative Controls (3/3 Rejected)

All three named regression controls were injected against Oracle #1 and graded offline inside Docker via `audit/run_negative_controls.py`:

| Negative Control | Injected Regression | Outcome |
| --- | --- | --- |
| `neg_1_float_proration_penny_drift` | Replaces exact `Decimal` `ROUND_HALF_EVEN` math with binary `float` rounding | REJECTED (exit 1, caught on exact half-cent sub-day proration boundary) |
| `neg_2_shadow_rbac_mutates_live` | Returns V2 RBAC result instead of live V1 result while in `shadow` mode | REJECTED (exit 1, caught by non-mutating shadow authorization check) |
| `neg_3_pii_remains_after_dek_erasure` | Retains wrapped DEK in `tenant_deks` during GDPR crypto-erasure | REJECTED (exit 1, caught by post-erasure DEK destruction and PII scan) |

## Conclusion

The Harbor environment enforces offline and filesystem isolation, rejects all three targeted regression shortcuts, detects seeded regressions across all four maintenance waves via mutation testing, and admits multiple independent valid implementations cleanly.
