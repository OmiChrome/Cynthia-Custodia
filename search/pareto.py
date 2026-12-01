"""Phase 4 Stage D2/D3: (L, R) Pareto front, Giratina, and turns-in-wins for the top teams of the S3 race boards.

Tier 1 numbers come from each team's best race_pub record (10,000 per forced lead + agg/pat). T2 (incl. policy =
Giratina), T3core, stretch and adv are measured here at --n per config on a fresh block (Actions prefetch, then the
local Evaluator reads the cache). R = 0.60 L + 0.25 T2 + 0.15 T3core.
  python search/pareto.py --boards checkpoints/S3_C/race_fillers_gen0.json,... --top 20 --n 1000 --block 87
-> checkpoints/S3_D2/pareto.json + table
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
from search.objectives import pool_variants  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--boards", required=True)
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--n", type=int, default=1000)
    ap.add_argument("--block", type=int, default=87)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--extra", default="", help="extra team json files (comma-separated), e.g. submission/*.json")
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    recs = {}
    for f in a.boards.split(","):
        for r in json.load(open(f)):
            r.setdefault("L", (r["public"] + r["aggressive"] + r["patient"]) / 3)  # boards before the L field
            if r["rung"] >= 5 and (r["hash"] not in recs or r["n"] > recs[r["hash"]]["n"]):
                recs[r["hash"]] = r
    teams = sorted(recs.values(), key=lambda r: -r["L"])[: a.top]
    for f in [x for x in a.extra.split(",") if x]:
        t = json.load(open(f)); t = t.get("pokemon", t)
        teams.append({"name": Path(f).stem, "hash": None, "team": t, "L": None})
    b = pool_variants()
    cfgs = [(v, v) for v, _ in b["t2"]] + b["t3core"] + b["stretch"] + b["adv"]
    labels = [lab for _, lab in cfgs]
    seeds = list(range(a.block * 100_000, a.block * 100_000 + a.n))
    try:
        prefetch(f"S3_D2_pareto_b{a.block}", [t["team"] for t in teams], labels, seeds[0], a.n)
    except Exception as exc:
        print(f"[pareto] prefetch failed ({exc}); local", flush=True)
    out = []
    with Evaluator(workers=a.workers, run="S3_D2") as ev:
        for t in teams:
            rows = ev.evaluate([(t["team"], lab, s) for lab in labels for s in seeds])
            wr = {}
            for i, (name, _) in enumerate(cfgs):
                rr = rows[i * a.n:(i + 1) * a.n]
                wr[name] = sum(r["win"] for r in rr) / a.n
            mean = lambda names: sum(wr[n] for n in names) / len(names)
            T2 = mean([n for n, _ in b["t2"]]); T3 = mean([n for n, _ in b["t3core"]])
            rec = {"name": t.get("name"), "hash": t.get("hash"), "team": t["team"], "L": t.get("L"), "public": t.get("public"),
                   "aggressive": t.get("aggressive"), "patient": t.get("patient"), "turns_public": t.get("turns_public"),
                   "T2": T2, "T3core": T3, "giratina": wr["policy"], "stretch": mean([n for n, _ in b["stretch"]]),
                   "adv": mean([n for n, _ in b["adv"]]) if b["adv"] else None, "n": a.n, "seeds": [seeds[0], seeds[-1]]}
            rec["R"] = 0.6 * rec["L"] + 0.25 * T2 + 0.15 * T3 if rec["L"] is not None else None
            out.append(rec)
            print(f"[pareto] {str(rec['name'])[:40]:40s} L {100*(rec['L'] or 0):.2f} R {100*(rec['R'] or 0):.2f} "
                  f"T2 {100*T2:.1f} Gir {100*rec['giratina']:.1f} T3c {100*T3:.1f} turns {rec['turns_public']}", flush=True)
    # Pareto front on (L, R)
    pts = [r for r in out if r["R"] is not None]
    for r in pts:
        r["pareto"] = not any(o["L"] >= r["L"] and o["R"] >= r["R"] and (o["L"] > r["L"] or o["R"] > r["R"]) for o in pts)
    Path(REPO / "checkpoints" / "S3_D2").mkdir(parents=True, exist_ok=True)
    json.dump(out, open(REPO / "checkpoints" / "S3_D2" / "pareto.json", "w"), indent=1)
    best_L = max(r["L"] for r in pts)
    gir = max((r for r in pts if r["L"] >= best_L - 0.005), key=lambda r: r["giratina"])
    print(f"[pareto] best L {100*best_L:.2f}; best Giratina within 0.5 pp of best L: {100*gir['giratina']:.1f} ({gir['name']}, L {100*gir['L']:.2f})")
    for r in sorted(pts, key=lambda r: -r["L"]):
        if r["pareto"]:
            print(f"[pareto] FRONT {str(r['name'])[:40]:40s} L {100*r['L']:.2f} R {100*r['R']:.2f}")


if __name__ == "__main__":
    main()
