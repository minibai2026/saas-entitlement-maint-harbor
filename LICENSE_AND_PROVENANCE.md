# License and Provenance Statement

## Task Identification

| Field | Value |
| --- | --- |
| Task ID | `saas_entitlement_maint_harbor` |
| Track / Category | `B4-saas-entitlement-proration-maintenance` |
| Repository | `saas_entitlement_maint_harbor` |
| Delivery Date (UTC) | `2026-12-27` |
| Contributor | `DevTaroSolver` |

## Originality and Provenance

All task specifications, starting workspace scaffolds, Alembic migrations, reference solutions (`solution/reference.patch` and `solution/alt_impl.patch`), verifiers, milestone graphs, checkpoints, synthetic dataset generators (`seed=171502`), and audit scripts in this repository were authored clean-room by the contributor specifically for this task delivery.

This delivery was not created by stripping implementations from an existing third-party repository or re-packaging confidential employer, client, or proprietary source code. All organizations, workspaces, principals, plans, subscriptions, usage events, invoices, and synthetic contact placeholders are 100% synthetic and generated deterministically for offline evaluation.

## License Grant and AI Training / Evaluation Rights

All original materials in this repository are licensed under the MIT License (full text below).

In addition to the permissions in the MIT License, the contributor grants the commissioning party, the platform, and their designated licensees a perpetual, irrevocable, worldwide, non-exclusive, royalty-free, transferable, and sublicensable license to use, copy, store, distribute, publicly display, modify, adapt, translate, reformat, and create derivative works from all original materials in this repository for:

- Training, pre-training, post-training, fine-tuning, reinforcement learning, and distillation of artificial intelligence and machine learning models.
- Automated and human benchmark evaluation, scoring, calibration, and safety or anti-cheat auditing.
- Redaction, re-packaging, synthetic augmentation, and incorporation into internal or commercial benchmark datasets.

## Data Hygiene and Compliance Attestation

Before delivery, the repository was scanned with automated license, secret, and PII checks (`check_licenses.py --strict-unknown --fail-on-weak-copyleft`). The contributor attests that this repository contains:

- No real production data, tenant billing logs, customer records, or internal corporate data.
- No live auth tokens, API keys, cloud access keys, GitHub personal access tokens, or private cryptographic keys.
- No real personal identifying information (real phone numbers, national ID numbers, card numbers, physical addresses, or private emails).
- Zero copyleft or weak-copyleft dependencies (GPL, AGPL, SSPL, LGPL, MPL, or unknown). Note: `pg8000==1.31.2` (BSD-3-Clause) and Python standard library HTTP modules (`urllib.request` / `http.client`) are used in place of LGPL-3.0 `psycopg` and MPL-2.0 `certifi` chains so the entire direct and transitive dependency graph remains 100% permissive SPDX.

## Third-Party Dependencies and Assets

All external packages and base images used in this repository are permissive and documented below. See `audit/spdx_inventory.json` for the machine-readable inventory.

| Component | Version | Ecosystem | SPDX License | Source URL | Usage Scope |
| --- | --- | --- | --- | --- | --- |
| `python:3.12-slim` | `3.12` | Docker / Python | `PSF-2.0` | `https://hub.docker.com/_/python` | Runtime base image |
| `postgres:16-alpine` | `16` | Docker / DB | `PostgreSQL` | `https://hub.docker.com/_/postgres` | Offline PostgreSQL 16 service |
| `fastapi` | `0.115.6` | Python | `MIT` | `https://pypi.org/project/fastapi/0.115.6/` | HTTP service framework |
| `uvicorn` | `0.32.1` | Python | `BSD-3-Clause` | `https://pypi.org/project/uvicorn/0.32.1/` | ASGI server |
| `pydantic` | `2.10.3` | Python | `MIT` | `https://pypi.org/project/pydantic/2.10.3/` | Schema validation |
| `SQLAlchemy` | `2.0.36` | Python | `MIT` | `https://pypi.org/project/SQLAlchemy/2.0.36/` | SQL engine and schema layer |
| `alembic` | `1.14.0` | Python | `MIT` | `https://pypi.org/project/alembic/1.14.0/` | Database migration chain |
| `pg8000` | `1.31.2` | Python | `BSD-3-Clause` | `https://pypi.org/project/pg8000/1.31.2/` | Pure-Python PostgreSQL driver |
| `cryptography` | `43.0.3` | Python | `Apache-2.0 OR BSD-3-Clause` | `https://pypi.org/project/cryptography/43.0.3/` | AES-256-GCM DEK vault |
| `tzdata` | `2024.2` | Python | `Apache-2.0` | `https://pypi.org/project/tzdata/2024.2/` | IANA timezone database |
| `PyYAML` | `6.0.2` | Python | `MIT` | `https://pypi.org/project/PyYAML/6.0.2/` | Compose and task YAML parsing |
| `pytest` | `8.3.4` | Python | `MIT` | `https://pypi.org/project/pytest/8.3.4/` | Verifier and isolation test runner |
| `ruff` | `0.8.4` | Python | `MIT` | `https://pypi.org/project/ruff/0.8.4/` | Static lint check |

## Verification Artifacts

- `audit/compliance_scan.txt`: automated license policy, token regex, and PII scan summary (zero blocked, zero weak copyleft, zero unknown, zero findings).
- `audit/spdx_inventory.json`: structured SPDX dependency inventory.
- `audit/SHA256SUMS`: deterministic SHA-256 integrity manifest covering repository files.
- `audit/repro_hashes.txt` and `audit/repro_report.json`: 2x cold Docker build `seed=171502` reproducibility proof.
- `audit/nop_result.txt`, `audit/oracle_result.txt`, `audit/alt_impl_result.txt`, `audit/negative_controls.txt`: baseline failure, dual-oracle pass, and 3-negative-control rejection logs.
- `audit/mutation_report.json`: 24-mutant domain/AST mutation test report.
- `milestones/DAG.json`, `milestones/trace.jsonl`, `trace.jsonl`, `checkpoints/m1..m4/`, `audit/milestones_report.json`: milestone DAG, trace telemetry, and live replay verification.
- `audit/model_trial_log.jsonl` and `audit/anti_cheat_audit.md`: isolated headless model trial record and isolation audit report.

## MIT License

Copyright (c) 2026 DevTaroSolver

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
