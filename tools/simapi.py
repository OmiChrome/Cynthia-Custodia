#!/usr/bin/env python3
"""Evaluator: the one API the Stage 2-5 search uses to score teams (Stage 0, infra).

    from tools.simapi import Evaluator
    with Evaluator(workers=4, run="S2_map_a") as ev:
        rows = ev.evaluate([(team, "public", s) for s in range(60)] + [(team, "file:pool/tier3/t3_x.json", s) ...])
        k, n = ...   # rows: dicts {team_hash, variant, seed, win, turns, end_reason, engine}
        stats = ev.winrates(team, ["public", "aggressive", "patient"], range(60))  # {variant: (k, n)}

* team: list of 6 {species, moves} (or a dict with "pokemon", or a path); order-sensitive, team_hash v2.
* variant: an official name, or "file:<path>" for a custom Cynthia config (label "file:<stem>").
* Tasks already in the index (same run class) are NOT re-run: their stored rows are returned.
* Only the battles actually run are counted (tools/simcount.py, kind official or search).
* Workers run fastsim (behaviour-identical to vendor/sim, see fastsim/README.md) with debug=True when
  telemetry is on. The parent process alone writes the results store, the index, the telemetry
  summaries and the counter. Output rows are in task order.
* Full event logs (2% deterministic sample + every battle of `full_log_teams`) go to
  telemetry/logs/<run>/*.jsonl.zst. Per-(team, variant) aggregates go to telemetry/agg/<run>.parquet.

Run `python tools/simapi.py bench --seeds 0:600 --workers 4` for a throughput probe (queue it).
"""
from __future__ import annotations

import hashlib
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

from tools.common import canonical_team, team_hash  # noqa: E402
from tools.resultsdb import ResultsDB, run_class_of  # noqa: E402
from tools import simcount  # noqa: E402

CHUNK = 200

_W: Dict[str, Any] = {}


# ---------------------------------------------------------------------------- worker side
def _winit(telemetry: bool) -> None:
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    from fastsim.runner import run_battle, _get_data
    _get_data()  # load GameData once per worker
    if str(REPO / "tools") not in sys.path:
        sys.path.insert(0, str(REPO / "tools"))
    from variants_ext import run_any

    def _run(team, seed, variant, debug=False):
        if variant.startswith("public_lead:") or variant.startswith("pol:"):  # forced leads / policy runs
            return run_any(team, variant, seed, "fast", debug=debug)
        return run_battle(team, seed=seed, variant=variant, debug=debug)
    _W["run"] = _run
    _W["telemetry"] = telemetry


def _job(args: Tuple) -> List[Tuple]:
    team, th, spec, label, seeds, log_all, run = args
    from fastsim import telemetry as T
    run_battle = _W["run"]
    out = []
    for s in seeds:
        if _W["telemetry"]:
            with T.recording() as rec:
                r = run_battle(team, seed=s, variant=spec, debug=True)
            if "error" in r:
                raise ValueError(f"illegal team {th}: {r.get('errors')}")
            summ = T.summarize(r, rec, th, label, s, run)
            want_log = log_all or T.sampled_for_log(th, label, s)
            line = None
            if want_log:
                line = T.log_jsonl_line(r, th, label, s)
        else:
            r = run_battle(team, seed=s, variant=spec, debug=False)
            if "error" in r:
                raise ValueError(f"illegal team {th}: {r.get('errors')}")
            summ, line = None, None
        out.append((s, 1 if r["winner"] == "a" else 0, r["turns"], r["end_reason"], summ, line))
    return out


# ---------------------------------------------------------------------------- driver side
def _pol_sha(path):
    import hashlib
    p = Path(path)
    if not p.is_absolute():
        p = Path(__file__).resolve().parent.parent / p
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def _norm_variant(v: str) -> Tuple[str, str]:
    """-> (label recorded in the index, spec passed to fastsim)."""
    if v.startswith("pol:"):  # "pol:<policy.py>|<inner>" -> label "pol:<stem>|<inner label>", spec unchanged
        path, inner = v[4:].split("|", 1)
        return "pol:" + Path(path).stem + "@" + _pol_sha(path) + "|" + _norm_variant(inner)[0], v
    if v.startswith("file:"):
        p = Path(v[5:])
        if not p.is_absolute():
            p = REPO / p
        return "file:" + p.stem, str(p)
    return v, v


