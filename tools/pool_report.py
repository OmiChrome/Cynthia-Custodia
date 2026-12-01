"""Print markdown tables (per-variant win rates, tier means, J) for several teams side by side.

    python tools/pool_report.py --team baselines/meomeow.json --team baselines/datasage.json \
        --seeds 50000-50999 > /tmp/tables.md
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tools.common import team_hash  # noqa: E402
from tools.objective import compute_objective, load_pool  # noqa: E402


def pct(x):
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:.1f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", action="append", required=True)
    ap.add_argument("--seeds", default=None)
    ap.add_argument("--worst", type=int, default=8)
    ap.add_argument("--glob", default="D_*.jsonl")
    ap.add_argument("--v1", action="store_true", help="use the legacy v1 team hash (rows not yet migrated)")
    a = ap.parse_args()
    seeds = None
    if a.seeds:
        lo, _, hi = a.seeds.partition("-")
        seeds = set(range(int(lo), int(hi) + 1))
    labels = [Path(t).stem for t in a.team]
    from tools import common as _c
    _h = _c.team_hash_v1 if a.v1 else _c.team_hash
    print(f"<!-- team hash: {'v1' if a.v1 else 'v2'}: " + ", ".join(f"{Path(t).stem}={_h(REPO / t)}" for t in a.team) + " -->")
    print()
    res = [compute_objective(_h(REPO / t), seeds, n_boot=2000, results_glob=a.glob) for t in a.team]
    byname = [{v["name"]: v for v in r["per_variant"]} for r in res]
    pool = load_pool()
    hdr = "| tier | variant | " + " | ".join(f"{l} win% [95% CI] | n | turns(win)" for l in labels) + " |"
    print(hdr)
    print("|" + "---|" * (2 + 3 * len(labels)))
    for e in pool:
        cells = []
        for bn in byname:
            v = bn.get(e["name"])
            if v is None:
                cells += ["n/a", "0", "n/a"]
            else:
                cells += [f"{pct(v['win_rate'])} [{pct(v['ci_lo'])}, {pct(v['ci_hi'])}]", str(v["n"]),
                          "n/a" if math.isnan(v["avg_turns_win"]) else f"{v['avg_turns_win']:.1f}"]
        print(f"| {e['tier']} | {e['name']} | " + " | ".join(cells) + " |")
    print()
    print("| metric | " + " | ".join(labels) + " |")
    print("|---|" + "---|" * len(labels))
    for k, name in (("tier1", "**Tier 1 mean (official score)**"), ("tier2", "Tier 2 mean"),
                    ("tier3_mean", "Tier 3 mean"), ("tier3_cvar25", "Tier 3 CVaR25 (worst 8 of 30)"), ("J", "**J**")):
        cells = []
        for r in res:
            c = r["ci95"].get(k)
            cells.append(f"{pct(r['point'][k])} [{pct(c[0])}, {pct(c[1])}]" if c else pct(r["point"][k]))
        print(f"| {name} | " + " | ".join(cells) + " |")
    print()
    for l, r in zip(labels, res):
        t3 = sorted((v for v in r["per_variant"] if v["tier"] == 3), key=lambda v: v["win_rate"])[:a.worst]
        print(f"- Hardest tier-3 for **{l}**: " + ", ".join(f"{v['name']} {pct(v['win_rate'])}%" for v in t3))


if __name__ == "__main__":
    main()
