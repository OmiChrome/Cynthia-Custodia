"""Phase 4 Stage C: neighbourhood generator around the top teams of a race_pub board (public objective).

Mutations (Slaking stays the lead; pillars Garchomp/Gliscor stay on the team):
  filler_swap   : replace one filler (non-pillar) with any species fitting the budget (random set)
  filler_set    : change a filler's moveset
  move_perm     : permute two moves of any mon (fillers' order matters: they finish weakened sweepers)
  bench_perm    : swap two bench slots (1..5)
  pillar_set    : alternative moveset for Garchomp or Gliscor from the candidate pool
  python search/neigh_pub.py --board checkpoints/S3_C/race_fillers_gen0.json --top 10 --n 3000 --out checkpoints/S3_C/cands_gen1.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.genome import BUDGET, Pool, from_json, legal, thash, to_json  # noqa: E402

PILLARS = ("slaking", "garchomp", "gliscor")


def mutate(pool, t, rng):
    t = list(t)
    kind = rng.choices(["filler_swap", "filler_set", "move_perm", "bench_perm", "pillar_set"], [0.35, 0.15, 0.25, 0.15, 0.10])[0]
    fill = [i for i, (s, _) in enumerate(t) if s not in PILLARS]
    if kind == "filler_swap" and fill:
        i = rng.choice(fill)
        left = BUDGET - sum(pool.cost[s] for s, _ in t) + pool.cost[t[i][0]]
        used = {s for s, _ in t}
        src = pool.inside if rng.random() > 0.1 else pool.outside
        opts = [s for s in src if pool.cost[s] <= left and s not in used]
        if not opts:
            return None
        s = rng.choice(opts)
        t[i] = (s, rng.choice(pool.sets[s]))
    elif kind == "filler_set" and fill:
        i = rng.choice(fill)
        opts = [m for m in pool.sets.get(t[i][0], []) if m != t[i][1]]
        if not opts:
            return None
        t[i] = (t[i][0], rng.choice(opts))
    elif kind == "move_perm":
        i = rng.randrange(6)
        m = list(t[i][1]); a, b = rng.sample(range(4), 2); m[a], m[b] = m[b], m[a]
        t[i] = (t[i][0], tuple(m))
    elif kind == "bench_perm":
        a, b = rng.sample(range(1, 6), 2)
        t[a], t[b] = t[b], t[a]
    elif kind == "pillar_set":
        idx = [i for i, (s, _) in enumerate(t) if s in ("garchomp", "gliscor")]
        if not idx:
            return None
        i = rng.choice(idx)
        opts = [m for m in pool.sets.get(t[i][0], []) if m != t[i][1]]
        if not opts:
            return None
        t[i] = (t[i][0], rng.choice(opts))
    else:
        return None
    t = tuple(t)
    return t if legal(pool, t) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", required=True, help="race_pub board(s), comma-separated")
    ap.add_argument("--top", type=int, default=10)
    ap.add_argument("--n", type=int, default=3000)
    ap.add_argument("--seed", type=int, default=41)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exclude", default="", help="species never allowed (e.g. slaking for the D1 fallback)")
    a = ap.parse_args()
    pool = Pool()
    rng = random.Random(a.seed)
    excl = {x for x in a.exclude.split(",") if x}
    board = []
    for f in a.board.split(","):
        board += json.load(open(f))
    best = {}
    for r in board:  # highest rung, then public
        if r["hash"] not in best or (r["rung"], r["public"]) > (best[r["hash"]]["rung"], best[r["hash"]]["public"]):
            best[r["hash"]] = r
    top = sorted(best.values(), key=lambda r: (-r["rung"], -r["public"]))[: a.top]
    parents = [from_json(r["team"]) for r in top]
    seen = {thash(p) for p in parents}
    out = [{"name": f"parent:{r['hash'][:6]}", "team": r["team"]} for r in top]
    tries = 0
    while len(out) < a.n and tries < a.n * 50:
        tries += 1
        p = rng.choice(parents)
        c = p
        for _ in range(1 + int(rng.expovariate(1.5))):
            c2 = mutate(pool, c, rng)
            c = c2 if c2 is not None else c
        h = thash(c)
        if excl and any(s in excl for s, _ in c):
            continue
        if c == p or h in seen:
            continue
        seen.add(h)
        out.append({"name": "n:" + "/".join(s for s, _ in c[1:]), "team": to_json(c)})
    json.dump(out, open(a.out, "w"))
    print(f"{len(out)} candidates ({len(top)} parents, publics {[round(100*r['public'],2) for r in top]}) -> {a.out}")


if __name__ == "__main__":
    main()