def _safe(label: str) -> str:
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in label)


class Evaluator:
    def __init__(self, workers: int = 4, run: str = "S2_scratch", telemetry: bool = True,
                 chunk: int = CHUNK, db: Optional[ResultsDB] = None) -> None:
        self.workers = max(1, int(workers))
        self.run = run
        self.run_class = run_class_of(run)
        self.kind = "official" if self.run_class == "official" else "search"
        self.telemetry = bool(telemetry)
        self.chunk = int(chunk)
        self.db = db or ResultsDB()
        self.log_dir = self.db.summaries.base.parent / "logs"  # telemetry/logs (repo) or <scratch>/logs
        self.last: Dict[str, float] = {}
        self._pool = None
        if self.workers > 1:
            self._pool = Pool(self.workers, initializer=_winit, initargs=(self.telemetry,))
        else:
            _winit(self.telemetry)

    # context manager
    def __enter__(self) -> "Evaluator":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def close(self) -> None:
        if self._pool is not None:
            self._pool.close()
            self._pool.join()
            self._pool = None
        self.db.flush()
        try:
            self.db.export_telem_agg(self.run)
        except Exception as exc:  # never fail a run over the git-tracked aggregate
            print(f"[simapi] telemetry aggregate export failed: {exc}", file=sys.stderr, flush=True)

    def _imap(self, jobs: List[Tuple]):
        if self._pool is None:
            return map(_job, jobs)
        return self._pool.imap(_job, jobs)

    def evaluate(self, tasks: Sequence[Tuple[Any, str, int]], full_log_teams: Iterable[Any] = ()) -> List[Dict[str, Any]]:
        t0 = time.time()
        full_hashes = set()
        for t in full_log_teams:
            full_hashes.add(team_hash(canonical_team(t)))

        # 1. normalise tasks and collect what is already in the index
        norm: List[Tuple[str, str, str, int, List[Dict[str, Any]], str]] = []
        team_cache: Dict[str, Tuple[List[Dict[str, Any]], str]] = {}
        for team, variant, seed in tasks:
            canon = canonical_team(team)
            th = team_hash(canon)
            if th not in team_cache:
                team_cache[th] = (canon, json.dumps(canon, separators=(",", ":")))
                self.db.add_team(team_cache[th][1], th)
            label, spec = _norm_variant(variant)
            norm.append((th, label, spec, int(seed), canon, spec))
        need: Dict[Tuple[str, str], List[int]] = {}
        for th, label, spec, seed, _, _ in norm:
            need.setdefault((th, label), []).append(seed)
        cached: Dict[Tuple[str, str], Dict[int, Dict[str, Any]]] = {}
        for (th, label), seeds in need.items():
            cached[(th, label)] = self.db.get_rows(th, label, seeds, self.run_class)

        # 2. jobs for the battles that are missing (ordered by team, variant, then seed chunks)
        jobs: List[Tuple] = []
        todo: Dict[Tuple[str, str], List[int]] = {}
        for th, label, spec, seed, canon, _ in norm:
            if seed in cached[(th, label)]:
                continue
            lst = todo.setdefault((th, label), [])
            if seed not in lst:
                lst.append(seed)
        spec_of = {(th, label): spec for th, label, spec, _, _, _ in norm}
        for (th, label), seeds in todo.items():
            canon = team_cache[th][0]
            log_all = th in full_hashes
            for i in range(0, len(seeds), self.chunk):
                jobs.append((canon, th, spec_of[(th, label)], label, seeds[i:i + self.chunk], log_all, self.run))

        # 3. run, then write from the parent process only
        fresh: Dict[Tuple[str, str, int], Dict[str, Any]] = {}
        ran = 0
        for job, res in zip(jobs, self._imap(jobs)):
            canon, th, spec, label, seeds, log_all, run = job
            rows, summs, lines = [], [], []
            for s, win, turns, end_reason, summ, line in res:
                rows.append({"team_hash": th, "variant": label, "seed": s, "win": win,
                             "turns": turns, "end_reason": end_reason, "engine": "fast", "run": run})
                summs.append(summ)
                if line is not None:
                    lines.append(line)
            self.db.add_rows(rows, self.run, summs if self.telemetry else None)
            for r in rows:
                fresh[(th, label, r["seed"])] = r
            ran += len(rows)
            simcount.add(self.kind, len(rows))
            if lines:
                _write_log_chunk(self.log_dir, self.run, th, label, seeds[0], lines)
        self.db.flush()
        if jobs:
            self.db.export_telem_agg(self.run)

        # 4. output in task order
        out: List[Dict[str, Any]] = []
        for th, label, spec, seed, _, _ in norm:
            r = fresh.get((th, label, seed)) or cached[(th, label)][seed]
            out.append(r)
        self.last = {"tasks": len(norm), "cached": len(norm) - ran, "ran": ran,
                     "sec": time.time() - t0, "battles_per_s": ran / max(time.time() - t0, 1e-9)}
        return out

    def winrates(self, team: Any, variants: Sequence[str], seeds: Iterable[int]) -> Dict[str, Tuple[int, int]]:
        seeds = list(seeds)
        tasks = [(team, v, s) for v in variants for s in seeds]
        rows = self.evaluate(tasks)
        out: Dict[str, List[int]] = {}
        for v in variants:
            label, _ = _norm_variant(v)
            out.setdefault(label, [0, 0])
        for r in rows:
            k = out[r["variant"]]
            k[0] += int(r["win"])
            k[1] += 1
        return {lab: (k, n) for lab, (k, n) in out.items()}


