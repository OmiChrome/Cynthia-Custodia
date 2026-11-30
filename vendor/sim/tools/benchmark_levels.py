"""Benchmark suite for Cynthia AI levels and personality variants.

Evaluates teams across 200+ seeds, measuring:
- Win rate distribution (mean, min, median, p95, max)
- Average turns in won battles
- % of battles hitting 200 turns (stall rate)
- Average time per battle (ms)
- Test-retest correlation (Pearson r across different seed sets)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import random
import sys
import time
from typing import Any, Dict, List, Optional, Tuple

# Ensure repository root is in sys.path
ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from engine.config import get_mechanics
from engine.data import load_all, is_move_supported, GameData
from engine.runner import evaluate, run_battle
from engine.validator import validate_team

SAMPLE_TEAM = [
    {"species": "lucario", "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "brick-break"]},
    {"species": "medicham", "moves": ["brick-break", "drain-punch", "strength", "swift"]},
    {"species": "quagsire", "moves": ["earthquake", "surf", "aqua-tail", "stone-edge"]},
    {"species": "bibarel", "moves": ["surf", "strength", "aqua-tail", "pluck"]},
    {"species": "staraptor", "moves": ["aerial-ace", "wing-attack", "pluck", "u-turn"]},
    {"species": "pikachu", "moves": ["quick-attack", "shock-wave", "brick-break", "slam"]},
]

TOP_TEAM = [
    {"species": "weavile", "moves": ["ice-punch", "night-slash", "brick-break", "aerial-ace"]},
    {"species": "gastrodon", "moves": ["earthquake", "surf", "ice-beam", "sludge-bomb"]},
    {"species": "gengar", "moves": ["shadow-ball", "thunderbolt", "energy-ball", "focus-blast"]},
    {"species": "gyarados", "moves": ["waterfall", "ice-fang", "earthquake", "bite"]},
    {"species": "swinub", "moves": ["ice-shard", "earthquake", "ice-beam", "take-down"]},
    {"species": "zubat", "moves": ["air-cutter", "bite", "wing-attack", "sludge-bomb"]},
]


def generate_random_legal_teams(count: int, seed: int = 42, data: Optional[GameData] = None) -> List[Tuple[str, List[Dict[str, Any]]]]:
    """Sample N legal teams uniformly using the budget cap and cost table."""
    if data is None:
        data = load_all()
    mech = get_mechanics()
    cap = mech.budget_cap

    eligible: List[Tuple[str, int, List[str]]] = []
    for s, pkmn in data.pokemon.items():
        if not pkmn.is_default_form or pkmn.is_legendary or pkmn.is_mythical:
            continue
        if s not in data.costs:
            continue
        supported_moves = [m for m in data.learnsets.get(s, set()) if is_move_supported(data.moves.get(m))]
        if len(supported_moves) >= 4:
            eligible.append((s, data.costs[s], sorted(supported_moves)))

    rng = random.Random(seed)
    teams: List[Tuple[str, List[Dict[str, Any]]]] = []

    attempts = 0
    while len(teams) < count and attempts < 20000:
        attempts += 1
        samp = rng.sample(eligible, 6)
        if sum(x[1] for x in samp) <= cap:
            candidate_team = [{"species": x[0], "moves": rng.sample(x[2], 4)} for x in samp]
            is_valid, _ = validate_team(candidate_team, data, budget_cap=cap)
            if is_valid:
                team_name = f"RandomTeam-{len(teams) + 1} (" + ", ".join(x[0].capitalize() for x in samp[:3]) + "...)"
                teams.append((team_name, candidate_team))

    return teams


def pearson_correlation(x: List[float], y: List[float]) -> float:
    """Compute Pearson correlation coefficient r between two vectors."""
    n = len(x)
    if n != len(y) or n < 2:
        return 0.0

    mean_x = sum(x) / n
    mean_y = sum(y) / n

    num = sum((x[i] - mean_x) * (y[i] - mean_y) for i in range(n))
    den_x = math.sqrt(sum((x[i] - mean_x) ** 2 for i in range(n)))
    den_y = math.sqrt(sum((y[i] - mean_y) ** 2 for i in range(n)))

    den = den_x * den_y
    if den == 0:
        return 0.0
    return num / den


def percentile(data: List[float], p: float) -> float:
    """Calculate percentile p (0-100) from list of floats."""
    if not data:
        return 0.0
    s = sorted(data)
    idx = (len(s) - 1) * (p / 100.0)
    low = int(math.floor(idx))
    high = int(math.ceil(idx))
    weight = idx - low
    return s[low] * (1.0 - weight) + s[high] * weight


def run_benchmark(variant: str = "public", seed_count: int = 200, random_team_count: int = 4) -> Dict[str, Any]:
    """Execute standard benchmark across the test teams and seed sets."""
    data = load_all()
    random_teams = generate_random_legal_teams(random_team_count, seed=1001, data=data)
    all_teams = [
        ("Official Sample Team", SAMPLE_TEAM),
        ("Top Competitive Team", TOP_TEAM),
    ] + random_teams

    seeds_run1 = list(range(seed_count))
    seeds_run2 = list(range(seed_count, seed_count * 2))

    run1_win_rates: List[float] = []
    run2_win_rates: List[float] = []
    all_turns_in_wins: List[float] = []
    stall_battles_total = 0
    total_battles_run = 0
    total_time_seconds = 0.0

    team_reports: List[Dict[str, Any]] = []

    for name, team in all_teams:
        t0 = time.perf_counter()
        res1 = evaluate(team, seeds=seeds_run1, variant=variant)
        elapsed1 = time.perf_counter() - t0

        res2 = evaluate(team, seeds=seeds_run2, variant=variant)

        wr1 = res1["win_rate"]
        wr2 = res2["win_rate"]
        run1_win_rates.append(wr1)
        run2_win_rates.append(wr2)

        if res1["avg_turns_in_wins"] is not None:
            all_turns_in_wins.append(res1["avg_turns_in_wins"])

        total_battles_run += len(seeds_run1)
        total_time_seconds += elapsed1

        # Check turn limit reaches (200 turns)
        stalls = sum(1 for d in res1.get("per_seed", []) if d.get("turns", 0) >= 200)
        stall_battles_total += stalls

        team_reports.append({
            "name": name,
            "win_rate_run1": wr1,
            "win_rate_run2": wr2,
            "avg_turns": res1.get("avg_turns_in_wins"),
            "stalls": stalls,
        })

    corr = pearson_correlation(run1_win_rates, run2_win_rates)
    mean_wr = sum(run1_win_rates) / len(run1_win_rates)
    min_wr = min(run1_win_rates)
    med_wr = percentile(run1_win_rates, 50.0)
    p95_wr = percentile(run1_win_rates, 95.0)
    max_wr = max(run1_win_rates)
    avg_turns = sum(all_turns_in_wins) / len(all_turns_in_wins) if all_turns_in_wins else 0.0
    stall_pct = (stall_battles_total / total_battles_run) * 100.0 if total_battles_run > 0 else 0.0
    ms_per_battle = (total_time_seconds / total_battles_run) * 1000.0 if total_battles_run > 0 else 0.0

    report = {
        "variant": variant,
        "team_count": len(all_teams),
        "seeds_per_run": seed_count,
        "mean_win_rate": round(mean_wr, 1),
        "spread": {
            "min": round(min_wr, 1),
            "median": round(med_wr, 1),
            "p95": round(p95_wr, 1),
            "max": round(max_wr, 1),
        },
        "avg_turns_in_wins": round(avg_turns, 1),
        "stall_percentage_200_turns": round(stall_pct, 2),
        "ms_per_battle": round(ms_per_battle, 2),
        "test_retest_correlation": round(corr, 3),
        "teams": team_reports,
    }
    return report


def print_benchmark_table(report: Dict[str, Any]) -> None:
    """Print markdown formatted benchmark table."""
    print(f"\n### Benchmark Results: Variant '{report['variant']}' ({report['seeds_per_run']} seeds/team)")
    print(f"| Metric | Value |")
    print(f"| :--- | :--- |")
    print(f"| **Mean Win Rate** | {report['mean_win_rate']}% |")
    print(f"| **Win Rate Spread (min / med / p95 / max)** | {report['spread']['min']}% / {report['spread']['median']}% / {report['spread']['p95']}% / {report['spread']['max']}% |")
    print(f"| **Average Turns in Wins** | {report['avg_turns_in_wins']} |")
    print(f"| **Battles Hitting 200 Turns** | {report['stall_percentage_200_turns']}% |")
    print(f"| **Time per Battle** | {report['ms_per_battle']} ms |")
    print(f"| **Test-Retest Correlation (Pearson r)** | {report['test_retest_correlation']} |")
    print("\n#### Team Breakdown:")
    print(f"| Team | Run 1 (0..{report['seeds_per_run']-1}) | Run 2 ({report['seeds_per_run']}..{report['seeds_per_run']*2-1}) | Avg Turns | Stalls |")
    print(f"| :--- | :--- | :--- | :--- | :--- |")
    for t in report["teams"]:
        print(f"| {t['name']} | {t['win_rate_run1']}% | {t['win_rate_run2']}% | {t['avg_turns']} | {t['stalls']} |")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Run benchmark suite for Cynthia AI variants.")
    parser.add_argument("--variant", default="public", help="Variant name to evaluate (default: public)")
    parser.add_argument("--all", action="store_true", help="Run benchmark across all 5 standard variants")
    parser.add_argument("--seeds", type=int, default=200, help="Number of seeds per team run (default: 200)")
    args = parser.parse_args()

    if args.all:
        for var in ["public", "offensive", "defensive", "status", "speed"]:
            rep = run_benchmark(variant=var, seed_count=args.seeds, random_team_count=4)
            print_benchmark_table(rep)
    else:
        rep = run_benchmark(variant=args.variant, seed_count=args.seeds, random_team_count=4)
        print_benchmark_table(rep)
