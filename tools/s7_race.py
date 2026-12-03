"""S7 steps 2-3: successive halving of teams (with one fixed policy) on S, on GitHub Actions (fastsim, CRN).

S = 0.8*mean(core 9 real-setup opponents) + 0.2*mean(aggressive, patient). Policy is ours (in-process on fastsim).
  python tools/s7_race.py --teams checkpoints/S7/pool_r1.json --policy policies/dev/v2_tuned.py --name r1 \
      --rungs 60,300,1000,3000 --block 130
teams file: [{"name", "team": [{species, moves}, ...], "tags": [...]}]. -> checkpoints/S7/race_<name>.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from org_bench import CORE, SIDE, S_WEIGHTS  # noqa: E402

FILE = {o: f"file:pool/real/{o}.json" for o in CORE[:5]}
LABELS = [FILE.get(o, o) for o in CORE + SIDE]
WTS = [S_WEIGHTS[o] for o in CORE + SIDE]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teams", required=True); ap.add_argument("--policy", required=True)
    ap.add_argument("--name", required=True); ap.add_argument("--rungs", default="60,300,1000,3000")
    ap.add_argument("--block", type=int, default=130); ap.add_argument("--keep", type=float, default=3.0)
    ap.add_argument("--min-keep", type=int, default=4); ap.add_argument("--shards", type=int, default=20)
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    pool = json.load(open(REPO / a.teams))
    names = {t["name"]: t for t in pool}
    labels = [f"pol:{a.policy}|{x}" for x in LABELS]
    s0 = a.block * 100_000
    alive, recs, out = list(names), {}, REPO / "checkpoints" / "S7" / f"race_{a.name}.json"
    with Evaluator(workers=4, run=f"S7_race_{a.name}") as ev:
        for r, n in enumerate([int(x) for x in a.rungs.split(",")], 1):
            try:
                prefetch(f"S7_race_{a.name}_r{r}", [names[c]["team"] for c in alive], labels, s0, n, shards=a.shards)
            except Exception as exc:  # noqa: BLE001
                print(f"[race] prefetch failed: {exc}", flush=True)
            vec = {}
            for c in alive:
                rows = ev.evaluate([(names[c]["team"], l, s) for l in labels for s in range(s0, s0 + n)])
                wins = [x["win"] for x in rows]
                w = [sum(wins[i * n:(i + 1) * n]) / n for i in range(len(labels))]
                vec[c] = [sum(WTS[i] * wins[i * n + j] for i in range(len(labels))) for j in range(n)]
                recs[c] = {"name": c, "tags": names[c].get("tags", []), "team": names[c]["team"], "n": n, "turns_win": (sum(x["turns"] for x in rows if x["win"]) / max(1, sum(x["win"] for x in rows))),
                           "S": 100 * sum(x * y for x, y in zip(WTS, w)), "per": {o: round(100 * v, 2) for o, v in zip(CORE + SIDE, w)}}
            order = sorted(alive, key=lambda c: -recs[c]["S"])
            ref = order[0]
            for c in alive:
                d = [x - y for x, y in zip(vec[c], vec[ref])]; m = sum(d) / len(d)
                sd = math.sqrt(max(1e-12, sum((x - m) ** 2 for x in d) / max(1, len(d) - 1) / len(d)))
                recs[c].update(dS_vs_best=100 * m, z_vs_best=m / sd)
            keep = order[: max(a.min_keep, math.ceil(len(order) / a.keep))]
            print(f"[race] {a.name} rung {r} n={n}: {len(alive)} -> {len(keep)}; best {ref} S {recs[ref]['S']:.2f}", flush=True)
            json.dump(sorted(recs.values(), key=lambda x: (-x["n"], -x["S"])), open(out, "w"), indent=1)
            alive = keep
    print("[race] top:", [(c, round(recs[c]["S"], 2)) for c in alive], flush=True)


if __name__ == "__main__":
    main()
