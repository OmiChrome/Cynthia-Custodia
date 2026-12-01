"""Evaluation backend for the search. Uses tools/simapi.Evaluator (results index + telemetry + simcount) when present;
otherwise a minimal fastsim multiprocessing fallback (no index, for tests only).

`evaluate(tasks) -> list of rows` with task = (team_json, variant, seed); row has at least win, turns, variant, seed.
"""
from __future__ import annotations

import multiprocessing as mp
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
for p in (str(REPO), str(REPO / "tools")):
    if p not in sys.path:
        sys.path.insert(0, p)


def _fb_init():
    global _run
    from fastsim.runner import run_battle as _rb
    _run = _rb


def _fb_chunk(chunk):
    out = []
    for team, variant, seed in chunk:
        v = str(REPO / variant[5:]) if variant.startswith("file:") else variant
        r = _run(team, seed=seed, variant=v)
        out.append({"win": int(r["winner"] == "a"), "turns": r["turns"], "variant": variant, "seed": seed,
                    "end_reason": r["end_reason"]})
    return out


class FallbackEvaluator:
    def __init__(self, workers: int = 4, run: str = "test", **_):
        self.pool = mp.get_context("fork").Pool(workers, initializer=_fb_init)
        self.workers = workers

    def evaluate(self, tasks, full_log_teams=()):
        n = max(1, len(tasks) // (self.workers * 8))
        chunks = [tasks[i:i + n] for i in range(0, len(tasks), n)]
        out = []
        for res in self.pool.map(_fb_chunk, chunks):
            out.extend(res)
        return out

    def close(self):
        self.pool.close(); self.pool.join()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def get_evaluator(workers: int = 4, run: str = "S2_test", telemetry: bool = True, force_fallback: bool = False):
    if not force_fallback and os.environ.get("S2_FALLBACK") != "1":
        try:
            from simapi import Evaluator  # type: ignore
            return Evaluator(workers=workers, run=run, telemetry=telemetry)
        except ImportError:
            pass
    return FallbackEvaluator(workers=workers, run=run)
