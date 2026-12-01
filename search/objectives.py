"""Objectives for Phase 3 (reports/PHASE3_PLAN.md).

L = mean(public, aggressive, patient)                         -- leaderboard score
R = 0.60*L + 0.25*T2 + 0.15*T3core                            -- all-rounder score
T2 = mean(offensive, defensive, speed, status, policy); T3core = tier-3 synthetic configs minus the stretch bucket.
Adversarial configs (pool/tier3/t3_adv_*) form an "adv" bucket, reported separately.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
T1 = ("public", "aggressive", "patient")
T2 = ("offensive", "defensive", "speed", "status", "policy")
STRETCH = ("t3_ubers", "t3_ubers_d1", "t3_dpp_ou_bulky")


def pool_variants():
    """-> dict bucket -> list of (name, evaluator variant string)."""
    m = json.load(open(REPO / "pool" / "manifest.json"))
    out = {"t1": [(v, v) for v in T1], "t2": [(v, v) for v in T2], "t3core": [], "stretch": [], "adv": []}
    for e in m["entries"]:
        if e["tier"] != 3:
            continue
        name = e["name"]
        b = "stretch" if name in STRETCH else ("adv" if name.startswith("t3_adv") else "t3core")
        out[b].append((name, "file:" + e["file"]))
    for p in sorted((REPO / "pool" / "tier3").glob("t3_adv_*.json")):  # adversary agent may add files before the manifest
        if all(n != p.stem for n, _ in out["adv"]):
            out["adv"].append((p.stem, "file:" + str(p.relative_to(REPO))))
    return out


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def score(wr: dict, buckets: dict) -> dict:
    """wr: name -> (k, n). Returns L, T2, T3core, stretch, adv, R (None where data is missing)."""
    def mean_of(names):
        xs = [wr[n][0] / wr[n][1] for n in names if n in wr and wr[n][1] > 0]
        return sum(xs) / len(xs) if xs and len(xs) == len(names) else None
    L = mean_of(T1)
    t2 = mean_of(T2)
    t3 = mean_of([n for n, _ in buckets["t3core"]])
    out = {"L": L, "T2": t2, "T3core": t3, "stretch": mean_of([n for n, _ in buckets["stretch"]]),
           "adv": mean_of([n for n, _ in buckets["adv"]]) if buckets["adv"] else None}
    out["R"] = (0.6 * L + 0.25 * t2 + 0.15 * t3) if None not in (L, t2, t3) else None
    # SE of L from per-variant binomial variances
    if L is not None:
        out["L_se"] = math.sqrt(sum((wr[v][0] / wr[v][1]) * (1 - wr[v][0] / wr[v][1]) / wr[v][1] for v in T1)) / 3
    return out
