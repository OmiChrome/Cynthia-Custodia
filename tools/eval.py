#!/usr/bin/env python3
"""Evaluate teams against Cynthia variants with common random numbers (same seeds for every team).

    python tools/eval.py --team baselines/meomeow.json --team baselines/datasage.json \
        --variants tier1 --n 1000 --seed-start 0 --workers 2 --engine fast --out results/A_eval.jsonl

--variants: comma list of official names, the aliases tier1 / tier2 / all, and/or
            file:path/to/variant.json (custom Cynthia config; recorded as variant "file:<stem>").
Resumable: (team_hash, variant, seed) triples already present in ANY results/**/*.jsonl are
skipped (tools/common.done_keys); stats are computed over all recorded rows for the requested
seeds. Rows are appended (flock) after every chunk. Our side is always played by the default
baseline policy (policy=None).

Library use:
    from tools.eval import evaluate
    stats = evaluate([team_or_path, ...], ["public", "aggressive", "patient"], range(0, 1000),
                     workers=2, engine="fast", out="results/X_run.jsonl")
    stats[team_hash]["public"] -> {"n", "wins", "win_rate", "ci_lo", "ci_hi", "avg_turns_wins"}
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.common import (ALL_OFFICIAL, TIER1, TIER2, RESULTS, append_results, canonical_team,  # noqa: E402
                          done_keys, iter_results, team_hash, wilson)
from tools import simcount  # noqa: E402

VENDOR = REPO / "vendor" / "sim"


def expand_variants(spec: str | Sequence[str]) -> List[str]:
    items = spec.split(",") if isinstance(spec, str) else list(spec)
    out: List[str] = []
    for it in items:
        it = it.strip()
        if not it:
            continue
        if it == "tier1":
            out += TIER1
        elif it == "tier2":
            out += TIER2
        elif it == "all":
            out += ALL_OFFICIAL
        else:
            out.append(it)
    seen = set()
    return [v for v in out if not (v in seen or seen.add(v))]


def variant_label(v: str) -> str:
    """Name recorded in results: official name, or file:<stem> for a custom config."""
    if v.startswith("file:"):
        return "file:" + Path(v[5:]).stem
    return v


# ---------------------------------------------------------------------------- worker side
_W: Dict[str, Any] = {}


def _winit(engine: str) -> None:
    _W["engine"] = engine
    if engine == "vendor":
        p = str(VENDOR)
        if p not in sys.path:
            sys.path.insert(0, p)
        os.chdir(VENDOR)  # vendor load_all() reads the relative path "cynthia_data"
        from engine.runner import run_battle
        from tools.parity import vendor_run_cfg
        _W["run"] = run_battle
        _W["run_cfg"] = vendor_run_cfg
    else:
        from fastsim.runner import run_battle
        _W["run"] = run_battle


def _abs_cfg(path: str) -> str:
    p = Path(path)
    if not p.is_absolute():
        p = REPO / p
    return str(p)


def _job(args: Tuple[List[Dict[str, Any]], str, str, str, List[int], str]) -> List[Dict[str, Any]]:
    team, th, variant, label, seeds, src = args
    run = _W["run"]
    rows = []
    for s in seeds:
        if variant.startswith("file:"):
            cfg = _abs_cfg(variant[5:])
            if _W["engine"] == "vendor":
                r = _W["run_cfg"](team, s, Path(cfg), debug=False)
            else:
                r = run(team, seed=s, variant=cfg)
        else:
            r = run(team, seed=s, variant=variant)  # NEVER pass policy=
        if "error" in r:
            raise ValueError(f"illegal team {th}: {r.get('errors')}")
        rows.append({"team_hash": th, "variant": label, "seed": s, "win": 1 if r["winner"] == "a" else 0,
                     "turns": r["turns"], "end_reason": r["end_reason"], "engine": _W["engine"], "src": src})
    return rows


# ---------------------------------------------------------------------------- driver
def _stats(rows: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    n = wins = tw = 0
    for r in rows:
        n += 1
        if r["win"]:
            wins += 1
            tw += r["turns"]
    p, lo, hi = wilson(wins, n)
    return {"n": n, "wins": wins, "win_rate": p, "ci_lo": lo, "ci_hi": hi,
            "avg_turns_wins": (tw / wins) if wins else float("nan")}


def evaluate(
    teams: Sequence[Any],
    variants: Sequence[str] | str,
    seeds: Iterable[int],
    workers: int = 2,
    engine: str = "fast",
    out: Optional[str | Path] = None,
    chunk: int = 50,
    src: str = "A/eval",
    verbose: bool = True,
) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Run missing battles, append them to `out`, and return stats[team_hash][variant_label]."""
    variants = expand_variants(variants)
    seeds = list(seeds)
    out = Path(out) if out else RESULTS / f"eval_{engine}.jsonl"
    tlist = [canonical_team(t) for t in teams]
    hashes = [team_hash(t) for t in tlist]
    have = done_keys(set(hashes))
    jobs = []
    for t, th in zip(tlist, hashes):
        for v in variants:
            lab = variant_label(v)
            todo = [s for s in seeds if (th, lab, s) not in have]
            for i in range(0, len(todo), chunk):
                jobs.append((t, th, v, lab, todo[i:i + chunk], src))
    total = sum(len(j[4]) for j in jobs)
    if verbose:
        print(f"[eval] {len(tlist)} team(s) x {len(variants)} variant(s) x {len(seeds)} seeds: "
              f"{total} battles to run, engine={engine}, workers={workers}", file=sys.stderr, flush=True)
    t0 = time.time()
    if jobs:
        done_n = 0
        if workers <= 1:
            _winit(engine)
            it = map(_job, jobs)
            pool = None
        else:
            pool = Pool(workers, initializer=_winit, initargs=(engine,))
            it = pool.imap_unordered(_job, jobs)
        try:
            last = time.time()
            for rows in it:
                append_results(out, rows)
                done_n += len(rows)
                if verbose and time.time() - last > 30:
                    last = time.time()
                    rate = done_n / (last - t0)
                    print(f"[eval] {done_n}/{total} ({rate:.1f} battles/s)", file=sys.stderr, flush=True)
        finally:
            if pool is not None:
                pool.close()
                pool.join()
        if verbose:
            el = time.time() - t0
            print(f"[eval] ran {done_n} battles in {el:.1f}s ({done_n / max(el, 1e-9):.1f}/s)",
                  file=sys.stderr, flush=True)
        simcount.add("official" if out.name.startswith("official_") else "search", done_n)  # counter (tools/simcount.py)
    # Stats over every recorded row for the requested (team, variant, seed) triples.
    want = {(th, variant_label(v)) for th in hashes for v in variants}
    seedset = set(seeds)
    buckets: Dict[Tuple[str, str], Dict[int, Dict[str, Any]]] = {k: {} for k in want}
    for r in iter_results():
        k = (r.get("team_hash"), r.get("variant"))
        if k in buckets and r.get("seed") in seedset:
            buckets[k][int(r["seed"])] = r  # one row per seed
    stats: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for th in hashes:
        stats[th] = {}
        for v in variants:
            lab = variant_label(v)
            stats[th][lab] = _stats(buckets[(th, lab)].values())
        t1 = [stats[th][v]["win_rate"] for v in TIER1 if v in stats[th]]
        if len(t1) == 3:
            stats[th]["tier1_mean"] = {"win_rate": sum(t1) / 3}
    return stats


