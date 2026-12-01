"""Validation tool for Cynthia variant configurations.

Checks:
  1. team has exactly 6 pokemon
  2. all 6 have different species
  3. each species exists in data.pokemon
  4. each pokemon has exactly 4 moves
  5. each move is in that species' learnset
  6. each move is supported (data.is_move_supported)

Prints 'OK' or a list of problems. Exit code 0 on success, 1 on fail.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Add repo root to sys.path so engine can be imported
repo_root = Path(__file__).resolve().parent.parent
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from engine.data import load_all


def check_variant(json_path: str | Path) -> list[str]:
    path = Path(json_path)
    if not path.is_file():
        return [f"File not found: {json_path}"]

    try:
        with open(path, "r", encoding="utf-8") as f:
            data_json = json.load(f)
    except Exception as e:
        return [f"Failed to parse JSON in {json_path}: {e}"]

    team = data_json.get("team")
    if not isinstance(team, list):
        return [f"Variant '{json_path}' missing 'team' list"]

    # Load engine data
    data_dir = repo_root / "cynthia_data"
    data = load_all(data_dir if data_dir.is_dir() else "cynthia_data")

    problems: list[str] = []

    # 1. team has exactly 6 pokemon
    if len(team) != 6:
        problems.append(f"Team must have exactly 6 pokemon, found {len(team)}")

    # 2. all 6 have different species
    species_seen = set()
    for i, p in enumerate(team):
        if not isinstance(p, dict):
            problems.append(f"Pokemon #{i+1} is not an object")
            continue
        sp = p.get("species")
        if not sp or not isinstance(sp, str):
            problems.append(f"Pokemon #{i+1} missing valid 'species'")
            continue
        sp_clean = sp.strip().lower()
        if sp_clean in species_seen:
            problems.append(f"Duplicate species: {sp_clean}")
        species_seen.add(sp_clean)

        # 3. each species exists in data.pokemon
        if sp_clean not in data.pokemon:
            problems.append(f"Species '{sp_clean}' does not exist in data.pokemon")
            continue

        # 4. each pokemon has exactly 4 moves
        moves = p.get("moves")
        if not isinstance(moves, list) or len(moves) != 4:
            count = len(moves) if isinstance(moves, list) else 0
            problems.append(f"Pokemon '{sp_clean}' must have exactly 4 moves, found {count}")
            continue

        learnset = data.learnsets.get(sp_clean, set())
        for m in moves:
            if not isinstance(m, str):
                problems.append(f"Pokemon '{sp_clean}' has invalid move entry: {m}")
                continue
            m_clean = m.strip().lower()
            # 5. each move is in that species' learnset
            if m_clean not in learnset:
                problems.append(f"Move '{m_clean}' is not in {sp_clean}'s learnset")

            # 6. each move is supported (data.is_move_supported)
            if not data.is_move_supported(m_clean):
                problems.append(f"Move '{m_clean}' is not supported")

    return problems


def main() -> None:
    if len(sys.argv) < 2:
        print("Usage: python tools/check_variant.py <variant_json_path>")
        sys.exit(1)

    problems = check_variant(sys.argv[1])
    if problems:
        for p in problems:
            print(p)
        sys.exit(1)
    else:
        print("OK")
        sys.exit(0)


if __name__ == "__main__":
    main()
