#!/usr/bin/env python3
"""Telemetry rows for one team (Stage 7 analyst): load, or produce, the per-battle summary rows.

Summary rows live in telemetry/summary/<run>/part-*.parquet (fastsim/telemetry.summarize, one row
per battle: mons_a / mons_b JSON, cynthia_lead, tie_list, vol_switches(_phantom), pp_exhausted, ...).
Analysis runs are named S2_analysis_<name> (run class `search`).

Why `ensure` does more than call the Evaluator: the Evaluator only writes a summary row for a battle
it inserts into the results store. A battle that is already cached in the store (e.g. the 100000-
100999 block from the mechanics runs, which had no telemetry) is returned from the cache with no
summary. `ensure` therefore (1) evaluates the tasks through Evaluator(run=S2_analysis_<name>,
telemetry=True), which writes summaries for every new battle, then (2) recomputes the missing
summaries with the same worker code (simapi._job with telemetry on), writes them under the same
run, and checks that the recomputed win equals the stored win for every cached battle.

CLI:
  python tools/analysis/telem.py ensure --team X.json --name NAME [--variants public,aggressive,patient] [--seeds 100000:101000]
  python tools/analysis/telem.py info --name NAME --team X.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

TIER1 = ("public", "aggressive", "patient")
SUMMARY_ROOT = REPO / "telemetry" / "summary"


def run_name(name: str) -> str:
    return name if name.startswith("S2_analysis_") else f"S2_analysis_{name}"


def team_key(team: Any) -> Tuple[List[Dict[str, Any]], str]:
    from tools.common import canonical_team, team_hash
    canon = canonical_team(team)
    return canon, team_hash(canon)


def _existing_keys(run: str) -> Set[Tuple[str, str, int]]:
    import pyarrow.parquet as pq
    d = SUMMARY_ROOT / run
    keys: Set[Tuple[str, str, int]] = set()
    if not d.exists():
        return keys
    for fp in sorted(d.glob("part-*.parquet")):
        t = pq.read_table(fp, columns=["team_hash", "variant", "seed"]).to_pydict()
        keys.update((h, v, int(s)) for h, v, s in zip(t["team_hash"], t["variant"], t["seed"]))
    return keys


def ensure(team: Any, name: str, variants: Sequence[str] = TIER1, seeds: Iterable[int] = range(100000, 101000),
           workers: int = 4) -> Dict[str, Any]:
    """Make sure every (team, variant, seed) has a summary row under run S2_analysis_<name>."""
    from tools import simapi
    from tools.resultsdb import ResultsDB
    from tools.common import canonical_team
    from tools.simapi import _norm_variant
    run = run_name(name)
    canon, th = team_key(team)
    seeds = [int(s) for s in seeds]
    tasks = [(canon, v, s) for v in variants for s in seeds]

    with simapi.Evaluator(workers=workers, run=run, telemetry=True) as ev:
        ev.evaluate(tasks)
        eval_last = dict(ev.last)

    have = _existing_keys(run)
    missing: Dict[str, List[int]] = {}
    labels: Dict[str, str] = {}
    for v in variants:
        label, spec = _norm_variant(v)
        labels[v] = label
        miss = [s for s in seeds if (th, label, s) not in have]
        if miss:
            missing[v] = miss
    stats: Dict[str, Any] = {"run": run, "team_hash": th, "evaluator": eval_last,
                             "missing_filled": sum(len(x) for x in missing.values())}
    if not missing:
        return stats

    db = ResultsDB()
    cached = {v: db.get_rows(th, labels[v], missing[v], "search") for v in missing}
    jobs = []
    for v, ss in missing.items():
        _, spec = _norm_variant(v)
        for i in range(0, len(ss), 200):
            jobs.append((canon, th, spec, labels[v], ss[i:i + 200], False, run))
    from multiprocessing import Pool
    rows_out: List[Dict[str, Any]] = []
    mism: List[Tuple[str, int, int, int]] = []
    if workers > 1:
        pool = Pool(workers, initializer=simapi._winit, initargs=(True,))
        it = pool.imap(simapi._job, jobs)
    else:
        simapi._winit(True)
        pool = None
        it = map(simapi._job, jobs)
    for job, res in zip(jobs, it):
        label = job[3]
        for s, win, turns, end_reason, summ, _line in res:
            rows_out.append(summ)
            c = cached[[v for v in missing if labels[v] == label][0]].get(s)
            if c is not None and int(c["win"]) != int(win):
                mism.append((label, s, int(c["win"]), int(win)))
    if pool is not None:
        pool.close()
        pool.join()
    if mism:
        raise RuntimeError(f"recomputed summaries disagree with the store on {len(mism)} battles, e.g. {mism[:3]}")
    db.summaries.add(run, rows_out)
    db.summaries.flush()
    db.close()
    from tools import simcount
    simcount.add("analysis", len(rows_out))
    stats["recomputed"] = len(rows_out)
    stats["store_check"] = "ok: recomputed wins equal stored wins on all cached battles"
    return stats


def load(name: str, team: Any, variants: Sequence[str] = TIER1, seeds: Optional[Iterable[int]] = None):
    """Summary rows of one team as a pandas DataFrame, with parsed mon lists (mons_a, mons_b)."""
    import pandas as pd
    run = run_name(name)
    d = SUMMARY_ROOT / run
    _, th = team_key(team)
    df = pd.read_parquet(d)
    from tools.simapi import _norm_variant
    labels = [_norm_variant(v)[0] for v in variants]
    df = df[(df["team_hash"] == th) & (df["variant"].isin(labels))]
    if seeds is not None:
        df = df[df["seed"].isin(list(seeds))]
    df = df.drop_duplicates(subset=["variant", "seed"], keep="first").reset_index(drop=True)
    df["mons_a"] = df["mons_a"].map(json.loads)
    df["mons_b"] = df["mons_b"].map(json.loads)
    df["tie_list"] = df["tie_list"].map(json.loads)
    return df


def _seeds(s: str) -> range:
    a, b = s.split(":")
    return range(int(a), int(b))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("ensure")
    e.add_argument("--team", required=True)
    e.add_argument("--name", required=True)
    e.add_argument("--variants", default=",".join(TIER1))
    e.add_argument("--seeds", default="100000:101000")
    e.add_argument("--workers", type=int, default=4)
    i = sub.add_parser("info")
    i.add_argument("--team", required=True)
    i.add_argument("--name", required=True)
    a = ap.parse_args()
    from tools.common import canonical_team
    team = canonical_team(a.team)
    if a.cmd == "ensure":
        st = ensure(team, a.name, a.variants.split(","), _seeds(a.seeds), a.workers)
        print(json.dumps(st, indent=1, default=str))
    else:
        df = load(a.name, team)
        print(df.groupby("variant")["win"].agg(["count", "sum", "mean"]).to_string())


if __name__ == "__main__":
    main()
