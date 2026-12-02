"""S6 A3: tune submission/policy.py PARAMS by racing on GitHub Actions (CRN, paired).

Round r: sample K parameter sets around the incumbent (round 0: wide Latin-hypercube-ish), write each as
policies/tune/r<r>_<i>.py (a copy of submission/policy.py with PARAMS replaced), then race on P = mean(policy, aggressive,
patient) with rungs 200 -> 1000 -> 5000 per variant (keep top third + the incumbent). Stop when the round's best beats the
incumbent by < 0.3 pp in 2 consecutive rounds.
  python tools/s6_tune.py --rounds 4 --k 36 --block 96
-> checkpoints/S6/tune.json (all records), checkpoints/S6/tune_best.json (best PARAMS + paired stats vs default)
"""
import argparse
import json
import math
import random
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "tools"))
SPACE = {  # name: (lo, hi, kind) ; kind "c" = categorical (lo = list of choices)
    "MODE": ([1, 2], None, "c"), "SCOPE": ([0, 1], None, "c"), "ENABLE": ([13, 15], None, "c"),
    "KO_CONF": (0.5, 0.99, "f"), "RISK": (0.8, 2.2, "f"), "KILL": (0.5, 3.0, "f"), "DEATH": (0.5, 3.0, "f"),
    "W_MIN": (0.2, 1.0, "f"), "SW_STAY": (-1.5, 0.2, "f"), "SW_GAIN": (0.1, 1.5, "f"), "SWIN_DEATH": (0.5, 4.0, "f"),
    "SURV": (0.6, 1.4, "f"), "SLOW_HIT": (0.0, 1.0, "f"), "SURE_KO": (0.0, 1.0, "f"), "HORIZON": (2, 6, "i"),
}
SRC = (REPO / "submission" / "policy.py").read_text()


def default_params():
    ns = {}
    block = re.search(r"PARAMS = \{.*?\n\}", SRC, re.S).group(0)
    exec(block, ns)  # noqa: S102 - our own file
    return ns["PARAMS"]


def write_policy(name, params):
    body = "PARAMS = " + json.dumps(params, indent=4).replace("true", "True").replace("false", "False")
    src = re.sub(r"PARAMS = \{.*?\n\}", lambda m: body, SRC, count=1, flags=re.S)
    p = REPO / "policies" / "tune" / f"{name}.py"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(src)
    return str(p.relative_to(REPO))


def sample(rng, base, scale):
    out = {}
    for k, (lo, hi, kind) in SPACE.items():
        if kind == "c":
            out[k] = base[k] if rng.random() < 0.5 else rng.choice(lo)
            continue
        if kind == "i":
            out[k] = base[k] if rng.random() < 0.6 else rng.randint(int(lo), int(hi))
            continue
        v = base[k] + rng.gauss(0, scale * (hi - lo))
        out[k] = round(min(hi, max(lo, v)), 3)
    return out


def labels(path):
    return [f"pol:{path}|public", f"pol:{path}|aggressive", f"pol:{path}|patient"]


def race(ev, prefetch, team, cands, s0, rungs, tag):
    """cands: {name: path}. Returns records of the last rung reached per name."""
    alive, recs = list(cands), {}
    for r, n in enumerate(rungs, 1):
        seeds = list(range(s0, s0 + n))
        try:
            prefetch(f"S6_tune_{tag}_r{r}", [team], [l for c in alive for l in labels(cands[c])], s0, n)
        except Exception as exc:  # noqa: BLE001
            print(f"[tune] prefetch failed: {exc}", flush=True)
        vec = {}
        for c in alive:
            rows = ev.evaluate([(team, l, s) for l in labels(cands[c]) for s in seeds])
            vec[c] = [x["win"] for x in rows]
            w = [sum(vec[c][i * n:(i + 1) * n]) / n for i in range(3)]
            recs[c] = {"name": c, "path": cands[c], "n": n, "policy_var": w[0], "aggressive": w[1], "patient": w[2], "P": sum(w) / 3}
        ref = "inc" if "inc" in vec else alive[0]
        for c in alive:
            d = [x - y for x, y in zip(vec[c], vec[ref])]; m = sum(d) / len(d)
            sd = math.sqrt(max(1e-12, sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d)))
            recs[c].update(dP_pp=100 * m, z=m / sd)
        ok = [c for c in alive if recs[c]["aggressive"] >= 0.97 and recs[c]["patient"] >= 0.97]
        ok.sort(key=lambda c: -recs[c]["P"])
        keep = ok[: max(3, math.ceil(len(ok) / 3))]
        if "inc" in alive and "inc" not in keep:
            keep.append("inc")
        print(f"[tune] {tag} rung {r} n={n}: {len(alive)} -> {len(keep)}; best {keep[0]} P {100*recs[keep[0]]['P']:.2f} "
              f"(inc {100*recs['inc']['P']:.2f})" if "inc" in recs else "", flush=True)
        alive = keep
    return [recs[c] for c in alive]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=4); ap.add_argument("--k", type=int, default=36)
    ap.add_argument("--block", type=int, default=96); ap.add_argument("--rungs", default="200,1000,5000"); ap.add_argument("--start-round", type=int, default=0)
    a = ap.parse_args()
    from simapi import Evaluator
    from actions_prefetch import prefetch
    team = json.load(open(REPO / "submission" / "team.json"))["pokemon"]
    rng = random.Random(606)
    inc = default_params(); inc_path = write_policy("default", inc)
    rungs = [int(x) for x in a.rungs.split(",")]
    hist, small = [], 0
    with Evaluator(workers=4, run="S6_tune") as ev:
        for rd in range(a.start_round, a.start_round + a.rounds):
            scale = 0.35 if rd == 0 else 0.15 / (1 + rd * 0.5)
            cands = {"inc": inc_path}
            base = dict(inc)
            for i in range(a.k):
                cands[f"r{rd}_{i}"] = write_policy(f"r{rd}_{i}", {**base, **sample(rng, inc, scale)})
            s0 = (a.block + rd) * 100_000
            fin = race(ev, prefetch, team, cands, s0, rungs, f"rd{rd}")
            best = max(fin, key=lambda r: r["P"])
            hist += fin
            gain = best["dP_pp"] if best["name"] != "inc" else 0.0
            print(f"[tune] round {rd}: best {best['name']} P {100*best['P']:.2f} dP {gain:+.2f} z {best.get('z',0):+.1f}", flush=True)
            if best["name"] != "inc" and best.get("z", 0) >= 2:
                ns = {}
                exec(re.search(r"PARAMS = \{.*?\n\}", (REPO / best["path"]).read_text(), re.S).group(0), ns)  # noqa: S102
                inc = ns["PARAMS"]; inc_path = write_policy(f"inc_after_r{rd}", inc)
            small = small + 1 if gain < 0.3 else 0
            json.dump(hist, open(REPO / "checkpoints" / "S6" / "tune.json", "w"), indent=1)
            json.dump({"params": inc, "path": inc_path, "round": rd}, open(REPO / "checkpoints" / "S6" / "tune_best.json", "w"), indent=1)
            if small >= 2:
                break
    print(f"[tune] final PARAMS {inc}", flush=True)


if __name__ == "__main__":
    main()
