"""fastsim: hashable cache keys for Pokemon-like and Move-like objects.

A key contains EVERY attribute that stats.calc_stats, damage.calculate_damage and
ai_core.expected_damage read from the object, so two objects with equal keys produce
identical results. Objects owned by the shared GameData (alive for the whole process)
are registered by id() so their key is a single dict lookup; any other object
(cynthia.DummyPokemon, ai_core.DummyMove, ...) gets its key computed from its fields.
"""
from __future__ import annotations

from typing import Any, Dict, List, Tuple

_PK_BY_ID: Dict[int, Tuple] = {}
_MK_BY_ID: Dict[int, Tuple] = {}
_ALIVE: List[Any] = []  # keeps registered objects alive so their id() is never reused


def _pkey_fields(p: Any) -> Tuple:
    return (getattr(p, "identifier", ""), tuple(p.types), p.hp, p.attack, p.defense,
            p.sp_atk, p.sp_def, p.speed)


def _mkey_fields(m: Any) -> Tuple:
    return (m.identifier, m.type, m.category, m.power, getattr(m, "accuracy", None),
            getattr(m, "crit_rate", 0), getattr(m, "min_hits", 1), getattr(m, "max_hits", 1))


def pkey(p: Any) -> Tuple:
    k = _PK_BY_ID.get(id(p))
    if k is None:
        k = _pkey_fields(p)
    return k


def mkey(m: Any) -> Tuple:
    k = _MK_BY_ID.get(id(m))
    if k is None:
        k = _mkey_fields(m)
    return k


def register(data: Any) -> None:
    """Register the immutable Pokemon/Move objects of a GameData instance."""
    _ALIVE.append(data)
    for p in data.pokemon.values():
        _ALIVE.append(p)
        _PK_BY_ID[id(p)] = _pkey_fields(p)
    for m in data.moves.values():
        _ALIVE.append(m)
        _MK_BY_ID[id(m)] = _mkey_fields(m)
