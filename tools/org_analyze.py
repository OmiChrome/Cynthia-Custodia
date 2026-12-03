"""Aggregate org_repro shards -> checkpoints/org/summary.json and a printed table.

  python tools/org_analyze.py --run <run_id>      (downloads the org-* artifacts with gh api)
  python tools/org_analyze.py --dir checkpoints/org/raw
"""
import argparse
import io
import json
import math
import subprocess
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "checkpoints" / "org"
SLUG = "OmiChrome/Cynthia-Custodia"
LEADER = {"pcsd": 92.72, "meomeow": 97.44, "datasage": 97.72}
BOARD = [98.11, 97.72, 97.44, 97.44, 97.39, 96.17, 94.61, 94.61, 93.61, 93.44, 92.72, 92.17, 91.06, 90.33]
SWAPS = ["glaceon", "salamence", "glaceon_salamence", "glaceon_for_roserade_salamence"]
SETS = {  # (setup, opponent set) -> opponents (policy runs use 'public' for B and 'public_canonical' for C)
    ("A", "i"): (False, ["public", "aggressive", "patient"]),
    ("A", "ii"): (False, ["public", *SWAPS]),
    ("B", "i"): (True, ["public", "aggressive", "patient"]),
    ("B", "ii"): (True, ["public", *SWAPS]),
    ("C", "i"): (True, ["public_canonical", "aggressive", "patient"]),
    ("C", "ii"): (True, ["public_canonical", *SWAPS]),
}


def download(run_id):
    raw = OUT / "raw"; raw.mkdir(parents=True, exist_ok=True)
    arts = json.loads(subprocess.check_output(["gh", "api", f"repos/{SLUG}/actions/runs/{run_id}/artifacts?per_page=100"]))
    for a in arts["artifacts"]:
        z = subprocess.check_output(["gh", "api", f"repos/{SLUG}/actions/artifacts/{a['id']}/zip"])
        zipfile.ZipFile(io.BytesIO(z)).extractall(raw)
    return raw


def rank(score):
    return 1 + sum(1 for b in BOARD if b > score)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run"); ap.add_argument("--dir")
    a = ap.parse_args()
    raw = download(a.run) if a.run else Path(a.dir)
    cell, fb = defaultdict(list), defaultdict(lambda: [0, 0])
    for f in sorted(raw.glob("*.jsonl")):
        for line in f.open():
            r = json.loads(line)
            cell[(r["team"], r["policy"], r["opp"])].append(r["win"])
            if r["policy"]:
                fb[r["team"]][0] += r["fallbacks"] > 0; fb[r["team"]][1] += 1
    rates = {f"{t}|{'pol' if p else 'team'}|{o}": {"n": len(v), "win": 100 * sum(v) / len(v)} for (t, p, o), v in sorted(cell.items())}
    res = {}
    for t in sorted({k[0] for k in cell}):
        for (setup, oset), (pol, opps) in SETS.items():
            vs = [cell.get((t, pol, o)) for o in opps]
            if not all(vs):
                continue
            m = sum(100 * sum(v) / len(v) for v in vs) / len(vs)
            se = math.sqrt(sum((sum(v) / len(v)) * (1 - sum(v) / len(v)) / len(v) for v in vs)) / len(vs) * 100
            res[f"{t}|{setup}|{oset}"] = {"score": round(m, 2), "ci95": round(1.96 * se, 2), "rank": rank(m),
                                          "leader": LEADER.get(t), "match": (abs(m - LEADER[t]) <= 1.96 * se) if t in LEADER else None}
    OUT.mkdir(parents=True, exist_ok=True)
    json.dump({"per_opponent": rates, "setups": res, "policy_fallback_battles": {k: v for k, v in fb.items()}},
              open(OUT / "summary.json", "w"), indent=1)
    for k, v in res.items():
        print(f"{k:22s} {v['score']:6.2f} ±{v['ci95']:.2f} rank {v['rank']:2d}" + (f"  leader {v['leader']} {'MATCH' if v['match'] else ''}" if v["leader"] else ""))
    for k, v in rates.items():
        print(f"  {k:48s} {v['win']:6.2f} (n {v['n']})")
    print("fallback battles:", dict(fb))


if __name__ == "__main__":
    main()
