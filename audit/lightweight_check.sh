#!/usr/bin/env bash
# SPDX-License-Identifier: MIT
# Docker-free pure-Python/git/SHA-256 structural & evidence self-check.

set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${REPO_ROOT}"

echo "=== [1/4] SHA256SUMS Manifest Integrity ==="
sha256sum -c audit/SHA256SUMS >/dev/null
echo "SHA256SUMS verified cleanly ($(wc -l < audit/SHA256SUMS) files)"

echo "=== [2/4] Clean Patch Dry-Run (reference.patch, alt_impl.patch, m2..m4) ==="
for p in solution/reference.patch solution/alt_impl.patch checkpoints/m2/m2.patch checkpoints/m3/m3.patch checkpoints/m4/m4.patch; do
  git apply --check "${p}"
  echo "  git apply --check ${p}: OK"
done

echo "=== [3/4] Milestone DAG & trace.jsonl Structural Check ==="
python3 audit/verify_milestones.py "${REPO_ROOT}" \
  --require-replay-scripts \
  --require-all-milestones-traced >/dev/null
echo "  DAG & trace.jsonl valid"

echo "=== [4/4] Audit JSON/YAML Reports & Metadata Check ==="
python3 - <<'PY'
import json
from pathlib import Path
import tomllib

root = Path(".")
t = tomllib.loads((root / "task.toml").read_text(encoding="utf-8"))
assert t["id"] == "saas_entitlement_maint_harbor" and t["seed"] == 171502

repro = json.loads((root / "audit/repro_report.json").read_text(encoding="utf-8"))
assert repro["status"] == "PASS" and repro["identical_across_builds"] is True

mut = json.loads((root / "audit/mutation_report.json").read_text(encoding="utf-8"))
assert mut["status"] == "PASS" and mut["summary"]["total_mutants"] >= 20
assert mut["summary"]["detection_rate"] >= 0.90

ms = json.loads((root / "audit/milestones_report.json").read_text(encoding="utf-8"))
assert ms["status"] == "PASS" and ms["acyclic"] is True

spdx = json.loads((root / "audit/spdx_inventory.json").read_text(encoding="utf-8"))
assert spdx["status"] == "PASS"
assert spdx["summary"]["blocked_license_count"] == 0
assert spdx["summary"]["weak_copyleft_count"] == 0
assert spdx["summary"]["unknown_license_count"] == 0
assert spdx["summary"]["secret_pii_finding_count"] == 0

trial_lines = [
    json.loads(ln)
    for ln in (root / "audit/model_trial_log.jsonl").read_text(encoding="utf-8").splitlines()
    if ln.strip()
]
assert len(trial_lines) >= 6
assert all(not row.get("sandbox_escape_detected", True) for row in trial_lines)
print("  All JSON/TOML/JSONL audit evidence validated cleanly")
PY

echo "LIGHTWEIGHT CHECK PASSED for saas_entitlement_maint_harbor"
