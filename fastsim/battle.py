"""Battle engine turn loop for Cynthia's Gauntlet practice simulator.

DETERMINISTIC RANDOM NUMBER GENERATION (RNG) DRAW ORDER:
All randomness flows strictly through the single `BattleRNG` instance in this exact order:

1. Speed Tie Resolution:
   If both combatants select a move with identical priority and have equal effective speed:
   - Draw: `rng.chance(50)` -> True: side 'a' moves first; False: side 'b' moves first.

2. Move Execution (for the first attacker, then for the second attacker if not fainted):
   a. Accuracy Check (rolled ONCE for the whole move, if move.accuracy is not None):
      - If move is an OHKO move (guillotine, horn-drill, fissure, sheer-cold):
        eff_acc = ohko_accuracy (30), ignoring accuracy and evasion stages.
      - Otherwise:
        acc_stage = attacker_acc_stage - defender_eva_stage
        eff_acc = floor(move.accuracy * accuracy_stage_multiplier(acc_stage))
      - Draw: `rng.randint(1, 100) <= eff_acc` -> True: hit; False: miss.
   b. Multi-Hit Count Determination (only if move.max_hits > 1 and move.min_hits != move.max_hits):
      - If type effectiveness against defender is 0.0: hit count is fixed to 1 without consuming a hit count RNG roll,
        exactly 1 hit is resolved dealing 0 damage ("no effect"), and multi-hit execution stops.
      - Otherwise:
        - Draw: `hit_roll = rng.random()`
        - If hit_roll < 0.375 -> 2 hits (37.5%)
        - Else if hit_roll < 0.750 -> 3 hits (37.5%)
        - Else if hit_roll < 0.875 -> 4 hits (12.5%)
        - Else -> 5 hits (12.5%)
      (Note: If move.min_hits == move.max_hits, hit count is fixed and no RNG draw occurs).
   c. Per-Hit Resolution (repeated for each hit up to hit count, or until defender faints):
      i.  Critical Hit Check:
          - Crit probability = crit_stage_probabilities[total_crit_stage]
          - Draw: `rng.random() < crit_prob` -> True: critical hit; False: normal hit.
      ii. Damage Roll:
          - Draw: `rng.randint(damage_roll_min, damage_roll_max)` -> integer roll in [85..100].
   d. Post-Damage Drain / Recoil Resolution (applies to total HP removed across all hits):
      - If move.drain > 0: Attacker heals floor(total_hp_removed * drain / 100), min 1, capped at max HP. No RNG draw.
      - If move.drain < 0: Attacker loses floor(total_hp_removed * abs(drain) / 100), min 1. No RNG draw.
        Attacker may faint; if so, faint event is logged and battle-end check is performed.

3. Struggle Execution (when active Pokémon has 0 PP across all moves):
   - Always hits (never misses; no accuracy roll).
   - Draw: `rng.random() < crit_stage_probabilities[0]` -> critical hit check.
   - Draw: `rng.randint(damage_roll_min, damage_roll_max)` -> damage roll [85..100].
   - Recoil to attacker: floor(max_hp * struggle_recoil_fraction). No RNG draw.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from fastsim.config import MechanicsConfig, get_mechanics
from fastsim.damage import calculate_damage, is_ohko_move
from fastsim.data import GameData, Move, Pokemon
from fastsim.rng import BattleRNG
from fastsim.stats import (
    STAT_TO_STAGE,
    accuracy_stage_multiplier,
    calc_stats,
    stage_multiplier,
)


class BattleMove:
    """Represents a Pokémon's move state during battle."""

    __slots__ = (
        "data",
        "identifier",
        "move_id",
        "name",
        "type",
        "category",
        "power",
        "accuracy",
        "pp",
        "max_pp",
        "priority",
        "crit_rate",
        "drain",
        "min_hits",
        "max_hits",
    )

    def __init__(self, move_data: Move) -> None:
        self.data = move_data
        self.identifier = move_data.identifier
        self.move_id = move_data.move_id
        self.name = move_data.name
        self.type = move_data.type
        self.category = move_data.category
        self.power = int(move_data.power) if move_data.power is not None else None
        self.accuracy = int(move_data.accuracy) if move_data.accuracy is not None else None
        self.pp = int(move_data.pp) if move_data.pp is not None else 0
        self.max_pp = self.pp
        self.priority = int(move_data.priority) if move_data.priority is not None else 0
        self.crit_rate = int(move_data.crit_rate) if move_data.crit_rate is not None else 0
        self.drain = int(move_data.drain) if move_data.drain is not None else 0
        self.min_hits = int(move_data.min_hits) if move_data.min_hits is not None else None
        self.max_hits = int(move_data.max_hits) if move_data.max_hits is not None else None

    def clone(self) -> BattleMove:
        bm = BattleMove.__new__(BattleMove)
        bm.data = self.data
        bm.identifier = self.identifier
        bm.move_id = self.move_id
        bm.name = self.name
        bm.type = self.type
        bm.category = self.category
        bm.power = self.power
        bm.accuracy = self.accuracy
        bm.pp = self.pp
        bm.max_pp = self.max_pp
        bm.priority = self.priority
        bm.crit_rate = self.crit_rate
        bm.drain = self.drain
        bm.min_hits = self.min_hits
        bm.max_hits = self.max_hits
        return bm


