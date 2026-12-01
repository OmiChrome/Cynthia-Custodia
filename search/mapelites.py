"""Stage 2: MAP-Elites archetype exploration (resumable).

Archive cell = (has_slaking, n slots <= 2 pts (0-3), lead role by lead's slot-0 move type: ice/ground/fighting/water/other).
Each cell keeps its top K teams. Fitness = L at rung 1 = mean Tier-1 win rate over the SAME 60 seeds per variant (CRN,
seed block 1: 100000..100059). Every evaluated team is appended to `evaluated.jsonl` (surrogate training data).

  python search/mapelites.py --run S2_me1 --budget 20000 --batch 400
Checkpoints: checkpoints/<run>/state.json (archive, rng state, counters) after every generation.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.backend import get_evaluator  # noqa: E402
from search.genome import Pool, crossover, descriptors, from_json, legal, mutate, thash, to_json  # noqa: E402

T1 = ("public", "aggressive", "patient")


def rung_seeds(block: int, n: int):
    return list(range(block * 100_000, block * 100_000 + n))


class Archive:
    def __init__(self, k: int = 8):
        self.k = k
        self.cells: dict = {}  # cell key -> list of {hash, team, fit, wins}

    def insert(self, cell: str, entry: dict) -> bool:
        lst = self.cells.setdefault(cell, [])
        if any(e["hash"] == entry["hash"] for e in lst):
            return False
        lst.append(entry)
        lst.sort(key=lambda e: -e["fit"])
        del lst[self.k:]
        return entry in lst

    def all(self):
        return [e for lst in self.cells.values() for e in lst]

    def best(self):
        return max(self.all(), key=lambda e: e["fit"], default=None)

    def qd(self):
        return sum(lst[0]["fit"] for lst in self.cells.values())


def evaluate_teams(ev, teams, seeds):
    tasks = [(to_json(t), v, s) for t in teams for v in T1 for s in seeds]
    rows = ev.evaluate(tasks)
    per = len(T1) * len(seeds)
    out = []
    for i, t in enumerate(teams):
        rs = rows[i * per:(i + 1) * per]
        wins = {v: sum(r["win"] for r in rs if r["variant"] == v) for v in T1}
        fit = sum(wins.values()) / per
        out.append({"hash": thash(t), "team": to_json(t), "fit": round(fit, 5), "wins": wins, "n": len(seeds)})
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="S2_me1")
    ap.add_argument("--budget", type=int, default=20000, help="max team evaluations")
    ap.add_argument("--batch", type=int, default=400)
    ap.add_argument("--n", type=int, default=60, help="battles per Tier-1 variant (rung 1)")
    ap.add_argument("--block", type=int, default=1)
    ap.add_argument("--k", type=int, default=8)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=20261201)
    ap.add_argument("--warm", default=str(REPO / "checkpoints" / "S2_warmstart.json"))
    a = ap.parse_args()

    cdir = REPO / "checkpoints" / a.run
    cdir.mkdir(parents=True, exist_ok=True)
    state_p, evald_p, prog_p = cdir / "state.json", cdir / "evaluated.jsonl", cdir / "progress.jsonl"
    pool = Pool()
    arch = Archive(a.k)
    rng = random.Random(a.seed)
    gen, n_evals = 0, 0
    seen = set()
    if state_p.exists():  # resume
        st = json.load(open(state_p))
        arch.cells = st["cells"]
        gen, n_evals = st["gen"], st["n_evals"]
        rng.setstate(tuple(st["rng"][0:1]) + (tuple(st["rng"][1]),) + tuple(st["rng"][2:]))
        print(f"[me] resumed gen={gen} evals={n_evals} cells={len(arch.cells)}", flush=True)
    if evald_p.exists():
        for line in open(evald_p):
            try:
                seen.add(json.loads(line)["hash"])
            except Exception:
                pass
    seeds = rung_seeds(a.block, a.n)

    def add_results(res, gen):
        nonlocal n_evals
        with open(evald_p, "a") as f:
            for e in res:
                t = from_json(e["team"])
                cell = "-".join(map(str, descriptors(pool, t)))
                e["cell"], e["gen"] = cell, gen
                f.write(json.dumps(e) + "\n")
                seen.add(e["hash"])
                arch.insert(cell, {k: e[k] for k in ("hash", "team", "fit", "wins")})
        n_evals += len(res)

    def save():
        tmp = state_p.with_suffix(".tmp")
        json.dump({"cells": arch.cells, "gen": gen, "n_evals": n_evals, "rng": rng.getstate(), "args": vars(a),
                   "seeds": [seeds[0], seeds[-1]]}, open(tmp, "w"))
        tmp.replace(state_p)

    with get_evaluator(workers=a.workers, run=a.run) as ev:
        if gen == 0 and not arch.cells:
            warm = [from_json(t["team"]) for t in json.load(open(a.warm))]
            warm = [t for t in warm if legal(pool, t) and thash(t) not in seen]
            t0 = time.time()
            add_results(evaluate_teams(ev, warm, seeds), 0)
            gen = 1
            save()
            print(f"[me] warm start: {len(warm)} teams in {time.time()-t0:.0f}s; best {arch.best()['fit']:.3f}", flush=True)
        while n_evals < a.budget:
            t0 = time.time()
            elites = arch.all()
            cells = list(arch.cells.values())
            kids, hs = [], set()
            tries = 0
            while len(kids) < a.batch and tries < a.batch * 50:
                tries += 1
                lst = rng.choice(cells)
                p1 = from_json(lst[min(int(rng.expovariate(0.7)), len(lst) - 1)]["team"])
                if rng.random() < 0.3:
                    p2 = from_json(rng.choice(elites)["team"])
                    c = crossover(pool, p1, p2, rng)
                    c = mutate(pool, c, rng) if (c is not None and rng.random() < 0.5) else c
                    if c is not None and not legal(pool, c):
                        c = None
                else:
                    c = p1
                    for _ in range(1 + int(rng.expovariate(1.0))):
                        c2 = mutate(pool, c, rng)
                        c = c2 if c2 is not None else c
                    c = None if c == p1 else c
                if c is None:
                    continue
                h = thash(c)
                if h in seen or h in hs:
                    continue
                hs.add(h)
                kids.append(c)
            res = evaluate_teams(ev, kids, seeds)
            add_results(res, gen)
            b = arch.best()
            prog = {"ts": time.strftime("%F %T"), "gen": gen, "evals": n_evals, "battles": n_evals * a.n * 3,
                    "best_fit": b["fit"], "best_hash": b["hash"], "cells": len(arch.cells), "qd": round(arch.qd(), 3),
                    "batch_best": max(r["fit"] for r in res) if res else None, "sec": round(time.time() - t0, 1)}
            with open(prog_p, "a") as f:
                f.write(json.dumps(prog) + "\n")
            print("[me]", json.dumps(prog), flush=True)
            gen += 1
            save()
    print("[me] budget reached", flush=True)


if __name__ == "__main__":
    main()
