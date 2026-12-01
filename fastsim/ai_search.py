"""Lookahead simultaneous search for Pokemon battles (Level 4 Minimax/Expectimax).

Key Principles:
1. Zero RNG: Pure forward simulation using expected value damage and deterministic ordering.
2. Information Fairness: Search evaluates only observed or publicly known information.
3. Budget-Guarded: Iterative deepening with node_budget and time_budget_ms.
4. Pure Standard Library: No external dependencies. Flat in engine/ for Pyodide bundling.
"""

from __future__ import annotations

import copy
import math
from typing import Any, Dict, List, Optional, Tuple

from fastsim.ai_config import AIConfig
from fastsim.ai_core import (
    can_ko,
    choose_best_move_action,
    compute_matchup,
    expected_damage,
    get_effective_speed,
    moves_first,
    resolve_move,
    resolve_pokemon,
    score_legal_move,
    score_switch_action,
    should_tactical_switch,
)
from fastsim.config import get_mechanics, MechanicsConfig
from fastsim.data import load_all, GameData, get_data
from fastsim import telemetry as _tel


class NodeBudgetExceeded(TimeoutError):
    """Raised when the search node budget is exceeded during lookahead search."""
    pass


def position_value(
    state: Dict[str, Any],
    ai_config: AIConfig,
    data: Optional[GameData] = None,
    config: Optional[MechanicsConfig] = None,
) -> float:
    """Evaluate leaf state value from Cynthia's perspective. Higher = better for Cynthia."""
    if data is None:
        data = get_data()
    if config is None:
        config = get_mechanics()

    own_active = state.get("active_pokemon", {})
    opp_active = state.get("opponent_active", {})
    bench = state.get("bench", [])

    # 1. Active HP fraction
    own_max_hp = max(1, own_active.get("max_hp", 100))
    own_curr_hp = max(0, own_active.get("current_hp", 0))
    own_active_frac = own_curr_hp / own_max_hp if not own_active.get("fainted", False) else 0.0

    opp_max_hp = max(1, opp_active.get("max_hp", 100))
    opp_curr_hp = max(0, opp_active.get("current_hp", 0))
    opp_active_frac = opp_curr_hp / opp_max_hp if not opp_active.get("fainted", False) else 0.0

    # 2. Bench HP fractions and living count
    own_alive = 1 if own_active_frac > 0 else 0
    own_bench_hp_sum = 0.0
    for mon in bench:
        if not mon.get("fainted", False) and mon.get("current_hp", 0) > 0:
            own_alive += 1
            m_max = max(1, mon.get("max_hp", 100))
            own_bench_hp_sum += mon.get("current_hp", 0) / m_max

    opp_alive = state.get("opponent_remaining_count", 6)
    if opp_active_frac == 0.0 and opp_alive > 0:
        opp_alive = max(0, opp_alive - 1)

    # Decisive win/loss conditions
    if opp_alive == 0 and opp_active_frac == 0:
        return 100.0  # Decisive Cynthia win
    if own_alive == 0 and own_active_frac == 0:
        return -100.0  # Decisive Cynthia loss

    # Weight components
    hp_diff = (own_active_frac * 1.5 + own_bench_hp_sum) - (opp_active_frac * 1.5 + (opp_alive - 1) * 0.8)
    alive_diff = (own_alive - opp_alive) * 1.5

    # 3. Speed / tempo advantage
    spe_self = get_effective_speed(own_active, stages=own_active.get("stat_stages"), status=own_active.get("status"), config=config)
    spe_opp = get_effective_speed(opp_active, stages=opp_active.get("stat_stages"), status=opp_active.get("status"), config=config)
    tempo = 0.25 if spe_self > spe_opp else (-0.25 if spe_opp > spe_self else 0.0)

    # 4. Status ailment advantages
    status_bonus = 0.0
    if opp_active.get("status") in ("paralysis", "burn", "sleep", "toxic"):
        status_bonus += 0.35 * ai_config.status_weight
    if own_active.get("status") in ("paralysis", "burn", "sleep", "toxic"):
        status_bonus -= 0.35

    # 5. Closer preservation bonus (Garchomp)
    closer_bonus = 0.0
    closer_species = getattr(ai_config, "closer_species", "garchomp").lower()
    for mon in bench:
        if mon.get("species", "").lower() == closer_species and not mon.get("fainted", False):
            closer_hp_frac = mon.get("current_hp", mon.get("max_hp", 1)) / max(1, mon.get("max_hp", 1))
            closer_bonus += 0.50 * closer_hp_frac * ai_config.endgame_closer_weight

    # 6. Level 6 PP Awareness, Endgame Closer Release, and Stall Guard
    pp_penalty = 0.0
    active_moves = own_active.get("moves", [])
    if active_moves and own_active_frac > 0:
        active_pp_total = sum(m.get("pp", 10) for m in active_moves if m)
        if active_pp_total == 0:
            pp_penalty -= 15.0  # Severe penalty for forced Struggle
        elif active_pp_total <= 2:
            pp_penalty -= 3.0

    # Stall penalty if turns are dragging out past turn 60
    stall_penalty = 0.0
    turn_num = state.get("turn", 1)
    if turn_num > 60:
        stall_penalty = -((turn_num - 60) * 0.05) * ai_config.stall_penalty

    # Endgame closer release:
    # When Cynthia is down to her last Pokemon (or close to winning) and active is the closer,
    # grant an endgame urgency bonus.
    endgame_boost = 0.0
    if own_alive == 1 and own_active.get("species", "").lower() == closer_species:
        endgame_boost = 0.50 * own_active_frac * ai_config.endgame_closer_weight

    score = hp_diff * ai_config.aggression + alive_diff + tempo + status_bonus + closer_bonus + pp_penalty + stall_penalty + endgame_boost
    return float(score)


