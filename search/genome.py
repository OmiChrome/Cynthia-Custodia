"""Team genome for Phase 3 search: 6 ORDERED slots of (species, moves in pilot order), cost <= 40, unique species.

A team is a tuple of 6 (species, (m1, m2, m3, m4)) pairs. Slot 0 is the lead. Move order matters (pilot tie-break =
lowest slot), so it is part of the genome. Legality is checked with the engine's own validator (fastsim copy, bit-exact).
"""
from __future__ import annotations

import json
import random
import sys
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
if str(REPO / "tools") not in sys.path:
    sys.path.insert(0, str(REPO / "tools"))

from common import team_hash  # noqa: E402

BUDGET = 40
Slot = Tuple[str, Tuple[str, ...]]
Team = Tuple[Slot, ...]


class Pool:
    """Species and movesets available to the search (candidates.json + pruned species' best sets)."""

    def __init__(self, cand_path: Path = REPO / "data" / "candidates.json") -> None:
        d = json.load(open(cand_path))
        self.info: Dict[str, dict] = {}
        self.sets: Dict[str, List[Tuple[str, ...]]] = {}
        self.inside: List[str] = []
        self.outside: List[str] = []
        for c in d["candidates"]:
            sp = c["species"]
            self.info[sp] = {"cost": c["cost"], "types": c["types"], "lv50": c["lv50"]}
            self.sets[sp] = [tuple(s["moves"]) for s in c["sets"]]
            self.inside.append(sp)
        from fastsim.runner import _get_data  # engine data (cost table, learnsets, types)
        self.data = _get_data()
        for p in d["pruned"]:
            sp = p["species"]
            if sp in self.info or not p.get("best_set"):
                continue
            pk = self.data.pokemon.get(sp)
            self.info[sp] = {"cost": int(p["cost"]), "types": list(getattr(pk, "types", []) or []), "lv50": None}
            self.sets[sp] = [tuple(p["best_set"])]
            self.outside.append(sp)
        self.cost = {sp: v["cost"] for sp, v in self.info.items()}

    # ------------------------------------------------------------------ helpers
    def move_type(self, move: str) -> str:
        m = self.data.moves.get(move)
        return getattr(m, "type", "?") if m is not None else "?"

    def team_cost(self, team: Team) -> int:
        return sum(self.cost[s] for s, _ in team)

    def random_species(self, rng: random.Random, max_cost: int, exclude: set, p_outside: float = 0.05) -> Optional[str]:
        src = self.outside if (self.outside and rng.random() < p_outside) else self.inside
        opts = [s for s in src if self.cost[s] <= max_cost and s not in exclude]
        if not opts and src is self.outside:
            opts = [s for s in self.inside if self.cost[s] <= max_cost and s not in exclude]
        return rng.choice(opts) if opts else None


@lru_cache(maxsize=200_000)
def _legal_cached(team: Team) -> bool:
    from fastsim.runner import _get_data
    from fastsim.validator import validate_team
    ok, _ = validate_team(to_json(team), data=_get_data())
    return bool(ok)


def to_json(team: Team) -> List[dict]:
    return [{"species": s, "moves": list(m)} for s, m in team]


def from_json(t) -> Team:
    if isinstance(t, dict):
        t = t.get("pokemon", t)
    return tuple((p["species"], tuple(p["moves"])) for p in t)


def legal(pool: Pool, team: Team) -> bool:
    if len(team) != 6 or len({s for s, _ in team}) != 6:
        return False
    if any(s not in pool.cost for s, _ in team) or pool.team_cost(team) > BUDGET:
        return False
    return _legal_cached(team)


def thash(team: Team) -> str:
    return team_hash(to_json(team))


# ---------------------------------------------------------------------- descriptors (MAP-Elites)
LEAD_ROLES = ("ice", "ground", "fighting", "water", "other")


def descriptors(pool: Pool, team: Team) -> Tuple[int, int, int]:
    """(has_slaking 0/1, n slots costing <= 2 (clipped to 3), lead role index by the type of the lead's slot-0 move)."""
    has_slaking = int(any(s == "slaking" for s, _ in team))
    n_cheap = min(3, sum(1 for s, _ in team if pool.cost[s] <= 2))
    lt = pool.move_type(team[0][1][0])
    role = LEAD_ROLES.index(lt) if lt in LEAD_ROLES[:4] else 4
    return (has_slaking, n_cheap, role)


