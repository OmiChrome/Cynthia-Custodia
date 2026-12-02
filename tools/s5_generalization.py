"""Session 5 generalization check: G = mean win rate on the fresh 100-team pool (pool/fresh, tools/pool_fresh.py).

Teams: checkpoints/S5_G/candidates.json (top 30 S2-S4 finalists by search L, plus e96a49 and the no-Slaking team).
1,000 battles per opponent, CRN seeds 40,000,000+ (fastsim on GitHub Actions; bit-exact with vendor/sim).
Report per team: G, worst-25% mean (CVaR25 over opponents), paired G difference vs e96a49 (z over 100k paired battles).
  python tools/s5_generalization.py [--no-prefetch]  ->  checkpoints/S5_G/results.json
"""
import json
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
REF = "e96a4919c79cee4d"
S0, N = 40_000_000, 1000


def main():
    from simapi import Evaluator
    from actions_prefetch import prefetch
    cands = json.load(open(REPO / "checkpoints" / "S5_G" / "candidates.json"))
    labels = ["file:" + e["file"] for e in json.load(open(REPO / "pool" / "fresh" / "manifest.json"))["entries"]]
    hashes = list(cands)
    if "--no-prefetch" not in sys.argv:
        prefetch("S5_G_fresh", [cands[h]["team"] for h in hashes], labels, S0, N)
    seeds = list(range(S0, S0 + N))
    vec = {}
    with Evaluator(workers=4, run="S5_G") as ev:
        for h in hashes:
            rows = ev.evaluate([(cands[h]["team"], lab, s) for lab in labels for s in seeds])
            vec[h] = [r["win"] for r in rows]
    ref = vec[REF]
    out = []
    for h in hashes:
        v = vec[h]
        per = [sum(v[i * N:(i + 1) * N]) / N for i in range(len(labels))]
        d = [a - b for a, b in zip(v, ref)]
        m = sum(d) / len(d)
        sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1)) / math.sqrt(len(d)) if h != REF else 0.0
        worst = sorted(per)[: len(per) // 4]
        out.append({"hash": h, "tag": cands[h].get("tag"), "L_search": cands[h].get("L_search"), "G": sum(per) / len(per),
                    "worst25": sum(worst) / len(worst), "dG_pp": 100 * m, "z": m / sd if sd else 0.0,
                    "per_opponent": dict(zip([l[5:] for l in labels], per)), "team": cands[h]["team"]})
    out.sort(key=lambda r: -r["G"])
    json.dump({"seeds": [S0, S0 + N - 1], "n_per_opponent": N, "opponents": len(labels), "teams": out},
              open(REPO / "checkpoints" / "S5_G" / "results.json", "w"), indent=1)
    for r in out[:8] + [r for r in out if r["tag"]]:
        L = f"{100 * r['L_search']:.2f}" if r["L_search"] else "  -  "
        print(f"{r['hash'][:6]} {str(r['tag'] or ''):10s} L {L} G {100 * r['G']:.2f} worst25 {100 * r['worst25']:.2f} "
              f"dG {r['dG_pp']:+.2f} z {r['z']:+.1f}")


if __name__ == "__main__":
    main()
