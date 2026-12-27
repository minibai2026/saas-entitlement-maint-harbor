# Checkpoint M1: Frozen V1 Baseline, Alembic 0001 & Seed=171502

Verifies the unpatched baseline against PostgreSQL 16: deterministic `seed=171502` counts (40 orgs, 160 workspaces, 320 principals, 4,000 usage/invoice events), frozen V1 `/v1/authorize` schema, monotonic `VirtualClock`, and SHA-256 `audit_log` chain verification.
