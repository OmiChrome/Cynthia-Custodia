"""Default baseline player policy for Cynthia's Gauntlet practice simulator.

Built on the same shared decision engine as Cynthia, configured with weaker
parameters (Level 3 expected-damage evaluation, shallow search depth 1, zero
opponent prediction) so participant teams can clearly test their team quality.

Fallback Safety:
- Any unexpected observation format or runtime exception safely falls back
  to legal struggle, legal move, or first legal action.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from fastsim.ai_config import AIConfig
from fastsim.ai_core import (
    choose_best_move_action,
    score_switch_action,
)
from fastsim.ai_search import SearchAgent
from fastsim.data import load_all, GameData, get_data

logger = logging.getLogger(__name__)

# Default weaker configuration for player baseline policy
BASELINE_CONFIG = AIConfig(
    level=3,
    search_depth=1,
    node_budget=50,
    time_budget_ms=10.0,
    p_predict=0.0,
    switch_threshold=2.5,
    switch_cooldown=3,
    style="balanced",
    aggression=1.0,
    status_weight=1.0,
    priority_weight=1.0,
    endgame_closer_weight=1.0,
    stall_penalty=0.5,
)

_DATA: Optional[GameData] = None


def _get_data() -> GameData:
    global _DATA
    if _DATA is None:
        _DATA = get_data()
    return _DATA


def choose_move(observation: Dict[str, Any]) -> Dict[str, Any]:
    """Default player policy function.

    Called by the battle engine with the player's observation dict.
    Returns an action dict, e.g. {"action": "move", "index": 0} or {"action": "switch", "index": 1}.
    """
    legal_actions = observation.get("legal_actions", [])
    if not legal_actions:
        return {"action": "struggle"}

    # Separate actions
    move_actions = [a for a in legal_actions if a.get("action") in ("move", "struggle")]
    switch_actions = [a for a in legal_actions if a.get("action") == "switch"]

    try:
        data = _get_data()

        # 1. Forced switch / replacement (when no move actions available)
        if not move_actions and switch_actions:
            scored_switches: List[tuple[float, int, Dict[str, Any]]] = []
            for sa in switch_actions:
                sc = score_switch_action(
                    sa,
                    observation,
                    BASELINE_CONFIG,
                    data=data,
                    is_forced=True,
                )
                scored_switches.append((sc, sa.get("index", 0), sa))
            if scored_switches:
                scored_switches.sort(key=lambda x: (-x[0], x[1]))
                return scored_switches[0][2]
            return switch_actions[0]

        # 2. Check struggle
        if any(a.get("action") == "struggle" for a in move_actions):
            if all(a.get("action") == "struggle" for a in move_actions):
                return {"action": "struggle"}

        # 3. Decision search via shared SearchAgent (depth 1, p_predict=0)
        actual_moves = [a for a in move_actions if a.get("action") == "move"]
        if not actual_moves:
            return move_actions[0]

        if BASELINE_CONFIG.search_depth > 0:
            agent = SearchAgent(BASELINE_CONFIG)
            agent.tel_side = "a"  # telemetry: this is our pilot (recording only)
            return agent.select_action(observation, data=data)

        # Fallback to direct greedy expected damage scoring
        return choose_best_move_action(
            move_actions=actual_moves,
            observation=observation,
            ai_config=BASELINE_CONFIG,
            data=data,
        )

    except Exception as exc:
        logger.warning("Baseline policy exception: %s. Falling back to default legal action.", exc)
        # Safe deterministic fallback
        if move_actions:
            return move_actions[0]
        return legal_actions[0]
