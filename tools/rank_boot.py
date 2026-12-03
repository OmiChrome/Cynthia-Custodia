"""P(rank 1) by bootstrapping 1,800-battle board samples from holdout results (checkpoints/org/raw_<name>/*.jsonl).

A board sample = the fitted mix (org_bench.FIT_MIX, k=9 variants) x 200 battles each, drawn with replacement
from our holdout battles of that variant. Score = wins/1800. Rank 1 = strictly above the current board top
(ties reported separately).
  python tools/rank_boot.py --name holdout --id v2sac --b 20000
"""
import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from org_bench import FIT_MIX  # noqa: E402
from bench_analyze import BOARD  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="holdout"); ap.add_argument("--id", default="v2sac")
    ap.add_argument("--b", type=int, default=20000); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    cell = defaultdict(list)
    for f in (ROOT / "checkpoints" / "org" / f"raw_{a.name}").glob("*.jsonl"):
        for line in f.open():
            r = json.loads(line)
            if r["id"] == a.id:
                cell[r["opp"]].append(r["win"])
    import numpy as np  # drawing 200 battles with replacement from one variant = Binomial(200, holdout win rate)
    rng, top = np.random.default_rng(a.seed), max(BOARD)
    per = 1800 // len(FIT_MIX)
    k = sum(rng.binomial(per, sum(cell[o]) / len(cell[o]), size=a.b) for o in FIT_MIX)
    scores = [float(x) for x in 100 * k / 1800]
    above = sum(s > top + 1e-9 for s in scores) / a.b
    tie = sum(abs(s - top) < 0.03 for s in scores) / a.b
    scores.sort()
    out = {"id": a.id, "board_top": top, "B": a.b, "p_rank1_strict": round(above, 4), "p_tie_top": round(tie, 4),
           "mean": round(sum(scores) / a.b, 3), "p05": scores[int(0.05 * a.b)], "p95": scores[int(0.95 * a.b)],
           "n_per_variant": {o: len(cell[o]) for o in sorted(set(FIT_MIX))}}
    print(json.dumps(out))
    json.dump(out, open(ROOT / "checkpoints" / "org" / f"rank_{a.name}_{a.id}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
