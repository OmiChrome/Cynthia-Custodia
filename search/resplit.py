"""Phase 4 B3/B5 + Stage C seeding: surrogate-screened budget re-splits around the best team.

Schemes (Slaking always kept; it is the core):
  keep3   : Slaking + Garchomp + Gliscor + 3 fillers (cost <= 7)            [B3 filler repurposing]
  noglis  : Slaking + Garchomp + 4 others (<= 16)                            [B5]
  nochomp : Slaking + Gliscor + 4 others (<= 18)                             [B5]
  free    : Slaking + 5 others (<= 27) sharing >= 1 pillar                   [Stage C neighbourhood]
Pillars keep the base team's movesets/order; others draw from the candidate pool (sets in pilot order).
Order: Slaking leads (base order), pillars keep their base slots where possible, others fill the rest.
Each candidate is scored by the S2 surrogate (per-variant LightGBM): we rank by predicted PUBLIC subject to
predicted aggressive/patient >= 0.97 (looser than the 0.99 gate; the simulator decides), + kappa*std.
  python search/resplit.py --base submission/team.json --n 40000 --top 60 --out checkpoints/S3_levers/resplit.json
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.genome import BUDGET, Pool, from_json, legal, thash, to_json  # noqa: E402

PILLARS = ("slaking", "garchomp", "gliscor")


def sample(pool, base, scheme, rng):
    bmap = {s: (s, m) for s, m in base}
    keep = {"keep3": ["slaking", "garchomp", "gliscor"], "noglis": ["slaking", "garchomp"],
            "nochomp": ["slaking", "gliscor"], "free": ["slaking"] + rng.sample(["garchomp", "gliscor"], 1)}[scheme]
    left = BUDGET - sum(pool.cost[s] for s in keep)
    k = 6 - len(keep)
    others = []
    used = set(keep)
    for i in range(k):
        need = k - i - 1  # remaining slots after this one need >= 1 point each
        opts = [s for s in (pool.inside if rng.random() > 0.05 else pool.outside)
                if s not in used and pool.cost[s] <= left - need]
        if not opts:
            return None
        if i == k - 1:  # last slot: prefer spending the budget
            opts = sorted(opts, key=lambda s: -pool.cost[s])[: max(3, len(opts) // 3)]
        s = rng.choice(opts)
        others.append((s, rng.choice(pool.sets[s])))
        used.add(s)
        left -= pool.cost[s]
    # order: base order for kept pillars, others fill the remaining slots in random order
    slots = [None] * 6
    for i, (s, m) in enumerate(base):
        if s in keep:
            slots[i] = bmap[s]
    rng.shuffle(others)
    it = iter(others)
    slots = [x if x is not None else next(it) for x in slots]
    t = tuple(slots)
    return t if legal(pool, t) else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default=str(REPO / "submission" / "team.json"))
    ap.add_argument("--n", type=int, default=40000)
    ap.add_argument("--top", type=int, default=60)
    ap.add_argument("--kappa", type=float, default=0.5)
    ap.add_argument("--seed", type=int, default=4)
    ap.add_argument("--train", default="S2_me1,S2_race1")
    ap.add_argument("--out", default=str(REPO / "checkpoints" / "S3_levers" / "resplit.json"))
    a = ap.parse_args()
    from search.features import Featurizer
    from search.surrogate import Surrogate, load_training
    pool = Pool()
    base = from_json(json.load(open(a.base)))
    rng = random.Random(a.seed)
    T, W, N = load_training([REPO / "checkpoints" / r / "evaluated.jsonl" for r in a.train.split(",")])
    sur = Surrogate(Featurizer(pool), n_models=5, rounds=300, seed=a.seed)
    print("[resplit] surrogate", sur.fit(T, W, N), flush=True)
    cands, seen = {}, {thash(base)}
    per_scheme = a.n // 4
    for scheme in ("keep3", "noglis", "nochomp", "free"):
        got = 0
        tries = 0
        while got < per_scheme and tries < per_scheme * 20:
            tries += 1
            t = sample(pool, base, scheme, rng)
            if t is None:
                continue
            h = thash(t)
            if h in seen:
                continue
            seen.add(h)
            cands[h] = (scheme, t)
            got += 1
        print(f"[resplit] {scheme}: {got} candidates", flush=True)
    hs = list(cands)
    teams = [cands[h][1] for h in hs]
    mu, sd, per = sur.predict(teams)  # per: (3, n) public, aggressive, patient
    mu_b, _, per_b = sur.predict([base])
    ok = (per[1] >= 0.97) & (per[2] >= 0.97)
    score = np.where(ok, per[0] + a.kappa * sd, -1)
    order = np.argsort(-score)
    out, by_scheme = [], {}
    for i in order:
        sch = cands[hs[i]][0]
        if by_scheme.get(sch, 0) >= a.top // 2 and len(out) < a.top:  # keep scheme diversity
            continue
        by_scheme[sch] = by_scheme.get(sch, 0) + 1
        out.append({"name": f"{sch}:{hs[i][:6]}", "lever": f"B5/B3 {sch}", "scheme": sch, "hash": hs[i], "team": to_json(teams[i]),
                    "pred_public": float(per[0][i]), "pred_agg": float(per[1][i]), "pred_pat": float(per[2][i]), "pred_sd": float(sd[i])})
        if len(out) >= a.top:
            break
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    json.dump({"base_pred": {"public": float(per_b[0][0]), "aggressive": float(per_b[1][0]), "patient": float(per_b[2][0])},
               "candidates": out}, open(a.out, "w"), indent=1)
    print(f"[resplit] base pred public {per_b[0][0]:.3f}; top {len(out)}:", flush=True)
    for e in out[:15]:
        print(f"  {e['name']:16s} pub {e['pred_public']:.3f} agg {e['pred_agg']:.3f} pat {e['pred_pat']:.3f} sd {e['pred_sd']:.3f} "
              f"{[p['species'] for p in e['team']]}")


if __name__ == "__main__":
    main()
