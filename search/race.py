"""Stage 3 + 4: racing memetic search with a surrogate pre-screen (resumable).

Each generation g (seed block b = base_block + g // 3, rotating every 3 generations; search seeds < 10,000,000):
  1. Candidates: g == 0 -> top teams of the MAP-Elites archive across niches; g > 0 -> carried elites + offspring.
     Offspring: 50k mutations/crossovers of the elites, scored by the surrogate (mean + kappa*std); top `--new` simulated.
  2. Successive halving on Tier 1 with CRN seeds of block b: rungs 60 -> 240 -> 1000 -> 4000 per variant.
     Keep the top third per rung; additionally keep anything within 1 paired SE of the cut team (conservative).
     The top `--protect` carried elites are always promoted.
  3. Teams reaching rung >= 3 (1000/variant) also run T2 + T3core + stretch (+ adv) at 300/variant -> R.
  4. Log evaluated.jsonl (surrogate data), leaderboard.json, progress; checkpoint state.
Stop: best rung-4 L improves < 0.5 pp over 3 generations, or total battles >= --max-battles.

  python search/race.py --run S2_race1 --archive checkpoints/S2_me1/state.json
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.backend import get_evaluator  # noqa: E402
from search.genome import Pool, crossover, from_json, legal, mutate, thash, to_json  # noqa: E402
from search.objectives import T1, pool_variants, score, wilson  # noqa: E402

RUNGS = (60, 240, 1000, 4000)
R_N = 300


def seeds_of(block, n):
    return list(range(block * 100_000, block * 100_000 + n))


class Racer:
    def __init__(self, a):
        self.a = a
        self.cdir = REPO / "checkpoints" / a.run
        self.cdir.mkdir(parents=True, exist_ok=True)
        self.pool = Pool()
        self.buckets = pool_variants()
        self.rng = random.Random(a.seed)
        self.st = {"gen": 0, "elites": [], "history": [], "battles": 0, "seen": []}
        p = self.cdir / "state.json"
        if p.exists():
            self.st = json.load(open(p))
            r = self.st.pop("rng", None)
            if r:
                self.rng.setstate((r[0], tuple(r[1]), r[2]))
            print(f"[race] resumed at gen {self.st['gen']}", flush=True)
        self.seen = set(self.st.get("seen", []))
        self.sur = None

    # ------------------------------------------------------------------ io
    def save(self):
        st = dict(self.st, seen=sorted(self.seen), rng=self.rng.getstate())
        tmp = self.cdir / "state.tmp"
        json.dump(st, open(tmp, "w"))
        tmp.replace(self.cdir / "state.json")

    def log_eval(self, rec):
        with open(self.cdir / "evaluated.jsonl", "a") as f:
            f.write(json.dumps(rec) + "\n")

    # ------------------------------------------------------------------ evaluation
    def run_t1(self, ev, teams, block, n):
        """-> per team: outcome matrix (3, n) of 0/1 on the first n seeds of block, all Tier-1 variants."""
        sd = seeds_of(block, n)
        tasks = [(to_json(t), v, s) for t in teams for v in T1 for s in sd]
        full = [to_json(t) for t in teams] if n >= RUNGS[2] else ()
        rows = ev.evaluate(tasks, full_log_teams=full) if full else ev.evaluate(tasks)
        self.st["battles"] += len(tasks)  # upper bound (cached rows are free); simcount has the exact number
        out = []
        per = 3 * n
        for i in range(len(teams)):
            w = np.array([r["win"] for r in rows[i * per:(i + 1) * per]], dtype=np.int8).reshape(3, n)
            out.append(w)
        return out

    def run_r(self, ev, team, block):
        sd = seeds_of(block, R_N)
        names = []
        tasks = []
        for b in ("t2", "t3core", "stretch", "adv"):
            for name, var in (self.buckets[b] if b != "t2" else [(v, v) for v, _ in self.buckets["t2"]]):
                names.append(name)
                tasks += [(to_json(team), var, s) for s in sd]
        rows = ev.evaluate(tasks)
        self.st["battles"] += len(tasks)
        wr = {}
        for i, name in enumerate(names):
            rs = rows[i * R_N:(i + 1) * R_N]
            wr[name] = (sum(r["win"] for r in rs), len(rs))
        return wr

    # ------------------------------------------------------------------ candidates
    def initial(self):
        st = json.load(open(self.a.archive))
        cells = st["cells"]
        picked = {}
        for lst in cells.values():  # top 5 per niche
            for e in lst[:5]:
                picked[e["hash"]] = e
        rest = sorted((e for lst in cells.values() for e in lst), key=lambda e: -e["fit"])
        for e in rest:
            if len(picked) >= self.a.init:
                break
            picked.setdefault(e["hash"], e)
        return [from_json(e["team"]) for e in sorted(picked.values(), key=lambda e: -e["fit"])[: self.a.init]]

    def train_surrogate(self):
        from search.features import Featurizer
        from search.surrogate import Surrogate, load_training
        paths = [REPO / "checkpoints" / r / "evaluated.jsonl" for r in self.a.train_runs.split(",")] + [self.cdir / "evaluated.jsonl"]
        teams, wins, ns = load_training(paths)
        if len(teams) < 2000:
            print(f"[race] surrogate skipped: {len(teams)} teams < 2000", flush=True)
            return None
        if self.sur is None:
            self.feat = Featurizer(self.pool)
        sur = Surrogate(self.feat, n_models=5, rounds=300, seed=self.st["gen"])
        log = sur.fit(teams, wins, ns)
        log["gen"] = self.st["gen"]
        with open(self.cdir / "surrogate_log.jsonl", "a") as f:
            f.write(json.dumps(log) + "\n")
        print("[race] surrogate", json.dumps(log), flush=True)
        self.sur = sur
        return sur

    def offspring(self, elites):
        n_gen = self.a.mutants if self.sur is not None else self.a.new
        cand, hs = [], set()
        tries = 0
        while len(cand) < n_gen and tries < n_gen * 5:
            tries += 1
            p1 = self.rng.choice(elites)
            if self.rng.random() < 0.25 and len(elites) > 1:
                c = crossover(self.pool, p1, self.rng.choice(elites), self.rng)
                c = c if (c is not None and legal(self.pool, c)) else None
            else:
                c = p1
                for _ in range(1 + int(self.rng.expovariate(1.2))):
                    c2 = mutate(self.pool, c, self.rng)
                    c = c2 if c2 is not None else c
                c = None if c == p1 else c
            if c is None:
                continue
            h = thash(c)
            if h in self.seen or h in hs:
                continue
            hs.add(h)
            cand.append(c)
        if self.sur is None or not cand:
            return cand[: self.a.new]
        mu, sd, _ = self.sur.predict(cand)
        acq = mu + self.a.kappa * sd
        order = np.argsort(-acq)[: self.a.new]
        return [cand[i] for i in order]

    # ------------------------------------------------------------------ one generation
    def generation(self, ev):
        g = self.st["gen"]
        block = self.a.base_block + g // 3
        if g == 0:
            teams = self.initial()
            protected = set()
        else:
            elites = [from_json(e["team"]) for e in self.st["elites"]]
            if self.a.surrogate:
                self.train_surrogate()
            kids = self.offspring(elites)
            teams = elites + kids
            protected = {thash(t) for t in elites[: self.a.protect]}
        for t in teams:
            self.seen.add(thash(t))
        alive = list(teams)
        res = {}
        t0 = time.time()
        for ri, n in enumerate(RUNGS):
            outs = self.run_t1(ev, alive, block, n)
            Ls = [float(o.mean()) for o in outs]
            for t, o, L in zip(alive, outs, Ls):
                h = thash(t)
                res[h] = {"team": t, "rung": ri + 1, "n": n, "L": L, "wins": {v: int(o[k].sum()) for k, v in enumerate(T1)}, "o": o}
                self.log_eval({"hash": h, "team": to_json(t), "block": block, "rung": ri + 1, "n": n, "gen": g,
                               "wins": res[h]["wins"], "L": round(L, 5)})
            if ri == len(RUNGS) - 1:
                break
            # Collapse behavioural duplicates: identical outcome vectors on every (variant, seed) at this rung
            # (e.g. a filler move that is never used). Keep the first (protected teams win ties).
            reps, dup = {}, 0
            for i in (sorted(range(len(alive)), key=lambda i: (thash(alive[i]) not in protected, i)) if n >= 240 else []):
                key = outs[i].tobytes()
                if key in reps:
                    dup += 1
                    continue
                reps[key] = i
            if dup and n >= 240:
                idx = sorted(reps.values())
                alive, outs, Ls = [alive[i] for i in idx], [outs[i] for i in idx], [Ls[i] for i in idx]
                print(f"[race] gen {g} rung {ri+1}: collapsed {dup} behavioural duplicates", flush=True)
            order = np.argsort(-np.array(Ls))
            k = max(1, math.ceil(len(alive) / 3))
            cut = outs[order[k - 1]].reshape(-1).astype(np.float32)
            keep = set(order[:k].tolist())
            for i in order[k:]:
                d = outs[i].reshape(-1).astype(np.float32) - cut
                se = d.std(ddof=1) / math.sqrt(len(d)) if d.std() > 0 else 0.0
                if d.mean() >= -se or thash(alive[i]) in protected:
                    keep.add(int(i))
            alive = [alive[i] for i in sorted(keep, key=lambda i: -Ls[i])]
            print(f"[race] gen {g} block {block} rung {ri+1} n={n}: {len(outs)} -> {len(alive)} "
                  f"(best L {max(Ls):.3f}) {time.time()-t0:.0f}s", flush=True)
        # R for every team that reached rung >= 3
        top = sorted((r for r in res.values() if r["rung"] >= 3), key=lambda r: -r["L"])
        board = []
        for r in top:
            wr = {v: (r["wins"][v], r["n"]) for v in T1}
            wr.update(self.run_r(ev, r["team"], block))
            sc = score(wr, self.buckets)
            ci = {v: [round(x, 4) for x in wilson(*wr[v])] for v in T1}
            board.append({"hash": thash(r["team"]), "team": to_json(r["team"]), "rung": r["rung"], "n": r["n"],
                          "block": block, "seeds": [seeds_of(block, 1)[0], seeds_of(block, r["n"])[-1]],
                          "wr": {k: list(v) for k, v in wr.items()}, "ci": ci,
                          **{k: (round(v, 5) if isinstance(v, float) else v) for k, v in sc.items()}})
        board.sort(key=lambda b: (-b["rung"], -b["L"]))
        best4 = [b for b in board if b["rung"] == 4]
        bestL = best4[0]["L"] if best4 else None
        bestR = max((b for b in board if b.get("R") is not None and b["rung"] == 4), key=lambda b: b["R"], default=None)
        # elites for next generation: top by L at the highest rung reached
        ranked = sorted(res.values(), key=lambda r: (-r["rung"], -r["L"]))
        self.st["elites"] = [{"hash": thash(r["team"]), "team": to_json(r["team"]), "L": r["L"], "rung": r["rung"]}
                             for r in ranked[: self.a.elites]]
        hist = {"gen": g, "block": block, "n_teams": len(teams), "best_L": bestL,
                "best_hash": best4[0]["hash"] if best4 else None, "best_R": bestR["R"] if bestR else None,
                "best_R_hash": bestR["hash"] if bestR else None, "battles": self.st["battles"],
                "sec": round(time.time() - t0, 1), "ts": time.strftime("%F %T")}
        self.st["history"].append(hist)
        json.dump(board, open(self.cdir / f"board_gen{g:03d}.json", "w"), indent=1)
        self.st["gen"] = g + 1
        self.save()
        print("[race]", json.dumps(hist), flush=True)
        return hist

    def done(self):
        h = [x["best_L"] for x in self.st["history"] if x["best_L"] is not None]
        if self.st["battles"] >= self.a.max_battles:
            return "battle budget reached"
        if len(h) >= 4 and max(h[-3:]) - max(h[:-3]) < 0.005:
            return "best L improved < 0.5 pp over 3 generations"
        if self.st["gen"] >= self.a.max_gens:
            return "max generations"
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="S2_race1")
    ap.add_argument("--archive", default=str(REPO / "checkpoints" / "S2_me1" / "state.json"))
    ap.add_argument("--train-runs", default="S2_me1")
    ap.add_argument("--init", type=int, default=200)
    ap.add_argument("--new", type=int, default=200)
    ap.add_argument("--mutants", type=int, default=50000)
    ap.add_argument("--kappa", type=float, default=1.0)
    ap.add_argument("--elites", type=int, default=20)
    ap.add_argument("--protect", type=int, default=5)
    ap.add_argument("--base-block", type=int, default=2)
    ap.add_argument("--max-battles", type=float, default=40e6)
    ap.add_argument("--max-gens", type=int, default=60)
    ap.add_argument("--surrogate", type=int, default=1)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--once", action="store_true", help="run one generation then exit")
    ap.add_argument("--rungs", default="60,240,1000,4000")
    ap.add_argument("--r-n", type=int, default=300)
    a = ap.parse_args()
    global RUNGS, R_N
    RUNGS = tuple(int(x) for x in a.rungs.split(","))
    R_N = a.r_n
    r = Racer(a)
    with get_evaluator(workers=a.workers, run=a.run) as ev:
        while True:
            why = r.done()
            if why:
                print(f"[race] STOP: {why}", flush=True)
                (r.cdir / "STOPPED").write_text(why + "\n")
                break
            r.generation(ev)
            if a.once:
                break


if __name__ == "__main__":
    main()