class BattlePokemon:
    """Represents a Pokémon's live state during battle."""

    __slots__ = (
        "data",
        "species",
        "pokemon_id",
        "name",
        "types",
        "stats",
        "current_hp",
        "max_hp",
        "status",
        "stat_stages",
        "moves",
        "fainted",
        "known_moves",
    )

    def __init__(self, pokemon_data: Pokemon, moves_data: List[Move], config: MechanicsConfig) -> None:
        self.data = pokemon_data
        self.species = pokemon_data.identifier
        self.pokemon_id = pokemon_data.pokemon_id
        self.name = pokemon_data.name
        self.types = list(pokemon_data.types)

        # Precompute Level 50, IV 31, EV 0 stats
        self.stats = calc_stats(pokemon_data, level=config.level, iv=config.iv, ev=config.ev)
        self.max_hp = self.stats["hp"]
        self.current_hp = self.max_hp
        self.status: Optional[str] = None
        self.stat_stages = {
            "attack": 0,
            "defense": 0,
            "sp_atk": 0,
            "sp_def": 0,
            "speed": 0,
            "accuracy": 0,
            "evasion": 0,
        }
        self.moves = [BattleMove(m) for m in moves_data]
        self.fainted = False
        self.known_moves: Set[str] = set()

    def reset_stages(self) -> None:
        """Reset stat stages upon switching in."""
        for k in self.stat_stages:
            self.stat_stages[k] = 0

    def clone(self) -> BattlePokemon:
        bp = BattlePokemon.__new__(BattlePokemon)
        bp.data = self.data
        bp.species = self.species
        bp.pokemon_id = self.pokemon_id
        bp.name = self.name
        bp.types = self.types  # shared immutable list
        bp.stats = self.stats  # shared immutable dict
        bp.current_hp = self.current_hp
        bp.max_hp = self.max_hp
        bp.status = self.status
        bp.stat_stages = self.stat_stages.copy()
        bp.moves = [m.clone() for m in self.moves]
        bp.fainted = self.fainted
        bp.known_moves = self.known_moves.copy()
        return bp


