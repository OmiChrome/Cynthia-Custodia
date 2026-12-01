"""Cynthia AI bot placeholder for Cynthia's Gauntlet practice simulator.

TODO: replace with real variants + lookahead AI when official simulator is published.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from fastsim.ai_config import AIConfig
from fastsim.ai_search import SearchAgent
from fastsim.ai_core import (
    choose_best_move_action,
    compute_matchup,
    score_switch_action,
    should_tactical_switch,
)
from fastsim.damage import calculate_damage
from fastsim.data import load_all, GameData, Move, Pokemon, TypeChart, get_data
from fastsim.stats import calc_stats
from fastsim.paths import VARIANTS_DIR, VARIANTS_PRIVATE_DIR

_CFG_TEXT: Dict[Tuple[str, int], str] = {}

# Cynthia's canonical Gen 4 Platinum team with 4 supported DAMAGE-only moves each
CYNTHIA_PUBLIC_TEAM: List[Dict[str, Any]] = [
    {
        "species": "spiritomb",
        "moves": ["dark-pulse", "shadow-ball", "silver-wind", "psychic"],
    },
    {
        "species": "roserade",
        "moves": ["sludge-bomb", "energy-ball", "shadow-ball", "extrasensory"],
    },
    {
        "species": "gastrodon",
        "moves": ["earthquake", "surf", "ice-beam", "sludge-bomb"],
    },
    {
        "species": "lucario",
        "moves": ["aura-sphere", "dragon-pulse", "flash-cannon", "extreme-speed"],
    },
    {
        "species": "milotic",
        "moves": ["hydro-pump", "surf", "ice-beam", "dragon-pulse"],
    },
    {
        "species": "garchomp",
        "moves": ["earthquake", "dragon-claw", "stone-edge", "brick-break"],
    },
]

_DATA: Optional[GameData] = None


def _get_data() -> GameData:
    global _DATA
    if _DATA is None:
        _DATA = get_data()
    return _DATA


def _get_type_chart() -> TypeChart:
    return _get_data().type_chart


SPECIAL_TYPES: Set[str] = {
    "fire", "water", "grass", "electric", "ice", "psychic", "dragon", "dark"
}


class DummyPokemon:
    """Lightweight Pokemon adapter so calculate_damage and calc_stats work seamlessly."""

    def __init__(self, stats: Dict[str, int], types: Sequence[str], identifier: str = "") -> None:
        self.hp = stats.get("hp", 100) - 75
        self.attack = stats.get("atk", 100) - 20
        self.defense = stats.get("def", 100) - 20
        self.sp_atk = stats.get("spa", 100) - 20
        self.sp_def = stats.get("spd", 100) - 20
        self.speed = stats.get("spe", 100) - 20
        self.types = tuple(types)
        self.identifier = identifier


class DummyMove:
    """Lightweight Move adapter so damage calculation works for assumed or synthetic moves."""

    def __init__(
        self,
        identifier: str,
        move_type: str,
        category: str,
        power: Optional[int] = 90,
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


def opp_stats(
    species: str,
    hp_percent: float = 100.0,
    data: Optional[GameData] = None,
) -> Dict[str, Any]:
    """Look up the opponent species in data, compute stats with calc_stats at level 50, IV 31, EV 0.
    
    Opponent current HP = round(max_hp * hp_percent / 100), minimum 1.
    """
    if data is None:
        data = _get_data()
    pkmn = data.pokemon.get(species.strip().lower())
    if pkmn is None:
        base_stats = {"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}
    else:
        base_stats = calc_stats(pkmn, level=50, iv=31, ev=0)

    max_hp = base_stats["hp"]
    current_hp = max(1, round(max_hp * hp_percent / 100.0))
    res = dict(base_stats)
    res["max_hp"] = max_hp
    res["current_hp"] = current_hp
    res["hp"] = current_hp
    return res


_opp_stats = opp_stats


def est_damage(
    attacker_stats: Dict[str, int],
    attacker_types: Sequence[str],
    move: Any,
    defender_stats: Dict[str, int],
    defender_types: Sequence[str],
    attacker_stages: Optional[Dict[str, int]] = None,
    defender_stages: Optional[Dict[str, int]] = None,
    attacker_status: Optional[str] = None,
    roll: int = 92,
    type_chart: Optional[TypeChart] = None,
    data: Optional[GameData] = None,
) -> int:
    """Deterministic damage function from damage.py with a FIXED roll of 92 (or given) and no crit.
    
    Status moves and power None return 0.
    """
    if move is None:
        return 0

    if data is None:
        data = _get_data()
    if type_chart is None:
        type_chart = data.type_chart

    move_obj: Any
    if isinstance(move, Move) or isinstance(move, DummyMove):
        move_obj = move
    elif hasattr(move, "category") and hasattr(move, "power") and hasattr(move, "type"):
        move_obj = move
    elif isinstance(move, str):
        move_obj = data.moves.get(move.strip().lower())
    elif isinstance(move, dict):
        m_id = move.get("identifier")
        move_obj = data.moves.get(m_id.strip().lower()) if m_id else None
        if move_obj is None:
            cat = move.get("category", "physical")
            pwr = move.get("power")
            acc = move.get("accuracy", 100)
            m_type = move.get("type", "normal")
            move_obj = DummyMove(
                identifier=m_id or "synthetic",
                move_type=m_type,
                category=cat,
                power=pwr,
                accuracy=acc,
            )
    else:
        move_obj = None

    if move_obj is None:
        return 0
    if getattr(move_obj, "category", "") == "status":
        return 0
    if getattr(move_obj, "power", None) is None:
        return 0
    if move_obj.power <= 0:
        return 0

    attacker = DummyPokemon(attacker_stats, attacker_types)
    defender = DummyPokemon(defender_stats, defender_types)
    attacker_burned = (attacker_status == "burn")

    return calculate_damage(
        attacker=attacker,  # type: ignore
        defender=defender,  # type: ignore
        move=move_obj,
        type_chart=type_chart,
        attacker_stages=attacker_stages,
        defender_stages=defender_stages,
        attacker_burned=attacker_burned,
        is_crit=False,
        roll=roll,
        level=50,
    )


_est_damage = est_damage


def _get_threat(
    target_mon: Dict[str, Any],
    opp_stats_dict: Dict[str, int],
    opp_types: Sequence[str],
    opp_stages: Dict[str, int],
    opp_status: Optional[str],
    known_moves: Sequence[str],
    data: GameData,
) -> float:
    """Compute threat: highest est_damage against target_mon / target_mon current HP."""
    target_hp = max(1, target_mon.get("current_hp", 1))
    target_types = target_mon.get("types", [])
    target_stages = target_mon.get("stat_stages", {})
    target_stats = target_mon.get("stats")
    if not target_stats and target_mon.get("species"):
        pkmn = data.pokemon.get(target_mon["species"].strip().lower())
        if pkmn:
            target_stats = calc_stats(pkmn, level=50, iv=31, ev=0)
    if not target_stats:
        target_stats = {"hp": target_hp, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}

    moves_to_check: List[Any] = []
    if known_moves:
        for m_id in known_moves:
            m_obj = data.moves.get(m_id.strip().lower())
            if m_obj and getattr(m_obj, "category", "") != "status" and (getattr(m_obj, "power", None) or 0) > 0:
                moves_to_check.append(m_obj)

    if not moves_to_check:
        types_to_assume = opp_types if opp_types else ["normal"]
        for t in types_to_assume:
            t_lower = t.lower()
            cat = "special" if t_lower in SPECIAL_TYPES else "physical"
            moves_to_check.append(
                DummyMove(
                    identifier=f"assumed-{t_lower}",
                    move_type=t_lower,
                    category=cat,
                    power=90,
                    accuracy=100,
                )
            )

    highest_dmg = 0
    for m in moves_to_check:
        dmg = est_damage(
            attacker_stats=opp_stats_dict,
            attacker_types=opp_types,
            move=m,
            defender_stats=target_stats,
            defender_types=target_types,
            attacker_stages=opp_stages,
            defender_stages=target_stages,
            attacker_status=opp_status,
            roll=92,
            type_chart=data.type_chart,
            data=data,
        )
        if dmg > highest_dmg:
            highest_dmg = dmg

    return highest_dmg / target_hp


def _get_best_move_frac(
    attacker_mon: Dict[str, Any],
    opp_stats_dict: Dict[str, int],
    opp_types: Sequence[str],
    opp_stages: Dict[str, int],
    opp_current_hp: int,
    data: GameData,
) -> float:
    """Best move damage fraction min(est_damage, opp_current_hp) / opp_current_hp."""
    attacker_types = attacker_mon.get("types", [])
    attacker_stages = attacker_mon.get("stat_stages", {})
    attacker_status = attacker_mon.get("status")
    attacker_stats = attacker_mon.get("stats")
    if not attacker_stats and attacker_mon.get("species"):
        pkmn = data.pokemon.get(attacker_mon["species"].strip().lower())
        if pkmn:
            attacker_stats = calc_stats(pkmn, level=50, iv=31, ev=0)
    if not attacker_stats:
        attacker_stats = {"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}

    moves = attacker_mon.get("moves", [])
    best_frac = 0.0
    for m in moves:
        m_id = m.get("identifier") if isinstance(m, dict) else m
        m_obj = data.moves.get(m_id.strip().lower()) if isinstance(m_id, str) else None
        if not m_obj and isinstance(m, dict):
            cat = m.get("category", "physical")
            pwr = m.get("power")
            acc = m.get("accuracy", 100)
            m_type = m.get("type", "normal")
            m_obj = DummyMove(
                identifier=m.get("identifier", "unknown"),
                move_type=m_type,
                category=cat,
                power=pwr,
                accuracy=acc,
            )
        if m_obj and (getattr(m_obj, "power", None) or 0) > 0 and getattr(m_obj, "category", "") != "status":
            dmg = est_damage(
                attacker_stats=attacker_stats,
                attacker_types=attacker_types,
                move=m_obj,
                defender_stats=opp_stats_dict,
                defender_types=opp_types,
                attacker_stages=attacker_stages,
                defender_stages=opp_stages,
                attacker_status=attacker_status,
                roll=92,
                type_chart=data.type_chart,
                data=data,
            )
            frac = min(dmg, opp_current_hp) / opp_current_hp
            if frac > best_frac:
                best_frac = frac
    return best_frac


class CynthiaBot:
    """Scripted Cynthia bot driven by variant configuration."""

    def __init__(
        self,
        variant: str = "public",
        config_path: Optional[Path | str] = None,
        params: Optional[Dict[str, Any]] = None,
    ) -> None:
        """fastsim: `params` (a variant config dict) may be given instead of a file; it is
        used exactly as if it had been json-loaded from `config_path`. Variant files are read
        once per process (the text is cached, then json-parsed per bot so nothing is shared)."""
        if params is not None:
            self._init_from_params(variant, json.loads(json.dumps(params)))
            return
        variants_dir = VARIANTS_DIR
        variants_private_dir = VARIANTS_PRIVATE_DIR

        if config_path is None:
            v1 = variants_dir / f"{variant}.json"
            v2 = variants_private_dir / f"{variant}.json"
            if v1.is_file():
                config_path = v1
            elif v2.is_file():
                config_path = v2
            else:
                available = sorted(list({
                    p.stem
                    for d in (variants_dir, variants_private_dir)
                    if d.is_dir()
                    for p in d.glob("*.json")
                }))
                raise FileNotFoundError(
                    f"Unknown Cynthia variant '{variant}'. Available: {available}"
                )
        else:
            config_path = Path(config_path)
            if not config_path.is_file():
                available = sorted(list({
                    p.stem
                    for d in (variants_dir, variants_private_dir)
                    if d.is_dir()
                    for p in d.glob("*.json")
                }))
                raise FileNotFoundError(
                    f"Unknown Cynthia variant '{variant}'. Available: {available}"
                )

        key = (str(config_path), os.stat(config_path).st_mtime_ns)
        text = _CFG_TEXT.get(key)
        if text is None:
            with open(config_path, "r", encoding="utf-8") as f:
                text = f.read()
            _CFG_TEXT[key] = text
        self._init_from_params(variant, json.loads(text))

    def _init_from_params(self, variant: str, params: Dict[str, Any]) -> None:
        self.variant = params.get("variant", variant)
        self.lead_order: List[int] = params.get("lead_order", [0, 1, 2, 3, 4, 5])
        self.switch_threshold: float = float(params.get("switch_threshold", 2.0))
        self.switch_cooldown_max: int = int(params.get("switch_cooldown", 3))
        self.shuffle_lead: bool = bool(params.get("shuffle_lead", False))
        self.danger_threshold: float = float(params.get("danger_threshold", 0.6))
        self.weak_offense_threshold: float = float(params.get("weak_offense_threshold", 0.4))
        self.style: str = str(params.get("style", "balanced"))
        self.cooldown: int = 0

        # AI Configuration
        self.ai_config = AIConfig.from_dict({
            "level": 1,
            "style": self.style,
            "switch_threshold": self.switch_threshold,
            "switch_cooldown": self.switch_cooldown_max,
            "danger_threshold": self.danger_threshold,
            "weak_offense_threshold": self.weak_offense_threshold,
            "shuffle_lead": self.shuffle_lead,
            "lead_order": self.lead_order,
            **{k: v for k, v in params.items() if hasattr(AIConfig, k)},
        })

        # Construct team ordered by lead_order
        raw_team = params.get("team")
        if raw_team:
            base_team = [dict(p) for p in raw_team]
        else:
            base_team = [dict(p) for p in CYNTHIA_PUBLIC_TEAM]
        self.team = [base_team[i] for i in self.lead_order]

    def team_for_seed(self, seed: Any) -> List[Dict[str, Any]]:
        """Return Cynthia's team, re-ordered per seed if shuffle_lead is True."""
        if not self.shuffle_lead:
            return [dict(p) for p in self.team]
        rng = random.Random(f"lead-{self.variant}-{seed}")
        shuffled = [dict(p) for p in self.team]
        rng.shuffle(shuffled)
        return shuffled

    def reset(self) -> None:
        """Reset state between battles."""
        self.cooldown = 0

    opp_stats = staticmethod(opp_stats)
    est_damage = staticmethod(est_damage)
    _opp_stats = staticmethod(_opp_stats)
    _est_damage = staticmethod(_est_damage)

    def choose_move(self, observation: Dict[str, Any]) -> Dict[str, Any]:
        """Choose action using only Cynthia's observation (side 'b')."""
        legal_actions = observation.get("legal_actions", [])
        if not legal_actions:
            return {"action": "struggle"}

        # Lookahead search (Level 4+)
        if getattr(self.ai_config, "search_depth", 0) > 0:
            return SearchAgent(self.ai_config).select_action(observation, data=_get_data())

        move_actions = [a for a in legal_actions if a.get("action") in ("move", "struggle")]
        switch_actions = [a for a in legal_actions if a.get("action") == "switch"]

        data = _get_data()
        opp_active_dict = observation.get("opponent_active", {})
        opp_species = opp_active_dict.get("species", "")
        opp_types = opp_active_dict.get("types", [])
        opp_hp_pct = opp_active_dict.get("hp_percent", 100.0)
        opp_stages = opp_active_dict.get("stat_stages", {})
        opp_status = opp_active_dict.get("status")
        known_moves = opp_active_dict.get("known_moves", [])

        opp_stats_dict = opp_stats(opp_species, hp_percent=opp_hp_pct, data=data)
        opp_current_hp = opp_stats_dict["current_hp"]

        own_active = observation.get("active_pokemon", {})
        own_types = own_active.get("types", [])
        own_stages = own_active.get("stat_stages", {})
        own_status = own_active.get("status")
        own_stats = own_active.get("stats")
        if not own_stats and own_active.get("species"):
            pkmn = data.pokemon.get(own_active["species"].strip().lower())
            if pkmn:
                own_stats = calc_stats(pkmn, level=50, iv=31, ev=0)
        if not own_stats:
            own_stats = {"hp": 100, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}

        bench = observation.get("bench", [])

        # 1. Forced replacement (no move actions available)
        if not move_actions and switch_actions:
            replacement_candidates = []
            for sa in switch_actions:
                sa_idx = sa.get("index")
                p = next(
                    (mon for mon in bench if mon.get("index") == sa_idx and not mon.get("fainted", False)),
                    None,
                )
                if p:
                    score = score_switch_action(sa, observation, self.ai_config, data=data, is_forced=True)
                    replacement_candidates.append((score, sa_idx, sa))

            if replacement_candidates:
                replacement_candidates.sort(key=lambda c: (-c[0], c[1]))
                return replacement_candidates[0][2]
            return switch_actions[0]

        # Decrement cooldown
        if self.cooldown > 0:
            self.cooldown -= 1

        # 2. Tactical Switch (Level 3)
        if self.cooldown == 0 and switch_actions and self.style != "aggressive":
            switch_choice = should_tactical_switch(
                observation=observation,
                ai_config=self.ai_config,
                data=data,
            )
            if switch_choice is not None:
                self.cooldown = self.switch_cooldown_max
                return switch_choice

        # 3. Check struggle
        if any(a.get("action") == "struggle" for a in move_actions):
            if all(a.get("action") == "struggle" for a in move_actions):
                return {"action": "struggle"}

        # 4. Move scoring via ai_core
        actual_moves = [a for a in move_actions if a.get("action") == "move"]
        if not actual_moves:
            return move_actions[0]

        return choose_best_move_action(
            move_actions=actual_moves,
            observation=observation,
            ai_config=self.ai_config,
            data=data,
        )