def predict_opponent_action(
    state: Dict[str, Any],
    candidate_opp: List[Dict[str, Any]],
    data: GameData,
    config: MechanicsConfig,
) -> Dict[str, Any]:
    """Predict the opponent's most likely move using expected damage reasoning."""
    if not candidate_opp:
        return {"action": "move", "identifier": "tackle"}
    if len(candidate_opp) == 1:
        return candidate_opp[0]

    own_active = state.get("active_pokemon", {})
    opp_active = state.get("opponent_active", {})
    own_curr_hp = own_active.get("current_hp", 100)

    scored_candidates = []
    for i, act in enumerate(candidate_opp):
        m_id = act.get("identifier") or act.get("move")
        if not m_id and isinstance(act.get("index"), int):
            known = opp_active.get("known_moves", [])
            idx = act["index"]
            m_id = known[idx] if idx < len(known) else "tackle"

        m_obj = resolve_move(m_id, data=data)
        dmg = expected_damage(
            attacker=opp_active,
            move=m_obj,
            defender=own_active,
            data=data,
            config=config,
            attacker_stages=opp_active.get("stat_stages"),
            defender_stages=own_active.get("stat_stages"),
            attacker_burned=(opp_active.get("status") == "burn"),
        )
        ko = can_ko(
            attacker=opp_active,
            move=m_obj,
            defender=own_active,
            defender_current_hp=own_curr_hp,
            data=data,
            config=config,
            min_roll=85,
        )
        score = dmg + (500.0 if ko else 0.0)
        prio = getattr(m_obj, "priority", 0) or 0
        score += prio * 10.0

        idx = act.get("index", i)
        scored_candidates.append((score, idx, act))

    # Sort descending by score, ascending by index for deterministic tie breaking
    scored_candidates.sort(key=lambda item: (-item[0], item[1]))
    return scored_candidates[0][2]


_ATOMIC = (str, int, float, bool, type(None))


def _tree_copy(x: Any) -> Any:
    """copy.deepcopy for the JSON-like observation dicts (dict/list of atoms). Observation
    sub-objects are never aliased inside one copied tree (checked: every dict/list in
    Battle.observation() and in simulate_turn_outcome's output is freshly built), so a plain
    tree copy is equivalent. Anything unexpected falls back to copy.deepcopy."""
    cls = x.__class__
    if cls is dict:
        return {k: (v if v.__class__ in _ATOMIC else _tree_copy(v)) for k, v in x.items()}
    if cls is list:
        return [(v if v.__class__ in _ATOMIC else _tree_copy(v)) for v in x]
    if cls in _ATOMIC:
        return x
    return copy.deepcopy(x)


