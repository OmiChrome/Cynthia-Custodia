"""Data layer for Cynthia's Gauntlet practice simulator.

Handles loading and typed representation of Pokémon, moves, learnsets,
the Gen 4 type chart, and draft point costs from CSV files.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Set, Tuple, Union

from fastsim.paths import CONFIG_DIR, DATA_DIR


# ---------------------------------------------------------------------------
# Supported move effect categories and special handling whitelist
# ---------------------------------------------------------------------------
# Categories that the simulator models (damage, status conditions, stat stages,
# recovery, multi-hit, draining, OHKO).
# Complex unmodelled categories (field-effect, whole-field-effect, force-switch,
# unique, swagger) are unsupported in v1.
SUPPORTED_EFFECT_CATEGORIES: Set[str] = {
    "damage",
    "damage-ailment",
    "ailment",
    "net-good-stats",
    "damage-lower",
    "damage-raise",
    "heal",
    "damage-heal",
    "ohko",
}

# Moves with needs_special_handling == 1 that ARE supported in v1 (per spec §6)
SPECIAL_HANDLING_WHITELIST: Set[str] = {
    "sonic-boom",
    "dragon-rage",
    "seismic-toss",
    "night-shade",
    "guillotine",
    "horn-drill",
    "fissure",
    "sheer-cold",
    "hidden-power",
}


# ---------------------------------------------------------------------------
# Data parsing helpers
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class StatChange:
    """Represents a stat stage change applied by a move."""
    stat: str
    stages: int


def parse_stat_changes(raw: str) -> Tuple[StatChange, ...]:
    """Parse raw stat_changes string (semicolon-separated).
    
    Format in CSV: 'attack:+1;defense:+1' or 'defense:-2'.
    Returns a tuple of StatChange objects.
    """
    if not raw or not raw.strip():
        return ()
    changes: List[StatChange] = []
    # Items are separated by ';'
    for item in raw.strip().split(";"):
        item = item.strip()
        if not item:
            continue
        if ":" in item:
            stat, val_str = item.split(":", 1)
            val_str = val_str.strip().replace("+", "")
            try:
                stages = int(val_str)
                changes.append(StatChange(stat=stat.strip(), stages=stages))
            except ValueError:
                continue
    return tuple(changes)


def parse_methods(raw: str) -> Tuple[str, ...]:
    """Parse pipe-separated learn methods string (e.g. 'level-up|machine')."""
    if not raw or not raw.strip():
        return ()
    return tuple(m.strip() for m in raw.strip().split("|") if m.strip())


def _parse_opt_float(val: str) -> Optional[float]:
    if not val or not val.strip():
        return None
    try:
        return float(val.strip())
    except ValueError:
        return None


def _parse_opt_int(val: str) -> Optional[int]:
    f = _parse_opt_float(val)
    return int(f) if f is not None else None


# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Pokemon:
    """Represents a Pokémon species / form in Gen 4."""
    pokemon_id: int
    species_id: int
    identifier: str
    name: str
    is_default_form: bool
    generation: int
    type1: str
    type2: Optional[str]
    hp: int
    attack: int
    defense: int
    sp_atk: int
    sp_def: int
    speed: int
    bst: int
    is_legendary: bool
    is_mythical: bool
    is_baby: bool
    fully_evolved: bool
    cost: int = 0

    @property
    def types(self) -> Tuple[str, ...]:
        """Return non-empty elemental types."""
        if self.type2:
            return (self.type1, self.type2)
        return (self.type1,)


@dataclass(frozen=True)
class Move:
    """Represents a move in Gen 4."""
    move_id: int
    identifier: str
    name: str
    introduced_gen: int
    type: str
    category: str  # 'physical', 'special', 'status'
    power: Optional[int]
    accuracy: Optional[int]
    pp: int
    priority: int
    target: str
    effect_category: str
    ailment: Optional[str]
    ailment_chance: int
    flinch_chance: int
    stat_changes: Tuple[StatChange, ...]
    stat_chance: int
    min_hits: Optional[int]
    max_hits: Optional[int]
    drain: int
    healing: int
    crit_rate: int
    needs_special_handling: bool
    learnable_in_gen4: bool


@dataclass
class TypeChart:
    """Gen 4 Type effectiveness lookup table (17 types)."""
    _chart: Dict[Tuple[str, str], float] = field(default_factory=dict)
    # fastsim: memo of type_effectiveness keyed on (move_type, tuple(defender_types)); cleared on set_factor.
    _memo: Dict[Tuple[str, Tuple[str, ...]], float] = field(default_factory=dict, repr=False, compare=False)

    def set_factor(self, attacking_type: str, defending_type: str, factor_percent: float) -> None:
        """Store damage factor multiplier (factor_percent / 100.0)."""
        self._chart[(attacking_type.strip().lower(), defending_type.strip().lower())] = factor_percent / 100.0
        self._memo.clear()

    def effectiveness(self, move_type: str, defending_type: str) -> float:
        """Lookup effectiveness of move_type against defending_type.
        
        Neutral (1.0) is returned if combination is unknown.
        """
        key = (move_type.strip().lower(), defending_type.strip().lower())
        return self._chart.get(key, 1.0)

    def type_effectiveness(self, move_type: str, defender_types: Sequence[str]) -> float:
        """Calculate combined damage multiplier across all defender types.
        
        Multiplies effectiveness across each non-empty type.
        Example: electric vs [water, flying] -> 2.0 * 2.0 = 4.0.
        """
        key = (move_type, tuple(defender_types))
        r = self._memo.get(key)
        if r is not None:
            return r
        mult = 1.0
        for dt in defender_types:
            if dt and dt.strip():
                mult *= self.effectiveness(move_type, dt)
        self._memo[key] = mult
        return mult


@dataclass
class GameData:
    """Aggregated container holding all loaded game data."""
    pokemon: Dict[str, Pokemon]
    moves: Dict[str, Move]
    learnsets: Dict[str, Set[str]]  # pokemon_identifier -> set of move identifiers
    learnset_details: Dict[Tuple[str, str], Tuple[str, ...]]  # (pokemon, move) -> methods
    type_chart: TypeChart
    costs: Dict[str, int]  # pokemon_identifier -> cost

    def type_effectiveness(self, move_type: str, defender_types: Sequence[str]) -> float:
        """Convenience method delegating to internal TypeChart."""
        return self.type_chart.type_effectiveness(move_type, defender_types)

    def is_move_supported(self, move_identifier: str) -> bool:
        """Check whether a move is supported in the simulator."""
        move = self.moves.get(move_identifier.strip().lower())
        if move is None:
            return False
        return is_move_supported(move)

    def supported_moves(self) -> Set[str]:
        """Return the set of all supported move identifiers."""
        return {
            m.identifier for m in self.moves.values() if is_move_supported(m)
        }


# ---------------------------------------------------------------------------
# Move Support Rule (SINGLE SOURCE OF TRUTH: config/unsupported_moves.json)
# ---------------------------------------------------------------------------
_UNSUPPORTED_MOVES: Optional[Set[str]] = None


def load_unsupported_moves(config_path: Optional[Union[str, Path]] = None) -> Set[str]:
    """Load unsupported moves from config/unsupported_moves.json.
    
    config/unsupported_moves.json is the SINGLE source of truth for unsupported moves.
    """
    global _UNSUPPORTED_MOVES
    if config_path is not None:
        p = Path(config_path)
    else:
        p = CONFIG_DIR / "unsupported_moves.json"

    with open(p, "r", encoding="utf-8") as f:
        data = json.load(f)
    moves_list = data.get("unsupported_moves", data) if isinstance(data, dict) else data
    _UNSUPPORTED_MOVES = {m.strip().lower() for m in moves_list}
    return _UNSUPPORTED_MOVES


def get_unsupported_moves() -> Set[str]:
    """Return the cached set of unsupported move identifiers."""
    global _UNSUPPORTED_MOVES
    if _UNSUPPORTED_MOVES is None:
        _UNSUPPORTED_MOVES = load_unsupported_moves()
    return _UNSUPPORTED_MOVES


def is_move_supported(move: Union[Move, str]) -> bool:
    """Check whether a move is supported in the simulator.
    
    Reads directly from config/unsupported_moves.json, which is the SINGLE source of truth.
    """
    ident = move.identifier if isinstance(move, Move) else move
    ident = ident.strip().lower()
    if ident in get_unsupported_moves():
        return False
    if isinstance(move, Move) and not move.learnable_in_gen4:
        return False
    return True


# Global cached game data instance for standalone convenience functions
_GLOBAL_DATA: Optional[GameData] = None


def supported_moves(data: Optional[GameData] = None) -> Set[str]:
    """Return the set of all move identifiers supported by the simulator.
    
    If data is not provided, loads data from the default directory.
    """
    global _GLOBAL_DATA
    if data is None:
        if _GLOBAL_DATA is None:
            _GLOBAL_DATA = load_all()
        data = _GLOBAL_DATA
    return data.supported_moves()


def type_effectiveness(move_type: str, defender_types: Sequence[str], type_chart: Optional[TypeChart] = None) -> float:
    """Damage-factor lookup that multiplies across both defender types.
    
    Factors in CSV are in percent (100 = neutral / 1.0x).
    """
    global _GLOBAL_DATA
    if type_chart is None:
        if _GLOBAL_DATA is None:
            _GLOBAL_DATA = load_all()
        type_chart = _GLOBAL_DATA.type_chart
    return type_chart.type_effectiveness(move_type, defender_types)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------
def load_all(data_dir: Union[str, Path] = DATA_DIR) -> GameData:
    """Load all 5 CSV files from data_dir and return a GameData instance."""
    path = Path(data_dir)
    if not path.is_dir():
        raise FileNotFoundError(f"Data directory not found: {data_dir}")

    # 1. Load Costs
    costs_path = path / "costs.csv"
    costs: Dict[str, int] = {}
    with open(costs_path, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ident = row["identifier"].strip().lower()
            costs[ident] = int(row["cost"].strip())

    # 2. Load Pokémon
    pokemon_path = path / "pokemon.csv"
    pokemon_dict: Dict[str, Pokemon] = {}
    with open(pokemon_path, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ident = row["identifier"].strip().lower()
            p = Pokemon(
                pokemon_id=int(row["pokemon_id"]),
                species_id=int(row["species_id"]),
                identifier=ident,
                name=row["name"].strip(),
                is_default_form=(row["is_default_form"].strip() == "1"),
                generation=int(row["generation"]),
                type1=row["type1"].strip().lower(),
                type2=row["type2"].strip().lower() if row["type2"].strip() else None,
                hp=int(row["hp"]),
                attack=int(row["attack"]),
                defense=int(row["defense"]),
                sp_atk=int(row["sp_atk"]),
                sp_def=int(row["sp_def"]),
                speed=int(row["speed"]),
                bst=int(row["bst"]),
                is_legendary=(row["is_legendary"].strip() == "1"),
                is_mythical=(row["is_mythical"].strip() == "1"),
                is_baby=(row["is_baby"].strip() == "1"),
                fully_evolved=(row["fully_evolved"].strip() == "1"),
                cost=costs.get(ident, 0),
            )
            pokemon_dict[ident] = p

    # 3. Load Moves
    moves_path = path / "moves.csv"
    moves_dict: Dict[str, Move] = {}
    with open(moves_path, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            ident = row["identifier"].strip().lower()
            m = Move(
                move_id=int(row["move_id"]),
                identifier=ident,
                name=row["name"].strip(),
                introduced_gen=int(row["introduced_gen"]),
                type=row["type"].strip().lower(),
                category=row["category"].strip().lower(),
                power=_parse_opt_int(row["power"]),
                accuracy=_parse_opt_int(row["accuracy"]),
                pp=_parse_opt_int(row["pp"]) or 0,
                priority=int(row["priority"].strip() or 0),
                target=row["target"].strip().lower(),
                effect_category=row["effect_category"].strip().lower(),
                ailment=row["ailment"].strip().lower() if row["ailment"].strip() else None,
                ailment_chance=int(row["ailment_chance"].strip() or 0),
                flinch_chance=int(row["flinch_chance"].strip() or 0),
                stat_changes=parse_stat_changes(row["stat_changes"]),
                stat_chance=int(row["stat_chance"].strip() or 0),
                min_hits=_parse_opt_int(row["min_hits"]),
                max_hits=_parse_opt_int(row["max_hits"]),
                drain=int(row["drain"].strip() or 0),
                healing=int(row["healing"].strip() or 0),
                crit_rate=int(row["crit_rate"].strip() or 0),
                needs_special_handling=(row["needs_special_handling"].strip() == "1"),
                learnable_in_gen4=(row["learnable_in_gen4"].strip() == "1"),
            )
            moves_dict[ident] = m

    # 4. Load Type Chart
    type_chart_path = path / "type_chart.csv"
    type_chart = TypeChart()
    with open(type_chart_path, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            atk = row["attacking_type"].strip().lower()
            dfn = row["defending_type"].strip().lower()
            factor = float(row["damage_factor"].strip())
            type_chart.set_factor(atk, dfn, factor)

    # 5. Load Learnsets
    learnsets_path = path / "learnsets.csv"
    learnsets: Dict[str, Set[str]] = {}
    learnset_details: Dict[Tuple[str, str], Tuple[str, ...]] = {}
    with open(learnsets_path, mode="r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            p_ident = row["pokemon"].strip().lower()
            m_ident = row["move"].strip().lower()
            methods = parse_methods(row["methods"])

            if p_ident not in learnsets:
                learnsets[p_ident] = set()
            learnsets[p_ident].add(m_ident)
            learnset_details[(p_ident, m_ident)] = methods

    return GameData(
        pokemon=pokemon_dict,
        moves=moves_dict,
        learnsets=learnsets,
        learnset_details=learnset_details,
        type_chart=type_chart,
        costs=costs,
    )


# ---------------------------------------------------------------------------
# fastsim: one shared GameData per process (vendor loads 4 identical copies; behavior is the same)
# ---------------------------------------------------------------------------
_SHARED: Optional[GameData] = None


def get_data() -> GameData:
    global _SHARED
    if _SHARED is None:
        from fastsim.keys import register
        _SHARED = load_all()
        register(_SHARED)
    return _SHARED
