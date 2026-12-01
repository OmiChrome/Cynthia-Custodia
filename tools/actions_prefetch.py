"""Run a CRN grid (teams x labels x seeds) on GitHub Actions shards and ingest it into the local results store,
so the local Evaluator then serves those battles from cache.

  from actions_prefetch import prefetch
  prefetch("S3C_r3", teams, labels, seed_start, n, shards=20)      # blocks until collected; returns run id

Steps: write jobs/auto/<name>.json -> commit + push (tools/checkpoint.sh) -> dispatch .github/workflows/shard.yml
(REST, JSON body) -> find the run (newest workflow_dispatch run on the ref created after dispatch) -> poll until
completed -> tools/shard_collect.py --run-id <id> (strict checks, ingest once, simcount kind actions, minutes log).
Raises on failure; callers fall back to local simulation.
"""
from __future__ import annotations

import datetime as dt
import json
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
OWNER_REPO = "OmiChrome/Cynthia-Custodia"
BRANCH = "claude/lucid-pascal-1zhtkj"


def _gh(args, input_=None):
    r = subprocess.run(["gh", "api"] + args, input=input_, capture_output=True, text=True, cwd=REPO)
    if r.returncode != 0:
        raise RuntimeError(f"gh api {' '.join(args[:3])} failed: {r.stderr.strip()[:300]}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def prefetch(name, teams, labels, seed_start, n, shards=20, engine="fast", poll=20, timeout=3 * 3600):
    spec = {"name": name, "engine": engine, "teams": teams, "variants": list(labels), "seed_start": int(seed_start),
            "n": int(n), "shards": int(min(shards, n))}
    p = REPO / "jobs" / "auto" / f"{name}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    json.dump(spec, open(p, "w"))
    rel = str(p.relative_to(REPO))
    subprocess.run(["bash", "tools/checkpoint.sh", f"actions job spec {name}"], cwd=REPO, check=True,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    t_disp = dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=5)
    _gh(["-X", "POST", f"repos/{OWNER_REPO}/actions/workflows/shard.yml/dispatches", "--input", "-"],
        json.dumps({"ref": BRANCH, "inputs": {"spec": rel}}))
    run_id, t0 = None, time.time()
    while time.time() - t0 < timeout:
        time.sleep(poll)
        if run_id is None:
            runs = _gh([f"repos/{OWNER_REPO}/actions/workflows/shard.yml/runs?event=workflow_dispatch&branch={BRANCH}&per_page=10"])
            for r in runs.get("workflow_runs", []):
                if dt.datetime.fromisoformat(r["created_at"].replace("Z", "+00:00")) >= t_disp:
                    run_id = r["id"]
                    break
            continue
        r = _gh([f"repos/{OWNER_REPO}/actions/runs/{run_id}"])
        if r["status"] == "completed":
            if r["conclusion"] != "success":
                raise RuntimeError(f"actions run {run_id} concluded {r['conclusion']}")
            for attempt in range(4):  # artifact downloads can hit transient HTTP 5xx
                c = subprocess.run([sys.executable, "tools/shard_collect.py", "--run-id", str(run_id)], cwd=REPO,
                                   capture_output=True, text=True)
                if c.returncode == 0:
                    break
                time.sleep(30 * (attempt + 1))
            else:
                raise RuntimeError(f"collect failed after retries: {c.stdout[-500:]} {c.stderr[-500:]}")
            print(f"[prefetch] {name}: run {run_id} collected ({len(teams)} teams x {len(labels)} labels x {n} seeds)", flush=True)
            return run_id
    raise TimeoutError(f"actions run for {name} not completed within {timeout}s")
