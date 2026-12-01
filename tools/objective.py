"""Robust objective over the opponent pool, computed from results JSONL.

    J = 0.70 * mean(Tier1) + 0.15 * mean(Tier2) + 0.15 * CVaR25(Tier3)

  * Tier means are unweighted means of per-variant win rates (Tier 1 mean == the official score).
  * CVaR25(Tier3) = mean of the worst ceil(25%) of Tier-3 per-variant win rates (30 configs -> worst 8).
  * CIs: Wilson per variant; tier means and J use a paired-by-seed bootstrap
    (seeds resampled within each variant, B resamples), so CVaR's selection effect is included.

CLI:
    python tools/objective.py --team baselines/meomeow.json [--team ...] \
        [--seeds 50000-50999 | --seed-start 50000 --n 300] [--per-variant] [--json]
Importable:
    from tools.objective import compute_objective
    res = compute_objective(team_hash, seeds=None)   # dict with tier1/tier2/tier3/J and per-variant rows
"""
from __future__ import annotations

import argparse
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Set

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tools.common import iter_results, team_hash, wilson  # noqa: E402

WEIGHTS = {1: 0.70, 2: 0.15, 3: 0.15}
CVAR_ALPHA = 0.25


def load_pool() -> List[Dict[str, Any]]:
    return json.loads((REPO / "pool" / "manifest.json").read_text())["entries"]


def cvar(values: List[float], alpha: float = CVAR_ALPHA) -> float:
    if not values:
        return float("nan")
    k = max(1, math.ceil(alpha * len(values)))
    return sum(sorted(values)[:k]) / k


def collect(th: str, seeds: Optional[Set[int]] = None, results_glob: str = "*.jsonl") -> Dict[str, Dict[int, Dict[str, Any]]]:
    """variant -> seed -> row (first occurrence wins; duplicates across files are ignored)."""
    out: Dict[str, Dict[int, Dict[str, Any]]] = defaultdict(dict)
    for r in iter_results(results_glob):
        if r.get("team_hash") != th:
            continue
        s = int(r["seed"])
        if seeds is not None and s not in seeds:
            continue
        out[r["variant"]].setdefault(s, r)
    return out


def _tier_stats(rates: Dict[int, List[float]]) -> Dict[str, float]:
    t1 = rates.get(1, [])
    t2 = rates.get(2, [])
    t3 = rates.get(3, [])
    m = lambda v: sum(v) / len(v) if v else float("nan")  # noqa: E731
    out = {"tier1": m(t1), "tier2": m(t2), "tier3_mean": m(t3), "tier3_cvar25": cvar(t3)}
    parts = [(1, out["tier1"]), (2, out["tier2"]), (3, out["tier3_cvar25"])]
    if all(not math.isnan(v) for _, v in parts):
        out["J"] = sum(WEIGHTS[t] * v for t, v in parts)
    else:
        out["J"] = float("nan")
    return out


def compute_objective(th: str, seeds: Optional[Iterable[int]] = None, n_boot: int = 1000,
                      boot_seed: int = 0, results_glob: str = "*.jsonl") -> Dict[str, Any]:
    seedset = set(seeds) if seeds is not None else None
    data = collect(th, seedset, results_glob)
    pool = load_pool()
    per_variant = []
    wins: Dict[str, List[int]] = {}
    tier_of: Dict[str, int] = {}
    for e in pool:
        rv = e["result_variant"]
        rows = data.get(rv, {})
        if not rows:
            continue
        w = [int(r["win"]) for r in rows.values()]
        tw = [int(r["turns"]) for r in rows.values() if int(r["win"])]
        p, lo, hi = wilson(sum(w), len(w))
        per_variant.append({"name": e["name"], "variant": rv, "tier": e["tier"], "n": len(w), "wins": sum(w),
                            "win_rate": p, "ci_lo": lo, "ci_hi": hi,
                            "avg_turns_win": (sum(tw) / len(tw)) if tw else float("nan")})
        wins[rv] = w
        tier_of[rv] = e["tier"]
    rates: Dict[int, List[float]] = defaultdict(list)
    for v in per_variant:
        rates[v["tier"]].append(v["win_rate"])
    point = _tier_stats(rates)
    # bootstrap: resampling n battles with replacement within a variant == Binomial(n, p_hat)/n
    boots: Dict[str, List[float]] = defaultdict(list)
    if per_variant and n_boot > 0:
        try:
            import numpy as np
            g = np.random.default_rng(boot_seed)
            draws = {rv: g.binomial(len(w), sum(w) / len(w), size=n_boot) / len(w) for rv, w in wins.items()}
            get = lambda rv, b: float(draws[rv][b])  # noqa: E731
        except ImportError:
            rng = random.Random(boot_seed)
            draws = {rv: [rng.binomialvariate(len(w), sum(w) / len(w)) / len(w) for _ in range(n_boot)]
                     for rv, w in wins.items()}
            get = lambda rv, b: draws[rv][b]  # noqa: E731
        for b in range(n_boot):
            br: Dict[int, List[float]] = defaultdict(list)
            for rv in wins:
                br[tier_of[rv]].append(get(rv, b))
            for k, v in _tier_stats(br).items():
                boots[k].append(v)
    ci = {}
    for k, vals in boots.items():
        vals = sorted(x for x in vals if not math.isnan(x))
        if vals:
            ci[k] = (vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))])
    counts = {t: sum(1 for v in per_variant if v["tier"] == t) for t in (1, 2, 3)}
    expected = {t: sum(1 for e in pool if e["tier"] == t) for t in (1, 2, 3)}
    return {"team_hash": th, "point": point, "ci95": ci, "per_variant": per_variant,
            "variants_present": counts, "variants_expected": expected}


