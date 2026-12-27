#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""AC2c independent alternative implementation runner (solution/alt_impl.patch)."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def main() -> int:
    src_env = Path("/workspace/environment")
    pyproject = Path("/workspace/pyproject.toml")
    alt_patch = Path("/solution/alt_impl.patch")
    tests_dir = Path("/tests")

    with tempfile.TemporaryDirectory(prefix="ch17150_alt_") as td:
        work = Path(td)
        env_dst = work / "environment"
        shutil.copytree(src_env, env_dst)
        shutil.copy2(pyproject, work / "pyproject.toml")

        env = os.environ.copy()
        env["HARBOR_WORKSPACE"] = str(work)
        env["HARBOR_PATCH_FILE"] = str(alt_patch)
        apply_proc = subprocess.run(
            ["bash", "/solution/solve.sh"], env=env, capture_output=True, text=True, check=False
        )
        sys.stdout.write(apply_proc.stdout)
        sys.stderr.write(apply_proc.stderr)
        if apply_proc.returncode != 0:
            return apply_proc.returncode

        lint_proc = subprocess.run(
            ["ruff", "check", "--config", str(work / "pyproject.toml"), str(env_dst)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        sys.stdout.write(lint_proc.stdout)
        sys.stderr.write(lint_proc.stderr)
        if lint_proc.returncode != 0:
            return lint_proc.returncode

        env["HARBOR_ENV_DIR"] = str(env_dst)
        env["PYTHONPATH"] = str(env_dst)
        test_proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                "-v",
                "-o",
                "cache_dir=/tmp/pytest_cache",
                str(tests_dir / "test_outputs.py"),
            ],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        sys.stdout.write(test_proc.stdout)
        sys.stderr.write(test_proc.stderr)
        return test_proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
