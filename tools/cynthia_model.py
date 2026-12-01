#!/usr/bin/env python3
"""Exact replica of Cynthia's SWITCH logic (vendor/sim/engine/cynthia.py CynthiaBot.choose_move, search_depth 0).

Her decision order (one call = one of her decisions, including forced replacements):
  1. Forced replacement (no move action, only switches): switch to the best bench mon by
     score_switch_action(is_forced=True); ties -> lowest index. Cooldown is NOT touched.
  2. Otherwise the cooldown ticks down by 1 if > 0.
  3. If cooldown == 0 and she is not style "aggressive": tactical switch via
     should_tactical_switch (same rule as the pilot, with HER variant parameters:
     danger_threshold, weak_offense_threshold, style; patient: danger -0.15; turn > 50 raises
     the bar). A switch sets cooldown = switch_cooldown (the variant's value).
  4. Otherwise she picks a move (choose_best_move_action / score_legal_move), which is NOT
     replicated here: `cynthia_decide` returns {"action": "no_switch"} for those.

Her variant parameters are read from the variant JSON the way CynthiaBot does it
(AIConfig defaults for anything the JSON omits: closer garchomp, aggression 1, ...). The switch
logic itself reuses the pilot replica's compute_matchup / score_switch_action /
tactical_switch (tools/pilot_model.py), which are line-for-line ports of ai_core.

Public API:
  cynthia_switch_decision(obs, bot_state) -> int | None
      Returns the bench index she switches to (forced or tactical) or None. `bot_state` is a dict
      with "cooldown" and "switch_cooldown_max" (+ "style", "danger_threshold",
      "weak_offense_threshold"); its "cooldown" is updated in place, as CynthiaBot does.
  cynthia_decide(obs, state) -> (action_dict, new_cooldown)     (pure; state is not mutated)
  bot_state_from_variant(name_or_path) -> dict                  (reads variants/ or variants_private/)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

REPO = Path(__file__).resolve().parent.parent
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import pilot_model as pm  # noqa: E402

DEFAULTS = dict(style="balanced", danger_threshold=0.6, weak_offense_threshold=0.4,
                switch_cooldown=3, closer_species="garchomp")


def bot_state_from_variant(name_or_path: str) -> Dict[str, Any]:
    """Her switch-relevant state from a variant JSON (variants/ first, then variants_private/)."""
    p = Path(name_or_path)
    if not p.is_file():
        for d in ("variants", "variants_private"):
            cand = REPO / "vendor" / "sim" / d / f"{name_or_path}.json"
            if cand.is_file():
                p = cand
                break
    params = json.loads(p.read_text(encoding="utf-8"))
    return {
        "cooldown": 0,
        "style": str(params.get("style", DEFAULTS["style"])),
        "danger_threshold": float(params.get("danger_threshold", DEFAULTS["danger_threshold"])),
        "weak_offense_threshold": float(params.get("weak_offense_threshold", DEFAULTS["weak_offense_threshold"])),
        "switch_cooldown_max": int(params.get("switch_cooldown", DEFAULTS["switch_cooldown"])),
        "closer": DEFAULTS["closer_species"],
        "variant": params.get("variant", p.stem),
    }


def cynthia_decide(obs: Dict[str, Any], state: Dict[str, Any]) -> Tuple[Dict[str, Any], int]:
    """Her action for the switch question, plus her cooldown afterwards (state is not mutated)."""
    cd = int(state.get("cooldown", 0))
    closer = state.get("closer", DEFAULTS["closer_species"])
    legal = obs.get("legal_actions", [])
    if not legal:
        return {"action": "struggle"}, cd
    move_actions = [a for a in legal if a.get("action") in ("move", "struggle")]
    switch_actions = [a for a in legal if a.get("action") == "switch"]

    # 1. Forced replacement
    if not move_actions and switch_actions:
        cands = []
        for sa in switch_actions:
            if pm._bench_mon(obs, sa.get("index")) is not None:
                cands.append((pm.score_switch_action(sa, obs, closer), sa.get("index"), sa))
        if cands:
            cands.sort(key=lambda c: (-c[0], c[1]))
            return cands[0][2], cd
        return switch_actions[0], cd

    # 2. Cooldown tick
    if cd > 0:
        cd -= 1

    # 3. Tactical switch
    if cd == 0 and switch_actions and state.get("style", "balanced") != "aggressive":
        tac = pm.tactical_switch(obs, float(state.get("danger_threshold", 0.6)),
                                 float(state.get("weak_offense_threshold", 0.4)),
                                 state.get("style", "balanced"), closer)
        if tac is not None:
            return tac, int(state.get("switch_cooldown_max", 3))
    return {"action": "no_switch"}, cd


def cynthia_switch_decision(obs: Dict[str, Any], bot_state: Dict[str, Any]) -> Optional[int]:
    """Switch target index (forced or tactical) or None. Updates bot_state['cooldown'] in place."""
    act, cd = cynthia_decide(obs, bot_state)
    bot_state["cooldown"] = cd
    return act.get("index") if act.get("action") == "switch" else None


if __name__ == "__main__":
    print(bot_state_from_variant("public"))
    print(bot_state_from_variant("patient"))