# ---------------------------------------------------------------------- mutations
def _replace(team: Team, i: int, slot: Slot) -> Team:
    t = list(team)
    t[i] = slot
    return tuple(t)


def mut_swap_species(pool: Pool, team: Team, rng: random.Random) -> Optional[Team]:
    i = rng.randrange(6)
    budget_left = BUDGET - pool.team_cost(team) + pool.cost[team[i][0]]
    sp = pool.random_species(rng, budget_left, {s for s, _ in team})
    if sp is None:
        return None
    return _replace(team, i, (sp, rng.choice(pool.sets[sp])))


def mut_swap_species_repair(pool: Pool, team: Team, rng: random.Random) -> Optional[Team]:
    """Insert a species of any affordable-after-repair cost, then downgrade the most expensive other slots to fit."""
    i = rng.randrange(6)
    used = {s for s, _ in team}
    sp = pool.random_species(rng, 14, used)
    if sp is None:
        return None
    t = list(_replace(team, i, (sp, rng.choice(pool.sets[sp]))))
    for _ in range(6):
        over = sum(pool.cost[s] for s, _ in t) - BUDGET
        if over <= 0:
            return tuple(t)
        js = sorted((j for j in range(6) if j != i), key=lambda j: -pool.cost[t[j][0]])
        j = js[0]
        cap = pool.cost[t[j][0]] - over
        rep = pool.random_species(rng, max(1, cap), {s for s, _ in t})
        if rep is None:
            return None
        t[j] = (rep, rng.choice(pool.sets[rep]))
    return tuple(t) if sum(pool.cost[s] for s, _ in t) <= BUDGET else None


def mut_swap_set(pool: Pool, team: Team, rng: random.Random) -> Optional[Team]:
    idx = [i for i in range(6) if len(pool.sets[team[i][0]]) > 1]
    if not idx:
        return None
    i = rng.choice(idx)
    opts = [m for m in pool.sets[team[i][0]] if m != team[i][1]]
    return _replace(team, i, (team[i][0], rng.choice(opts))) if opts else None


def mut_permute_moves(pool: Pool, team: Team, rng: random.Random) -> Optional[Team]:
    i = rng.randrange(6)
    m = list(team[i][1])
    a, b = rng.sample(range(4), 2)
    m[a], m[b] = m[b], m[a]
    return _replace(team, i, (team[i][0], tuple(m)))


def mut_swap_order(pool: Pool, team: Team, rng: random.Random) -> Optional[Team]:
    t = list(team)
    if rng.random() < 0.5:  # change the lead
        j = rng.randrange(1, 6)
        t[0], t[j] = t[j], t[0]
    else:
        a, b = rng.sample(range(6), 2)
        t[a], t[b] = t[b], t[a]
    return tuple(t)


def crossover(pool: Pool, a: Team, b: Team, rng: random.Random) -> Optional[Team]:
    """Uniform slot crossover keeping a's order where possible, then budget/uniqueness repair."""
    out: List[Slot] = []
    used = set()
    for i in range(6):
        pick = a[i] if rng.random() < 0.5 else b[i]
        if pick[0] in used:
            pick = a[i] if pick is b[i] else b[i]
        if pick[0] in used:
            continue
        out.append(pick)
        used.add(pick[0])
    while len(out) < 6:
        left = BUDGET - sum(pool.cost[s] for s, _ in out)
        sp = pool.random_species(rng, max(1, left - (5 - len(out))), used)
        if sp is None:
            return None
        out.append((sp, rng.choice(pool.sets[sp])))
        used.add(sp)
    t = tuple(out)
    return t if pool.team_cost(t) <= BUDGET else None


MUTATIONS = (
    (mut_swap_species, 0.30),
    (mut_swap_species_repair, 0.10),
    (mut_swap_set, 0.20),
    (mut_permute_moves, 0.15),
    (mut_swap_order, 0.25),
)


def mutate(pool: Pool, team: Team, rng: random.Random, n_tries: int = 20) -> Optional[Team]:
    fns, ws = zip(*MUTATIONS)
    for _ in range(n_tries):
        f = rng.choices(fns, ws)[0]
        t = f(pool, team, rng)
        if t is not None and t != team and legal(pool, t):
            return t
    return None