def _write_log_chunk(log_dir: Path, run: str, th: str, label: str, seed0: int, lines: List[str]) -> None:
    import zstandard
    d = Path(log_dir) / run
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{th}_{_safe(label)}_{seed0}_{len(lines)}.jsonl.zst"
    if path.exists():
        return  # idempotent: the same chunk was already written
    data = zstandard.ZstdCompressor(level=9).compress("".join(lines).encode())
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# ---------------------------------------------------------------------------- CLI: throughput probe
def _parse_seeds(s: str) -> range:
    a, b = s.split(":")
    return range(int(a), int(b))


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description="Evaluator throughput probe (writes to the index under run S2_bench_*)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench")
    b.add_argument("--seeds", default="0:600")
    b.add_argument("--workers", type=int, default=4)
    b.add_argument("--run", default="S2_bench")
    b.add_argument("--no-telemetry", action="store_true")
    b.add_argument("--team", action="append", default=None)
    b.add_argument("--dir", default=None, help="scratch store dir (index + parquet); keeps bench rows out of results/")
    a = ap.parse_args()
    teams = a.team or [str(REPO / "baselines" / "meomeow.json")]
    variants = ["public", "aggressive", "patient"]
    seeds = _parse_seeds(a.seeds)
    tasks = []
    for t in teams:
        tj = json.loads(Path(t).read_text())
        for v in variants:
            for s in seeds:
                tasks.append((tj, v, s))
    db = None
    if a.dir:
        d = Path(a.dir)
        db = ResultsDB(path=d / "index.sqlite", runs_dir=d / "runs", summary_dir=d / "summary")
    with Evaluator(workers=a.workers, run=a.run, telemetry=not a.no_telemetry, db=db) as ev:
        rows = ev.evaluate(tasks)
        print(json.dumps({"rows": len(rows), **ev.last, "workers": a.workers, "per_core_battles_per_s": round(ev.last["battles_per_s"] / a.workers, 1),
                          "telemetry": not a.no_telemetry, "run": a.run}, indent=1))


if __name__ == "__main__":
    main()
