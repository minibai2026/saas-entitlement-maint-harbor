#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""AC3 fast domain/AST mutation harness running 24 mutants across M1-M4 (<2 min)."""

from __future__ import annotations

import argparse
import difflib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from typing import Any
from urllib.parse import urlparse, urlunparse

from sqlalchemy import create_engine, text

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from mutant_catalog import MUTANTS, MutantSpec  # noqa: E402

DEFAULT_DSN = "postgresql+pg8000://entitlement:entitlement_offline_dev@db:5432/entitlement_lab"


def _swap_db_name(dsn: str, new_db: str) -> str:
    parsed = urlparse(dsn)
    return urlunparse(parsed._replace(path="/" + new_db))


def _prepare_oracle_dir(src_env: Path, patch_path: Path, dst_root: Path) -> Path:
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
        raise RuntimeError(f"Failed applying reference.patch:\n{proc.stdout}\n{proc.stderr}")
    return env_dst


def _run_pytest(
    env_dir: Path, tests_dir: Path, dsn: str, expr: str | None = None
) -> tuple[int, str]:
    env = os.environ.copy()
    env["HARBOR_ENV_DIR"] = str(env_dir)
    env["PYTHONPATH"] = str(env_dir)
    env["DATABASE_URL"] = dsn
    cmd = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        "-x",
        "--tb=line",
        "-o",
        "cache_dir=/tmp/pytest_cache",
        str(tests_dir / "test_outputs.py"),
    ]
    if expr:
        cmd.extend(["-k", expr])
    proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
    return proc.returncode, (proc.stdout + "\n" + proc.stderr).strip()


def _create_worker_dbs(base_dsn: str, count: int) -> list[str]:
    names = [f"entitlement_mut_{i}" for i in range(count)]
    eng = create_engine(base_dsn, isolation_level="AUTOCOMMIT", future=True)
    try:
        with eng.connect() as conn:
            for name in names:
                conn.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
                conn.execute(text(f"CREATE DATABASE {name}"))
    finally:
        eng.dispose()
    return names


def _drop_worker_dbs(base_dsn: str, names: list[str]) -> None:
    eng = create_engine(base_dsn, isolation_level="AUTOCOMMIT", future=True)
    try:
        with eng.connect() as conn:
            for name in names:
                conn.execute(text(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)"))
    finally:
        eng.dispose()


def _eval_mutant(
    spec: MutantSpec,
    oracle_env: Path,
    td_path: Path,
    tests_dir: Path,
    dsn_pool: Queue[str],
) -> dict[str, Any]:
    worker_dsn = dsn_pool.get()
    run_env = td_path / f"run_{spec.mutant_id}"
    try:
        m_start = time.monotonic()
        shutil.copytree(oracle_env, run_env)
        target_file = run_env / spec.rel_path
        original = target_file.read_text(encoding="utf-8")
        if spec.old_snippet not in original:
            raise RuntimeError(f"Mutant {spec.mutant_id}: snippet not found in {spec.rel_path}")
        mutated = original.replace(spec.old_snippet, spec.new_snippet, 1)
        if mutated == original:
            raise RuntimeError(f"Mutant {spec.mutant_id} produced no-op mutation")
        target_file.write_text(mutated, encoding="utf-8")

        diff_lines = list(
            difflib.unified_diff(
                original.splitlines(),
                mutated.splitlines(),
                fromfile=f"a/{spec.rel_path}",
                tofile=f"b/{spec.rel_path}",
                lineterm="",
                n=1,
            )
        )
        rc, out = _run_pytest(run_env, tests_dir, worker_dsn, expr=spec.pytest_expr)
        dur_ms = round((time.monotonic() - m_start) * 1000.0, 2)
        status = "DETECTED" if rc != 0 else "SURVIVED"
        first_fail = next(
            (
                ln
                for ln in out.splitlines()
                if ln.startswith("FAILED ") or "AssertionError" in ln or "Error:" in ln
            ),
            out.splitlines()[-1] if out.splitlines() else "",
        )
        return {
            "mutant_id": spec.mutant_id,
            "module": spec.module,
            "file": spec.rel_path,
            "description": spec.description,
            "status": status,
            "exit_code": rc,
            "duration_ms": dur_ms,
            "evidence_line": first_fail[:240],
            "diff": "\n".join(diff_lines),
        }
    finally:
        shutil.rmtree(run_env, ignore_errors=True)
        dsn_pool.put(worker_dsn)


def main() -> int:
    parser = argparse.ArgumentParser(description="Run fast 24-mutant domain/AST audit (<2 min).")
    parser.add_argument("--env-dir", default="/workspace/environment")
    parser.add_argument("--patch", default="/solution/reference.patch")
    parser.add_argument("--tests-dir", default="/tests")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--min-detection-rate", type=float, default=0.90)
    parser.add_argument("--budget-seconds", type=float, default=120.0)
    parser.add_argument("--out", default=None)
    args = parser.parse_args()

    t_start = time.monotonic()
    src_env = Path(args.env_dir).resolve()
    patch_path = Path(args.patch).resolve()
    tests_dir = Path(args.tests_dir).resolve()
    base_dsn = os.environ.get("DATABASE_URL", DEFAULT_DSN)
    workers = max(1, min(args.workers, 4))
    worker_dbs = _create_worker_dbs(base_dsn, workers)

    try:
        with tempfile.TemporaryDirectory(prefix="ch17150_mut_") as td:
            td_path = Path(td)
            oracle_root = td_path / "oracle"
            oracle_root.mkdir()
            oracle_env = _prepare_oracle_dir(src_env, patch_path, oracle_root)

            base_rc, base_out = _run_pytest(oracle_env, tests_dir, base_dsn)
            if base_rc != 0:
                sys.stderr.write(f"ERROR: unmutated oracle failed baseline tests:\n{base_out}\n")
                return 1

            dsn_pool: Queue[str] = Queue()
            for db_name in worker_dbs:
                dsn_pool.put(_swap_db_name(base_dsn, db_name))

            with ThreadPoolExecutor(max_workers=workers) as pool:
                futs = [
                    pool.submit(_eval_mutant, spec, oracle_env, td_path, tests_dir, dsn_pool)
                    for spec in MUTANTS
                ]
                results = [fut.result() for fut in futs]
    finally:
        _drop_worker_dbs(base_dsn, worker_dbs)

    results.sort(key=lambda item: item["mutant_id"])
    detected = sum(1 for item in results if item["status"] == "DETECTED")
    survived = len(results) - detected
    elapsed_s = round(time.monotonic() - t_start, 2)
    total = len(results)
    rate = round(detected / total, 4) if total else 0.0
    passed = total >= 20 and rate >= args.min_detection_rate and elapsed_s < args.budget_seconds

    report = {
        "schema_version": "1.0",
        "task_id": "saas_entitlement_maint_harbor",
        "status": "PASS" if passed else "FAIL",
        "summary": {
            "total_mutants": total,
            "detected": detected,
            "survived": survived,
            "detection_rate": rate,
            "min_detection_rate": args.min_detection_rate,
            "elapsed_seconds": elapsed_s,
            "budget_seconds": args.budget_seconds,
        },
        "mutants": results,
    }
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(payload, encoding="utf-8")
    sys.stdout.write(payload)
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
