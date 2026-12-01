#!/usr/bin/env python3
"""Actions minutes log (Phase 4 infra). The repo is public, so standard runners are free; minutes are logged for the record.

  python tools/actions_minutes.py total          # sum over runs in checkpoints/actions/minutes.jsonl
  python tools/actions_minutes.py record RUN_ID  # fetch a run's jobs and append its minutes (idempotent)

Minutes of a run = sum over its jobs of (completed_at - started_at), from the jobs API.
One line per run in checkpoints/actions/minutes.jsonl: {run_id, name, minutes, jobs, head_sha, ts}.
"""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
for _p in (str(REPO), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

MINUTES = REPO / "checkpoints" / "actions" / "minutes.jsonl"


def _ts(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def job_minutes(jobs: Iterable[Dict[str, Any]]) -> float:
    """Sum of (completed_at - started_at) over jobs, in minutes. Jobs that never started or finished count 0."""
    total = 0.0
    for j in jobs:
        a, b = _ts(j.get("started_at")), _ts(j.get("completed_at"))
        if a is not None and b is not None and b > a:
            total += (b - a).total_seconds() / 60.0
    return total


def load_minutes(path: Path = MINUTES) -> List[Dict[str, Any]]:
    if not path.is_file():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue  # torn line from an interrupted append
    return out


def total_minutes(path: Path = MINUTES) -> Dict[str, Any]:
    rows = {}
    for r in load_minutes(path):
        rows.setdefault(r["run_id"], r)  # one entry per run
    return {"runs": len(rows), "minutes": round(sum(float(r["minutes"]) for r in rows.values()), 2)}


def record_minutes(run_id: int, name: str, head_sha: Optional[str], path: Path = MINUTES,
                   jobs: Optional[List[Dict[str, Any]]] = None) -> float:
    """Append the run's minutes once. Returns the minutes for this run (from the log if already recorded)."""
    for r in load_minutes(path):
        if r.get("run_id") == run_id:
            return float(r["minutes"])
    if jobs is None:
        from shard_collect import repo_path, api_json
        jobs = api_json(repo_path(f"actions/runs/{run_id}/jobs?per_page=100")).get("jobs", [])
    mins = round(job_minutes(jobs), 3)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"run_id": run_id, "name": name, "minutes": mins, "jobs": len(jobs),
                             "head_sha": head_sha, "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
    return mins


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["total"]:
        t = total_minutes()
        print(f"[actions] Actions minutes logged: {t['minutes']:.2f} min over {t['runs']} run(s) ({MINUTES.relative_to(REPO)})")
        return 0
    if len(argv) == 2 and argv[0] == "record":
        from shard_collect import run_info
        info = run_info(int(argv[1]))
        m = record_minutes(int(argv[1]), info.get("display_title", "?"), info.get("head_sha"))
        print(f"[actions] run {argv[1]}: {m:.2f} min")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
