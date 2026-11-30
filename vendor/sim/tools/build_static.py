"""Static Site Generator for CynthiaXCustodia GitHub Pages deployment.

Generates:
1. ui/static/data/pokedex.json (all 443 eligible Gen 4 Pokemon with stats & costs)
2. ui/static/data/moves_by_species.json (all supported Gen 4 moves per eligible Pokemon)
3. ui/static/sprites/ (flattened front and back sprites with HGSS/DP fallback)
4. ui/static/engine_bundle.json (pure Python engine & CSV data for in-browser Pyodide WebAssembly execution)
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))
STATIC_DIR = ROOT_DIR / "ui" / "static"
DATA_DIR = STATIC_DIR / "data"
SPRITES_DIR = STATIC_DIR / "sprites"
BACK_SPRITES_DIR = SPRITES_DIR / "back"

SPRITE_DIRS = [
    ROOT_DIR / "pokemon" / "main-sprites" / "platinum",
    ROOT_DIR / "pokemon" / "main-sprites" / "heartgold-soulsilver",
    ROOT_DIR / "pokemon" / "main-sprites" / "diamond-pearl",
]


def build_data() -> None:
    from engine.data import load_all
    from ui.server import _ELIGIBLE_POKEMON, get_power_display

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Pokedex JSON
    pokedex_path = DATA_DIR / "pokedex.json"
    with open(pokedex_path, "w", encoding="utf-8") as f:
        json.dump(_ELIGIBLE_POKEMON, f, separators=(",", ":"))
    print(f"[OK] Exported pokedex.json ({len(_ELIGIBLE_POKEMON)} Pokemon, {pokedex_path.stat().st_size // 1024} KB)")

    # 2. Moves by Species JSON
    data = load_all()
    moves_by_species: dict[str, list[dict[str, Any]]] = {}
    for pkmn in _ELIGIBLE_POKEMON:
        ident = pkmn["identifier"]
        learnable = data.learnsets.get(ident, set())
        supported: list[dict[str, Any]] = []
        for m_ident in sorted(learnable):
            m = data.moves.get(m_ident)
            if not m or not data.is_move_supported(m.identifier):
                continue
            supported.append({
                "identifier": m.identifier,
                "name": m.name,
                "type": m.type,
                "category": m.category,
                "power": get_power_display(m),
                "accuracy": m.accuracy,
                "pp": m.pp,
                "priority": m.priority,
            })
        moves_by_species[ident] = supported

    moves_path = DATA_DIR / "moves_by_species.json"
    with open(moves_path, "w", encoding="utf-8") as f:
        json.dump(moves_by_species, f, separators=(",", ":"))
    print(f"[OK] Exported moves_by_species.json ({len(moves_by_species)} species, {moves_path.stat().st_size // 1024} KB)")


def copy_sprites() -> None:
    SPRITES_DIR.mkdir(parents=True, exist_ok=True)
    BACK_SPRITES_DIR.mkdir(parents=True, exist_ok=True)

    # Front sprites (1 to 493)
    copied_front = 0
    copied_back = 0

    for mon_id in range(1, 494):
        # Front
        dest_front = SPRITES_DIR / f"{mon_id}.png"
        if not dest_front.exists():
            for base_dir in SPRITE_DIRS:
                candidate = base_dir / f"{mon_id}.png"
                if candidate.is_file():
                    shutil.copy2(candidate, dest_front)
                    copied_front += 1
                    break

        # Back
        dest_back = BACK_SPRITES_DIR / f"{mon_id}.png"
        if not dest_back.exists():
            for base_dir in SPRITE_DIRS:
                candidate = base_dir / "back" / f"{mon_id}.png"
                if candidate.is_file():
                    shutil.copy2(candidate, dest_back)
                    copied_back += 1
                    break

    # Placeholder 0.png
    placeholder = SPRITES_DIR / "0.png"
    if not placeholder.exists():
        src_zero = ROOT_DIR / "pokemon" / "main-sprites" / "platinum" / "0.png"
        if src_zero.is_file():
            shutil.copy2(src_zero, placeholder)
        elif (SPRITES_DIR / "1.png").is_file():
            shutil.copy2(SPRITES_DIR / "1.png", placeholder)

    print(f"[OK] Flattened sprites: {copied_front} front, {copied_back} back in ui/static/sprites/")


def build_engine_bundle() -> None:
    """Package engine Python files, config, variants, and data CSVs into bundle for Pyodide."""
    bundle: dict[str, str] = {}

    # Engine source files
    engine_dir = ROOT_DIR / "engine"
    for py_file in engine_dir.glob("*.py"):
        bundle[f"engine/{py_file.name}"] = py_file.read_text(encoding="utf-8")

    # Configs
    bundle["config/mechanics.json"] = (ROOT_DIR / "config" / "mechanics.json").read_text(encoding="utf-8")
    bundle["config/unsupported_moves.json"] = (ROOT_DIR / "config" / "unsupported_moves.json").read_text(encoding="utf-8")

    # Variants
    variants_dir = ROOT_DIR / "variants"
    for var_file in variants_dir.glob("*.json"):
        bundle[f"variants/{var_file.name}"] = var_file.read_text(encoding="utf-8")

    # Cynthia data CSVs
    cynthia_data_dir = ROOT_DIR / "cynthia_data"
    for csv_file in cynthia_data_dir.glob("*.csv"):
        bundle[f"cynthia_data/{csv_file.name}"] = csv_file.read_text(encoding="utf-8")

    bundle_path = STATIC_DIR / "engine_bundle.json"
    with open(bundle_path, "w", encoding="utf-8") as f:
        json.dump(bundle, f)
    print(f"[OK] Exported engine_bundle.json ({bundle_path.stat().st_size // 1024} KB)")


def main() -> None:
    print("Building CynthiaXCustodia static distribution assets...")
    build_data()
    copy_sprites()
    build_engine_bundle()
    print("Done!")


if __name__ == "__main__":
    main()
