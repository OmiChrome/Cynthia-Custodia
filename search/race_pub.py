"""Phase 4 racer with the PUBLIC objective (Stage B3 filler search, Stage C wide search). Resumable via the Evaluator cache.

Labels per rung: Cynthia's 6 forced public leads (public estimate = uniform mean) + aggressive + patient, CRN seeds.
Rungs (battles per label): default 60 -> 240 -> 1000 -> 4000 -> 10000.
At each rung: teams with agg or pat below the rung's floor are dropped (floor 0.97 for n < 1000, 0.985 for n >= 1000,
0.99 at the last rung = the plan's gate); then keep the top third by public, plus anything within 1 PAIRED SE of the cut
team (paired over the 6 x n (lead, seed) pairs); behavioural duplicates (identical outcome vectors, n >= 240) collapse.
  python search/race_pub.py --cands checkpoints/S3_C/cands_gen0.json --run S3_C --block 82
cands: [{"name", "team", ...}]  ->  checkpoints/<run>/race_<stem>.json (board, best first)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from common import team_hash  # noqa: E402
from variants_ext import CYNTHIA_PUBLIC  # noqa: E402

LEADS = [f"public_lead:{m}" for m in CYNTHIA_PUBLIC]
LABELS = LEADS + ["aggressive", "patient"]


def evaluate(ev, teams, seeds, chunk_battles=400_000):
    """Evaluate in chunks of teams (memory: rows are dicts; 3M+ rows at once got the process OOM-killed)."""
    n, per = len(seeds), len(LABELS) * len(seeds)
    step = max(1, chunk_battles // per)
    out = []
    for c0 in range(0, len(teams), step):
        out += _evaluate_chunk(ev, teams[c0:c0 + step], seeds)
    return out


def _evaluate_chunk(ev, teams, seeds):
    tasks = [(t, lab, s) for t in teams for lab in LABELS for s in seeds]
    rows = ev.evaluate(tasks)
    n, per = len(seeds), len(LABELS) * len(seeds)
    out = []
    for i in range(len(teams)):
        rr = rows[i * per:(i + 1) * per]
        o = {lab: np.array([r["win"] for r in rr[j * n:(j + 1) * n]], dtype=np.int8) for j, lab in enumerate(LABELS)}
        t = {lab: float(np.mean([r["turns"] for r in rr[j * n:(j + 1) * n] if r["win"]] or [0])) for j, lab in enumerate(LABELS)}
        out.append((o, t))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cands", required=True)
    ap.add_argument("--run", default="S3_C")
    ap.add_argument("--block", type=int, default=82)
    ap.add_argument("--rungs", default="60,240,1000,4000,10000")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--keep-frac", type=float, default=1 / 3)
    ap.add_argument("--objective", choices=["public", "L"], default="public",
                    help="public (with agg/pat floors) or L = mean(public, aggressive, patient) with no floors (Stage D1)")
    ap.add_argument("--actions-min", type=int, default=150_000,
                    help="prefetch a rung on GitHub Actions when it needs >= this many battles (0 = never)")
    a = ap.parse_args()
    from simapi import Evaluator
    cands = json.load(open(a.cands))
    cands = cands["candidates"] if isinstance(cands, dict) else cands
    rungs = [int(x) for x in a.rungs.split(",")]
    out_p = REPO / "checkpoints" / a.run / f"race_{Path(a.cands).stem}.json"
    out_p.parent.mkdir(parents=True, exist_ok=True)
    alive = list(range(len(cands)))
    board = {}
    t0 = time.time()
    with Evaluator(workers=a.workers, run=a.run) as ev:
        for ri, n in enumerate(rungs):
            seeds = list(range(a.block * 100_000, a.block * 100_000 + n))
            need = 0
            for i in alive:  # battles not yet in the results index (Actions results are ingested there)
                th = team_hash(cands[i]["team"])
                for lab in LABELS:
                    need += n - len(ev.db.have(th, lab, seeds))
            if a.actions_min and need >= a.actions_min:
                try:
                    from actions_prefetch import prefetch
                    prefetch(f"{a.run}_{Path(a.cands).stem}_r{ri+1}", [cands[i]["team"] for i in alive], LABELS, seeds[0], n)
                except Exception as exc:  # fall back to local simulation
                    print(f"[race_pub] actions prefetch failed ({exc}); simulating locally", flush=True)
            res = evaluate(ev, [cands[i]["team"] for i in alive], seeds)
            stats = []
            for i, (o, t) in zip(alive, res):
                pub = float(np.mean([o[l].mean() for l in LEADS]))
                agg, pat = float(o["aggressive"].mean()), float(o["patient"].mean())
                rec = {"name": cands[i].get("name"), "hash": team_hash(cands[i]["team"]), "team": cands[i]["team"], "rung": ri + 1,
                       "n": n, "public": pub, "aggressive": agg, "patient": pat,
                       "leads": {l.split(":")[1]: float(o[l].mean()) for l in LEADS},
                       "turns_public": float(np.mean([t[l] for l in LEADS])), "seeds": [seeds[0], seeds[-1]]}
                rec["L"] = (pub + agg + pat) / 3
                rec["obj"] = pub if a.objective == "public" else rec["L"]
                vec = np.concatenate([o[l] for l in LEADS]).astype(np.float32)
                if a.objective == "L":  # paired vector for L: public part weighted 1/6 per lead, agg & pat 1 each
                    vec = np.concatenate([np.mean([o[l] for l in LEADS], axis=0), o["aggressive"], o["patient"]]).astype(np.float32)
                board[rec["hash"]] = rec
                stats.append((i, rec, vec, agg, pat))
            if ri == len(rungs) - 1:
                break
            floor = (0.97 if n < 1000 else 0.985) if a.objective == "public" else 0.0
            stats = [s for s in stats if s[3] >= floor and s[4] >= floor]
            # behavioural duplicates
            if n >= 240:
                seen, uniq = set(), []
                for s in stats:
                    key = s[2].tobytes()
                    if key not in seen:
                        seen.add(key); uniq.append(s)
                dup = len(stats) - len(uniq); stats = uniq
            else:
                dup = 0
            stats.sort(key=lambda s: -s[1]["obj"])
            if not stats:
                alive = []
                break
            k = max(1, math.ceil(len(stats) * a.keep_frac))
            cut = stats[k - 1][2]
            keep = stats[:k]
            for s in stats[k:]:
                d = s[2] - cut
                se = d.std(ddof=1) / math.sqrt(len(d)) if d.std() > 0 else 0.0
                if d.mean() >= -se:
                    keep.append(s)
            alive = [s[0] for s in keep]
            print(f"[race_pub] rung {ri+1} n={n}: {len(res)} -> {len(alive)} (dups {dup}); best public "
                  f"{100*stats[0][1]['public']:.2f} (obj {100*stats[0][1]['obj']:.2f}, {stats[0][1]['name']}) {time.time()-t0:.0f}s", flush=True)
            json.dump(sorted(board.values(), key=lambda r: (-r["rung"], -r["obj"])), open(out_p, "w"), indent=1)
    final = sorted(board.values(), key=lambda r: (-r["rung"], -r["obj"]))
    json.dump(final, open(out_p, "w"), indent=1)
    for r in final[:10]:
        print(f"[race_pub] FINAL r{r['rung']} n={r['n']} L {100*r['L']:.2f} public {100*r['public']:.2f} agg {100*r['aggressive']:.2f} "
              f"pat {100*r['patient']:.2f} {r['name']} " + " ".join(f"{m[:4]}{100*v:.1f}" for m, v in r["leads"].items()), flush=True)


if __name__ == "__main__":
    main()
