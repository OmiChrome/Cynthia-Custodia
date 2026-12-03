"""Score org_bench results: S = 0.8*mean(core) + 0.2*mean(side), per-variant win rates, best-fit board mix.

  python tools/bench_analyze.py --run <run_id> --name bench1     (downloads bench-* artifacts)
-> checkpoints/org/<name>.json
Best-fit leaderboard mix (docs/POSTMORTEM.md): policy on, public roster without the Giratina swap = public_canonical.
"""
import argparse
import io
import json
import math
import subprocess
import sys
import zipfile
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from org_bench import CORE, SIDE  # noqa: E402
SLUG = "OmiChrome/Cynthia-Custodia"
BOARD = [98.11, 97.72, 97.44, 97.44, 97.39, 96.17, 94.61, 94.61, 93.61, 93.44, 92.72, 92.17, 91.06, 90.33]
SHORT = {"public_canonical": "pubC", "glaceon": "gla0", "salamence": "sal5", "glaceon_salamence": "g0s5",
         "glaceon_for_roserade_salamence": "g1s5", "offensive": "off", "defensive": "def", "speed": "spd",
         "status": "sts", "aggressive": "agg", "patient": "pat", "public": "pubB"}


def rank(x):
    return 1 + sum(b > x for b in BOARD)


def load(run, name):
    raw = ROOT / "checkpoints" / "org" / f"raw_{name}"
    if run:
        raw.mkdir(parents=True, exist_ok=True)
        arts = json.loads(subprocess.check_output(["gh", "api", f"repos/{SLUG}/actions/runs/{run}/artifacts?per_page=100"]))
        for a in arts["artifacts"]:
            zipfile.ZipFile(io.BytesIO(subprocess.check_output(["gh", "api", f"repos/{SLUG}/actions/artifacts/{a['id']}/zip"]))).extractall(raw)
    cell, fb = defaultdict(list), defaultdict(int)
    for f in raw.glob("*.jsonl"):
        for line in f.open():
            r = json.loads(line)
            cell[(r["id"], r["opp"])].append(r["win"])
            fb[r["id"]] += r["fb"] > 0
    return cell, fb


def score(cell, eid):
    rate = {o: 100 * sum(v) / len(v) for (e, o), v in cell.items() if e == eid}
    n = {o: len(v) for (e, o), v in cell.items() if e == eid}
    core = [o for o in CORE if o in rate]; side = [o for o in SIDE if o in rate]
    S = 0.8 * sum(rate[o] for o in core) / len(core) + (0.2 * sum(rate[o] for o in side) / len(side) if side else 0) if core else None
    if not side and core:
        S = sum(rate[o] for o in core) / len(core)
    var = sum(0.64 / len(core) ** 2 * rate[o] * (100 - rate[o]) / n[o] for o in core) + \
        sum(0.04 / len(side) ** 2 * rate[o] * (100 - rate[o]) / n[o] for o in side)
    fit = rate.get("public_canonical")
    return {"S": round(S, 2), "S_ci95": round(1.96 * math.sqrt(var), 2), "fit": fit, "fit_rank": rank(fit) if fit is not None else None,
            "per_variant": {SHORT.get(o, o): round(v, 1) for o, v in rate.items()}, "n": min(n.values())}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--run"); ap.add_argument("--name", required=True)
    a = ap.parse_args()
    cell, fb = load(a.run, a.name)
    res = {e: {**score(cell, e), "fallback_battles": fb[e]} for e in sorted({k[0] for k in cell})}
    json.dump(res, open(ROOT / "checkpoints" / "org" / f"{a.name}.json", "w"), indent=1)
    order = sorted(res, key=lambda e: -res[e]["S"])
    cols = list(next(iter(res.values()))["per_variant"])
    print(f"{'entry':16s} {'S':>6s} {'fit':>5s} rk " + " ".join(f"{SHORT.get(c, c):>5s}" for c in cols))
    for e in order:
        r = res[e]
        print(f"{e:16s} {r['S']:6.2f} {r['fit']:5.1f} {r['fit_rank']:2d} " + " ".join(f"{r['per_variant'][c]:5.1f}" for c in cols)
              + (f"  fb={r['fallback_battles']}" if r["fallback_battles"] else ""))


if __name__ == "__main__":
    main()
