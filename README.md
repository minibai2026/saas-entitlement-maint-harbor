# saas_entitlement_maint_harbor

Harbor B4 Ultra Long Horizon multi-wave maintenance benchmark task for a 2-container FastAPI + PostgreSQL 16 multi-tenant SaaS entitlement, proration, RBAC shadow migration, and GDPR DEK crypto-erasure service (`seed=171502`, 40 organizations, 160 workspaces, 320 principals, 4,000 usage/invoice events).

## Quick Verification

Docker-free structural, patch, and integrity self-check:

```bash
sha256sum -c audit/SHA256SUMS
bash audit/lightweight_check.sh
```

Full offline Docker Compose verification (AC1-AC6):

```bash
bash audit/verify_all.sh
```

## Layout

- `task.yaml`, `task.toml`, `instruction.md`: Harbor task metadata and agent specification.
- `Dockerfile`, `docker-compose.yml`, `requirements.txt`, `requirements.lock`: offline 2-container runtime (`python:3.12-slim` + `postgres:16-alpine`, `pg8000` + stdlib HTTP, zero copyleft, internal bridge network only).
- `environment/`: V1 baseline FastAPI service (`app/`), Alembic migration chain (`alembic/`), and deterministic synthetic seeder (`fixtures/seed_synthetic.py`, `seed=171502`).
- `solution/`: `solve.sh`, `reference.patch` (Oracle #1), and `alt_impl.patch` (Oracle #2, independent valid implementation).
- `tests/`: `test_outputs.py` (behavior-only multi-wave verifier), `test_anti_cheat.py` (isolation and integrity verifier), `conftest.py`, `http_helpers.py`.
- `milestones/`, `trace.jsonl`, and `checkpoints/m1..m4/`: acyclic milestone DAG, trace telemetry, and live-replayed Postgres checkpoints.
- `audit/`: master verifier (`verify_all.sh`), Docker-free checker (`lightweight_check.sh`), reproducibility checker (`check_repro.py`), 24-mutant suite (`run_mutants.py`, `mutant_catalog.py`), negative controls (`run_negative_controls.py`), alternative oracle runner (`run_alt_impl.py`), milestone verifier (`verify_milestones.py`), model trial log, anti-cheat audit, SPDX inventory, compliance scan, and `SHA256SUMS`.
- `LICENSE`, `LICENSE_AND_PROVENANCE.md`: MIT license, AI training/evaluation/modification grant, and SPDX dependency inventory.
