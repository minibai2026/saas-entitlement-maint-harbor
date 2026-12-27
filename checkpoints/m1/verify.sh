#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Checkpoint M1 verifier: checks V1 baseline seed=171502, /v1/authorize, clock, and audit chain.

set -euo pipefail

PROJECT="${COMPOSE_PROJECT_NAME:-ch17150}"
docker compose -p "${PROJECT}" up -d --wait db >/dev/null
docker compose -p "${PROJECT}" run --rm -T grader bash -c '
set -euo pipefail
export HARBOR_ENV_DIR=/workspace/environment
export PYTHONPATH=/workspace/environment
pytest -q -o cache_dir=/tmp/pytest_cache /tests/test_outputs.py -k "test_m1_"
'