def _mon_copy(m: Any) -> Any:
    """Copy-on-write replacement for copy.deepcopy(mon_dict) in simulate_turn_outcome.

    simulate_turn_outcome only ever mutates, on the new state: the top-level keys of the two
    active mon dicts ("current_hp", "fainted"), the "pp" of entries of active_pokemon["moves"],
    and slots of the "bench" list (switch). So we copy exactly those containers: the mon dict,
    its "moves" list and each move dict; the bench list is copied shallowly and the mon that is
    switched in is copied before it is mutated. Nested values that are never mutated anywhere
    (types, stats, stat_stages, known_moves) are shared with the input state. Every reader
    (position_value, expected_damage, ...) is read-only. Non-dict input falls back to deepcopy."""
    if m.__class__ is not dict:
        return copy.deepcopy(m)
    c = dict(m)
    mv = c.get("moves")
    if mv.__class__ is list:
        c["moves"] = [dict(x) if x.__class__ is dict else copy.deepcopy(x) for x in mv]
    elif mv is not None:
        c["moves"] = copy.deepcopy(mv)
    return c


def simulate_turn_outcome(
    state: Dict[str, Any],
    action_me: Dict[str, Any],
    action_opp: Dict[str, Any],
    data: GameData,
    config: MechanicsConfig,
) -> Dict[str, Any]:
    """Pure, zero-RNG forward simulation of a single simultaneous turn."""
    # Shallow copy structure with deepcopy for mutated mon dictionaries
    new_state = {
        "turn": state.get("turn", 1) + 1,
        "active_pokemon": _mon_copy(state.get("active_pokemon", {})),
        "opponent_active": _mon_copy(state.get("opponent_active", {})),
        "bench": list(state.get("bench", [])),
        "opponent_remaining_count": state.get("opponent_remaining_count", 6),
    }

    me_act = new_state["active_pokemon"]
    opp_act = new_state["opponent_active"]

    # Handle switches first (priority +6)
    if action_me.get("action") == "switch":
        idx = action_me.get("index")
        bench = new_state["bench"]
        for i, mon in enumerate(bench):
            if mon.get("index") == idx and not mon.get("fainted", False):
                mon = _mon_copy(mon)  # fastsim: copy-on-write (this mon is mutated below)
                old_active = me_act
                new_state["active_pokemon"] = mon
                bench[i] = old_active
                me_act = new_state["active_pokemon"]
                break

    if action_opp.get("action") == "switch":
        # Opponent switch (if predicted)
        pass

    # If both switched, turn ends with no damage
    if action_me.get("action") == "switch" and action_opp.get("action") == "switch":
        return new_state

    # Attacking moves
    m_me = None
    if action_me.get("action") == "move":
        idx = action_me.get("index", 0)
        moves = me_act.get("moves", [])
        if idx < len(moves):
            m_me = resolve_move(moves[idx], data=data)
            # Level 6 PP Tracking in simulation: decrement move PP
            curr_pp = moves[idx].get("pp", 10)
            moves[idx]["pp"] = max(0, curr_pp - 1)

    m_opp = None
    if action_opp.get("action") == "move":
        m_id = action_opp.get("identifier") or (action_opp.get("move") if isinstance(action_opp.get("move"), str) else None)
        if m_id:
            m_opp = resolve_move(m_id, data=data)
        else:
            # Fall back to known move or synthetic
            known = opp_act.get("known_moves", [])
            idx = action_opp.get("index", 0)
            if idx < len(known):
                m_opp = resolve_move(known[idx], data=data)
            else:
                m_opp = resolve_move("tackle", data=data)

    # Determine turn order
    if m_me and m_opp:
        turn_order = moves_first(
            attacker_info=me_act,
            move_a=m_me,
            defender_info=opp_act,
            move_b=m_opp,
            attacker_stages=me_act.get("stat_stages"),
            defender_stages=opp_act.get("stat_stages"),
            attacker_status=me_act.get("status"),
            defender_status=opp_act.get("status"),
            config=config,
        )
    elif m_me:
        turn_order = 1
    elif m_opp:
        turn_order = -1
    else:
        turn_order = 1

    first_side = "me" if turn_order >= 0 else "opp"
    second_side = "opp" if first_side == "me" else "me"

    for side in (first_side, second_side):
        if side == "me" and m_me and not me_act.get("fainted", False):
            dmg = expected_damage(
                attacker=me_act,
                move=m_me,
                defender=opp_act,
                data=data,
                config=config,
                attacker_stages=me_act.get("stat_stages"),
                defender_stages=opp_act.get("stat_stages"),
                attacker_burned=(me_act.get("status") == "burn"),
            )
            opp_curr = opp_act.get("current_hp", 100)
            opp_curr = max(0, int(opp_curr - dmg))
            opp_act["current_hp"] = opp_curr
            if opp_curr <= 0:
                opp_act["fainted"] = True
                new_state["opponent_remaining_count"] = max(0, new_state["opponent_remaining_count"] - 1)
                break  # Second side cannot move if fainted!

        elif side == "opp" and m_opp and not opp_act.get("fainted", False):
            dmg = expected_damage(
                attacker=opp_act,
                move=m_opp,
                defender=me_act,
                data=data,
                config=config,
                attacker_stages=opp_act.get("stat_stages"),
                defender_stages=me_act.get("stat_stages"),
                attacker_burned=(opp_act.get("status") == "burn"),
            )
            me_curr = me_act.get("current_hp", 100)
            me_curr = max(0, int(me_curr - dmg))
            me_act["current_hp"] = me_curr
            if me_curr <= 0:
                me_act["fainted"] = True
                break  # Second side cannot move if fainted!

    return new_state


