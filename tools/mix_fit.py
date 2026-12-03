"""Fit the organizers' opponent mix to the known board scores.

Calibration points (entrant team + own policy, board score): DataSage 97.72, MEOMEOW 97.44, Twinkle 97.44, pcsd 92.72.
Candidate mixes: k equal-weight variants drawn with repetition from our opponents, k in {3, 6, 9}
(1,800 battles = 3x600 / 6x300 / 9x200). Reports the lowest-RMSE mixes. -> checkpoints/org/mix_fit.json
  python tools/mix_fit.py --names bench1,bench2
"""
import argparse
import itertools
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BOARD = {"ds+ds": 97.72, "meo+meo": 97.44, "twk+twk": 97.44, "pcsd+pcsd": 92.72}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--names", default="bench1,bench2"); ap.add_argument("--top", type=int, default=8)
    a = ap.parse_args()
    cell = defaultdict(list)
    for nm in a.names.split(","):
        for f in (ROOT / "checkpoints" / "org" / f"raw_{nm}").glob("*.jsonl"):
            for line in f.open():
                r = json.loads(line)
                if r["id"] in BOARD:
                    cell[(r["id"], r["opp"])].append(r["win"])
    pts = [e for e in BOARD if any(k[0] == e for k in cell)]
    opps = sorted({o for (e, o) in cell if all((p, o) in cell for p in pts)})
    rate = {(e, o): 100 * sum(v) / len(v) for (e, o), v in cell.items()}
    res = []
    for k in (1, 3, 6, 9):
        for mix in itertools.combinations_with_replacement(opps, k):
            pred = {e: sum(rate[(e, o)] for o in mix) / k for e in pts}
            rmse = math.sqrt(sum((pred[e] - BOARD[e]) ** 2 for e in pts) / len(pts))
            res.append((rmse, k, mix, pred))
    res.sort(key=lambda x: x[0])
    out = [{"rmse": round(r, 3), "k": k, "mix": list(m), "pred": {e: round(v, 2) for e, v in p.items()}} for r, k, m, p in res[: a.top]]
    json.dump({"points": {e: BOARD[e] for e in pts}, "opponents": opps, "best": out}, open(ROOT / "checkpoints" / "org" / "mix_fit.json", "w"), indent=1)
    print("points:", {e: BOARD[e] for e in pts})
    for r in out:
        print(f"rmse {r['rmse']:.2f} k={r['k']} {r['mix']} {r['pred']}")


if __name__ == "__main__":
    main()
