"""Configuration loader for Cynthia's Gauntlet practice simulator.

Loads and validates mechanics constants from config/mechanics.json.
Guarantees fail-fast behavior if any required mechanics constant is missing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


REQUIRED_KEYS = [
    "level",
    "iv",
    "ev",
    "turn_limit",
    "budget_cap",
    "moves_per_pokemon",
    "team_size",
    "crit_multiplier",
    "crit_stage_probabilities",
    "damage_roll_min",
    "damage_roll_max",
    "stab_multiplier",
    "burn_damage_fraction",
    "burn_physical_attack_multiplier",
    "poison_damage_fraction",
    "toxic_damage_base_fraction",
    "paralysis_speed_multiplier",
    "paralysis_fully_paralyzed_chance",
    "freeze_thaw_chance",
    "confusion_min_turns",
    "confusion_max_turns",
    "confusion_self_hit_chance",
    "confusion_self_hit_power",
    "sleep_min_turns",
    "sleep_max_turns",
    "struggle_power",
    "struggle_recoil_fraction",
    "ohko_accuracy",
]


@dataclass(frozen=True)
class MechanicsConfig:
    level: int
    iv: int
    ev: int
    turn_limit: int
    budget_cap: int
    moves_per_pokemon: int
    team_size: int
    crit_multiplier: float
    crit_stage_probabilities: List[float]
    damage_roll_min: int
    damage_roll_max: int
    stab_multiplier: float
    burn_damage_fraction: float
    burn_physical_attack_multiplier: float
    poison_damage_fraction: float
    toxic_damage_base_fraction: float
    paralysis_speed_multiplier: float
    paralysis_fully_paralyzed_chance: int
    freeze_thaw_chance: int
    confusion_min_turns: int
    confusion_max_turns: int
    confusion_self_hit_chance: int
    confusion_self_hit_power: int
    sleep_min_turns: int
    sleep_max_turns: int
    struggle_power: int
    struggle_recoil_fraction: float
    ohko_accuracy: int


_CONFIG_PATH: Optional[Path] = None
_CACHED_CONFIG: Optional[MechanicsConfig] = None


def set_mechanics_path(path: Optional[Path | str] = None) -> None:
    """Set the active mechanics.json path and reset cached config.
    Passing None resets back to the default config/mechanics.json path."""
    global _CONFIG_PATH, _CACHED_CONFIG
    _CONFIG_PATH = Path(path) if path is not None else None
    _CACHED_CONFIG = None


def reset_mechanics() -> None:
    """Reset cached mechanics configuration."""
    global _CONFIG_PATH, _CACHED_CONFIG
    _CONFIG_PATH = None
    _CACHED_CONFIG = None


def load_mechanics_config(config_path: Optional[Path | str] = None) -> MechanicsConfig:
    """Load config/mechanics.json once, raising a clear KeyError if any key is missing."""
    global _CACHED_CONFIG
    if _CACHED_CONFIG is not None and config_path is None and _CONFIG_PATH is None:
        return _CACHED_CONFIG

    if config_path is None:
        if _CONFIG_PATH is not None:
            config_path = _CONFIG_PATH
        else:
            # Default to repo root / config / mechanics.json
            config_path = Path(__file__).resolve().parent.parent / "config" / "mechanics.json"
    else:
        config_path = Path(config_path)

    if not config_path.is_file():
        raise FileNotFoundError(f"Mechanics config file not found: {config_path}")

    with open(config_path, mode="r", encoding="utf-8") as f:
        data = json.load(f)

    # Validate all required keys
    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        raise KeyError(
            f"Missing required mechanics configuration key(s) in {config_path}: {', '.join(missing)}"
        )

    cfg = MechanicsConfig(
        level=int(data["level"]),
        iv=int(data["iv"]),
        ev=int(data["ev"]),
        turn_limit=int(data["turn_limit"]),
        budget_cap=int(data["budget_cap"]),
        moves_per_pokemon=int(data["moves_per_pokemon"]),
        team_size=int(data["team_size"]),
        crit_multiplier=float(data["crit_multiplier"]),
        crit_stage_probabilities=[float(p) for p in data["crit_stage_probabilities"]],
        damage_roll_min=int(data["damage_roll_min"]),
        damage_roll_max=int(data["damage_roll_max"]),
        stab_multiplier=float(data["stab_multiplier"]),
        burn_damage_fraction=float(data["burn_damage_fraction"]),
        burn_physical_attack_multiplier=float(data["burn_physical_attack_multiplier"]),
        poison_damage_fraction=float(data["poison_damage_fraction"]),
        toxic_damage_base_fraction=float(data["toxic_damage_base_fraction"]),
        paralysis_speed_multiplier=float(data["paralysis_speed_multiplier"]),
        paralysis_fully_paralyzed_chance=int(data["paralysis_fully_paralyzed_chance"]),
        freeze_thaw_chance=int(data["freeze_thaw_chance"]),
        confusion_min_turns=int(data["confusion_min_turns"]),
        confusion_max_turns=int(data["confusion_max_turns"]),
        confusion_self_hit_chance=int(data["confusion_self_hit_chance"]),
        confusion_self_hit_power=int(data["confusion_self_hit_power"]),
        sleep_min_turns=int(data["sleep_min_turns"]),
        sleep_max_turns=int(data["sleep_max_turns"]),
        struggle_power=int(data["struggle_power"]),
        struggle_recoil_fraction=float(data["struggle_recoil_fraction"]),
        ohko_accuracy=int(data["ohko_accuracy"]),
    )

    default_path = Path(__file__).resolve().parent.parent / "config" / "mechanics.json"
    if config_path == default_path or config_path == _CONFIG_PATH:
        _CACHED_CONFIG = cfg
    return cfg


def get_mechanics(config_path: Optional[Path | str] = None, reload: bool = False) -> MechanicsConfig:
    """Helper to retrieve the cached MechanicsConfig."""
    global _CACHED_CONFIG
    if reload or _CACHED_CONFIG is None or config_path is not None:
        _CACHED_CONFIG = load_mechanics_config(config_path)
    return _CACHED_CONFIG
