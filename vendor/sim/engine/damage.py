"""Damage calculation for Cynthia's Gauntlet practice simulator.

Implements the Generation 4 damage formula strictly in the order given in
spec §5, applying floor() at every step:
  1. base = floor(floor(floor(2*L/5 + 2) * Power * A / D) / 50)
  2. apply burn (x0.5 if attacker burned and move physical)
  3. base = base + 2
  4. critical hit x2
  5. random factor (roll 85..100) / 100
  6. STAB x1.5
  7. type effectiveness (product across both defender types; 0 = immune)

Also implements fixed-damage moves (sonic-boom, dragon-rage, seismic-toss,
night-shade) and OHKO moves (guillotine, horn-drill, fissure, sheer-cold).
"""

from __future__ import annotations

import math
from typing import Dict, Optional, Tuple, TYPE_CHECKING

from engine.config import MechanicsConfig, get_mechanics
from engine.stats import STAT_TO_STAGE, calc_stats, stage_multiplier

if TYPE_CHECKING:
    from engine.data import Move, Pokemon, TypeChart
    from engine.rng import BattleRNG


FIXED_DAMAGE_MOVES: Dict[str, int] = {
    "sonic-boom": 20,
    "dragon-rage": 40,
}

LEVEL_BASED_DAMAGE_MOVES = {
    "seismic-toss",
    "night-shade",
}

OHKO_MOVES = {
    "guillotine",
    "horn-drill",
    "fissure",
    "sheer-cold",
}


def is_fixed_damage_move(move: Move | str) -> bool:
    ident = move.identifier if hasattr(move, "identifier") else move
    return ident in FIXED_DAMAGE_MOVES or ident in LEVEL_BASED_DAMAGE_MOVES


def is_ohko_move(move: Move | str) -> bool:
    ident = move.identifier if hasattr(move, "identifier") else move
    return ident in OHKO_MOVES


def calculate_damage(
    attacker: Pokemon,
    defender: Pokemon,
    move: Move,
    type_chart: TypeChart,
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_burned: bool = False,
    is_crit: bool = False,
    roll: int = 100,
    level: int = 50,
    config: Optional[MechanicsConfig] = None,
) -> int:
    """Calculate damage dealt by attacker to defender using move.
    
    Deterministic function with explicit `is_crit` and `roll` parameters.
    Applies integer/floor arithmetic at every step per spec §5.
    """
    if config is None:
        config = get_mechanics()

    # Status category moves deal 0 direct damage
    if move.category == "status":
        return 0

    # Type effectiveness check (0 = immune)
    eff = type_chart.type_effectiveness(move.type, defender.types)
    if eff <= 0.0:
        return 0

    move_id = move.identifier.strip().lower()

    # Fixed damage moves
    if move_id in FIXED_DAMAGE_MOVES:
        return FIXED_DAMAGE_MOVES[move_id]

    # Level-based fixed damage moves (Seismic Toss, Night Shade)
    if move_id in LEVEL_BASED_DAMAGE_MOVES:
        return level

    # OHKO moves: deal target's max HP (at equal level)
    if move_id in OHKO_MOVES:
        def_stats = calc_stats(defender, level=level, iv=config.iv, ev=config.ev)
        return def_stats["hp"]

    # If power is missing or 0
    power = move.power or 0
    if power <= 0:
        return 0

    # Calculate stats
    atk_stats = calc_stats(attacker, level=level, iv=config.iv, ev=config.ev)
    def_stats = calc_stats(defender, level=level, iv=config.iv, ev=config.ev)

    is_physical = (move.category == "physical")

    # Determine Attack and Defense stats and stages via STAT_TO_STAGE mapping
    if is_physical:
        stat_a = atk_stats["atk"]
        stage_a = (attacker_stages or {}).get(STAT_TO_STAGE["atk"], (attacker_stages or {}).get("atk", 0))
        stat_d = def_stats["def"]
        stage_d = (defender_stages or {}).get(STAT_TO_STAGE["def"], (defender_stages or {}).get("def", 0))
    else:  # special
        stat_a = atk_stats["spa"]
        stage_a = (attacker_stages or {}).get(STAT_TO_STAGE["spa"], (attacker_stages or {}).get("spa", 0))
        stat_d = def_stats["spd"]
        stage_d = (defender_stages or {}).get(STAT_TO_STAGE["spd"], (defender_stages or {}).get("spd", 0))

    # Critical hit stage-ignoring rule:
    # A critical hit ignores attacker's negative stat stages and defender's positive stat stages.
    if is_crit:
        if stage_a < 0:
            stage_a = 0
        if stage_d > 0:
            stage_d = 0

    a = math.floor(stat_a * stage_multiplier(stage_a))
    d = math.floor(stat_d * stage_multiplier(stage_d))
    d = max(1, d)

    # 1. Base damage: floor(floor(floor(2*L/5 + 2) * Power * A / D) / 50)
    level_term = math.floor(2 * level / 5 + 2)
    step1 = math.floor(math.floor(level_term * power * a / d) / 50)

    # 2. Burn: x0.5 if attacker burned and move physical
    if attacker_burned and is_physical:
        step2 = math.floor(step1 * config.burn_physical_attack_multiplier)
    else:
        step2 = step1

    # 3. +2 flat bonus
    step3 = step2 + 2

    # 4. Critical hit: x2
    if is_crit:
        step4 = math.floor(step3 * config.crit_multiplier)
    else:
        step4 = step3

    # 5. Random roll factor: integer 85..100 / 100
    step5 = math.floor(step4 * roll / 100)

    # 6. STAB: x1.5 if move type matches attacker's types
    if move.type in attacker.types:
        step6 = math.floor(step5 * config.stab_multiplier)
    else:
        step6 = step5

    # 7. Type effectiveness
    step7 = math.floor(step6 * eff)

    return step7


def calculate_damage_with_rng(
    attacker: Pokemon,
    defender: Pokemon,
    move: Move,
    type_chart: TypeChart,
    rng: BattleRNG,
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_burned: bool = False,
    attacker_crit_stage: int = 0,
    level: int = 50,
    config: Optional[MechanicsConfig] = None,
) -> Tuple[int, bool]:
    """Calculate damage by drawing random roll and critical hit from BattleRNG.
    
    Returns:
      (damage, is_crit)
    """
    if config is None:
        config = get_mechanics()

    # Determine crit
    total_crit_stage = max(0, move.crit_rate + attacker_crit_stage)
    idx = min(len(config.crit_stage_probabilities) - 1, total_crit_stage)
    crit_prob = config.crit_stage_probabilities[idx]
    is_crit = rng.random() < crit_prob

    # Draw damage roll
    roll = rng.randint(config.damage_roll_min, config.damage_roll_max)

    damage = calculate_damage(
        attacker=attacker,
        defender=defender,
        move=move,
        type_chart=type_chart,
        attacker_stages=attacker_stages,
        defender_stages=defender_stages,
        attacker_burned=attacker_burned,
        is_crit=is_crit,
        roll=roll,
        level=level,
        config=config,
    )
    return damage, is_crit
