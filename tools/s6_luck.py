"""S6 A4: crit+miss luck ceiling WITH the policy (analysis-only RNG patch, roll left random), team e96a49.
  python tools/s6_luck.py --n 1000 -> checkpoints/S6/luck.json"""
import argparse, json, sys
from multiprocessing import Pool
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
LABS = {"policy_var": "pol:submission/policy.py|public", "aggressive": "pol:submission/policy.py|aggressive",
        "patient": "pol:submission/policy.py|patient", "policy_var_nopol": "policy", "public_nopol": "public"}


def job(args):
    from analysis.counterfactual import replay
    team, lab, s = args
    return lab, replay(team, s, lab, ())["win"], replay(team, s, lab, ("crit", "miss"))["win"]


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--n", type=int, default=1000); ap.add_argument("--s0", type=int, default=100000)
    a = ap.parse_args()
    team = json.load(open(REPO / "submission" / "team.json"))["pokemon"]
    jobs = [(team, l, s) for l in LABS.values() for s in range(a.s0, a.s0 + a.n)]
    with Pool(4) as p:
        res = p.map(job, jobs, chunksize=50)
    out = {}
    for k, l in LABS.items():
        rr = [(w, c) for lab, w, c in res if lab == l]
        real = sum(w for w, _ in rr) / len(rr); ceil = sum(c for _, c in rr) / len(rr)
        out[k] = {"real": real, "ceiling_cm": ceil, "luck_share": (ceil - real) / max(1e-9, 1 - real)}
    P = sum(out[k]["real"] for k in ("policy_var", "aggressive", "patient")) / 3
    Pc = sum(out[k]["ceiling_cm"] for k in ("policy_var", "aggressive", "patient")) / 3
    out["P"] = {"real": P, "ceiling_cm": Pc}
    out.update(n=a.n, seeds=[a.s0, a.s0 + a.n - 1])
    json.dump(out, open(REPO / "checkpoints" / "S6" / "luck.json", "w"), indent=1)
    for k in list(LABS) + ["P"]:
        print(f"{k:17s} real {100*out[k]['real']:.1f} ceiling {100*out[k]['ceiling_cm']:.1f}")


if __name__ == "__main__":
    main()
