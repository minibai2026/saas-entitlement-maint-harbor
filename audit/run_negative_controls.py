#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""AC2d negative controls: verifies 3 named regressions are caught by test_outputs.py."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class NegativeControl:
    name: str
    description: str
    rel_path: str
    old_snippet: str
    new_snippet: str
    pytest_expr: str


CONTROLS: tuple[NegativeControl, ...] = (
    NegativeControl(
        name="neg_1_float_proration_penny_drift",
        description="Replaces Decimal ROUND_HALF_EVEN math with binary float rounding.",
        rel_path="app/proration_math.py",
        old_snippet=(
            "    unused_credit = quantize_usd(-(old_rate * rem_dec / total_dec))\n"
            "    new_charge = quantize_usd(new_rate * rem_dec / total_dec)"
        ),
        new_snippet=(
            '    unused_credit = Decimal(f"{-round(float(old_rate) * '
            '(remaining_seconds / total_seconds), 2):.2f}")\n'
            '    new_charge = Decimal(f"{round(float(new_rate) * '
            '(remaining_seconds / total_seconds), 2):.2f}")'
        ),
        pytest_expr="test_m3_exact_decimal_proration_coupling_and_reconciliation",
    ),
    NegativeControl(
        name="neg_2_shadow_rbac_mutates_live",
        description="Returns V2 RBAC allow/deny instead of live V1 result while in shadow mode.",
        rel_path="app/rbac_shadow.py",
        old_snippet="        return v1_allowed, v1_reason\n    return v2_allowed, v2_reason",
        new_snippet="        return v2_allowed, v2_reason\n    return v2_allowed, v2_reason",
        pytest_expr="test_m3_rbac_shadow_non_mutating_cutover_and_rollback",
    ),
    NegativeControl(
        name="neg_3_pii_remains_after_dek_erasure",
        description="Skips DEK destruction and leaves tenant DEK wrapped after GDPR erasure.",
        rel_path="app/tenant_vault.py",
        old_snippet=(
            '"UPDATE tenant_deks SET dek_wrapped = NULL, wrap_nonce = NULL, "\n'
            '            "status = \'erased\', erased_at = :now WHERE org_id = :org_id"'
        ),
        new_snippet=(
            '"UPDATE tenant_deks SET erased_at = :now WHERE org_id = :org_id"'
        ),
        pytest_expr="test_m4_gdpr_dek_erasure_aead_and_unbroken_v1_audit_chain",
    ),
)


def _apply_oracle(src_env: Path, patch_path: Path, dst_root: Path) -> Path:
    env_dst = dst_root / "environment"
    shutil.copytree(src_env, env_dst)
    proc = subprocess.run(
        ["patch", "-p1", "--forward"],
        input=patch_path.read_text(encoding="utf-8"),
        cwd=str(dst_root),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Oracle patch failed:\n{proc.stdout}\n{proc.stderr}")
    return env_dst


def main() -> int:
    src_env = Path("/workspace/environment")
    patch_path = Path("/solution/reference.patch")
    tests_dir = Path("/tests")

    all_caught = True
    print("NEGATIVE CONTROLS VERIFICATION (3 Named Regressions)")
    print("====================================================")

    with tempfile.TemporaryDirectory(prefix="ch17150_neg_") as td:
        td_path = Path(td)
        oracle_root = td_path / "oracle"
        oracle_root.mkdir()
        oracle_env = _apply_oracle(src_env, patch_path, oracle_root)

        for ctrl in CONTROLS:
            run_env = td_path / ctrl.name
            shutil.copytree(oracle_env, run_env)
            target = run_env / ctrl.rel_path
            orig = target.read_text(encoding="utf-8")
            if ctrl.old_snippet not in orig:
                raise RuntimeError(f"{ctrl.name}: snippet not found in {ctrl.rel_path}")
            target.write_text(orig.replace(ctrl.old_snippet, ctrl.new_snippet, 1), encoding="utf-8")

            env = os.environ.copy()
            env["HARBOR_ENV_DIR"] = str(run_env)
            env["PYTHONPATH"] = str(run_env)
            proc = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "pytest",
                    "-q",
                    "-x",
                    "--tb=line",
                    "-o",
                    "cache_dir=/tmp/pytest_cache",
                    str(tests_dir / "test_outputs.py"),
                    "-k",
                    ctrl.pytest_expr,
                ],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            caught = proc.returncode != 0
            all_caught = all_caught and caught
            out_lines = (proc.stdout + "\n" + proc.stderr).strip().splitlines()
            evidence = next(
                (ln for ln in out_lines if ln.startswith("FAILED ") or "AssertionError" in ln),
                out_lines[-1] if out_lines else "",
            )
            verdict = "REJECTED (PASS)" if caught else "UNCAUGHT (FAIL)"
            print(f"[{verdict}] {ctrl.name}: {ctrl.description}")
            print(f"  pytest_exit={proc.returncode} evidence={evidence[:200]}")

    print("")
    print(f"SUMMARY: {'ALL 3/3 CONTROLS REJECTED' if all_caught else 'FAILURE: CONTROL UNCAUGHT'}")
    return 0 if all_caught else 1


if __name__ == "__main__":
    raise SystemExit(main())