def _tel_label(action: Dict[str, Any], state: Dict[str, Any]) -> List[Any]:
    """Compact label for telemetry: [move_slot, move_identifier] or ["s", bench_index]."""
    if action.get("action") == "switch":
        return ["s", action.get("index")]
    idx = action.get("index", 0)
    moves = (state.get("active_pokemon") or {}).get("moves", [])
    name = moves[idx].get("identifier") if idx < len(moves) else None
    return [idx, name]


def _tel_replace_ties(scored: List[Tuple[float, int, Dict[str, Any]]], observation: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Ties at the top replacement score (telemetry only; scored is sorted by (-score, index))."""
    if len(scored) < 2 or scored[1][0] != scored[0][0]:
        return []
    top = scored[0][0]
    tied = [[e[1], e[2].get("index")] for e in scored if e[0] == top]
    bench = {m.get("index"): m.get("species") for m in observation.get("bench", [])}
    tied_named = [[idx, bench.get(idx)] for _, idx in tied]
    return [{"kind": "replace", "tied": tied_named, "chosen": tied_named[0]}]


class SearchAgent:
    """Budget-guarded iterative deepening minimax search over simultaneous turns."""

    def __init__(self, ai_config: AIConfig) -> None:
        self.ai_config = ai_config
        self.node_count = 0
        # Telemetry (recording only): "a" for the baseline pilot, None for Cynthia's own searches.
        self.tel_side: Optional[str] = None
        self._tel_info: Optional[Dict[str, Any]] = None

    def select_action(
        self,
        observation: Dict[str, Any],
        data: Optional[GameData] = None,
        config: Optional[MechanicsConfig] = None,
    ) -> Dict[str, Any]:
        """Choose the optimal action within node budget (telemetry wrapper, same return value)."""
        rec = _tel._CUR if self.tel_side == "a" else None
        if rec is None:
            return self._select_action(observation, data, config)
        self._tel_info = None
        act = self._select_action(observation, data, config)
        active = observation.get("active_pokemon") or {}
        rec.on_pilot_decision(observation.get("turn", 0), active.get("species", ""), act, self._tel_info)
        return act

    def _select_action(
        self,
        observation: Dict[str, Any],
        data: Optional[GameData] = None,
        config: Optional[MechanicsConfig] = None,
    ) -> Dict[str, Any]:
        """Choose the optimal action within node budget."""
        if data is None:
            data = get_data()
        if config is None:
            config = get_mechanics()

        legal_actions = observation.get("legal_actions", [])
        if not legal_actions:
            return {"action": "struggle"}

        move_actions = [a for a in legal_actions if a.get("action") in ("move", "struggle")]
        switch_actions = [a for a in legal_actions if a.get("action") == "switch"]

        # Forced replacement after faint
        if not move_actions and switch_actions:
            scored = []
            for sa in switch_actions:
                sc = score_switch_action(sa, observation, self.ai_config, data=data, is_forced=True)
                scored.append((sc, sa.get("index", 0), sa))
            scored.sort(key=lambda item: (-item[0], item[1]))
            if self.tel_side == "a" and _tel._CUR is not None:  # telemetry: replacement ties
                self._tel_info = {"ties": _tel_replace_ties(scored, observation)}
            return scored[0][2]

        # Depth 0: heuristic Level 3 decision
        if self.ai_config.search_depth <= 0:
            tac = should_tactical_switch(observation, self.ai_config, data=data, config=config)
            if tac is not None:
                return tac
            return choose_best_move_action(move_actions, observation, self.ai_config, data=data, config=config)

        # Candidate actions for Cynthia
        candidate_me: List[Dict[str, Any]] = []
        actual_moves = [a for a in move_actions if a.get("action") == "move"]
        candidate_me.extend(actual_moves)

        # Include tactical switch candidate if viable
        tac_switch = should_tactical_switch(observation, self.ai_config, data=data, config=config)
        if tac_switch:
            candidate_me.append(tac_switch)

        if not candidate_me:
            return legal_actions[0]

        # Candidate actions for opponent
        opp_active = observation.get("opponent_active", {})
        known_opp = opp_active.get("known_moves", [])
        candidate_opp: List[Dict[str, Any]] = []
        if known_opp:
            # Deterministic sorted order
            sorted_known = sorted(list(known_opp))
            for i, km in enumerate(sorted_known):
                candidate_opp.append({"action": "move", "identifier": km, "index": i})
        else:
            candidate_opp.append({"action": "move", "identifier": "tackle", "index": 0})

        # Initialize node counter (strictly deterministic; no wall-clock time)
        self.node_count = 0

        # Deterministic baseline action (Level 3 heuristic) in case depth 1 exhausts budget mid-depth
        tac = should_tactical_switch(observation, self.ai_config, data=data, config=config)
        if tac is not None:
            best_action = tac
        elif actual_moves:
            best_action = choose_best_move_action(actual_moves, observation, self.ai_config, data=data, config=config)
        else:
            best_action = candidate_me[0]

        max_depth = min(self.ai_config.search_depth, 3)

        # Iterative Deepening
        for d in range(1, max_depth + 1):
            if self.node_count >= self.ai_config.node_budget:
                break
            try:
                action, val = self._search_root(
                    state=observation,
                    candidate_me=candidate_me,
                    candidate_opp=candidate_opp,
                    depth=d,
                    data=data,
                    config=config,
                )
                if action is not None:
                    best_action = action
            except NodeBudgetExceeded:
                # Discard incomplete depth and keep last fully completed depth's action
                break

        return best_action

    def _search_root(
        self,
        state: Dict[str, Any],
        candidate_me: List[Dict[str, Any]],
        candidate_opp: List[Dict[str, Any]],
        depth: int,
        data: GameData,
        config: MechanicsConfig,
    ) -> Tuple[Optional[Dict[str, Any]], float]:
        """Root simultaneous minimax with optional Level 5 prediction blend."""
        pred_opp_act = predict_opponent_action(state, candidate_opp, data=data, config=config)
        p = min(1.0, max(0.0, getattr(self.ai_config, "p_predict", 0.0)))

        scored_me: List[Tuple[float, int, int, Dict[str, Any]]] = []
        rec_on = self.tel_side == "a" and _tel._CUR is not None  # telemetry (recording only)
        tel_cands: List[Dict[str, Any]] = []

        for a_me in candidate_me:
            worst_opp_val = float("inf")
            pred_val = None
            cf_worst = float("inf")
            for a_opp in candidate_opp:
                self.node_count += 1
                if self.node_count > self.ai_config.node_budget:
                    raise NodeBudgetExceeded()

                next_st = simulate_turn_outcome(state, a_me, a_opp, data=data, config=config)
                val = self._minimax(next_st, depth - 1, candidate_opp, data, config)
                if val < worst_opp_val:
                    worst_opp_val = val
                if a_opp == pred_opp_act:
                    pred_val = val
                if rec_on and a_me.get("action") == "switch":
                    cf = _tel.counterfactual_value(next_st, self.ai_config, data, config)
                    if cf < cf_worst:
                        cf_worst = cf

            if pred_val is None:
                pred_val = worst_opp_val

            # Level 5: Blend predicted response with worst-case response
            if p > 0.0:
                combined_val = p * pred_val + (1.0 - p) * worst_opp_val
            else:
                combined_val = worst_opp_val

            # Action type (0 for move, 1 for switch, 2 for other) and index for deterministic tie breaking
            act_type = 0 if a_me.get("action") == "move" else (1 if a_me.get("action") == "switch" else 2)
            act_idx = a_me.get("index", 0)
            scored_me.append((combined_val, act_type, act_idx, a_me))
            if rec_on:
                tel_cands.append({"kind": "switch" if act_type == 1 else "move", "idx": act_idx,
                                  "val": combined_val, "cf": cf_worst if act_type == 1 else None,
                                  "label": _tel_label(a_me, state)})

        if not scored_me:
            return None, -float("inf")

        # Deterministic sorting: highest score, lowest act_type, lowest act_idx
        scored_me.sort(key=lambda item: (-item[0], item[1], item[2]))
        best_act = scored_me[0][3]
        best_val = scored_me[0][0]
        if rec_on:  # telemetry: move/switch ties at the top value of this completed root
            tied = [e for e in scored_me if e[0] == best_val]
            ties = []
            if len(tied) > 1:
                ties.append({"kind": "move", "tied": [_tel_label(e[3], state) for e in tied],
                             "chosen": _tel_label(best_act, state)})
            self._tel_info = {"ties": ties, "cands": tel_cands}

        return best_act, best_val

    def _minimax(
        self,
        state: Dict[str, Any],
        depth: int,
        candidate_opp: List[Dict[str, Any]],
        data: GameData,
        config: MechanicsConfig,
    ) -> float:
        """Recursive simultaneous minimax step with Level 5 prediction blend."""
        if depth <= 0:
            return position_value(state, self.ai_config, data=data, config=config)

        # Check terminal state
        opp_alive = state.get("opponent_remaining_count", 0)
        opp_hp = state.get("opponent_active", {}).get("current_hp", 0)
        if opp_alive == 0 and opp_hp <= 0:
            return 100.0

        own_hp = state.get("active_pokemon", {}).get("current_hp", 0)
        if own_hp <= 0:
            return -100.0

        self.node_count += 1
        if self.node_count > self.ai_config.node_budget:
            raise NodeBudgetExceeded()

        moves_me = state.get("active_pokemon", {}).get("moves", [])
        if not moves_me:
            return position_value(state, self.ai_config, data=data, config=config)

        best_val = -float("inf")
        # Evaluate top 2 moves for branching efficiency
        actions_me = [{"action": "move", "index": i} for i in range(min(2, len(moves_me)))]

        pred_opp_act = predict_opponent_action(state, candidate_opp, data=data, config=config)
        p = min(1.0, max(0.0, getattr(self.ai_config, "p_predict", 0.0)))

        for a_me in actions_me:
            worst_opp_val = float("inf")
            pred_val = None
            for a_opp in candidate_opp:
                next_st = simulate_turn_outcome(state, a_me, a_opp, data=data, config=config)
                val = position_value(next_st, self.ai_config, data=data, config=config)
                if val < worst_opp_val:
                    worst_opp_val = val
                if a_opp == pred_opp_act:
                    pred_val = val

            if pred_val is None:
                pred_val = worst_opp_val

            if p > 0.0:
                combined_val = p * pred_val + (1.0 - p) * worst_opp_val
            else:
                combined_val = worst_opp_val

            if combined_val > best_val:
                best_val = combined_val

        return best_val
