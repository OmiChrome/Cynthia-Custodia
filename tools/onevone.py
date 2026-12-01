"""1v1 battle mode (Agent C): one of our Pokemon (baseline pilot) vs one Cynthia Pokemon (real CynthiaBot).

The engine is NOT modified. `run_1v1` is the `engine.runner.run_battle` loop with:
  * no validator (a 1-mon team is not a legal 6-mon team; legality of the species/moves is checked
    separately by tools/candidates.py with the validator's own learnset/support rules),
  * team_a = [our_mon], team_b = [opp_mon] (both active at turn 1, full HP, no bench),
  * CynthiaBot built from the variant's own config (AI params of that variant), so her move
    scoring is the variant's; `Battle(variant=...)` gets the variant name, so "policy" keeps its
    boss mode on ~30% of seeds exactly as in 6v6.

Semantics checked against the code (vendor/sim/engine):
  * Battle/observation/legal_actions handle a 1-element team: bench == [], no switch actions,
    needs_replacement() is False once the only mon faints (no unfainted member), and
    _check_battle_end ends the game. No crash, no code path that assumes 6 mons.
  * Pilot (baseline_policy -> SearchAgent depth 1): should_tactical_switch returns None (no switch
    actions); the search sees opponent_remaining_count == 1, so a simulated KO is terminal (+100)
    instead of +1.5 alive_diff. Move ranking is the same expected-damage ranking as in 6v6.
  * Cynthia: no tactical switching possible (no bench); opponent_remaining_count == 1 adds the
    "endgame urgency" +0.15*aggression to all of her damaging moves equally (same in 6v6 only when
    we are on our last mon). Her switch-AI parameters therefore have no effect in 1v1.
  * RNG: same single BattleRNG(seed); draws only happen inside Battle.step (neither AI draws).
Caveat: 1v1 measures a pure head-to-head from full HP. In 6v6 our mon usually enters on a forced
replacement against an opponent that may be damaged, and Cynthia can switch out of bad matchups.

Engines: "vendor" (original vendor/sim, ground truth) or "fast" (Agent A's fastsim, used only when
STATE.md says fastsim parity PASS). Both expose the same Battle/CynthiaBot/choose_move API.
"""
from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

_ENGINE: Dict[str, Any] = {}


def load_engine(engine: str = "vendor") -> Dict[str, Any]:
    """Return {'Battle', 'CynthiaBot', 'choose_move', 'data'} for the chosen engine (cached)."""
    if engine in _ENGINE:
        return _ENGINE[engine]
    if engine == "vendor":
        p = str(VENDOR)
        if p not in sys.path:
            sys.path.insert(0, p)
        if Path.cwd() != VENDOR:
            os.chdir(VENDOR)  # engine.data.load_all() reads the relative path ./cynthia_data
        from engine.battle import Battle
        from engine.cynthia import CynthiaBot
        from engine.baseline_policy import choose_move, _get_data
        ns = {"Battle": Battle, "CynthiaBot": CynthiaBot, "choose_move": choose_move, "data": _get_data()}
    elif engine == "fast":
        # Agent A's behavior-identical copy (fastsim/README.md); reads data from vendor/sim by absolute path
        from fastsim.battle import Battle as FBattle
        from fastsim.cynthia import CynthiaBot as FBot
        from fastsim.baseline_policy import choose_move as fchoose, _get_data as fdata
        ns = {"Battle": FBattle, "CynthiaBot": FBot, "choose_move": fchoose, "data": fdata()}
    else:
        raise ValueError(f"unknown engine {engine!r}")
    _ENGINE[engine] = ns
    return ns


_BOTS: Dict[tuple, Any] = {}


def get_bot(variant: str, engine: str = "vendor", config_path: Optional[str] = None):
    key = (engine, variant, config_path)
    if key not in _BOTS:
        ns = load_engine(engine)
        _BOTS[key] = ns["CynthiaBot"](variant=variant, config_path=config_path) if config_path else ns["CynthiaBot"](variant=variant)
    bot = _BOTS[key]
    bot.reset()
    return bot


def run_1v1(our_mon: Dict[str, Any], opp_mon: Dict[str, Any], seed: int, variant: str = "public",
            engine: str = "vendor", config_path: Optional[str] = None) -> Dict[str, Any]:
    """our_mon/opp_mon: {"species": str, "moves": [4 move ids]}. Returns a compact result dict."""
    ns = load_engine(engine)
    bot = get_bot(variant, engine, config_path)
    battle = ns["Battle"](team_a=[{"species": our_mon["species"], "moves": list(our_mon["moves"])}],
                          team_b=[{"species": opp_mon["species"], "moves": list(opp_mon["moves"])}],
                          seed=seed, data=ns["data"], debug=False, variant=bot.variant if config_path else variant)
    policy = ns["choose_move"]
    while not battle.is_over:
        obs_a = battle.observation("a")
        obs_b = battle.observation("b")
        act_a = policy(obs_a)
        if not battle._is_legal("a", act_a):  # same fallback as runner (never triggers for baseline)
            act_a = policy(obs_a)
        act_b = bot.choose_move(obs_b)
        battle.step(act_a, act_b)
    a = battle.teams["a"][0]
    b = battle.teams["b"][0]
    used = Counter(e["move"] for e in battle.log if e.get("type") == "move_used" and e.get("side") == "a")
    n_struggle = sum(1 for e in battle.log if e.get("type") == "struggle" and e.get("side") == "a")
    sa, sb = a.stats["spe"], b.stats["spe"]
    return {
        "win": int(battle.winner == "a"),
        "turns": battle.turn,
        "end_reason": battle.end_reason,
        "hp_a": a.current_hp / a.max_hp,
        "hp_b": b.current_hp / b.max_hp,
        "speed": "faster" if sa > sb else ("slower" if sa < sb else "tie"),
        "moves_a": dict(used),
        "struggle_a": n_struggle,
    }


if __name__ == "__main__":
    import argparse
    import json
    import time
    ap = argparse.ArgumentParser(description="Run 1v1 battles (our mon vs one Cynthia mon).")
    ap.add_argument("--ours", required=True, help='JSON {"species":..,"moves":[..]}')
    ap.add_argument("--opp", required=True, help="opponent species (taken from the variant's team)")
    ap.add_argument("--variant", default="public")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--engine", default="vendor", choices=["vendor", "fast"])
    args = ap.parse_args()
    ours = json.loads(args.ours)
    ns = load_engine(args.engine)
    team = get_bot(args.variant, args.engine).team
    opp = next(p for p in team if p["species"] == args.opp)
    t0 = time.time()
    rs = [run_1v1(ours, opp, args.seed_start + i, args.variant, args.engine) for i in range(args.n)]
    dt = time.time() - t0
    from tools import simcount  # noqa: E402
    simcount.add("onevone", args.n)
    simcount.flush()
    w = sum(r["win"] for r in rs)
    print(json.dumps({"wins": w, "n": args.n, "mean_turns": sum(r["turns"] for r in rs) / args.n,
                      "hp_a": sum(r["hp_a"] for r in rs) / args.n, "hp_b": sum(r["hp_b"] for r in rs) / args.n,
                      "sec_per_battle": dt / args.n, "moves": sum((Counter(r["moves_a"]) for r in rs), Counter())}))
