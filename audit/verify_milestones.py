#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Standalone Harbor milestone DAG, checkpoint replay, and trace.jsonl validator."""

from __future__ import annotations

import argparse
import heapq
import json
import math
import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

REQUIRED_TRACE_FIELDS = (
    "timestamp",
    "wait_ms",
    "input_tokens",
    "output_tokens",
    "milestone_id",
)


def _parse_ts(val: Any) -> tuple[bool, float | None, str | None]:
    if isinstance(val, bool):
        return False, None, "timestamp must not be bool"
    if isinstance(val, int | float):
        if math.isnan(val) or math.isinf(val) or val <= 0:
            return False, None, "numeric timestamp must be positive finite"
        return True, float(val), None
    if isinstance(val, str) and val.strip():
        raw = val.strip()
        iso = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        try:
            return True, datetime.fromisoformat(iso).timestamp(), None
        except ValueError:
            return False, None, f"invalid ISO-8601 timestamp: {val!r}"
    return False, None, "timestamp must be ISO-8601 string or epoch number"


def kahns_sort(milestones: dict[str, dict[str, Any]]) -> tuple[list[str], list[str], list[str]]:
    errors: list[str] = []
    in_deg = {mid: 0 for mid in milestones}
    adj: dict[str, list[str]] = {mid: [] for mid in milestones}
    for mid, info in milestones.items():
        seen: set[str] = set()
        for dep in info["depends_on"]:
            if dep == mid:
                errors.append(f"self-dependency cycle on '{mid}'")
            elif dep not in milestones:
                errors.append(f"milestone '{mid}' depends on unknown '{dep}'")
            elif dep not in seen:
                seen.add(dep)
                adj[dep].append(mid)
                in_deg[mid] += 1
    if errors:
        return [], [], errors

    heap = [m for m, deg in in_deg.items() if deg == 0]
    heapq.heapify(heap)
    order: list[str] = []
    while heap:
        node = heapq.heappop(heap)
        order.append(node)
        for nxt in sorted(adj[node]):
            in_deg[nxt] -= 1
            if in_deg[nxt] == 0:
                heapq.heappush(heap, nxt)
    if len(order) != len(milestones):
        cyc = sorted(m for m, d in in_deg.items() if d > 0)
        return [], cyc, [f"cycle detected involving: {', '.join(cyc)}"]
    return order, [], []


