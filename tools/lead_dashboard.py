"""Phase 4 Stage A: public decomposed by Cynthia's forced lead (tools/variants_ext.py `public_lead:<mon>`).

For each team: win rate vs each of her 6 forced leads + plain public on the SAME seeds (CRN), Wilson CIs, and the
uniform-average check (mean of the 6 forced vs public; paired over seeds, since each seed's natural lead is one of the 6
forced runs, which is IDENTICAL to the public battle on that seed).
  python tools/lead_dashboard.py --teams checkpoints/S3_A_teams.json --seed-start 8000000 --n 10000 --run S3_leadA
Writes checkpoints/lead_dashboard.json (README dashboard) and prints a table.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from common import team_hash, wilson  # noqa: E402
from variants_ext import CYNTHIA_PUBLIC  # noqa: E402

LABELS = ["public"] + [f"public_lead:{m}" for m in CYNTHIA_PUBLIC]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--teams", required=True, help="json list of {name?, hash?, team}")
    ap.add_argument("--seed-start", type=int, default=8_000_000)
    ap.add_argument("--n", type=int, default=10_000)
    ap.add_argument("--run", default="S3_leadA")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default=str(REPO / "checkpoints" / "lead_dashboard.json"))
    a = ap.parse_args()
    from simapi import Evaluator
    teams = json.load(open(a.teams))
    seeds = list(range(a.seed_start, a.seed_start + a.n))
    out = {"seeds": [seeds[0], seeds[-1]], "n": a.n, "engine": "fastsim", "leads": list(CYNTHIA_PUBLIC), "teams": []}
    with Evaluator(workers=a.workers, run=a.run) as ev:
        for t in teams:
            team = t["team"]
            rows = ev.evaluate([(team, lab, s) for lab in LABELS for s in seeds])
            per = {lab: rows[i * a.n:(i + 1) * a.n] for i, lab in enumerate(LABELS)}
            rec = {"name": t.get("name", team_hash(team)), "hash": team_hash(team), "team": team, "rates": {}}
            for lab in LABELS:
                k = sum(r["win"] for r in per[lab])
                p, lo, hi = wilson(k, a.n)
                turns = [r["turns"] for r in per[lab] if r["win"]]
                rec["rates"][lab] = {"k": k, "n": a.n, "p": p, "ci": [lo, hi], "turns_in_wins": sum(turns) / max(1, len(turns))}
            fl = [rec["rates"][f"public_lead:{m}"]["p"] for m in CYNTHIA_PUBLIC]
            rec["uniform_avg"] = sum(fl) / 6
            pp = rec["rates"]["public"]["p"]
            # SE of (uniform avg - public): both sides' sampling variance (conservative; ignores positive correlation)
            se = math.sqrt(sum(x * (1 - x) for x in fl) / a.n / 36 + pp * (1 - pp) / a.n)
            rec["uniform_vs_public"] = {"diff": rec["uniform_avg"] - rec["rates"]["public"]["p"], "se": se}
            out["teams"].append(rec)
            print(f"{rec['name'][:22]:22s} public {100*rec['rates']['public']['p']:5.2f} | " +
                  " ".join(f"{m[:5]} {100*rec['rates'][f'public_lead:{m}']['p']:5.1f}" for m in CYNTHIA_PUBLIC) +
                  f" | avg6 {100*rec['uniform_avg']:5.2f} (diff {100*rec['uniform_vs_public']['diff']:+.2f} ± {100*se:.2f})", flush=True)
            json.dump(out, open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
