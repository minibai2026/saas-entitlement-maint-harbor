# Checkpoint M4: Per-Tenant AES-256-GCM DEK Vault & GDPR Crypto-Erasure (Alembic 0004)

Applies `m4.patch` onto an isolated workspace copy, runs Alembic `0001 -> 0004`, and verifies all M1-M4 invariants including AES-256-GCM AAD verification, atomic DEK destruction, zero recoverable PII, HTTP 410 erased reads, unbroken V1 `/v1/authorize`, and intact SHA-256 audit hash chain.
