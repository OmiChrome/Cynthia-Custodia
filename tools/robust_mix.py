"""Plausible board mixes and the worst-case score of an entry over them.

Plausible mix = an equal-weight multiset of k opponents (k divides 1,800: k in 1..6, 8, 9), whose predicted board
scores for the 4 calibration entrants (DataSage, MEOMEOW, Twinkle, pcsd; own team + own policy) are within
--rmse pp RMSE of their real board scores. Calibration rates: bench1 + bench2 + holdout (2,500 battles per cell).
  python tools/robust_mix.py                       # -> checkpoints/org/plausible_mixes.json, worst case of v2
  from robust_mix import load_mixes, worst          # worst(rates_by_opp_in_pct) -> (min S, argmin mix)
"""
import argparse
import itertools
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD = {"ds+ds": 97.72, "meo+meo": 97.44, "twk+twk": 97.44, "pcsd+pcsd": 92.72}
OUT = ROOT / "checkpoints" / "org" / "plausible_mixes.json"
KS = (1, 2, 3, 4, 5, 6, 8, 9)


def rates(names, ids):
    cell = defaultdict(list)
    for nm in names:
        for f in (ROOT / "checkpoints" / "org" / f"raw_{nm}").glob("*.jsonl"):
            for line in f.open():
                r = json.loads(line)
                if r["id"] in ids:
                    cell[(r["id"], r["opp"])].append(r["win"])
    return {k: 100 * sum(v) / len(v) for k, v in cell.items()}, {k: len(v) for k, v in cell.items()}


def build(rmse_max=1.0, names=("bench1", "bench2", "holdout")):
    rate, _ = rates(names, set(BOARD))
    opps = sorted({o for (_, o) in rate})
    mixes = []
    for k in KS:
        for mix in itertools.combinations_with_replacement(opps, k):
            pred = {e: sum(rate[(e, o)] for o in mix) / k for e in BOARD}
            rmse = math.sqrt(sum((pred[e] - BOARD[e]) ** 2 for e in BOARD) / len(BOARD))
            if rmse <= rmse_max:
                w = {o: mix.count(o) / k for o in set(mix)}
                mixes.append({"k": k, "w": w, "rmse": round(rmse, 3)})
    return {"rmse_max": rmse_max, "points": BOARD, "opponents": opps, "n": len(mixes), "mixes": mixes}


def load_mixes():
    return json.load(open(OUT))["mixes"]


def worst(rate_by_opp, mixes=None):
    """rate_by_opp: {opp: win rate in %}. Returns (min over plausible mixes of the mix score, that mix)."""
    mixes = mixes or load_mixes()
    best = None
    for m in mixes:
        s = sum(w * rate_by_opp[o] for o, w in m["w"].items())
        if best is None or s < best[0]:
            best = (s, m)
    return best


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--rmse", type=float, default=1.0)
    a = ap.parse_args()
    res = build(a.rmse)
    json.dump(res, open(OUT, "w"), indent=0)
    used = defaultdict(int)
    for m in res["mixes"]:
        for o in m["w"]:
            used[o] += 1
    print(f"[mix] {res['n']} plausible mixes (RMSE <= {a.rmse} pp); opponents used: {dict(sorted(used.items()))}")
    r, _ = rates(["holdout"], {"v2sac"})
    v2 = {o: v for (e, o), v in r.items()}
    s, m = worst(v2, res["mixes"])
    print(f"[mix] v2 worst case {s:.2f} at {m}")


if __name__ == "__main__":
    main()