def validate_trace(
    trace_path: Path, valid_ids: set[str], require_all: bool = False
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    events, total_wait, in_tok, out_tok = 0, 0.0, 0, 0
    counts: dict[str, int] = {}
    prev_ts: float | None = None

    if not trace_path.is_file():
        return {"path": str(trace_path), "valid": False, "errors": [f"missing {trace_path}"]}

    for lineno, line in enumerate(trace_path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {lineno}: invalid JSON ({exc.msg})")
            continue
        if not isinstance(obj, dict):
            errors.append(f"line {lineno}: expected JSON object")
            continue
        events += 1
        missing = [f for f in REQUIRED_TRACE_FIELDS if f not in obj]
        if missing:
            errors.append(f"line {lineno}: missing {', '.join(missing)}")
            continue
        ok_ts, epoch, ts_err = _parse_ts(obj["timestamp"])
        if not ok_ts:
            errors.append(f"line {lineno}: {ts_err}")
        elif prev_ts is not None and epoch is not None and epoch < prev_ts:
            warnings.append(f"line {lineno}: timestamp decreased")
        if epoch is not None:
            prev_ts = epoch

        wm = obj["wait_ms"]
        if isinstance(wm, bool) or not isinstance(wm, int | float) or wm < 0:
            errors.append(f"line {lineno}: invalid wait_ms")
        else:
            total_wait += float(wm)
        for field_name in ("input_tokens", "output_tokens"):
            val = obj[field_name]
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                errors.append(f"line {lineno}: invalid {field_name}")
            elif field_name == "input_tokens":
                in_tok += val
            else:
                out_tok += val

        mid = str(obj["milestone_id"]).strip()
        if mid not in valid_ids:
            errors.append(f"line {lineno}: unknown milestone_id '{mid}'")
        else:
            counts[mid] = counts.get(mid, 0) + 1

    if events == 0:
        errors.append("trace.jsonl has zero events")
    uncovered = sorted(valid_ids - set(counts))
    if uncovered:
        msg = f"milestones missing from trace: {', '.join(uncovered)}"
        (errors if require_all else warnings).append(msg)
    return {
        "path": str(trace_path),
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "event_count": events,
            "total_wait_ms": round(total_wait, 2),
            "total_input_tokens": in_tok,
            "total_output_tokens": out_tok,
            "per_milestone_events": dict(sorted(counts.items())),
            "milestones_covered": sorted(counts),
            "milestones_uncovered": uncovered,
        },
    }


def run_script(script: Path, cwd: Path, timeout_s: int) -> dict[str, Any]:
    t0 = time.monotonic()
    cmd = (
        [sys.executable, str(script)]
        if script.suffix == ".py"
        else ([str(script)] if os.access(script, os.X_OK) else ["bash", str(script)])
    )
    proc = subprocess.run(cmd, cwd=str(cwd), capture_output=True, text=True, timeout=timeout_s)
    return {
        "script": str(script),
        "exit_code": proc.returncode,
        "passed": proc.returncode == 0,
        "duration_ms": round((time.monotonic() - t0) * 1000.0, 2),
        "stdout_tail": proc.stdout[-1000:],
        "stderr_tail": proc.stderr[-1000:],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate milestones/DAG.json and checkpoints.")
    parser.add_argument("target", nargs="?", default=".")
    parser.add_argument("--dag", default="milestones/DAG.json")
    parser.add_argument("--trace", default=None)
    parser.add_argument("--replay", action="store_true")
    parser.add_argument("--replay-timeout", type=int, default=120)
    parser.add_argument("--require-replay-scripts", action="store_true")
    parser.add_argument("--require-all-milestones-traced", action="store_true")
    parser.add_argument("--report-out", default=None)
    args = parser.parse_args()

    root = Path(args.target).resolve()
    dag_path = (root / args.dag).resolve()
    trace_path = (root / args.trace).resolve() if args.trace else dag_path.parent / "trace.jsonl"
    dag_data = json.loads(dag_path.read_text(encoding="utf-8"))
    milestones = {m["id"]: m for m in dag_data["milestones"]}
    order, cycles, errors = kahns_sort(milestones)
    checkpoints: dict[str, Any] = {}
    replays: dict[str, Any] = {}

    for mid in sorted(milestones):
        info = milestones[mid]
        cp_dir = (root / info["checkpoint_dir"]).resolve()
        script = cp_dir / info.get("checkpoint_script", "verify.sh")
        exists = cp_dir.is_dir()
        if not exists:
            errors.append(f"missing checkpoint dir: {cp_dir}")
        if args.require_replay_scripts and not script.is_file():
            errors.append(f"missing checkpoint script: {script}")
        checkpoints[mid] = {
            "checkpoint_dir": str(cp_dir),
            "exists": exists,
            "script": str(script) if script.is_file() else None,
        }

    if args.replay and order:
        for mid in order:
            script_str = checkpoints[mid]["script"]
            if script_str:
                res = run_script(Path(script_str), root, args.replay_timeout)
                replays[mid] = res
                if not res["passed"]:
                    errors.append(f"milestone '{mid}' failed (exit={res['exit_code']})")

    trace_res = validate_trace(trace_path, set(milestones), args.require_all_milestones_traced)
    errors.extend(trace_res.get("errors", []))
    report = {
        "status": "PASS" if not errors else "FAIL",
        "repo_root": str(root),
        "dag_path": str(dag_path),
        "milestone_count": len(milestones),
        "acyclic": not cycles and len(order) == len(milestones),
        "topological_order": order,
        "cycle_nodes": cycles,
        "checkpoints": checkpoints,
        "replay_executed": args.replay,
        "replay_results": replays,
        "trace": trace_res,
        "errors": errors,
        "warnings": trace_res.get("warnings", []),
    }
    payload = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.report_out:
        out = Path(args.report_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(payload, encoding="utf-8")
    sys.stdout.write(payload)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