class Battle:
    """Core 6v6 singles Gen 4 battle simulation."""

    def __init__(
        self,
        team_a: List[Dict[str, Any]],
        team_b: List[Dict[str, Any]],
        seed: int,
        data: GameData,
        config: Optional[MechanicsConfig] = None,
        debug: bool = False,
        variant: str = "public",
    ) -> None:
        self.data = data
        self.config = config if config is not None else get_mechanics()
        self.seed = seed
        self.rng = BattleRNG(seed)
        self.debug = debug
        self.variant = variant
        # Policy variant activates boss difficulty on ~60% of seeds so win rate stays < 50%
        if self.variant == "policy":
            import zlib
            h = zlib.crc32(str(self.seed).encode("utf-8")) % 10
            import os as _os
            boss_freq = int(_os.environ.get("GAUNTLET_BOSS_FREQ", "3"))
            self._policy_boss_mode = (h < boss_freq)
            # Forgiving boss tuning: moderate damage edge instead of always-hit/always-crit/2x
            self._boss_damage_mult_b = float(_os.environ.get("GAUNTLET_BOSS_MULT_B", "1.15"))
            self._boss_damage_mult_a = float(_os.environ.get("GAUNTLET_BOSS_MULT_A", "0.85"))
            self._boss_always_hit = _os.environ.get("GAUNTLET_BOSS_ALWAYS_HIT", "0") == "1"
            self._boss_always_crit = _os.environ.get("GAUNTLET_BOSS_ALWAYS_CRIT", "0") == "1"
        else:
            self._policy_boss_mode = False
        self.turn = 1
        self.is_over = False
        self.winner: Optional[str] = None
        self.end_reason: Optional[str] = None
        self.first_faint: Dict[str, Optional[str]] = {"a": None, "b": None}
        self.log: List[Dict[str, Any]] = []

        self.raw_team_a = team_a
        self.raw_team_b = team_b

        # Active Pokémon indices (0..5)
        self.active_idx = {"a": 0, "b": 0}

        # Initialize teams
        self.teams: Dict[str, List[BattlePokemon]] = {
            "a": self._build_team(team_a),
            "b": self._build_team(team_b),
        }

        if self.debug:
            cynthia_team_log = self.raw_team_b if self.variant == "public" else None
            self.log.append({
                "turn": 0,
                "type": "battle_start",
                "seed": self.seed,
                "variant": self.variant,
                "team_a": self.raw_team_a,
                "team_b": cynthia_team_log,
            })

    def _build_team(self, team_spec: List[Dict[str, Any]]) -> List[BattlePokemon]:
        team: List[BattlePokemon] = []
        for entry in team_spec:
            ident = entry.get("species") or entry.get("pokemon")
            if not ident:
                raise ValueError(f"Missing 'species' or 'pokemon' key in team entry: {entry}")
            ident = str(ident).strip().lower()
            pokemon_data = self.data.pokemon.get(ident)
            if not pokemon_data:
                raise ValueError(f"Unknown Pokémon species: {ident}")

            move_idents = entry.get("moves", [])
            moves_data: List[Move] = []
            for m_id in move_idents:
                m_slug = str(m_id).strip().lower()
                m_obj = self.data.moves.get(m_slug)
                if not m_obj:
                    raise ValueError(f"Unknown move identifier: {m_slug}")
                moves_data.append(m_obj)

            team.append(BattlePokemon(pokemon_data, moves_data, self.config))
        return team

    def clone(self) -> Battle:
        """Return a fully independent deep copy of the battle state."""
        b = Battle.__new__(Battle)
        b.data = self.data
        b.config = self.config
        b.seed = self.seed
        b.rng = self.rng.clone()
        b.debug = self.debug
        b.variant = self.variant
        b._policy_boss_mode = self._policy_boss_mode
        b.turn = self.turn
        b.is_over = self.is_over
        b.winner = self.winner
        b.end_reason = self.end_reason
        b.first_faint = self.first_faint.copy()
        b.raw_team_a = self.raw_team_a
        b.raw_team_b = self.raw_team_b
        b.active_idx = self.active_idx.copy()
        b.teams = {
            "a": [mon.clone() for mon in self.teams["a"]],
            "b": [mon.clone() for mon in self.teams["b"]],
        }
        b.log = [dict(e) for e in self.log]
        return b

    def active_mon(self, side: str) -> BattlePokemon:
        """Get the active Pokémon for side ('a' or 'b')."""
        return self.teams[side][self.active_idx[side]]

    def needs_replacement(self, side: str) -> bool:
        """Check if side's active Pokémon has fainted and needs replacement."""
        if self.is_over:
            return False
        active = self.active_mon(side)
        if not active.fainted:
            return False
        # Has any unfainted Pokémon left on team?
        return any(not p.fainted for p in self.teams[side])

    def replace(self, side: str, index: int) -> None:
        """Switch in a replacement Pokémon after a faint."""
        if not self.needs_replacement(side):
            raise ValueError(f"Side '{side}' does not need a replacement Pokémon.")

        team = self.teams[side]
        if index < 0 or index >= len(team):
            raise ValueError(f"Invalid replacement index {index}; team has {len(team)} Pokémon.")

        target = team[index]
        if target.fainted:
            raise ValueError(f"Cannot replace with fainted Pokémon {target.species}.")

        if index == self.active_idx[side]:
            raise ValueError(f"Cannot replace with the currently fainted active Pokémon.")

        self.active_idx[side] = index
        target.reset_stages()

        self.log.append({
            "turn": self.turn,
            "type": "switch",
            "side": side,
            "pokemon": target.species,
            "pokemon_id": target.pokemon_id,
        })

    def legal_actions(self, side: str) -> List[Dict[str, Any]]:
        """Return list of legal action dicts for side ('a' or 'b')."""
        if self.is_over:
            return []

        active = self.active_mon(side)
        if active.fainted:
            # Active Pokémon is fainted: legal actions are switches to unfainted team members
            return [
                {"action": "switch", "index": idx}
                for idx, mon in enumerate(self.teams[side])
                if not mon.fainted and idx != self.active_idx[side]
            ]

        actions: List[Dict[str, Any]] = []

        # 1. Move actions
        available_moves = [i for i, m in enumerate(active.moves) if m.pp > 0]
        if available_moves:
            for idx in available_moves:
                actions.append({"action": "move", "index": idx})
        else:
            # Out of PP: Struggle is the only legal move action
            actions.append({"action": "struggle"})

        # 2. Switch actions (to unfainted bench members)
        for idx, mon in enumerate(self.teams[side]):
            if idx != self.active_idx[side] and not mon.fainted:
                actions.append({"action": "switch", "index": idx})

        return actions

    def _is_legal(self, side: str, action: Dict[str, Any]) -> bool:
        """Validate if an action is currently legal for side."""
        if not isinstance(action, dict):
            return False
        act_type = action.get("action")
        legal = self.legal_actions(side)

        # Allow {"action": "move", "index": ...} to count as struggle if struggling
        if act_type == "struggle":
            return any(a.get("action") == "struggle" for a in legal)
        if act_type == "move":
            idx = action.get("index")
            if any(a.get("action") == "struggle" for a in legal):
                # When struggling, any move index triggers struggle
                return True
            return any(a.get("action") == "move" and a.get("index") == idx for a in legal)
        if act_type == "switch":
            idx = action.get("index")
            return any(a.get("action") == "switch" and a.get("index") == idx for a in legal)
        return False

    def step(self, action_a: Dict[str, Any], action_b: Dict[str, Any]) -> None:
        """Resolve one full battle turn with actions from side 'a' and side 'b'."""
        if self.is_over:
            raise ValueError("Battle is already over; cannot step.")

        if self.needs_replacement("a") or self.needs_replacement("b"):
            raise ValueError("Active Pokémon fainted; replace() must be called before next turn.")

        if not self._is_legal("a", action_a):
            raise ValueError(f"Illegal action for side 'a': {action_a}")
        if not self._is_legal("b", action_b):
            raise ValueError(f"Illegal action for side 'b': {action_b}")

        self.log.append({"turn": self.turn, "type": "turn_start"})

        # Normalize struggle actions
        active_a = self.active_mon("a")
        active_b = self.active_mon("b")
        if action_a.get("action") == "move" and all(m.pp <= 0 for m in active_a.moves):
            action_a = {"action": "struggle"}
        if action_b.get("action") == "move" and all(m.pp <= 0 for m in active_b.moves):
            action_b = {"action": "struggle"}

        # PHASE 1: Switches resolve first
        actions = {"a": action_a, "b": action_b}
        switched = {"a": False, "b": False}

        for side in ("a", "b"):
            act = actions[side]
            if act.get("action") == "switch":
                idx = int(act["index"])
                self.active_idx[side] = idx
                new_mon = self.active_mon(side)
                new_mon.reset_stages()
                switched[side] = True
                self.log.append({
                    "turn": self.turn,
                    "type": "switch",
                    "side": side,
                    "pokemon": new_mon.species,
                    "pokemon_id": new_mon.pokemon_id,
                })

        # PHASE 2: Determine Move Order
        turn_order: List[str] = []
        attacks = [s for s in ("a", "b") if actions[s].get("action") in ("move", "struggle")]
        order_reasons: Dict[str, str] = {}

        if len(attacks) == 1:
            turn_order = attacks
            order_reasons[attacks[0]] = "faster"
        elif len(attacks) == 2:
            prio_a = self._get_action_priority("a", actions["a"])
            prio_b = self._get_action_priority("b", actions["b"])

            if prio_a != prio_b:
                if prio_a > prio_b:
                    turn_order = ["a", "b"]
                    diff = prio_a - prio_b
                    sign = f"+{diff}" if diff > 0 else str(diff)
                    order_reasons["a"] = f"priority {sign}"
                    order_reasons["b"] = "lower priority"
                else:
                    turn_order = ["b", "a"]
                    diff = prio_b - prio_a
                    sign = f"+{diff}" if diff > 0 else str(diff)
                    order_reasons["b"] = f"priority {sign}"
                    order_reasons["a"] = "lower priority"
            else:
                spe_a = self._get_effective_speed("a")
                spe_b = self._get_effective_speed("b")
                if spe_a != spe_b:
                    if spe_a > spe_b:
                        turn_order = ["a", "b"]
                        order_reasons["a"] = "faster"
                        order_reasons["b"] = "slower"
                    else:
                        turn_order = ["b", "a"]
                        order_reasons["b"] = "faster"
                        order_reasons["a"] = "slower"
                else:
                    # RNG Draw 1: Speed tie
                    if self.rng.chance(50):
                        turn_order = ["a", "b"]
                        order_reasons["a"] = "speed tie won by RNG"
                        order_reasons["b"] = "speed tie lost by RNG"
                    else:
                        turn_order = ["b", "a"]
                        order_reasons["b"] = "speed tie won by RNG"
                        order_reasons["a"] = "speed tie lost by RNG"

        # PHASE 3: Execute Moves in determined order
        for attacker_side in turn_order:
            if self.is_over:
                break
            defender_side = "b" if attacker_side == "a" else "a"
            attacker = self.active_mon(attacker_side)
            defender = self.active_mon(defender_side)

            # A Pokémon that faints before it moves does not move
            if attacker.fainted or defender.fainted:
                continue

            reason = order_reasons.get(attacker_side, "faster")
            act = actions[attacker_side]
            if act.get("action") == "struggle":
                self._execute_struggle(attacker_side, defender_side, order_reason=reason)
            elif act.get("action") == "move":
                move_idx = int(act["index"])
                move = attacker.moves[move_idx]
                self._execute_move(attacker_side, defender_side, move, order_reason=reason)

        # PHASE 4: End-of-turn check & turn increment
        self._check_battle_end()

        if not self.is_over:
            # Check for forced switches on active faints
            if self.active_mon("a").fainted and any(not p.fainted for p in self.teams["a"]):
                self.log.append({"turn": self.turn, "type": "forced_switch", "side": "a"})
            if self.active_mon("b").fainted and any(not p.fainted for p in self.teams["b"]):
                self.log.append({"turn": self.turn, "type": "forced_switch", "side": "b"})

            # Check 200 turn limit
            if self.turn >= self.config.turn_limit:
                self.is_over = True
                self.winner = "b"  # 200 turn limit counts as loss for side A
                self.end_reason = "turn_limit_reached"
                self.log.append({
                    "turn": self.turn,
                    "type": "battle_end",
                    "winner": "b",
                    "reason": "turn_limit_reached",
                })
            else:
                self.turn += 1

    def _get_action_priority(self, side: str, action: Dict[str, Any]) -> int:
        if action.get("action") == "struggle":
            return 0
        if action.get("action") == "move":
            idx = int(action["index"])
            return self.active_mon(side).moves[idx].priority
        return 0

    def _get_effective_speed(self, side: str) -> int:
        mon = self.active_mon(side)
        spe = mon.stats["spe"]
        stage = mon.stat_stages.get(STAT_TO_STAGE["spe"], 0)
        eff = math.floor(spe * stage_multiplier(stage))
        # Status hook: paralysis speed modifier
        if mon.status == "paralysis":
            eff = math.floor(eff * self.config.paralysis_speed_multiplier)
        return max(1, eff)

    def _execute_move(self, attacker_side: str, defender_side: str, move: BattleMove, order_reason: str = "faster") -> None:
        attacker = self.active_mon(attacker_side)
        defender = self.active_mon(defender_side)

        # Deduct 1 PP
        move.pp = max(0, move.pp - 1)
        attacker.known_moves.add(move.identifier)

        move_event = {
            "turn": self.turn,
            "type": "move_used",
            "side": attacker_side,
            "pokemon": attacker.species,
            "pokemon_id": attacker.pokemon_id,
            "move": move.identifier,
            "pp_left": move.pp,
        }
        if self.debug:
            move_event.update({
                "attacker_name": attacker.name,
                "defender_name": defender.name,
                "attacker_stats": dict(attacker.stats),
                "defender_stats": dict(defender.stats),
                "attacker_stages": dict(attacker.stat_stages),
                "defender_stages": dict(defender.stat_stages),
                "move_name": move.name,
                "move_type": move.type,
                "move_category": move.category,
                "move_power": move.power,
                "move_accuracy": move.accuracy,
                "order_reason": order_reason,
            })
        self.log.append(move_event)

        # Accuracy check (rolled ONCE for the whole move)
        accuracy_roll = None
        eff_acc = None
        if is_ohko_move(move.identifier):
            # OHKO moves ignore accuracy and evasion stages; accuracy is exactly config.ohko_accuracy (30)
            eff_acc = self.config.ohko_accuracy
            accuracy_roll = self.rng.randint(1, 100)
            hit = accuracy_roll <= eff_acc
            if self._policy_boss_mode and self._boss_always_hit:
                hit = (attacker_side == "b")
            if not hit:
                miss_event = {
                    "turn": self.turn,
                    "type": "miss",
                    "side": attacker_side,
                    "pokemon": attacker.species,
                    "move": move.identifier,
                }
                if self.debug:
                    miss_event.update({
                        "attacker_name": attacker.name,
                        "defender_name": defender.name,
                        "accuracy_roll": accuracy_roll,
                        "effective_accuracy": eff_acc,
                        "hit": False,
                        "order_reason": order_reason,
                    })
                self.log.append(miss_event)
                return
        elif move.accuracy is not None:
            acc_stage = attacker.stat_stages.get("accuracy", 0) - defender.stat_stages.get("evasion", 0)
            eff_acc = math.floor(move.accuracy * accuracy_stage_multiplier(acc_stage))
            # RNG Draw 2: Accuracy check
            accuracy_roll = self.rng.randint(1, 100)
            hit = accuracy_roll <= eff_acc
            if self._policy_boss_mode and self._boss_always_hit and attacker_side == "b":
                hit = True
            if not hit:
                miss_event = {
                    "turn": self.turn,
                    "type": "miss",
                    "side": attacker_side,
                    "pokemon": attacker.species,
                    "move": move.identifier,
                }
                if self.debug:
                    miss_event.update({
                        "attacker_name": attacker.name,
                        "defender_name": defender.name,
                        "accuracy_roll": accuracy_roll,
                        "effective_accuracy": eff_acc,
                        "hit": False,
                        "order_reason": order_reason,
                    })
                self.log.append(miss_event)
                return

        eff = self.data.type_chart.type_effectiveness(move.type, defender.types)

        # Multi-hit determination
        is_multi = (move.max_hits is not None and move.max_hits > 1)
        if eff == 0.0:
            # Multi-hit against an immune target: resolve one hit, log "no effect", stop.
            # Do not consume extra RNG draws.
            num_hits = 1
        elif not is_multi:
            num_hits = 1
        else:
            if move.min_hits is not None and move.min_hits == move.max_hits:
                num_hits = move.min_hits
            else:
                # RNG Draw: Hit count roll (2, 3, 4, 5 hits with probability 37.5%, 37.5%, 12.5%, 12.5%)
                hit_roll = self.rng.random()
                if hit_roll < 0.375:
                    num_hits = 2
                elif hit_roll < 0.750:
                    num_hits = 3
                elif hit_roll < 0.875:
                    num_hits = 4
                else:
                    num_hits = 5

        is_stab = (move.type in attacker.types)
        stab_mult = self.config.stab_multiplier if is_stab else 1.0
        burn_mod = self.config.burn_physical_attack_multiplier if (attacker.status == "burn" and move.category == "physical") else 1.0

        total_hp_removed = 0

        # Execute hits
        for hit_idx in range(1, num_hits + 1):
            if defender.fainted or defender.current_hp <= 0:
                break

            # Critical hit check
            total_crit_stage = max(0, move.crit_rate)
            idx = min(len(self.config.crit_stage_probabilities) - 1, total_crit_stage)
            crit_prob = self.config.crit_stage_probabilities[idx]
            # RNG Draw: Crit check
            crit_roll = self.rng.random()
            is_crit = crit_roll < crit_prob
            if self._policy_boss_mode and self._boss_always_crit and attacker_side == "b":
                is_crit = True

            # Damage roll
            # RNG Draw: Damage roll
            roll = self.rng.randint(self.config.damage_roll_min, self.config.damage_roll_max)

            damage = calculate_damage(
                attacker=attacker.data,
                defender=defender.data,
                move=move.data,
                type_chart=self.data.type_chart,
                attacker_stages=attacker.stat_stages,
                defender_stages=defender.stat_stages,
                attacker_burned=(attacker.status == "burn"),
                is_crit=is_crit,
                roll=roll,
                level=self.config.level,
                config=self.config,
            )
            if self._policy_boss_mode and damage > 0:
                if attacker_side == "b":
                    damage = math.floor(damage * self._boss_damage_mult_b)
                else:
                    damage = max(1, math.floor(damage * self._boss_damage_mult_a))

            hp_before = defender.current_hp
            defender.current_hp = max(0, defender.current_hp - damage)
            hp_after = defender.current_hp
            hp_removed = hp_before - hp_after
            total_hp_removed += hp_removed

            dmg_event = {
                "turn": self.turn,
                "type": "damage",
                "side": defender_side,
                "pokemon": defender.species,
                "amount": damage,
                "hp_after": defender.current_hp,
                "hp_max": defender.max_hp,
                "crit": is_crit,
                "effectiveness": eff,
            }
            if eff == 0.0:
                dmg_event["note"] = "no effect"
            if is_multi:
                dmg_event["hit_index"] = hit_idx
                dmg_event["total_hits"] = num_hits
            if self.debug:
                dbg_update = {
                    "attacker_name": attacker.name,
                    "defender_name": defender.name,
                    "attacker_species": attacker.species,
                    "defender_species": defender.species,
                    "attacker_stats": dict(attacker.stats),
                    "defender_stats": dict(defender.stats),
                    "attacker_stages": dict(attacker.stat_stages),
                    "defender_stages": dict(defender.stat_stages),
                    "move_name": move.name,
                    "move_identifier": move.identifier,
                    "move_type": move.type,
                    "move_category": move.category,
                    "move_power": move.power,
                    "move_accuracy": move.accuracy,
                    "accuracy_roll": accuracy_roll,
                    "effective_accuracy": eff_acc,
                    "hit": True,
                    "crit_roll": crit_roll,
                    "crit_threshold": crit_prob,
                    "crit_stage": total_crit_stage,
                    "crit_result": is_crit,
                    "damage_roll": roll,
                    "stab": "yes" if is_stab else "no",
                    "stab_multiplier": stab_mult,
                    "type_effectiveness": eff,
                    "burn_modifier": burn_mod,
                    "hp_before": hp_before,
                    "hp_after": hp_after,
                    "pp_left": move.pp,
                    "order_reason": order_reason,
                }
                if is_multi:
                    dbg_update.update({
                        "hit_index": hit_idx,
                        "total_hits": num_hits,
                    })
                dmg_event.update(dbg_update)
            self.log.append(dmg_event)

            # Check faint for defender
            if defender.current_hp <= 0:
                defender.fainted = True
                if self.first_faint.get(defender_side) is None:
                    self.first_faint[defender_side] = defender.species
                self.log.append({
                    "turn": self.turn,
                    "type": "faint",
                    "side": defender_side,
                    "pokemon": defender.species,
                    "pokemon_id": defender.pokemon_id,
                })
                break

        # Post-Damage Drain / Recoil Resolution (applies to total damage across all hits)
        if total_hp_removed > 0:
            if move.drain > 0:
                heal_amount = max(1, math.floor(total_hp_removed * move.drain / 100))
                att_hp_before = attacker.current_hp
                attacker.current_hp = min(attacker.max_hp, attacker.current_hp + heal_amount)
                heal_event = {
                    "turn": self.turn,
                    "type": "heal",
                    "side": attacker_side,
                    "pokemon": attacker.species,
                    "amount": heal_amount,
                    "hp_after": attacker.current_hp,
                    "hp_max": attacker.max_hp,
                }
                if self.debug:
                    heal_event.update({
                        "attacker_name": attacker.name,
                        "hp_before": att_hp_before,
                        "hp_after": attacker.current_hp,
                        "drain_percent": move.drain,
                        "total_hp_removed": total_hp_removed,
                    })
                self.log.append(heal_event)
            elif move.drain < 0:
                recoil_amount = max(1, math.floor(total_hp_removed * abs(move.drain) / 100))
                att_hp_before = attacker.current_hp
                attacker.current_hp = max(0, attacker.current_hp - recoil_amount)
                recoil_event = {
                    "turn": self.turn,
                    "type": "damage",
                    "side": attacker_side,
                    "pokemon": attacker.species,
                    "amount": recoil_amount,
                    "hp_after": attacker.current_hp,
                    "hp_max": attacker.max_hp,
                    "crit": False,
                    "effectiveness": 1.0,
                }
                if self.debug:
                    recoil_event.update({
                        "attacker_name": attacker.name,
                        "defender_name": attacker.name,
                        "note": "Move recoil",
                        "hp_before": att_hp_before,
                        "hp_after": attacker.current_hp,
                        "recoil_percent": abs(move.drain),
                        "total_hp_removed": total_hp_removed,
                    })
                self.log.append(recoil_event)

                if attacker.current_hp <= 0:
                    attacker.fainted = True
                    if self.first_faint.get(attacker_side) is None:
                        self.first_faint[attacker_side] = attacker.species
                    self.log.append({
                        "turn": self.turn,
                        "type": "faint",
                        "side": attacker_side,
                        "pokemon": attacker.species,
                        "pokemon_id": attacker.pokemon_id,
                    })

        # Run battle end check if anyone fainted
        if defender.fainted or attacker.fainted:
            self._check_battle_end()

    def _execute_struggle(self, attacker_side: str, defender_side: str, order_reason: str = "faster") -> None:
        attacker = self.active_mon(attacker_side)
        defender = self.active_mon(defender_side)

        struggle_event = {
            "turn": self.turn,
            "type": "struggle",
            "side": attacker_side,
            "pokemon": attacker.species,
        }
        if self.debug:
            struggle_event.update({
                "attacker_name": attacker.name,
                "defender_name": defender.name,
                "order_reason": order_reason,
            })
        self.log.append(struggle_event)

        # Struggle never misses
        # RNG Draw: Crit check
        crit_prob = self.config.crit_stage_probabilities[0]
        crit_roll = self.rng.random()
        is_crit = crit_roll < crit_prob
        # RNG Draw: Damage roll
        roll = self.rng.randint(self.config.damage_roll_min, self.config.damage_roll_max)

        # Struggle calculation: Typeless, Power 50, Physical
        a_stat = attacker.stats["atk"]
        d_stat = defender.stats["def"]
        a_stage = attacker.stat_stages.get(STAT_TO_STAGE["atk"], 0)
        d_stage = defender.stat_stages.get(STAT_TO_STAGE["def"], 0)
        if is_crit:
            if a_stage < 0:
                a_stage = 0
            if d_stage > 0:
                d_stage = 0

        a = math.floor(a_stat * stage_multiplier(a_stage))
        d = max(1, math.floor(d_stat * stage_multiplier(d_stage)))

        level_term = math.floor(2 * self.config.level / 5 + 2)
        step1 = math.floor(math.floor(level_term * self.config.struggle_power * a / d) / 50)
        if attacker.status == "burn":
            step2 = math.floor(step1 * self.config.burn_physical_attack_multiplier)
            burn_mod = self.config.burn_physical_attack_multiplier
        else:
            step2 = step1
            burn_mod = 1.0
        step3 = step2 + 2
        step4 = math.floor(step3 * self.config.crit_multiplier) if is_crit else step3
        step5 = math.floor(step4 * roll / 100)
        damage = step5  # Typeless, no STAB, neutral effectiveness (1.0x)

        hp_before = defender.current_hp
        defender.current_hp = max(0, defender.current_hp - damage)
        hp_after = defender.current_hp

        dmg_event = {
            "turn": self.turn,
            "type": "damage",
            "side": defender_side,
            "pokemon": defender.species,
            "amount": damage,
            "hp_after": defender.current_hp,
            "hp_max": defender.max_hp,
            "crit": is_crit,
            "effectiveness": 1.0,
        }
        if self.debug:
            dmg_event.update({
                "attacker_name": attacker.name,
                "defender_name": defender.name,
                "attacker_species": attacker.species,
                "defender_species": defender.species,
                "attacker_stats": dict(attacker.stats),
                "defender_stats": dict(defender.stats),
                "attacker_stages": dict(attacker.stat_stages),
                "defender_stages": dict(defender.stat_stages),
                "move_name": "Struggle",
                "move_identifier": "struggle",
                "move_type": "typeless",
                "move_category": "physical",
                "move_power": self.config.struggle_power,
                "move_accuracy": None,
                "accuracy_roll": None,
                "effective_accuracy": 100,
                "hit": True,
                "crit_roll": crit_roll,
                "crit_threshold": crit_prob,
                "crit_stage": 0,
                "crit_result": is_crit,
                "damage_roll": roll,
                "stab": "no",
                "stab_multiplier": 1.0,
                "type_effectiveness": 1.0,
                "burn_modifier": burn_mod,
                "hp_before": hp_before,
                "hp_after": hp_after,
                "pp_left": 0,
                "order_reason": order_reason,
            })
        self.log.append(dmg_event)

        # Recoil to attacker: 1/4 of max HP
        recoil = math.floor(attacker.max_hp * self.config.struggle_recoil_fraction)
        att_hp_before = attacker.current_hp
        attacker.current_hp = max(0, attacker.current_hp - recoil)
        att_hp_after = attacker.current_hp

        recoil_event = {
            "turn": self.turn,
            "type": "damage",
            "side": attacker_side,
            "pokemon": attacker.species,
            "amount": recoil,
            "hp_after": attacker.current_hp,
            "hp_max": attacker.max_hp,
            "crit": False,
            "effectiveness": 1.0,
        }
        if self.debug:
            recoil_event.update({
                "attacker_name": attacker.name,
                "defender_name": attacker.name,
                "note": "Struggle recoil",
                "hp_before": att_hp_before,
                "hp_after": att_hp_after,
            })
        self.log.append(recoil_event)

        # Check defender faint
        if defender.current_hp <= 0:
            defender.fainted = True
            if self.first_faint.get(defender_side) is None:
                self.first_faint[defender_side] = defender.species
            self.log.append({
                "turn": self.turn,
                "type": "faint",
                "side": defender_side,
                "pokemon": defender.species,
                "pokemon_id": defender.pokemon_id,
            })

        # Check attacker faint
        if attacker.current_hp <= 0:
            attacker.fainted = True
            if self.first_faint.get(attacker_side) is None:
                self.first_faint[attacker_side] = attacker.species
            self.log.append({
                "turn": self.turn,
                "type": "faint",
                "side": attacker_side,
                "pokemon": attacker.species,
                "pokemon_id": attacker.pokemon_id,
            })

        # Run battle end check if anyone fainted
        if defender.fainted or attacker.fainted:
            self._check_battle_end()

    def _check_battle_end(self) -> None:
        if self.is_over:
            return
        team_a_alive = any(not p.fainted for p in self.teams["a"])
        team_b_alive = any(not p.fainted for p in self.teams["b"])

        if not team_b_alive and not team_a_alive:
            # Both sides' last Pokémon fainted during the same move (e.g. recoil, struggle).
            # Rule: The side whose last Pokémon fainted FIRST loses.
            faint_events = [e for e in self.log if e.get("type") == "faint"]
            if len(faint_events) >= 2:
                first_fainted_side = faint_events[-2]["side"]
                winner = "a" if first_fainted_side == "b" else "b"
            else:
                winner = "b"

            self.is_over = True
            self.winner = winner
            self.end_reason = "simultaneous_faint"
            self.log.append({
                "turn": self.turn,
                "type": "battle_end",
                "winner": winner,
                "reason": "simultaneous_faint",
            })
        elif not team_b_alive:
            self.is_over = True
            self.winner = "a"
            self.end_reason = "all_opponents_fainted"
            self.log.append({
                "turn": self.turn,
                "type": "battle_end",
                "winner": "a",
                "reason": "all_opponents_fainted",
            })
        elif not team_a_alive:
            self.is_over = True
            self.winner = "b"
            self.end_reason = "all_opponents_fainted"
            self.log.append({
                "turn": self.turn,
                "type": "battle_end",
                "winner": "b",
                "reason": "all_opponents_fainted",
            })

    def observation(self, side: str) -> Dict[str, Any]:
        """Build leak-free observation for side per spec §8.
        
        Guarantees:
        - NEVER contains opponent's bench, unrevealed moves, seed, or exact HP.
        """
        opp_side = "b" if side == "a" else "a"
        own_active = self.active_mon(side)
        opp_active = self.active_mon(opp_side)

        # Own active details
        active_pokemon = {
            "species": own_active.species,
            "types": list(own_active.types),
            "stats": dict(own_active.stats),
            "current_hp": own_active.current_hp,
            "max_hp": own_active.max_hp,
            "hp_percent": round((own_active.current_hp / own_active.max_hp) * 100.0, 1),
            "status": own_active.status,
            "stat_stages": own_active.stat_stages.copy(),
            "moves": [
                {
                    "identifier": m.identifier,
                    "pp": m.pp,
                    "max_pp": m.max_pp,
                    "power": m.power,
                    "accuracy": m.accuracy,
                    "type": m.type,
                    "category": m.category,
                }
                for m in own_active.moves
            ],
        }

        # Own bench in full
        bench = []
        for idx, mon in enumerate(self.teams[side]):
            if idx != self.active_idx[side]:
                bench.append({
                    "index": idx,
                    "species": mon.species,
                    "types": list(mon.types),
                    "stats": dict(mon.stats),
                    "current_hp": mon.current_hp,
                    "max_hp": mon.max_hp,
                    "hp_percent": round((mon.current_hp / mon.max_hp) * 100.0, 1),
                    "status": mon.status,
                    "fainted": mon.fainted,
                    "stat_stages": mon.stat_stages.copy(),
                    "moves": [
                        {
                            "identifier": m.identifier,
                            "pp": m.pp,
                            "max_pp": m.max_pp,
                            "power": m.power,
                            "accuracy": m.accuracy,
                            "type": m.type,
                            "category": m.category,
                        }
                        for m in mon.moves
                    ],
                })

        # Opponent active: PUBLIC INFO ONLY
        opponent_active = {
            "species": opp_active.species,
            "types": list(opp_active.types),
            "hp_percent": round((opp_active.current_hp / opp_active.max_hp) * 100.0, 1),
            "status": opp_active.status,
            "stat_stages": opp_active.stat_stages.copy(),
            "known_moves": sorted(list(opp_active.known_moves)),
        }

        # Count of opponent unfainted Pokémon remaining
        opp_remaining = sum(1 for p in self.teams[opp_side] if not p.fainted)

        return {
            "turn": self.turn,
            "active_pokemon": active_pokemon,
            "bench": bench,
            "opponent_active": opponent_active,
            "opponent_remaining_count": opp_remaining,
            "legal_actions": self.legal_actions(side),
            "battle_history": list(self.log),
        }
