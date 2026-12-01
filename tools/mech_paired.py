#!/usr/bin/env python3
"""Paired comparisons (CRN seeds) for the mechanics experiments.

For each (arm, baseline) pair and each variant, over the seeds both arms share:
  n, arm win rate with Wilson 95% CI, delta vs baseline (pp),
  b = seeds the baseline wins and the arm loses, c = the arm wins and the baseline loses,
  McNemar paired z = (c - b) / sqrt(b + c).
Team identity is the order-sensitive team_hash (tools/common.team_hash) of the team file.

    python3 tools/mech_paired.py --results results/S2_mech_order.jsonl \
        --pair checkpoints/mech/order/t_meomeow_mean_desc.json:checkpoints/mech/order/t_meomeow_given.json
    (repeat --pair; add --variants public,aggressive,patient)
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
from common import team_hash  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return max(0.0, c - h), min(1.0, c + h)


def load_rows(paths):
    rows = defaultdict(dict)  # (hash, variant) -> {seed: win}
    for p in paths:
        for line in open(p):
            r = json.loads(line)
            rows[(r["team_hash"], r["variant"])][r["seed"]] = r["win"]
    return rows


def team_of(path):
    d = json.load(open(REPO / path if not Path(path).is_absolute() else path))
    t = d.get("pokemon", d) if isinstance(d, dict) else d
    return team_hash(t), d.get("team_name", Path(path).stem)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", action="append", required=True)
    ap.add_argument("--pair", action="append", required=True, help="ARM.json:BASE.json")
    ap.add_argument("--variants", default="public,aggressive,patient")
    a = ap.parse_args()
    rows = load_rows(a.results)
    variants = a.variants.split(",")
    for spec in a.pair:
        arm_p, base_p = spec.split(":")
        ah, aname = team_of(arm_p)
        bh, bname = team_of(base_p)
        print(f"\n### {aname} vs {bname}")
        t1 = []
        for v in variants:
            A = rows.get((ah, v), {})
            B = rows.get((bh, v), {})
            seeds = sorted(set(A) & set(B))
            n = len(seeds)
            if n == 0:
                print(f"  {v}: no shared seeds (arm {len(A)}, base {len(B)})")
                continue
            ka = sum(A[s] for s in seeds)
            kb = sum(B[s] for s in seeds)
            b = sum(1 for s in seeds if B[s] == 1 and A[s] == 0)
            c = sum(1 for s in seeds if A[s] == 1 and B[s] == 0)
            z = (c - b) / math.sqrt(b + c) if (b + c) else 0.0
            lo, hi = wilson(ka, n)
            blo, bhi = wilson(kb, n)
            t1.append(ka / n)
            print(f"  {v:10s} n={n} arm={100*ka/n:5.1f}% [{100*lo:.1f},{100*hi:.1f}]  base={100*kb/n:5.1f}% [{100*blo:.1f},{100*bhi:.1f}]"
                  f"  delta={100*(ka-kb)/n:+5.1f}pp  b={b} c={c} z={z:+.2f}")
        if t1:
            print(f"  mean over variants: arm={100*sum(t1)/len(t1):.1f}%")


if __name__ == "__main__":
    main()
