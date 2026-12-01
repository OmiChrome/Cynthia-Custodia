"""Phase 4 Stage B: paired lever tests on CRN seeds.

Each candidate (a full team = base with a lever applied) vs the base team, on the SAME seeds:
  public_lead:<mon> for her 6 leads (public estimate = uniform mean of the 6; exact in expectation) + aggressive + patient.
Per lead: paired McNemar z (b = base-only wins, c = candidate-only wins). Public: z of the mean paired difference over the
6x n (lead, seed) pairs. KEEP rule (PHASE4_PLAN): public z >= 3 AND aggressive >= 99.0% AND patient >= 99.0%.
  python tools/lever_test.py --spec checkpoints/S3_levers/<name>.json [--n 10000 --seed-start 8100000]
spec: {"base": {"name","team"}, "candidates": [{"name","lever","team"}, ...]}  -> checkpoints/S3_levers/<name>.result.json
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from common import team_hash  # noqa: E402
from variants_ext import CYNTHIA_PUBLIC  # noqa: E402

LEADS = [f"public_lead:{m}" for m in CYNTHIA_PUBLIC]
LABELS = LEADS + ["aggressive", "patient"]


def outcomes(ev, team, seeds):
    rows = ev.evaluate([(team, lab, s) for lab in LABELS for s in seeds])
    n = len(seeds)
    return {lab: np.array([r["win"] for r in rows[i * n:(i + 1) * n]], dtype=np.int8) for i, lab in enumerate(LABELS)}, \
           {lab: float(np.mean([r["turns"] for r in rows[i * n:(i + 1) * n] if r["win"]] or [0])) for i, lab in enumerate(LABELS)}


def mcn(a, b):
    bb = int(((a == 1) & (b == 0)).sum()); cc = int(((a == 0) & (b == 1)).sum())
    return bb, cc, ((cc - bb) / math.sqrt(bb + cc) if bb + cc else 0.0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--n", type=int, default=10_000)
    ap.add_argument("--seed-start", type=int, default=8_100_000)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--run", default="S3_levers")
    a = ap.parse_args()
    from simapi import Evaluator
    spec = json.load(open(a.spec))
    seeds = list(range(a.seed_start, a.seed_start + a.n))
    outp = Path(a.spec).with_suffix(".result.json")
    res = {"spec": a.spec, "seeds": [seeds[0], seeds[-1]], "n": a.n, "results": []}
    with Evaluator(workers=a.workers, run=a.run) as ev:
        base_o, base_t = outcomes(ev, spec["base"]["team"], seeds)
        base_pub = np.mean([base_o[l] for l in LEADS], axis=0)  # per-seed mean over 6 leads
        res["base"] = {"name": spec["base"]["name"], "hash": team_hash(spec["base"]["team"]),
                       "public": float(np.mean([base_o[l].mean() for l in LEADS])),
                       "per": {l: float(base_o[l].mean()) for l in LABELS}, "turns": base_t}
        print(f"[lever] BASE {res['base']['name']}: public {100*res['base']['public']:.2f} agg {100*res['base']['per']['aggressive']:.2f} "
              f"pat {100*res['base']['per']['patient']:.2f}", flush=True)
        for c in spec["candidates"]:
            o, t = outcomes(ev, c["team"], seeds)
            d = np.concatenate([o[l].astype(np.float32) - base_o[l] for l in LEADS])
            z_pub = float(d.mean() / (d.std(ddof=1) / math.sqrt(len(d)))) if d.std() > 0 else 0.0
            pub = float(np.mean([o[l].mean() for l in LEADS]))
            per = {l: float(o[l].mean()) for l in LABELS}
            per_lead = {l.split(":")[1]: {"p": per[l], "delta": per[l] - res["base"]["per"][l], "bcz": mcn(base_o[l], o[l])} for l in LEADS}
            keep = z_pub >= 3 and per["aggressive"] >= 0.99 and per["patient"] >= 0.99
            r = {"name": c["name"], "lever": c.get("lever"), "hash": team_hash(c["team"]), "team": c["team"],
                 "public": pub, "public_delta": pub - res["base"]["public"], "z_public": z_pub, "per": per,
                 "per_lead": per_lead, "agg_delta_z": mcn(base_o["aggressive"], o["aggressive"]),
                 "pat_delta_z": mcn(base_o["patient"], o["patient"]), "turns": t, "keep": keep}
            res["results"].append(r)
            print(f"[lever] {c['name'][:40]:40s} public {100*pub:5.2f} ({100*r['public_delta']:+.2f}, z={z_pub:+.1f}) "
                  f"agg {100*per['aggressive']:.2f} pat {100*per['patient']:.2f} | " +
                  " ".join(f"{m[:4]}{100*v['delta']:+.1f}" for m, v in per_lead.items()) + (" KEEP" if keep else ""), flush=True)
            json.dump(res, open(outp, "w"), indent=1)


if __name__ == "__main__":
    main()
