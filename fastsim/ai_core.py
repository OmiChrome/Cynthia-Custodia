"""Core stateless decision-support functions for Cynthia AI and player policies.

Contains expected-damage calculations, KO detection, speed resolution, and move scoring.
Never mutates battle state or consumes the battle RNG.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple

from fastsim.ai_config import AIConfig, PRESET_BALANCED
from fastsim.config import MechanicsConfig, get_mechanics
from fastsim.damage import (
    FIXED_DAMAGE_MOVES,
    LEVEL_BASED_DAMAGE_MOVES,
    OHKO_MOVES,
    calculate_damage,
)
from fastsim.data import GameData, Move, Pokemon, TypeChart, is_move_supported, load_all, get_data
from fastsim.stats import STAT_TO_STAGE, accuracy_stage_multiplier, calc_stats, calc_stats_ro, stage_multiplier
from fastsim.keys import mkey, pkey

_DATA: Optional[GameData] = get_data()  # fastsim: shared instance, loaded once per process


def _get_data() -> GameData:
    global _DATA
    if _DATA is None:
        _DATA = get_data()
    return _DATA


class DummyMove:
    """Lightweight fallback container for moves not in datasets."""

    def __init__(
        self,
        identifier: str,
        move_type: str = "normal",
        category: str = "physical",
        power: Optional[int] = 50,
        accuracy: Optional[int] = 100,
        priority: int = 0,
        drain: int = 0,
        pp: int = 15,
        crit_rate: int = 0,
    ) -> None:
        self.move_id = 0
        self.identifier = identifier
        self.name = identifier
        self.type = move_type
        self.category = category
        self.power = power
        self.accuracy = accuracy
        self.priority = priority
        self.drain = drain
        self.pp = pp
        self.crit_rate = crit_rate
        self.min_hits = 1
        self.max_hits = 1


def resolve_pokemon(
    p: Any,
    data: Optional[GameData] = None,
    level: int = 50,
    config: Optional[MechanicsConfig] = None,
) -> Tuple[Pokemon, Dict[str, int]]:
    """Resolve a Pokemon input (Pokemon instance, dict, species string) to a Pokemon and its stats."""
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    if isinstance(p, Pokemon):
        stats = calc_stats(p, level=level, iv=config.iv, ev=config.ev)
        return p, stats

    species = ""
    custom_stats = None
    if isinstance(p, dict):
        species = p.get("species") or p.get("identifier") or p.get("pokemon") or ""
        custom_stats = p.get("stats")
    elif isinstance(p, str):
        species = p
    elif hasattr(p, "species"):
        species = getattr(p, "species", "")

    species_clean = species.strip().lower()
    pkmn = data.pokemon.get(species_clean)
    if pkmn is None:
        # Fallback dummy pokemon
        pkmn = Pokemon(
            pokemon_id=0,
            identifier=species_clean or "unknown",
            species=species_clean or "unknown",
            types=("normal",),
            base_stats={"hp": 80, "atk": 80, "def": 80, "spa": 80, "spd": 80, "spe": 80},
            height=10,
            weight=100,
            base_experience=100,
            order=0,
            is_default_form=True,
            is_legendary=False,
            is_mythical=False,
        )

    if custom_stats and isinstance(custom_stats, dict) and "hp" in custom_stats:
        stats = dict(custom_stats)
    else:
        stats = calc_stats(pkmn, level=level, iv=config.iv, ev=config.ev)

    return pkmn, stats


def resolve_move(m: Any, data: Optional[GameData] = None) -> Move | DummyMove:
    """Resolve a move input (Move instance, dict, identifier string) to a Move object."""
    if data is None:
        data = _get_data()

    if isinstance(m, Move) or isinstance(m, DummyMove):
        return m

    m_id = ""
    if isinstance(m, dict):
        m_id = m.get("identifier") or m.get("name") or ""
        if m_id.__class__ is str and data is _DATA:
            hit = _MOVE_BY_RAW_ID.get(m_id)
            if hit is not None:
                return hit
        m_obj = data.moves.get(m_id.strip().lower()) if m_id else None
        if m_obj and data is _DATA and m_id.__class__ is str:
            _MOVE_BY_RAW_ID[m_id] = m_obj
        if m_obj:
            return m_obj
        # Synthesize from dict fields
        return DummyMove(
            identifier=m_id or "synthetic",
            move_type=m.get("type", "normal"),
            category=m.get("category", "physical"),
            power=m.get("power"),
            accuracy=m.get("accuracy", 100),
            priority=m.get("priority", 0),
            drain=m.get("drain", 0),
            pp=m.get("pp", 15),
            crit_rate=m.get("crit_rate", 0),
        )
    elif isinstance(m, str):
        m_id = m
        if data is _DATA and m.__class__ is str:
            hit = _MOVE_BY_RAW_ID.get(m)
            if hit is not None:
                return hit
        m_obj = data.moves.get(m_id.strip().lower())
        if m_obj:
            if data is _DATA and m.__class__ is str:
                _MOVE_BY_RAW_ID[m] = m_obj
            return m_obj

    return DummyMove(identifier=m_id or "synthetic")


# fastsim: raw identifier string -> data Move (only successful lookups in the shared GameData)
_MOVE_BY_RAW_ID: Dict[str, Move] = {}


def _speed_stat(p: Any, data: GameData, config: MechanicsConfig) -> int:
    """resolve_pokemon(p)[1].get("spe", 100) without building the stats dict copy."""
    if isinstance(p, Pokemon):
        return calc_stats_ro(p, level=50, iv=config.iv, ev=config.ev).get("spe", 100)
    species = ""
    custom_stats = None
    if isinstance(p, dict):
        species = p.get("species") or p.get("identifier") or p.get("pokemon") or ""
        custom_stats = p.get("stats")
    elif isinstance(p, str):
        species = p
    elif hasattr(p, "species"):
        species = getattr(p, "species", "")
    pkmn = data.pokemon.get(species.strip().lower())
    if pkmn is None:
        return resolve_pokemon(p, data=data, config=config)[1].get("spe", 100)  # original fallback path
    if custom_stats and isinstance(custom_stats, dict) and "hp" in custom_stats:
        return custom_stats.get("spe", 100)
    return calc_stats_ro(pkmn, level=50, iv=config.iv, ev=config.ev).get("spe", 100)


def expected_damage(
    attacker: Any,
    move: Any,
    defender: Any,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_burned: bool = False,
    attacker_crit_stage: int = 0,
    level: int = 50,
) -> float:
    """Calculate the mathematical expected damage of a move without consuming RNG.

    Averages all damage rolls [85..100], factors in critical hit probability,
    accuracy, multi-hit distributions, STAB, type effectiveness, and burn.
    Uses the exact Gen 4 damage formula from fastsim.damage.
    """
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    atk_pkmn = _resolve_species(attacker, data, level, config)
    def_pkmn = _resolve_species(defender, data, level, config)
    m_obj = resolve_move(move, data=data)

    # fastsim: memoize on every input the computation below reads.
    ast = attacker_stages or {}
    dst = defender_stages or {}
    if m_obj.category == "physical":
        sa = ast.get("attack", ast.get("atk", 0))
        sd = dst.get("defense", dst.get("def", 0))
    else:
        sa = ast.get("sp_atk", ast.get("spa", 0))
        sd = dst.get("sp_def", dst.get("spd", 0))
    key = (pkey(atk_pkmn), pkey(def_pkmn), mkey(m_obj), sa, sd, ast.get("acc", 0), dst.get("eva", 0),
           bool(attacker_burned), attacker_crit_stage, level, id(config), id(data))
    r = _EXP_MEMO.get(key)
    if r is None:
        r = _expected_damage_uncached(atk_pkmn, m_obj, def_pkmn, data, config, attacker_stages,
                                      defender_stages, attacker_burned, attacker_crit_stage, level)
        if len(_EXP_MEMO) >= 1_000_000:
            _EXP_MEMO.clear()
        _EXP_MEMO[key] = r
    return r


_EXP_MEMO: Dict[tuple, float] = {}


def _resolve_species(p: Any, data: GameData, level: int, config: MechanicsConfig) -> Pokemon:
    """First element of resolve_pokemon(p) without computing the (unused) stats dict."""
    if isinstance(p, Pokemon):
        return p
    species = ""
    if isinstance(p, dict):
        species = p.get("species") or p.get("identifier") or p.get("pokemon") or ""
    elif isinstance(p, str):
        species = p
    elif hasattr(p, "species"):
        species = getattr(p, "species", "")
    pkmn = data.pokemon.get(species.strip().lower())
    if pkmn is None:
        return resolve_pokemon(p, data=data, level=level, config=config)[0]  # original fallback path
    return pkmn


def _expected_damage_uncached(
    atk_pkmn: Any,
    m_obj: Any,
    def_pkmn: Any,
    data: GameData,
    config: MechanicsConfig,
    attacker_stages: Optional[Dict[str, int]],
    defender_stages: Optional[Dict[str, int]],
    attacker_burned: bool,
    attacker_crit_stage: int,
    level: int,
) -> float:
    # Status moves deal 0 direct damage
    if m_obj.category == "status":
        return 0.0

    # Type immunity check (0 = immune)
    eff = data.type_chart.type_effectiveness(m_obj.type, def_pkmn.types)
    if eff <= 0.0:
        return 0.0

    move_id = m_obj.identifier.strip().lower()

    # Fixed damage moves
    if move_id in FIXED_DAMAGE_MOVES:
        base_dmg = FIXED_DAMAGE_MOVES[move_id]
        acc = 1.0 if m_obj.accuracy is None else (m_obj.accuracy / 100.0)
        return float(base_dmg * acc)

    if move_id in LEVEL_BASED_DAMAGE_MOVES:
        acc = 1.0 if m_obj.accuracy is None else (m_obj.accuracy / 100.0)
        return float(level * acc)

    if move_id in OHKO_MOVES:
        def_stats = calc_stats(def_pkmn, level=level, iv=config.iv, ev=config.ev)
        acc = config.ohko_accuracy / 100.0
        return float(def_stats["hp"] * acc)

    power = m_obj.power or 0
    if power <= 0:
        return 0.0

    # Critical hit probability
    total_crit_stage = max(0, getattr(m_obj, "crit_rate", 0) + attacker_crit_stage)
    idx = min(len(config.crit_stage_probabilities) - 1, total_crit_stage)
    crit_prob = config.crit_stage_probabilities[idx]

    # Roll expectation across [85..100] (16 uniform discrete rolls)
    sum_dmg = 0.0
    roll_min = config.damage_roll_min
    roll_max = config.damage_roll_max
    roll_count = roll_max - roll_min + 1

    for r in range(roll_min, roll_max + 1):
        dmg_normal = calculate_damage(
            attacker=atk_pkmn,
            defender=def_pkmn,
            move=m_obj,
            type_chart=data.type_chart,
            attacker_stages=attacker_stages,
            defender_stages=defender_stages,
            attacker_burned=attacker_burned,
            is_crit=False,
            roll=r,
            level=level,
            config=config,
        )
        dmg_crit = calculate_damage(
            attacker=atk_pkmn,
            defender=def_pkmn,
            move=m_obj,
            type_chart=data.type_chart,
            attacker_stages=attacker_stages,
            defender_stages=defender_stages,
            attacker_burned=attacker_burned,
            is_crit=True,
            roll=r,
            level=level,
            config=config,
        )
        sum_dmg += (1.0 - crit_prob) * dmg_normal + crit_prob * dmg_crit

    avg_single_hit = sum_dmg / roll_count

    # Multi-hit expectation
    min_hits = getattr(m_obj, "min_hits", 1) or 1
    max_hits = getattr(m_obj, "max_hits", 1) or 1
    if max_hits > 1:
        if min_hits == max_hits:
            expected_hits = float(min_hits)
        else:
            # Gen 4 standard 2-5 hit distribution:
            # 2 hits (37.5%), 3 hits (37.5%), 4 hits (12.5%), 5 hits (12.5%) -> 3.0 expected hits
            expected_hits = 3.0
    else:
        expected_hits = 1.0

    # Accuracy factor
    raw_acc = m_obj.accuracy
    if raw_acc is None:
        eff_acc = 1.0
    else:
        acc_stage = (attacker_stages or {}).get("acc", 0) - (defender_stages or {}).get("eva", 0)
        eff_acc = math.floor(raw_acc * accuracy_stage_multiplier(acc_stage)) / 100.0
        eff_acc = max(0.0, min(1.0, eff_acc))

    return eff_acc * expected_hits * avg_single_hit


def can_ko(
    attacker: Any,
    move: Any,
    defender: Any,
    defender_current_hp: int,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
    min_roll: int = 85,
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_burned: bool = False,
    level: int = 50,
) -> bool:
    """Check if a move is guaranteed to KO the defender at min_roll (no crit)."""
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    atk_pkmn = _resolve_species(attacker, data, level, config)
    def_pkmn = _resolve_species(defender, data, level, config)
    m_obj = resolve_move(move, data=data)

    min_dmg = calculate_damage(
        attacker=atk_pkmn,
        defender=def_pkmn,
        move=m_obj,
        type_chart=data.type_chart,
        attacker_stages=attacker_stages,
        defender_stages=defender_stages,
        attacker_burned=attacker_burned,
        is_crit=False,
        roll=min_roll,
        level=level,
        config=config,
    )

    min_hits = getattr(m_obj, "min_hits", 1) or 1
    total_min_damage = min_dmg * min_hits
    return total_min_damage >= defender_current_hp


def get_effective_speed(
    pokemon_info: Any,
    stages: Optional[Dict[str, int]] = None,
    status: Optional[str] = None,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
) -> int:
    """Compute effective speed of a Pokémon including stat stages and paralysis."""
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    base_spe = _speed_stat(pokemon_info, data, config)
    spe_stage = (stages or {}).get(STAT_TO_STAGE.get("spe", "spe"), (stages or {}).get("spe", 0))
    eff_spe = math.floor(base_spe * stage_multiplier(spe_stage))

    # In Gen 4, paralysis reduces speed by 75% (multiplier 0.25)
    if status == "paralysis":
        eff_spe = math.floor(eff_spe * config.paralysis_speed_multiplier)

    return max(1, eff_spe)


def moves_first(
    attacker_info: Any,
    move_a: Any,
    defender_info: Any,
    move_b: Any,
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_status: Optional[str] = None,
    defender_status: Optional[str] = None,
    config: Optional[MechanicsConfig] = None,
) -> int:
    """Determine turn order between attacker and defender.

    Returns:
       1 if attacker moves first
      -1 if defender moves first
       0 if speed tie
    """
    m_a = resolve_move(move_a)
    m_b = resolve_move(move_b)

    prio_a = getattr(m_a, "priority", 0) or 0
    prio_b = getattr(m_b, "priority", 0) or 0

    if prio_a > prio_b:
        return 1
    if prio_b > prio_a:
        return -1

    spe_a = get_effective_speed(attacker_info, stages=attacker_stages, status=attacker_status, config=config)
    spe_b = get_effective_speed(defender_info, stages=defender_stages, status=defender_status, config=config)

    if spe_a > spe_b:
        return 1
    if spe_b > spe_a:
        return -1
    return 0


def expected_turns_to_ko(
    attacker: Any,
    move: Any,
    defender: Any,
    defender_current_hp: int,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_burned: bool = False,
) -> float:
    """Estimate expected turns required to KO defender with a move."""
    dmg = expected_damage(
        attacker=attacker,
        move=move,
        defender=defender,
        data=data,
        config=config,
        attacker_stages=attacker_stages,
        defender_stages=defender_stages,
        attacker_burned=attacker_burned,
    )
    if dmg <= 0:
        return float("inf")
    return math.ceil(defender_current_hp / dmg)


# ---------------------------------------------------------------------------
# Level 1 Move Scoring
# ---------------------------------------------------------------------------

def score_legal_move(
    move_action: Dict[str, Any],
    observation: Dict[str, Any],
    ai_config: AIConfig,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
) -> float:
    """Score a legal move action using Level 1 expected damage principles.

    Returns a floating-point score where higher is strictly preferred.
    """
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    own_active = observation.get("active_pokemon", {})
    opp_active = observation.get("opponent_active", {})
    moves = own_active.get("moves", [])

    idx = move_action.get("index", 0)
    m_dict = moves[idx] if idx < len(moves) else {}
    m_pp = m_dict.get("pp", 10)

    # 0 PP moves cannot be selected
    if m_pp <= 0:
        return -99999.0

    m_obj = resolve_move(m_dict, data=data)

    # Resolve combatant info
    own_stages = own_active.get("stat_stages", {})
    opp_stages = opp_active.get("stat_stages", {})
    own_status = own_active.get("status")
    opp_status = opp_active.get("status")
    own_burned = (own_status == "burn")

    atk_pkmn, atk_stats = resolve_pokemon(own_active, data=data, config=config)
    def_pkmn, def_stats = resolve_pokemon(opp_active, data=data, config=config)

    # Effective speeds
    eff_spe_self = get_effective_speed(atk_pkmn, stages=own_stages, status=own_status, config=config)
    eff_spe_opp = get_effective_speed(def_pkmn, stages=opp_stages, status=opp_status, config=config)
    is_faster = eff_spe_self > eff_spe_opp
    is_slower = eff_spe_self < eff_spe_opp

    # Estimate opponent current HP
    opp_hp_pct = opp_active.get("hp_percent", 100.0)
    opp_max_hp = def_stats["hp"]
    opp_current_hp = max(1, round(opp_max_hp * opp_hp_pct / 100.0))

    own_max_hp = atk_stats["hp"]
    own_current_hp = own_active.get("current_hp", own_max_hp)

    # Opponent lethal danger assessment (Level 2)
    known_opp_moves = opp_active.get("known_moves", [])
    opp_can_ko_self = False
    for km in known_opp_moves:
        if can_ko(
            attacker=def_pkmn,
            move=km,
            defender=atk_pkmn,
            defender_current_hp=own_current_hp,
            data=data,
            config=config,
            min_roll=85,
            attacker_stages=opp_stages,
            defender_stages=own_stages,
            attacker_burned=(opp_status == "burn"),
        ):
            opp_can_ko_self = True
            break
    self_in_lethal_danger = opp_can_ko_self or (own_current_hp <= own_max_hp * 0.25)

    # Effective accuracy of this move
    raw_acc = m_obj.accuracy
    if raw_acc is None:
        eff_acc = 1.0
    else:
        acc_stage = own_stages.get("acc", 0) - opp_stages.get("eva", 0)
        eff_acc = math.floor(raw_acc * accuracy_stage_multiplier(acc_stage)) / 100.0
        eff_acc = max(0.0, min(1.0, eff_acc))

    priority = getattr(m_obj, "priority", 0) or 0

    # 1. Attacking moves (physical, special, or fixed)
    if m_obj.category in ("physical", "special") or m_obj.power or m_obj.identifier in FIXED_DAMAGE_MOVES or m_obj.identifier in OHKO_MOVES:
        exp_dmg = expected_damage(
            attacker=atk_pkmn,
            move=m_obj,
            defender=def_pkmn,
            data=data,
            config=config,
            attacker_stages=own_stages,
            defender_stages=opp_stages,
            attacker_burned=own_burned,
        )

        frac = min(exp_dmg, opp_current_hp) / opp_current_hp

        # Guaranteed KO check (roll 85)
        sure_ko = can_ko(
            attacker=atk_pkmn,
            move=m_obj,
            defender=def_pkmn,
            defender_current_hp=opp_current_hp,
            data=data,
            config=config,
            min_roll=85,
            attacker_stages=own_stages,
            defender_stages=opp_stages,
            attacker_burned=own_burned,
        )

        # Level 2 KO Awareness and Anti-Overkill
        if sure_ko:
            # Prefer higher accuracy among KO moves:
            # A 100% accuracy move that KOs receives 3.0 base; 70% accuracy receives 2.4.
            score = 2.0 + 1.0 * eff_acc

            # If faster or priority, this KO is guaranteed before taking damage!
            if priority > 0 or is_faster:
                score += 0.50

            # If slower and in lethal danger, a priority KO is life-saving!
            if is_slower and self_in_lethal_danger and priority > 0:
                score += 2.0 * ai_config.priority_weight

            # Recoil / stat drop deductions on KO moves to avoid unnecessary penalties
            drain = getattr(m_obj, "drain", 0) or 0
            if drain < 0:
                score -= 0.30
            ident = m_obj.identifier.strip().lower()
            if ident in ("close-combat", "superpower", "overheat", "draco-meteor", "leaf-storm"):
                score -= 0.15
        elif exp_dmg >= opp_current_hp:
            # High expected damage KO
            score = 1.20 + 0.60 * eff_acc
            if priority > 0 and (is_slower and self_in_lethal_danger):
                score += 1.5 * ai_config.priority_weight
        else:
            # Non-KO damage
            score = frac * ai_config.aggression * eff_acc

            # Priority chip when slower and facing death
            if priority > 0:
                if is_slower and self_in_lethal_danger:
                    score += 0.50 * ai_config.priority_weight
                else:
                    score += 0.05 * ai_config.priority_weight

        # Draining moves (healing)
        drain = getattr(m_obj, "drain", 0) or 0
        if drain > 0:
            heal_amount = (exp_dmg * drain) / 100.0
            missing_hp = own_max_hp - own_current_hp
            useful_heal = min(heal_amount, missing_hp)
            score += 0.15 * (useful_heal / max(1, own_max_hp))
        elif drain < 0 and not sure_ko:  # Non-KO recoil
            recoil_amount = (exp_dmg * abs(drain)) / 100.0
            score -= 0.10 * (recoil_amount / max(1, own_current_hp))

    # 2. Status / Ailment category moves
    elif m_obj.category == "status":
        score = 0.0
        eff_acc = (m_obj.accuracy or 100) / 100.0

        # Status ailment infliction (burn, paralysis, sleep, poison, toxic)
        ident = m_obj.identifier.strip().lower()
        is_ailment = any(w in ident for w in ("wave", "spore", "powder", "hypnosis", "toxic", "wisp", "glare", "stun"))
        
        if is_ailment:
            if opp_status is not None:
                # Pointless to apply status if opponent already has one
                return -10.0

            # Check immunities
            if "wisp" in ident and "fire" in def_pkmn.types:
                return -10.0
            if "wave" in ident and "ground" in def_pkmn.types:
                return -10.0
            if ("toxic" in ident or "poison" in ident) and ("poison" in def_pkmn.types or "steel" in def_pkmn.types):
                return -10.0

            # Status is worth more when target is healthy and has high HP
            target_health_factor = opp_current_hp / max(1, opp_max_hp)
            ailment_base = 0.60
            if "sleep" in ident or "spore" in ident or "hypnosis" in ident:
                ailment_base = 0.75
            elif "wave" in ident or "glare" in ident:
                ailment_base = 0.65

            score = eff_acc * ailment_base * target_health_factor * ai_config.status_weight

        # Healing moves (Recover, Roost, Softboiled, Slack Off, Milk Drink, Wish, Synthesis)
        elif any(w in ident for w in ("recover", "roost", "softboiled", "slack-off", "heal-order", "milk-drink", "synthesis", "rest")):
            if is_slower and self_in_lethal_danger:
                # Do not heal when slower and facing guaranteed lethal damage
                return -10.0
            health_pct = own_current_hp / max(1, own_max_hp)
            if health_pct >= 0.75:
                # Pointless to heal when healthy
                return -5.0
            missing_frac = (own_max_hp - own_current_hp) / max(1, own_max_hp)
            heal_val = min(0.50, missing_frac)
            score = heal_val * 1.25 * (1.0 / max(0.4, ai_config.aggression))

        # Stat-boosting moves (Swords Dance, Dragon Dance, Nasty Plot, Calm Mind, Bulk Up)
        elif any(w in ident for w in ("dance", "plot", "calm-mind", "bulk-up", "agility", "curse")):
            if is_slower and self_in_lethal_danger:
                # Do not set up when slower and facing guaranteed lethal damage
                return -10.0
            health_pct = own_current_hp / max(1, own_max_hp)
            if health_pct < 0.40:
                # Too low HP to safely set up
                return -2.0
            # Check current stages
            atk_stage = own_stages.get("atk", 0)
            spa_stage = own_stages.get("spa", 0)
            if atk_stage >= 4 or spa_stage >= 4:
                return -5.0
            score = 0.40 * health_pct * ai_config.aggression

        # Stat debuffs on opponent (Screech, Fake Tears, Metal Sound)
        elif any(w in ident for w in ("screech", "fake-tears", "metal-sound", "charm")):
            if opp_current_hp < (opp_max_hp * 0.35):
                # Target about to faint; just finish it off
                return -2.0
            score = 0.20 * (opp_current_hp / max(1, opp_max_hp))
        else:
            score = 0.10
    else:
        score = 0.0

    # Low-PP penalty: slight penalty to break near-ties in favor of moves with ample PP
    if m_pp <= 2:
        score -= 0.05

    # Level 6 PP Awareness, Endgame Urgency, and Stall Guard
    turn = observation.get("turn", 1)
    opp_remaining = observation.get("opponent_remaining_count", 6)

    # 1. PP Conservation:
    # If this move has low PP (<= 2) and does not guarantee a KO,
    # but another damaging move has healthy PP (>= 5), prefer the healthy move to conserve PP.
    if m_pp <= 2 and not sure_ko:
        has_healthy_substitute = any(
            (other_m.get("pp", 0) >= 5 and (other_m.get("power", 0) or 0) >= 50)
            for i, other_m in enumerate(moves) if i != idx
        )
        if has_healthy_substitute:
            score -= 0.15

    # If active Pokemon has very low total attacking PP, prioritize attacking over passive play
    total_attacking_pp = sum(m.get("pp", 0) for m in moves if (m.get("power", 0) or 0) > 0)
    if total_attacking_pp <= 3 and (m_obj.category in ("physical", "special") or m_obj.power):
        score += 0.20

    # 2. Stall Guard:
    # After turn 40, apply stall penalty to non-damaging recovery and setup moves
    if turn > 40:
        if m_obj.category == "status":
            stall_scale = min(3.0, (turn - 40) / 20.0)
            score -= ai_config.stall_penalty * stall_scale

    # 3. Endgame finisher urgency:
    # When opponent is down to their last Pokemon (opp_remaining <= 1), push to close the game
    if opp_remaining <= 1 and (m_obj.category in ("physical", "special") or m_obj.power):
        score += 0.15 * ai_config.aggression

    # Aggressive style bonus: small bonus to highest base power move
    if ai_config.style == "aggressive":
        all_powers = [getattr(resolve_move(m, data=data), "power", 0) or 0 for m in moves]
        max_power = max(all_powers, default=0)
        curr_power = getattr(m_obj, "power", 0) or 0
        if max_power > 0 and curr_power == max_power:
            score += 0.15

    return score


# ---------------------------------------------------------------------------
# Level 3 Switching and Matchup Evaluation
# ---------------------------------------------------------------------------

def compute_matchup(
    pokemon_info: Dict[str, Any],
    opp_active_dict: Dict[str, Any],
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
) -> Tuple[float, float, bool]:
    """Compute (threat_fraction, best_offense_fraction, is_faster).

    - threat_fraction: highest estimated damage opponent deals / pokemon current HP
    - best_offense_fraction: highest estimated damage pokemon deals / opponent current HP
    - is_faster: True if pokemon outspeeds opponent
    """
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    pkmn_obj, pkmn_stats = resolve_pokemon(pokemon_info, data=data, config=config)
    opp_obj, opp_stats = resolve_pokemon(opp_active_dict, data=data, config=config)

    pkmn_stages = pokemon_info.get("stat_stages", {})
    opp_stages = opp_active_dict.get("stat_stages", {})
    pkmn_status = pokemon_info.get("status")
    opp_status = opp_active_dict.get("status")

    pkmn_current_hp = max(1, pokemon_info.get("current_hp", pkmn_stats["hp"]))
    opp_hp_pct = opp_active_dict.get("hp_percent", 100.0)
    opp_current_hp = max(1, round(opp_stats["hp"] * opp_hp_pct / 100.0))

    # 1. Threat from opponent to pokemon
    known_moves = opp_active_dict.get("known_moves", [])
    moves_to_check: List[Any] = []
    if known_moves:
        for m_id in known_moves:
            m_res = resolve_move(m_id, data=data)
            if getattr(m_res, "category", "") != "status" and (getattr(m_res, "power", None) or 0) > 0:
                moves_to_check.append(m_res)

    if not moves_to_check:
        opp_types = opp_active_dict.get("types", opp_obj.types)
        for t in (opp_types or ["normal"]):
            cat = "special" if t.lower() in ("fire", "water", "grass", "electric", "ice", "psychic", "dragon", "dark") else "physical"
            moves_to_check.append({
                "identifier": f"assumed-{t.lower()}",
                "type": t.lower(),
                "category": cat,
                "power": 90,
                "accuracy": 100,
            })

    highest_incoming_dmg = 0.0
    for m in moves_to_check:
        dmg = expected_damage(
            attacker=opp_obj,
            move=m,
            defender=pkmn_obj,
            data=data,
            config=config,
            attacker_stages=opp_stages,
            defender_stages=pkmn_stages,
            attacker_burned=(opp_status == "burn"),
        )
        if dmg > highest_incoming_dmg:
            highest_incoming_dmg = dmg

    threat_frac = highest_incoming_dmg / pkmn_current_hp

    # 2. Best offense from pokemon to opponent
    moves = pokemon_info.get("moves", [])
    best_outgoing_dmg = 0.0
    for m in moves:
        m_res = resolve_move(m, data=data)
        if getattr(m_res, "category", "") != "status" and (getattr(m_res, "power", None) or 0) > 0:
            dmg = expected_damage(
                attacker=pkmn_obj,
                move=m_res,
                defender=opp_obj,
                data=data,
                config=config,
                attacker_stages=pkmn_stages,
                defender_stages=opp_stages,
                attacker_burned=(pkmn_status == "burn"),
            )
            if dmg > best_outgoing_dmg:
                best_outgoing_dmg = dmg

    offense_frac = min(best_outgoing_dmg, opp_current_hp) / opp_current_hp

    # 3. Speed comparison
    spe_self = get_effective_speed(pkmn_obj, stages=pkmn_stages, status=pkmn_status, config=config)
    spe_opp = get_effective_speed(opp_obj, stages=opp_stages, status=opp_status, config=config)
    is_faster = spe_self > spe_opp

    return threat_frac, offense_frac, is_faster


def score_switch_action(
    switch_action: Dict[str, Any],
    observation: Dict[str, Any],
    ai_config: AIConfig,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
    is_forced: bool = False,
) -> float:
    """Score a candidate switch action for bench replacement or tactical pivot."""
    if data is None:
        data = _get_data()
    if config is None:
        config = get_mechanics()

    bench = observation.get("bench", [])
    opp_active = observation.get("opponent_active", {})
    sa_idx = switch_action.get("index")

    candidate = next(
        (mon for mon in bench if mon.get("index") == sa_idx and not mon.get("fainted", False)),
        None,
    )
    if candidate is None:
        return -99999.0

    threat, offense, is_faster = compute_matchup(candidate, opp_active, data=data, config=config)

    # Base matchup score: high offense, low threat
    score = offense - threat

    # Speed advantage bonus
    if is_faster:
        score += 0.20

    # Closer protection heuristic:
    # If this candidate is the designated closer (e.g. Garchomp) and early in battle,
    # avoid pivoting them in on high threat.
    opp_remaining = observation.get("opponent_remaining_count", 6)
    cand_species = candidate.get("species", "").strip().lower()
    closer_species = getattr(ai_config, "closer_species", "garchomp").strip().lower()

    if cand_species == closer_species and opp_remaining >= 3:
        if threat > 0.25:
            score -= 0.40  # Preserve closer for endgame

    # Heavy penalty for switching into an attack that nearly KOs candidate
    if threat >= 0.85:
        score -= 2.0

    return score


def should_tactical_switch(
    observation: Dict[str, Any],
    ai_config: AIConfig,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
) -> Optional[Dict[str, Any]]:
    """Determine if a tactical switch should be made and return the best switch action, or None."""
    legal_actions = observation.get("legal_actions", [])
    switch_actions = [a for a in legal_actions if a.get("action") == "switch"]
    if not switch_actions:
        return None

    if ai_config.style == "aggressive":
        return None

    own_active = observation.get("active_pokemon", {})
    opp_active = observation.get("opponent_active", {})

    threat_active, offense_active, is_faster = compute_matchup(own_active, opp_active, data=data, config=config)

    eff_danger_thresh = ai_config.danger_threshold
    if ai_config.style == "patient":
        eff_danger_thresh -= 0.15

    # Level 6 Stall Guard:
    # If battle is taking many turns (> 50), raise danger threshold so Cynthia is less willing
    # to repeatedly switch defensive walls back and forth, preventing degenerate stall loops.
    turn = observation.get("turn", 1)
    if turn > 50:
        eff_danger_thresh += min(0.35, (turn - 50) * 0.01)

    # Check if active is in danger and offense is weak
    if threat_active < eff_danger_thresh or offense_active >= ai_config.weak_offense_threshold:
        return None

    # Never switch if active has a guaranteed KO on opponent!
    atk_pkmn, _ = resolve_pokemon(own_active, data=data, config=config)
    def_pkmn, def_stats = resolve_pokemon(opp_active, data=data, config=config)
    opp_hp_pct = opp_active.get("hp_percent", 100.0)
    opp_current_hp = max(1, round(def_stats["hp"] * opp_hp_pct / 100.0))

    for m in own_active.get("moves", []):
        m_obj = resolve_move(m, data=data)
        if can_ko(
            attacker=atk_pkmn,
            move=m_obj,
            defender=def_pkmn,
            defender_current_hp=opp_current_hp,
            data=data,
            config=config,
            min_roll=85,
        ):
            return None

    # Evaluate bench candidates
    scored_candidates: List[Tuple[float, int, Dict[str, Any]]] = []
    for sa in switch_actions:
        sa_idx = sa.get("index", 0)
        sc = score_switch_action(sa, observation, ai_config, data=data, config=config, is_forced=False)
        bench = observation.get("bench", [])
        cand = next((mon for mon in bench if mon.get("index") == sa_idx and not mon.get("fainted", False)), None)
        if cand:
            c_threat, _, _ = compute_matchup(cand, opp_active, data=data, config=config)
            # Only consider switch-in if candidate takes manageable threat
            if c_threat < 0.40:
                scored_candidates.append((sc, sa_idx, sa))

    if not scored_candidates:
        return None

    # Sort descending by score, ascending by index for deterministic tie breaking
    scored_candidates.sort(key=lambda item: (-item[0], item[1]))
    best_cand = scored_candidates[0]

    return best_cand[2]


def choose_best_move_action(
    move_actions: List[Dict[str, Any]],
    observation: Dict[str, Any],
    ai_config: AIConfig,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
) -> Dict[str, Any]:
    """Score all legal move actions and return the best action.

    Ties are broken deterministically by lowest move index.
    """
    if not move_actions:
        return {"action": "struggle"}

    if any(a.get("action") == "struggle" for a in move_actions):
        if all(a.get("action") == "struggle" for a in move_actions):
            return {"action": "struggle"}

    scored: List[Tuple[float, int, Dict[str, Any]]] = []
    for a in move_actions:
        idx = a.get("index", 0)
        score = score_legal_move(
            move_action=a,
            observation=observation,
            ai_config=ai_config,
            data=data,
            config=config,
        )
        scored.append((score, idx, a))

    # Sort descending by score, ascending by move index for deterministic tie breaking
    scored.sort(key=lambda item: (-item[0], item[1]))
    return scored[0][2]
