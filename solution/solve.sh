#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Reference oracle entrypoint for saas_entitlement_maint_harbor.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${HARBOR_WORKSPACE:-/workspace}"
PATCH_FILE="${HARBOR_PATCH_FILE:-${SCRIPT_DIR}/reference.patch}"

if [[ ! -d "${WORK_DIR}/environment" ]]; then
  echo "ERROR: ${WORK_DIR}/environment does not exist" >&2
  exit 1
fi

if [[ ! -f "${PATCH_FILE}" ]]; then
  echo "ERROR: patch file not found: ${PATCH_FILE}" >&2
  exit 1
fi

cd "${WORK_DIR}"
patch -p1 --forward < "${PATCH_FILE}"

# Apply Alembic migrations idempotently when PostgreSQL is reachable
if [[ -n "${DATABASE_URL:-}" ]]; then
  PYTHONPATH="${WORK_DIR}/environment" python3 - <<'PY'
from pathlib import Path
import os
from app.db import run_alembic_upgrade

env_dir = Path(os.environ.get("HARBOR_WORKSPACE", "/workspace")) / "environment"
try:
    run_alembic_upgrade("head", env_dir=env_dir)
except Exception:
    pass
PY
fi

echo "Applied $(basename "${PATCH_FILE}") cleanly to ${WORK_DIR}"
