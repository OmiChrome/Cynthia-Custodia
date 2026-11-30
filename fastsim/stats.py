"""Stat calculation and stage multiplier functions for Cynthia's Gauntlet.

Implements Generation 4 stat formulas at Level 50, IV 31, EV 0, neutral nature,
and stage multipliers (-6..+6).
"""

from __future__ import annotations

from typing import Dict, TYPE_CHECKING

from fastsim.keys import pkey

if TYPE_CHECKING:
    from fastsim.data import Pokemon


# Mapping between stats dict keys (atk, def, spa, spd, spe)
# and stat_stages dict keys (attack, defense, sp_atk, sp_def, speed).
# Matches moves.csv stat_changes naming scheme for stages.
STAT_TO_STAGE: Dict[str, str] = {
    "atk": "attack",
    "def": "defense",
    "spa": "sp_atk",
    "spd": "sp_def",
    "spe": "speed",
}

STAGE_TO_STAT: Dict[str, str] = {
    "attack": "atk",
    "defense": "def",
    "sp_atk": "spa",
    "sp_def": "spd",
    "speed": "spe",
}

STAT_STAGE_MAP: Dict[str, str] = STAT_TO_STAGE


def calc_stats(
    pokemon: Pokemon,
    level: int = 50,
    iv: int = 31,
    ev: int = 0,
) -> Dict[str, int]:
    """Calculate battle stats for a Pokémon using Gen 4 formulas.
    
    Level 50, IV 31, EV 0, neutral nature.
    Formulas from spec §5:
      HP = floor((2*B + IV + floor(EV/4)) * Level / 100) + Level + 10
      Other = floor((2*B + IV + floor(EV/4)) * Level / 100) + 5
    With integer floor division:
      HP = ((2*B + 31) * 50) // 100 + 50 + 10
      Other = ((2*B + 31) * 50) // 100 + 5
    
    Returns:
      dict with keys: 'hp', 'atk', 'def', 'spa', 'spd', 'spe'
    """
    key = (pkey(pokemon), level, iv, ev)
    cached = _STATS_MEMO.get(key)
    if cached is not None:
        return dict(cached)  # fresh dict, exactly like the original
    res = _calc_stats_uncached(pokemon, level, iv, ev)
    _STATS_MEMO[key] = dict(res)
    return res


_STATS_MEMO: Dict[tuple, Dict[str, int]] = {}


def calc_stats_ro(pokemon: Pokemon, level: int = 50, iv: int = 31, ev: int = 0) -> Dict[str, int]:
    """fastsim: calc_stats returning the shared cached dict. Callers MUST NOT mutate it."""
    key = (pkey(pokemon), level, iv, ev)
    cached = _STATS_MEMO.get(key)
    if cached is None:
        cached = _calc_stats_uncached(pokemon, level, iv, ev)
        _STATS_MEMO[key] = cached
    return cached


def _calc_stats_uncached(pokemon: Pokemon, level: int, iv: int, ev: int) -> Dict[str, int]:
    ev_term = ev // 4

    # Shedinja always has exactly 1 HP in Gen 3+
    if getattr(pokemon, "identifier", "") == "shedinja":
        hp = 1
    else:
        hp = ((2 * pokemon.hp + iv + ev_term) * level) // 100 + level + 10

    atk = ((2 * pokemon.attack + iv + ev_term) * level) // 100 + 5
    defense = ((2 * pokemon.defense + iv + ev_term) * level) // 100 + 5
    spa = ((2 * pokemon.sp_atk + iv + ev_term) * level) // 100 + 5
    spd = ((2 * pokemon.sp_def + iv + ev_term) * level) // 100 + 5
    spe = ((2 * pokemon.speed + iv + ev_term) * level) // 100 + 5

    return {
        "hp": hp,
        "atk": atk,
        "def": defense,
        "spa": spa,
        "spd": spd,
        "spe": spe,
    }


def stage_multiplier(stage: int) -> float:
    """Calculate stage multiplier for attack, defense, sp_atk, sp_def, and speed.
    
    Formula from spec §5:
      Stage clamped to -6..+6.
      (2 + s)/2 for s >= 0
      2 / (2 - s) for s < 0
    """
    r = _STAGE_MEMO.get(stage)
    if r is None:
        s = max(-6, min(6, stage))
        if s >= 0:
            r = (2 + s) / 2.0
        else:
            r = 2.0 / (2 - s)
        _STAGE_MEMO[stage] = r
    return r


_STAGE_MEMO: Dict[int, float] = {}


def accuracy_stage_multiplier(stage: int) -> float:
    """Calculate stage multiplier for accuracy and evasion (3-based stages).
    
    Formula from spec §5:
      Stage clamped to -6..+6.
      (3 + s)/3 for s >= 0
      3 / (3 - s) for s < 0
    """
    s = max(-6, min(6, stage))
    if s >= 0:
        return (3 + s) / 3.0
    return 3.0 / (3 - s)
