"""S6 A5: re-race the top teams (checkpoints/S5_G/candidates.json: 30 finalists + e96a49 + no-Slaking) WITH the policy.
P = mean(policy variant, aggressive, patient) with submission/policy.py; paired vs e96a49 (switch only if >= +1 pp, z >= 3).
Also reports T3core and fresh-pool G with the policy for e96a49 (secondary).
  python tools/s6_cotune.py --n 2000 --block 99   -> checkpoints/S6/cotune.json
"""
import argparse, json, math, sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
REF = "e96a4919c79cee4d"
POL = "submission/policy.py"


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=2000); ap.add_argument("--block", type=int, default=99)
    ap.add_argument("--sec-n", type=int, default=500)
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    from search.objectives import pool_variants
    cands = json.load(open(REPO / "checkpoints" / "S5_G" / "candidates.json"))
    hs = list(cands)
    labs = [f"pol:{POL}|{v}" for v in ("public", "aggressive", "patient")]
    s0 = a.block * 100_000; seeds = list(range(s0, s0 + a.n))
    prefetch(f"S6_cotune_b{a.block}", [cands[h]["team"] for h in hs], labs, s0, a.n)
    # secondary for e96a49: T3core + fresh pool with the policy (and without, same seeds)
    t3 = [lab for _, lab in pool_variants()["t3core"]]
    fresh = ["file:" + e["file"] for e in json.load(open(REPO / "pool" / "fresh" / "manifest.json"))["entries"]]
    sec = [f"pol:{POL}|{l}" for l in t3 + fresh] + t3 + fresh
    s1 = (a.block + 1) * 100_000
    prefetch(f"S6_cotune_sec_b{a.block + 1}", [cands[REF]["team"]], sec, s1, a.sec_n)
    out = {}
    with Evaluator(workers=4, run="S6_cotune") as ev:
        vec = {}
        for h in hs:
            rows = ev.evaluate([(cands[h]["team"], l, s) for l in labs for s in seeds])
            vec[h] = [r["win"] for r in rows]
            w = [sum(vec[h][i * a.n:(i + 1) * a.n]) / a.n for i in range(3)]
            out[h] = {"tag": cands[h].get("tag"), "L_search": cands[h].get("L_search"), "policy_var": w[0], "aggressive": w[1], "patient": w[2], "P": sum(w) / 3}
        for h in hs:
            d = [x - y for x, y in zip(vec[h], vec[REF])]; m = sum(d) / len(d)
            sd = math.sqrt(max(1e-12, sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d)))
            out[h].update(dP_pp=100 * m, z=m / sd if h != REF else 0.0)
        team = cands[REF]["team"]; sn = list(range(s1, s1 + a.sec_n))
        def mean_of(ls):
            rows = ev.evaluate([(team, l, s) for l in ls for s in sn]); return sum(r["win"] for r in rows) / len(rows)
        secr = {"T3core_policy": mean_of([f"pol:{POL}|{l}" for l in t3]), "T3core_nopolicy": mean_of(t3),
                "G_policy": mean_of([f"pol:{POL}|{l}" for l in fresh]), "G_nopolicy": mean_of(fresh), "n": a.sec_n, "seeds": [s1, s1 + a.sec_n - 1]}
    best = max(out.items(), key=lambda kv: kv[1]["P"])
    json.dump({"n": a.n, "seeds": [s0, s0 + a.n - 1], "teams": out, "secondary_e96a49": secr}, open(REPO / "checkpoints" / "S6" / "cotune.json", "w"), indent=1)
    r = out[REF]
    print(f"e96a49 P {100*r['P']:.2f} (gir {100*r['policy_var']:.1f} agg {100*r['aggressive']:.1f} pat {100*r['patient']:.1f})")
    print(f"best {best[0][:6]} P {100*best[1]['P']:.2f} dP {best[1]['dP_pp']:+.2f} z {best[1]['z']:+.1f}")
    print({k: round(100 * v, 2) if isinstance(v, float) else v for k, v in secr.items()})


if __name__ == "__main__":
    main()
