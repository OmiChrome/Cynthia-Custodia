"""Robustness hedge race (successive halving, CRN, GitHub Actions fastsim): rank by the worst case over plausible
board mixes (tools/robust_mix.py), with fitted S (org_bench.S_WEIGHTS) kept within --max-drop of the base entry.

  python tools/hedge_race.py --pool checkpoints/S8/pool.json --name h1 --rungs 100,600,3000 --block 150
Entries: {"name", "team", "tags", "policy"}; the entry named "v2" is the base and always survives.
-> checkpoints/S8/race_<name>.json
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from org_bench import CORE, SIDE, S_WEIGHTS  # noqa: E402
from robust_mix import load_mixes, worst  # noqa: E402

OPPS = CORE + SIDE
FILE = {o: f"file:pool/real/{o}.json" for o in CORE[:5]}
INNER = [FILE.get(o, o) for o in OPPS]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pool", required=True); ap.add_argument("--name", required=True)
    ap.add_argument("--rungs", default="100,600,3000"); ap.add_argument("--block", type=int, default=150)
    ap.add_argument("--keep", type=float, default=4.0); ap.add_argument("--min-keep", type=int, default=6)
    ap.add_argument("--max-drop", type=float, default=0.2); ap.add_argument("--shards", type=int, default=20)
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    pool = {t["name"]: t for t in json.load(open(REPO / a.pool))}
    mixes = load_mixes()
    s0 = a.block * 100_000
    alive, recs = list(pool), {}
    out = REPO / "checkpoints" / "S8" / f"race_{a.name}.json"
    with Evaluator(workers=4, run=f"S8_hedge_{a.name}") as ev:
        for r, n in enumerate([int(x) for x in a.rungs.split(",")], 1):
            by_pol = defaultdict(list)
            for c in alive:
                by_pol[pool[c]["policy"]].append(c)
            for j, (pol, cs) in enumerate(sorted(by_pol.items())):
                try:
                    prefetch(f"S8_hedge_{a.name}_r{r}_{j}", [pool[c]["team"] for c in cs],
                             [f"pol:{pol}|{x}" for x in INNER], s0, n, shards=a.shards)
                except Exception as exc:  # noqa: BLE001
                    print(f"[hedge] prefetch failed: {exc}", flush=True)
            for c in alive:
                labels = [f"pol:{pool[c]['policy']}|{x}" for x in INNER]
                rows = ev.evaluate([(pool[c]["team"], l, s) for l in labels for s in range(s0, s0 + n)])
                per = {o: 100 * sum(x["win"] for x in rows[i * n:(i + 1) * n]) / n for i, o in enumerate(OPPS)}
                wc, wm = worst(per, mixes)
                wins = [x for x in rows if x["win"]]
                recs[c] = {**{k: pool[c][k] for k in ("name", "tags", "team", "policy")}, "n": n,
                           "S": sum(S_WEIGHTS[o] * per[o] for o in OPPS), "worst": wc, "worst_mix": wm["w"],
                           "per": {o: round(v, 2) for o, v in per.items()},
                           "turns_win": sum(x["turns"] for x in wins) / max(1, len(wins))}
            base = recs["v2"]["S"]
            # rank by worst case; entries more than max-drop (+ sampling slack at small n) below base S rank last
            slack = a.max_drop + 2.0 * 100 * math.sqrt(0.02 / n)
            key = lambda c: (recs[c]["S"] >= base - slack, recs[c]["worst"])  # noqa: E731
            order = sorted(alive, key=key, reverse=True)
            keep = order[: max(a.min_keep, math.ceil(len(order) / a.keep))]
            if "v2" not in keep:
                keep.append("v2")
            b = order[0]
            print(f"[hedge] {a.name} rung {r} n={n}: {len(alive)} -> {len(keep)}; base S {base:.2f} worst "
                  f"{recs['v2']['worst']:.2f}; best {b} S {recs[b]['S']:.2f} worst {recs[b]['worst']:.2f} "
                  f"pat {recs[b]['per']['patient']:.1f}", flush=True)
            json.dump(sorted(recs.values(), key=lambda x: (-x["n"], -x["worst"])), open(out, "w"), indent=1)
            alive = keep
    print("[hedge] top:", [(c, round(recs[c]["S"], 2), round(recs[c]["worst"], 2)) for c in alive], flush=True)


if __name__ == "__main__":
    main()
