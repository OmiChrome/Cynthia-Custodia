"""S6 A6: final policy holdout on the ORIGINAL vendor/sim (GitHub Actions), seeds 50,000,000+.
e96a49 and the co-tune pick with submission/policy.py (20,000 per variant), e96a49 without a policy (same seeds),
and the rival policies on e96a49 (5,000 per variant). Paired P comparison of the two teams.
  python tools/s6_holdout.py --pick <hash>  -> checkpoints/S6/holdout.json"""
import argparse, json, math, sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
S0 = 50_000_000
V = ("public", "aggressive", "patient")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--pick", required=True); ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--n-rival", type=int, default=5000)
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    cands = json.load(open(REPO / "checkpoints" / "S5_G" / "candidates.json"))
    ref = "e96a4919c79cee4d"; teams = {"e96a49": cands[ref]["team"], a.pick[:6]: cands[[h for h in cands if h.startswith(a.pick)][0]]["team"]}
    pol = [f"pol:submission/policy.py|{v}" for v in V]
    nop = ["policy", "aggressive", "patient"]
    riv = [f"pol:policies/rivals/{r}_policy.py|{v}" for r in ("meomeow", "datasage") for v in V]
    prefetch("S6_holdout_pol", list(teams.values()), pol, S0, a.n, engine="vendor")
    prefetch("S6_holdout_nopol", [teams["e96a49"]], nop, S0, a.n, engine="vendor")
    prefetch("S6_holdout_rivals", [teams["e96a49"]], riv, S0, a.n_rival, engine="vendor")
    out, vec = {}, {}
    with Evaluator(workers=4, run="S6_holdout") as ev:
        def block(team, labs, n):
            rows = ev.evaluate([(team, l, s) for l in labs for s in range(S0, S0 + n)])
            assert all(r.get("engine", "vendor") == "vendor" for r in rows[:50]), "expected vendor rows"
            w = [sum(r["win"] for r in rows[i * n:(i + 1) * n]) / n for i in range(3)]
            return w, [r["win"] for r in rows]
        for k, t in teams.items():
            w, vec[k] = block(t, pol, a.n)
            out[k + "+policy"] = {"giratina": w[0], "aggressive": w[1], "patient": w[2], "P": sum(w) / 3, "n": a.n}
        w, _ = block(teams["e96a49"], nop, a.n)
        out["e96a49 no policy"] = {"giratina": w[0], "aggressive": w[1], "patient": w[2], "P": sum(w) / 3, "n": a.n}
        for r in ("meomeow", "datasage"):
            w, _ = block(teams["e96a49"], [l for l in riv if r in l], a.n_rival)
            out[f"e96a49+{r} policy"] = {"giratina": w[0], "aggressive": w[1], "patient": w[2], "P": sum(w) / 3, "n": a.n_rival}
    k2 = a.pick[:6]
    d = [x - y for x, y in zip(vec[k2], vec["e96a49"])]; m = sum(d) / len(d)
    sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d))
    se = lambda p, n: 100 * 1.96 * math.sqrt(p * (1 - p) / n)
    for k, r in out.items():
        r["P_ci95"] = 100 * 1.96 * math.sqrt(sum(r[v] * (1 - r[v]) / r["n"] for v in ("giratina", "aggressive", "patient"))) / 3
    res = {"seeds": [S0, S0 + a.n - 1], "engine": "vendor", "results": out, "paired_pick_vs_e96a49": {"dP_pp": 100 * m, "z": m / sd}}
    json.dump(res, open(REPO / "checkpoints" / "S6" / "holdout.json", "w"), indent=1)
    for k, r in out.items():
        print(f"{k:24s} P {100*r['P']:.2f} ±{r['P_ci95']:.2f} (gir {100*r['giratina']:.2f} agg {100*r['aggressive']:.2f} pat {100*r['patient']:.2f}) n={r['n']}")
    print(f"paired {k2} vs e96a49: dP {100*m:+.2f} pp z {m/sd:+.1f}")


if __name__ == "__main__":
    main()