def print_table(teams: Sequence[Any], names: Sequence[str], stats: Dict[str, Dict[str, Dict[str, Any]]],
                variants: Sequence[str]) -> None:
    labs = [variant_label(v) for v in expand_variants(variants)]
    print(f"{'team':28s} {'hash':16s} {'variant':14s} {'n':>6s} {'win%':>7s} {'95% CI':>17s} {'turns(W)':>8s}")
    for t, nm in zip(teams, names):
        th = team_hash(t)
        for lab in labs:
            s = stats[th][lab]
            if s["n"] == 0:
                print(f"{nm[:28]:28s} {th} {lab[:14]:14s} {0:6d}")
                continue
            print(f"{nm[:28]:28s} {th} {lab[:14]:14s} {s['n']:6d} {100 * s['win_rate']:6.1f}% "
                  f"[{100 * s['ci_lo']:5.1f}, {100 * s['ci_hi']:5.1f}]% {s['avg_turns_wins']:8.2f}")
        if "tier1_mean" in stats[th]:
            print(f"{nm[:28]:28s} {th} {'TIER1 MEAN':14s} {'':6s} {100 * stats[th]['tier1_mean']['win_rate']:6.1f}%")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--team", action="append", required=True, help="team JSON path (repeatable)")
    ap.add_argument("--variants", default="tier1")
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--engine", choices=["fast", "vendor"], default="fast")
    ap.add_argument("--out", default=None, help="results JSONL (default results/eval_<engine>.jsonl)")
    ap.add_argument("--chunk", type=int, default=50)
    ap.add_argument("--src", default="A/eval")
    ap.add_argument("--json", action="store_true", help="also print stats as JSON")
    a = ap.parse_args()
    teams = [canonical_team(p) for p in a.team]
    seeds = range(a.seed_start, a.seed_start + a.n)
    stats = evaluate(teams, a.variants, seeds, workers=a.workers, engine=a.engine, out=a.out,
                     chunk=a.chunk, src=a.src)
    print_table(teams, [Path(p).stem for p in a.team], stats, a.variants)
    if a.json:
        print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()
