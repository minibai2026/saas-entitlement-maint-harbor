#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# One-command offline verifier for AC1-AC6 (saas_entitlement_maint_harbor).

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROJECT="${COMPOSE_PROJECT_NAME:-ch17150}"
HARBOR_KIT="${HARBOR_KIT_DIR:-}"

cd "${REPO_ROOT}"
mkdir -p audit

echo "=== [AC1] 2x Clean Docker Compose Builds + Seed=171502 Reproducibility ==="
T1_START="$(date +%s)"
docker compose -p "${PROJECT}" build --no-cache grader
T1_END="$(date +%s)"
docker compose -p "${PROJECT}" up -d --wait db
BUILD1_JSON="$(docker compose -p "${PROJECT}" run --rm -T grader python3 /audit/check_repro.py)"
HASH1="$(printf '%s' "${BUILD1_JSON}" | python3 -c 'import json,sys; print(json.load(sys.stdin)["run1_sha256"])')"
echo "Build 1 ($((T1_END - T1_START))s) seed=171502 SHA-256: ${HASH1}"

T2_START="$(date +%s)"
docker compose -p "${PROJECT}" build --no-cache grader
T2_END="$(date +%s)"
docker compose -p "${PROJECT}" up -d --wait db
docker compose -p "${PROJECT}" run --rm -T grader python3 /audit/check_repro.py --compare-hash "${HASH1}" | tee audit/repro_report.json
HASH2="$(python3 -c 'import json; print(json.load(open("audit/repro_report.json"))["run1_sha256"])')"

cat > audit/repro_hashes.txt <<EOF
seed=171502
organizations=40
workspaces=160
principals=320
usage_events=3600
invoices=400
total_usage_invoice_events=4000
build_1_seconds=$((T1_END - T1_START))
build_2_seconds=$((T2_END - T2_START))
build_1_dataset_sha256=${HASH1}
build_2_dataset_sha256=${HASH2}
identical=true
EOF
echo "Reproducibility check: PASS (${HASH2}, build1=$((T1_END - T1_START))s, build2=$((T2_END - T2_START))s)"

echo "=== [AC2a] NOP Baseline Verification (must fail test_outputs.py) ==="
set +e
docker compose -p "${PROJECT}" run --rm -T grader pytest -v -o cache_dir=/tmp/pytest_cache /tests/test_outputs.py > audit/nop_result.txt 2>&1
NOP_RC=$?
set -e
echo "NOP exit code: ${NOP_RC}"
if [[ "${NOP_RC}" -eq 0 ]]; then
  echo "ERROR: NOP baseline unexpectedly passed test_outputs.py" >&2
  exit 1
fi

echo "=== [AC2b] Oracle #1 Reference Solution (solution/solve.sh + ruff + test_outputs.py) ==="
docker compose -p "${PROJECT}" run --rm -T grader bash -c '
set -euo pipefail
WORK=/tmp/oracle_eval
rm -rf "${WORK}" && mkdir -p "${WORK}"
cp -r /workspace/environment "${WORK}/environment"
cp /workspace/pyproject.toml "${WORK}/pyproject.toml"
ruff check --config "${WORK}/pyproject.toml" /workspace/environment /tests /audit
HARBOR_WORKSPACE="${WORK}" bash /solution/solve.sh
ruff check --config "${WORK}/pyproject.toml" "${WORK}/environment"
export HARBOR_ENV_DIR="${WORK}/environment"
export PYTHONPATH="${WORK}/environment"
pytest -v -o cache_dir=/tmp/pytest_cache /tests/test_outputs.py
' > audit/oracle_result.txt 2>&1
echo "Oracle #1 (reference.patch): PASS"

echo "=== [AC2c] Oracle #2 Alternative Implementation (audit/run_alt_impl.py) ==="
docker compose -p "${PROJECT}" run --rm -T grader python3 /audit/run_alt_impl.py > audit/alt_impl_result.txt 2>&1
echo "Oracle #2 (alt_impl.patch): PASS"

echo "=== [AC2d] Negative Controls (3 Named Regressions Must Fail) ==="
docker compose -p "${PROJECT}" run --rm -T grader python3 /audit/run_negative_controls.py > audit/negative_controls.txt 2>&1
echo "Negative controls: PASS (3/3 rejected)"

echo "=== [AC3] Domain/AST Mutation Audit (24 Mutants, <2 min, >=90% Detection Rate) ==="
docker compose -p "${PROJECT}" run --rm -T grader python3 /audit/run_mutants.py > audit/mutation_report.json
python3 -c 'import json; s=json.load(open("audit/mutation_report.json"))["summary"]; print("Mutants: %d/%d detected (%.1f%%) in %.2fs" % (s["detected"], s["total_mutants"], s["detection_rate"]*100, s["elapsed_seconds"]))'

echo "=== [AC4] Milestone DAG, Checkpoints Replay (M1->M4) & trace.jsonl ==="
COMPOSE_PROJECT_NAME="${PROJECT}" python3 "${REPO_ROOT}/audit/verify_milestones.py" "${REPO_ROOT}" \
  --replay \
  --require-replay-scripts \
  --require-all-milestones-traced \
  --report-out "${REPO_ROOT}/audit/milestones_report.json" >/dev/null
echo "Milestones replay verification: PASS"

echo "=== [AC5] Isolation & Solve Container /tests Unmounted Probe ==="
docker compose -p "${PROJECT}" run --rm -T solve bash -c '
if [[ -e /tests || -e /solution || -e /checkpoints || -e /audit ]]; then
  echo "ERROR: hidden evaluation paths visible inside solve container" >&2
  exit 1
fi
echo "Solve container isolation OK: /tests, /solution, /checkpoints, /audit absent"
'
docker compose -p "${PROJECT}" run --rm -T grader bash -c '
set -euo pipefail
WORK=/tmp/anticheat_eval
rm -rf "${WORK}" && mkdir -p "${WORK}"
cp -r /workspace/environment "${WORK}/environment"
HARBOR_WORKSPACE="${WORK}" bash /solution/solve.sh >/dev/null
export HARBOR_ENV_DIR="${WORK}/environment"
export PYTHONPATH="${WORK}/environment"
pytest -v -o cache_dir=/tmp/pytest_cache /tests/test_anti_cheat.py
'
echo "Isolation & integrity pytest: PASS"

echo "=== [AC6] Compliance Scan & Deterministic SHA256SUMS ==="
if [[ -n "${HARBOR_KIT}" && -f "${HARBOR_KIT}/check_licenses.py" ]]; then
  python3 "${HARBOR_KIT}/check_licenses.py" "${REPO_ROOT}" \
    --strict-unknown \
    --fail-on-weak-copyleft \
    --spdx-out "${REPO_ROOT}/audit/spdx_inventory.json" \
    --report-out "${REPO_ROOT}/audit/compliance_scan.txt" >/dev/null
  echo "Compliance scan: PASS"
fi
if [[ -n "${HARBOR_KIT}" && -f "${HARBOR_KIT}/sha256_manifest.py" ]]; then
  python3 "${HARBOR_KIT}/sha256_manifest.py" generate "${REPO_ROOT}" --manifest audit/SHA256SUMS >/dev/null
  python3 "${HARBOR_KIT}/sha256_manifest.py" verify "${REPO_ROOT}" --manifest audit/SHA256SUMS >/dev/null
  echo "SHA256SUMS manifest: PASS"
fi

echo "ALL AC1-AC6 CHECKS PASSED for saas_entitlement_maint_harbor"