def _fmt(x: float) -> str:
    return "  nan" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{100 * x:5.1f}"


def print_report(res: Dict[str, Any], label: str = "", per_variant: bool = False) -> None:
    p, ci = res["point"], res["ci95"]
    vp, ve = res["variants_present"], res["variants_expected"]
    print(f"== {label} [{res['team_hash']}]")
    t1 = [v for v in res["per_variant"] if v["tier"] == 1]
    print("  TIER 1 (official score): " + "  ".join(
        f"{v['name']} {_fmt(v['win_rate'])}% [{_fmt(v['ci_lo'])},{_fmt(v['ci_hi'])}] n={v['n']}" for v in t1))
    for k, name, t in (("tier1", "Tier1 mean (SCORE)", 1), ("tier2", "Tier2 mean", 2),
                       ("tier3_mean", "Tier3 mean", 3), ("tier3_cvar25", "Tier3 CVaR25", 3), ("J", "J", 0)):
        c = ci.get(k)
        cs = f"[{_fmt(c[0])},{_fmt(c[1])}]" if c else ""
        cov = f"({vp[t]}/{ve[t]} variants)" if t else ""
        print(f"  {name:20s} {_fmt(p[k])}% {cs} {cov}")
    if per_variant:
        for v in sorted(res["per_variant"], key=lambda v: (v["tier"], v["win_rate"])):
            print(f"    T{v['tier']} {v['name']:24s} {_fmt(v['win_rate'])}% [{_fmt(v['ci_lo'])},{_fmt(v['ci_hi'])}] "
                  f"n={v['n']:5d} turns(win)={v['avg_turns_win']:.1f}")


def _parse_seeds(a) -> Optional[Set[int]]:
    if a.seeds:
        out: Set[int] = set()
        for part in a.seeds.split(","):
            lo, _, hi = part.partition("-")
            out.update(range(int(lo), int(hi or lo) + 1))
        return out
    if a.seed_start is not None and a.n is not None:
        return set(range(a.seed_start, a.seed_start + a.n))
    return None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--team", action="append", default=[], help="team json path")
    ap.add_argument("--hash", action="append", default=[], help="team hash")
    ap.add_argument("--seeds", default=None, help="e.g. 50000-50999 or 1-5,10-20")
    ap.add_argument("--seed-start", type=int, default=None)
    ap.add_argument("--n", type=int, default=None)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--per-variant", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--glob", default="*.jsonl", help="results files to read, e.g. 'D_*.jsonl'")
    ap.add_argument("--v1", action="store_true", help="use the legacy v1 team hash (rows not yet migrated)")
    a = ap.parse_args()
    seeds = _parse_seeds(a)
    from tools import common as _c
    _h = _c.team_hash_v1 if a.v1 else _c.team_hash  # always the current hash fn, never cached values
    targets = [(t, _h(REPO / t if not Path(t).is_absolute() else t)) for t in a.team] + [(h, h) for h in a.hash]
    for label, th in targets:
        res = compute_objective(th, seeds, n_boot=a.boot, results_glob=a.glob)
        if a.json:
            print(json.dumps({"label": label, **res}, default=str))
        else:
            print_report(res, label, a.per_variant)
