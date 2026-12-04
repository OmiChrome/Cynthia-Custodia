"""Generalization of team + policy entries (org_bench run with the Session 5 fresh pool, no Giratina swap).

G = mean win rate over the 100 fresh opponents (pool/fresh); worst25 = mean of the lowest quarter (as in
tools/s5_generalization.py); paired dG vs the first entry on shared seeds; plus aggressive, patient and the fitted S
from S8 (checkpoints/S8/race_h1.json, 3,000 per variant). -> checkpoints/org/gen_<name>.json
  python tools/bench_analyze.py --run <id> --name gen90 ; python tools/gen_analyze.py --name gen90
"""
import argparse
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIT = {"v2": "v2", "v21": "swap3_alakazam->primeape", "hera": "swap2_weavile->heracross"}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--name", default="gen90")
    a = ap.parse_args()
    w = defaultdict(dict)
    for f in (ROOT / "checkpoints" / "org" / f"raw_{a.name}").glob("*.jsonl"):
        for line in f.open():
            r = json.loads(line)
            w[(r["id"], r["opp"])][r["seed"]] = r["win"]
    ids = sorted({i for i, _ in w}, key=list(FIT).index)
    fresh = sorted({o for _, o in w if o.startswith("g_")})
    s8 = {x["name"]: x for x in json.load(open(ROOT / "checkpoints" / "S8" / "race_h1.json")) if x["n"] == 3000}
    ref = ids[0]
    out = {}
    for e in ids:
        per = {o: 100 * sum(w[(e, o)].values()) / len(w[(e, o)]) for o in fresh}
        low = sorted(per.values())[: len(per) // 4]
        d = [w[(e, o)][s] - w[(ref, o)][s] for o in fresh for s in w[(e, o)] if s in w[(ref, o)]]
        m = sum(d) / len(d)
        sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d))
        out[e] = {"G": round(sum(per.values()) / len(per), 2), "worst25": round(sum(low) / len(low), 2),
                  "dG_vs_v2_pp": round(100 * m, 2), "z": round(m / sd, 2) if e != ref else 0.0,
                  "aggressive": round(100 * sum(w[(e, "aggressive")].values()) / len(w[(e, "aggressive")]), 1),
                  "patient": round(100 * sum(w[(e, "patient")].values()) / len(w[(e, "patient")]), 1),
                  "S_fit_S8": round(s8[FIT[e]]["S"], 2), "n_per_opponent": len(w[(e, fresh[0])]), "opponents": len(fresh)}
        print(e, out[e])
    json.dump(out, open(ROOT / "checkpoints" / "org" / f"gen_{a.name}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
