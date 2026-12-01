"""Engine package for Cynthia's Gauntlet practice simulator."""

from engine.data import (
    GameData,
    Move,
    Pokemon,
    StatChange,
    TypeChart,
    is_move_supported,
    load_all,
    supported_moves,
    type_effectiveness,
    load_unsupported_moves,
    get_unsupported_moves,
    SPECIAL_HANDLING_WHITELIST,
    SUPPORTED_EFFECT_CATEGORIES,
)
from engine.validator import validate_team
from engine.config import MechanicsConfig, get_mechanics, load_mechanics_config
from engine.rng import BattleRNG
from engine.stats import calc_stats, stage_multiplier, accuracy_stage_multiplier
from engine.damage import (
    calculate_damage,
    calculate_damage_with_rng,
    is_fixed_damage_move,
    is_ohko_move,
)
from engine.battle import Battle, BattlePokemon, BattleMove
from engine.policy import check_policy_file, load_policy_callable, load_policy_from_source, scan_policy_source

__all__ = [
    "GameData",
    "Pokemon",
    "Move",
    "StatChange",
    "TypeChart",
    "load_all",
    "type_effectiveness",
    "is_move_supported",
    "supported_moves",
    "load_unsupported_moves",
    "get_unsupported_moves",
    "SPECIAL_HANDLING_WHITELIST",
    "SUPPORTED_EFFECT_CATEGORIES",
    "validate_team",
    "MechanicsConfig",
    "get_mechanics",
    "load_mechanics_config",
    "BattleRNG",
    "calc_stats",
    "stage_multiplier",
    "accuracy_stage_multiplier",
    "calculate_damage",
    "calculate_damage_with_rng",
    "is_fixed_damage_move",
    "is_ohko_move",
    "Battle",
    "BattlePokemon",
    "BattleMove",
    "check_policy_file",
    "load_policy_callable",
    "load_policy_from_source",
    "scan_policy_source",
]
