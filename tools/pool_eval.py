"""Resumable evaluation of teams against the opponent pool (pool/manifest.json).

    python tools/pool_eval.py --team baselines/meomeow.json --tiers 1 --n 1000 --seed-start 50000 \
        --out results/D_baselines.jsonl --workers 1 [--engine vendor|fast]

Each (team_hash, variant, seed) already present anywhere in results/ is skipped (idempotent).
Official variants are run with engine.runner.run_battle(team, seed, variant=name) (never policy=);
tier-3 configs with tools.custom_variant.run_battle_cfg and recorded as variant "file:<stem>".
Rows follow the schema in tools/common.py. Engine "fast" uses fastsim.runner.run_battle
(only once Agent A's parity gate passes).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tools.common import append_results, canonical_team, done_keys, team_hash, wilson  # noqa: E402
from tools import simcount  # noqa: E402

_TEAM: Any = None
_ENGINE = "vendor"


def _init(team, engine):
    global _TEAM, _ENGINE
    _TEAM, _ENGINE = team, engine


def _one(job: Tuple[str, str, bool, int]) -> Dict[str, Any]:
    rv, cfg_file, official, seed = job
    if _ENGINE == "fast":
        from fastsim.runner import run_battle as fast_run
        r = fast_run(_TEAM, seed=seed, variant=(rv if official else str(REPO / cfg_file)))
    elif official:
        from tools.custom_variant import _enter_vendor
        _enter_vendor()
        from engine.runner import run_battle
        r = run_battle(_TEAM, seed=seed, variant=rv)  # policy=None, always
    else:
        from tools.custom_variant import run_battle_cfg
        r = run_battle_cfg(_TEAM, seed, REPO / cfg_file)
    if "error" in r:
        raise RuntimeError(r)
    return {"variant": rv, "seed": seed, "win": int(r["winner"] == "a"), "turns": int(r["turns"]),
            "end_reason": r["end_reason"]}


def pool_entries(tiers: List[int], names: List[str] | None = None) -> List[Dict[str, Any]]:
    man = json.loads((REPO / "pool" / "manifest.json").read_text())
    out = [e for e in man["entries"] if e["tier"] in tiers]
    if names:
        out = [e for e in out if e["name"] in names]
    return out


def run(team_path: str, tiers: List[int], n: int, seed_start: int, out: str, workers: int,
        engine: str, names: List[str] | None = None, src: str = "D/pool_eval", skip_scope: str = "all",
        hash_v1: bool = False) -> None:
    team = canonical_team(REPO / team_path if not os.path.isabs(team_path) else team_path)
    from tools import common as _c
    th = _c.team_hash_v1(team) if hash_v1 else _c.team_hash(team)
    if skip_scope == "out":  # only trust rows already in our own output file
        done = set()
        if (REPO / out).is_file():
            for line in open(REPO / out, encoding="utf-8"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if r.get("team_hash") == th:
                    done.add((th, r["variant"], int(r["seed"])))
    else:
        done = done_keys({th})
    jobs = []
    for e in pool_entries(tiers, names):
        for s in range(seed_start, seed_start + n):
            if (th, e["result_variant"], s) not in done:
                jobs.append((e["result_variant"], e["file"], e["official"], s))
    print(f"[pool_eval] team {th} ({team_path}): {len(jobs)} battles to run, engine={engine}, workers={workers}", flush=True)
    if not jobs:
        return
    t0 = time.time()
    buf: List[Dict[str, Any]] = []
    last_flush = time.time()

    def _emit(res):
        nonlocal last_flush
        res.update({"team_hash": th, "engine": engine, "src": src})
        buf.append(res)
        if len(buf) >= 200 or time.time() - last_flush > 60:
            append_results(REPO / out, buf)
            buf.clear()
            last_flush = time.time()

    if workers <= 1:
        _init(team, engine)
        for i, j in enumerate(jobs):
            _emit(_one(j))
            if (i + 1) % 1000 == 0:
                print(f"  {i + 1}/{len(jobs)} {(time.time() - t0) / (i + 1):.3f}s/battle", flush=True)
    else:
        with Pool(workers, initializer=_init, initargs=(team, engine)) as pool:
            for i, res in enumerate(pool.imap_unordered(_one, jobs, chunksize=20)):
                _emit(res)
                if (i + 1) % 1000 == 0:
                    print(f"  {i + 1}/{len(jobs)} {(time.time() - t0) / (i + 1):.3f}s/battle", flush=True)
    append_results(REPO / out, buf)
    print(f"[pool_eval] done {len(jobs)} in {time.time() - t0:.0f}s", flush=True)
    stem = Path(out).stem
    kind = "official" if (stem.startswith("official_") or stem == "D_baselines") else "analysis"
    simcount.add(kind, len(jobs))  # counter: battles actually run here (cached rows are skipped)
    simcount.flush()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", required=True, action="append")
    ap.add_argument("--tiers", default="1,2,3")
    ap.add_argument("--names", default=None, help="comma list of pool entry names (default all in tiers)")
    ap.add_argument("--n", type=int, default=300)
    ap.add_argument("--seed-start", type=int, default=50000)
    ap.add_argument("--out", default="results/D_pool.jsonl")
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--engine", choices=["vendor", "fast"], default="vendor")
    ap.add_argument("--hash-v1", action="store_true", help="key rows with the legacy v1 hash (resume pre-migration runs)")
    ap.add_argument("--skip-scope", choices=["all", "out"], default="all",
                    help="skip (team,variant,seed) already in any results/ file (all) or only in --out (out)")
    a = ap.parse_args()
    for t in a.team:
        run(t, [int(x) for x in a.tiers.split(",")], a.n, a.seed_start, a.out, a.workers, a.engine,
            a.names.split(",") if a.names else None, skip_scope=a.skip_scope, hash_v1=a.hash_v1)
