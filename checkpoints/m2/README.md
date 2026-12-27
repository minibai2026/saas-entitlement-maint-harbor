# Checkpoint M2: Hierarchical Org/Workspace Overrides (Alembic 0002)

Applies `m2.patch` onto an isolated workspace copy, runs Alembic `0001 -> 0002`, and verifies M1 + M2 invariants (Plan -> Org -> Workspace precedence, `hard_deny` guardrail, `cap_enforced` clamping, `VirtualClock` temporal windows, and cross-tenant workspace isolation).
