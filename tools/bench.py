#!/usr/bin/env python3
"""Benchmark vendor/sim vs fastsim, interleaved on the same core and the same seeds.

For every (team, variant, seed) the vendor battle and the fastsim battle run back to back in
this one process, so CPU contention from other jobs hits both about equally and cancels in
the ratio. debug=False (the evaluation setting). A short warm-up per engine is excluded
(fastsim's memo tables fill during the first battles of a process; workers are long-lived).

    python tools/bench.py --n 30 --seed-start 50000            # CPython
    /path/to/pypy3 tools/bench.py --n 30 --engines fast         # PyPy, fastsim only
    python tools/bench.py --json reports/bench_cpython.json
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(VENDOR))
os.chdir(VENDOR)

TEAMS = ["baselines/meomeow.json", "baselines/datasage.json"]
VARIANTS = ["public", "offensive", "defensive", "speed", "status", "policy", "aggressive", "patient"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=30, help="seeds per (team, variant)")
    ap.add_argument("--seed-start", type=int, default=50000)
    ap.add_argument("--variants", default=",".join(VARIANTS))
    ap.add_argument("--teams", default=",".join(TEAMS))
    ap.add_argument("--engines", default="vendor,fast")
    ap.add_argument("--warmup", type=int, default=10)
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    engines = a.engines.split(",")
    run = {}
    if "vendor" in engines:
        from engine.runner import run_battle as vrun
        run["vendor"] = vrun
    if "fast" in engines:
        from fastsim.runner import run_battle as frun
        run["fast"] = frun
    teams = [json.loads((REPO / t).read_text()) for t in a.teams.split(",")]
    variants = a.variants.split(",")
    for e, f in run.items():  # warm-up (data load, JIT, memo fill)
        for i in range(a.warmup):
            f(teams[i % len(teams)], seed=10_000_000 + i, variant=variants[i % len(variants)])
    tot = {e: 0.0 for e in run}
    nb = 0
    rows = []
    print(f"# {platform.python_implementation()} {platform.python_version()}  n={a.n}/team/variant  "
          f"teams={len(teams)}", flush=True)
    print(f"{'variant':12s} " + " ".join(f"{e + ' ms':>10s}" for e in run) + ("   ratio" if len(run) == 2 else ""))
    for v in variants:
        t = {e: 0.0 for e in run}
        n = 0
        for team in teams:
            for s in range(a.seed_start, a.seed_start + a.n):
                for e, f in run.items():
                    t0 = time.perf_counter()
                    f(team, seed=s, variant=v)
                    t[e] += time.perf_counter() - t0
                n += 1
        for e in run:
            tot[e] += t[e]
        nb += n
        ms = {e: 1000 * t[e] / n for e in run}
        ratio = (ms["vendor"] / ms["fast"]) if len(run) == 2 else None
        rows.append({"variant": v, "n": n, **{f"{e}_ms": ms[e] for e in run}, "ratio": ratio})
        print(f"{v:12s} " + " ".join(f"{ms[e]:10.2f}" for e in run) + (f"  {ratio:6.1f}x" if ratio else ""),
              flush=True)
    ms = {e: 1000 * tot[e] / nb for e in run}
    ratio = (ms["vendor"] / ms["fast"]) if len(run) == 2 else None
    print(f"{'ALL':12s} " + " ".join(f"{ms[e]:10.2f}" for e in run) + (f"  {ratio:6.1f}x" if ratio else ""))
    for e in run:
        per_h = 3600_000 / ms[e]
        print(f"{e}: {1000 / ms[e]:.1f} battles/s/core = {per_h:,.0f}/h/core, x4 cores = {4 * per_h:,.0f}/h")
    if a.json:
        out = {"impl": platform.python_implementation(), "version": platform.python_version(), "n": a.n,
               "seed_start": a.seed_start, "teams": a.teams.split(","), "rows": rows,
               "all": {f"{e}_ms": ms[e] for e in run}, "ratio": ratio}
        Path(a.json if os.path.isabs(a.json) else REPO / a.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
