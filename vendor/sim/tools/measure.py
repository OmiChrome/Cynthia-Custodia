"""Benchmark Cynthia variants against two teams across 200 seeds (0..199)."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.runner import evaluate

TEAM_1_PATH = ROOT / "examples" / "team_example.json"
with open(TEAM_1_PATH, "r", encoding="utf-8") as f:
    team_1 = json.load(f)

# Fallback team from runner.py specification
TEAM_2 = [
    {"species": "snorlax", "moves": ["body-slam", "earthquake", "crunch", "fire-punch"]},
    {"species": "starmie", "moves": ["surf", "ice-beam", "thunderbolt", "psychic"]},
    {"species": "gengar", "moves": ["shadow-ball", "focus-blast", "thunderbolt", "energy-ball"]},
    {"species": "weavile", "moves": ["night-slash", "ice-punch", "brick-break", "aerial-ace"]},
    {"species": "swinub", "moves": ["ice-shard", "earthquake", "ice-beam", "take-down"]},
    {"species": "pichu", "moves": ["thunderbolt", "iron-tail", "shock-wave", "charge-beam"]},
]

TEAMS = [
    ("team_example.json", team_1),
    ("fallback_team", TEAM_2),
]

VARIANTS = ["public", "aggressive", "patient"]


def main():
    results = []
    for team_name, team_data in TEAMS:
        for variant in VARIANTS:
            res = evaluate(team_data, variant=variant, total_seeds=200)
            win_rate = res["win_rate"]
            avg_turns = res["avg_turns_in_wins"]
            results.append({
                "team": team_name,
                "variant": variant,
                "win_rate": f"{win_rate:.1f}%",
                "avg_turns_in_wins": f"{avg_turns:.2f}",
            })

    header = f"{'team':<20} | {'variant':<12} | {'win_rate':<10} | {'avg_turns_in_wins':<18}"
    sep = "-" * len(header)
    print(header)
    print(sep)
    for r in results:
        print(f"{r['team']:<20} | {r['variant']:<12} | {r['win_rate']:<10} | {r['avg_turns_in_wins']:<18}")


if __name__ == "__main__":
    main()
