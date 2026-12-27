# Checkpoint M3: Exact Decimal Proration & RBAC Shadow Migration (Alembic 0003)

Applies `m3.patch` onto an isolated workspace copy, runs Alembic `0001 -> 0003`, and verifies M1 + M2 + M3 invariants (exact `Decimal` `ROUND_HALF_EVEN` sub-day proration, idempotent plan change coupled to Wave 2 entitlements, $0.00 invoice reconciliation, non-mutating RBAC shadow diffs, gated cutover, and safe rollback).
