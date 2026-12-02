"""S6 A2: team e96a49 with no policy / ours / MEOMEOW's / DataSage's policy. P = mean(policy, aggressive, patient).
With a policy, label "pol:<file>|public" runs the engine's swapped "policy" variant (Giratina boss mode).
  python tools/s6_policy_ab.py [--n 2000] [--block 95] [--no-prefetch]  -> checkpoints/S6/policy_ab.json
"""
import argparse, json, math, sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
POLS = {"none": None, "ours": "submission/policy.py", "meomeow": "policies/rivals/meomeow_policy.py",
        "datasage": "policies/rivals/datasage_policy.py"}


def labels(pol):
    if pol is None:
        return ["policy", "aggressive", "patient"]
    return [f"pol:{pol}|public", f"pol:{pol}|aggressive", f"pol:{pol}|patient"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=2000); ap.add_argument("--block", type=int, default=95)
    ap.add_argument("--no-prefetch", action="store_true"); ap.add_argument("--pols", default=",".join(POLS)); ap.add_argument("--tag", default="")
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    team = json.load(open(REPO / "submission" / "team.json"))["pokemon"]
    pols = {k: POLS.get(k, k) for k in a.pols.split(",")}
    labs = [l for p in pols.values() for l in labels(p)]
    s0 = a.block * 100_000; seeds = list(range(s0, s0 + a.n))
    if not a.no_prefetch:
        prefetch(f"S6_policy_ab{a.tag}_b{a.block}", [team], labs, s0, a.n)
    out = {}
    with Evaluator(workers=4, run="S6") as ev:
        vec = {}
        for k, p in pols.items():
            rows = ev.evaluate([(team, l, s) for l in labels(p) for s in seeds])
            vec[k] = [r["win"] for r in rows]
            w = [sum(vec[k][i * a.n:(i + 1) * a.n]) / a.n for i in range(3)]
            out[k] = {"file": p, "policy_var": w[0], "aggressive": w[1], "patient": w[2], "P": sum(w) / 3}
        if "none" in vec:
            for k in vec:
                d = [x - y for x, y in zip(vec[k], vec["none"])]; m = sum(d) / len(d)
                sd = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d)) or 1e-9
                out[k].update(dP_pp=100 * m, z=m / sd)
    json.dump({"n": a.n, "seeds": [s0, s0 + a.n - 1], "res": out}, open(REPO / "checkpoints" / "S6" / f"policy_ab{a.tag}.json", "w"), indent=1)
    for k, r in out.items():
        print(f"{k:9s} P {100*r['P']:.2f} (policy {100*r['policy_var']:.1f} agg {100*r['aggressive']:.1f} pat {100*r['patient']:.1f})"
              f" dP {r.get('dP_pp', 0):+.2f} z {r.get('z', 0):+.1f}")


if __name__ == "__main__":
    main()
