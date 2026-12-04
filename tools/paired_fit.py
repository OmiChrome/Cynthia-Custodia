"""Paired comparison of two entries of an org_bench run on the fitted objective (same seeds, original sim).

Fitted S per seed = sum over FIT_MIX variants of weight x win(variant, seed); dS and its paired z over the
common seeds. Worst case = min over plausible mixes (tools/robust_mix.py) of the per-variant win rates.
  python tools/bench_analyze.py --run <id> --name paired80   (downloads raw_paired80)
  python tools/paired_fit.py --name paired80 --a v2 --b primeape
"""
import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from org_bench import S_WEIGHTS  # noqa: E402
from robust_mix import worst  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default="paired80"); ap.add_argument("--a", default="v2"); ap.add_argument("--b", default="primeape")
    a = ap.parse_args()
    w = defaultdict(dict)  # (id, opp) -> {seed: win}
    for f in (ROOT / "checkpoints" / "org" / f"raw_{a.name}").glob("*.jsonl"):
        for line in f.open():
            r = json.loads(line)
            w[(r["id"], r["opp"])][r["seed"]] = r["win"]
    fit = [o for o, x in S_WEIGHTS.items() if x > 0]
    seeds = sorted(set.intersection(*[set(w[(e, o)]) for e in (a.a, a.b) for o in fit]))
    d = [sum(S_WEIGHTS[o] * (w[(a.b, o)][s] - w[(a.a, o)][s]) for o in fit) for s in seeds]
    m = sum(d) / len(d)
    se = math.sqrt(sum((x - m) ** 2 for x in d) / (len(d) - 1) / len(d))
    out = {"name": a.name, "a": a.a, "b": a.b, "n_seeds": len(seeds)}
    for e in (a.a, a.b):
        per = {o: 100 * sum(v.values()) / len(v) for (i, o), v in w.items() if i == e}
        wc, wm = worst(per)
        out[e] = {"S_fit": round(sum(S_WEIGHTS[o] * per[o] for o in fit), 3), "worst": round(wc, 3), "worst_mix": wm["w"],
                  "per": {o: round(v, 2) for o, v in sorted(per.items())}, "n": {o: len(v) for (i, o), v in w.items() if i == e}}
    out["dS_pp"] = round(100 * m, 3); out["z"] = round(m / se, 2); out["dWorst_pp"] = round(out[a.b]["worst"] - out[a.a]["worst"], 3)
    print(json.dumps({k: out[k] for k in ("n_seeds", "dS_pp", "z", "dWorst_pp")}),
          {e: (out[e]["S_fit"], out[e]["worst"], out[e]["per"].get("patient")) for e in (a.a, a.b)})
    json.dump(out, open(ROOT / "checkpoints" / "org" / f"paired_{a.name}.json", "w"), indent=1)


if __name__ == "__main__":
    main()
