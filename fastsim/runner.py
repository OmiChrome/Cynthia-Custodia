"""Battle runner and evaluator for Cynthia's Gauntlet.

Executes single battles and evaluates win rates across 100 seeds against Cynthia bots.
"""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple, Union

from fastsim.baseline_policy import choose_move as baseline_choose_move
from fastsim.battle import Battle
from fastsim.cynthia import CynthiaBot
from fastsim.data import load_all, GameData, get_data
from fastsim.validator import validate_team
from fastsim.paths import REPO

_DATA: Optional[GameData] = None


def _get_data() -> GameData:
    global _DATA
    if _DATA is None:
        _DATA = get_data()
    return _DATA


def parse_team(team_input: Union[str, Path, Dict[str, Any], List[Dict[str, Any]]]) -> List[Dict[str, Any]]:
    """Parse and normalize team input into a list of 6 Pokémon dicts."""
    if isinstance(team_input, (str, Path)):
        p = Path(team_input)
        if p.is_file():
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = json.loads(str(team_input))
    else:
        data = team_input

    if isinstance(data, dict):
        pokemon_list = data.get("pokemon", [])
    elif isinstance(data, list):
        pokemon_list = data
    else:
        raise ValueError(f"Invalid team data format: {type(data)}")

    normalized = []
    for item in pokemon_list:
        ident = item.get("species") or item.get("pokemon")
        moves = item.get("moves", [])
        normalized.append({"species": ident, "moves": moves})
    return normalized


_VALID_MEMO: Dict[str, Tuple[bool, List[str]]] = {}


def _validate_cached(team: List[Dict[str, Any]], data: GameData) -> Tuple[bool, List[str]]:
    """validate_team is a pure function of the parsed team; memoize it (errors list copied)."""
    try:
        key = json.dumps(team, sort_keys=True)
    except (TypeError, ValueError):
        return validate_team(team, data=data)
    hit = _VALID_MEMO.get(key)
    if hit is None:
        hit = validate_team(team, data=data)
        if len(_VALID_MEMO) > 100_000:
            _VALID_MEMO.clear()
        _VALID_MEMO[key] = (hit[0], list(hit[1]))
    return hit[0], list(hit[1])


VariantSpec = Union[str, Path, Dict[str, Any]]


def _is_custom_variant(variant: Any) -> bool:
    if isinstance(variant, dict) or isinstance(variant, Path):
        return True
    if isinstance(variant, str):
        return variant.endswith(".json") or "/" in variant or os.sep in variant
    return False


def make_cynthia(variant: VariantSpec) -> Tuple[CynthiaBot, str]:
    """Build the Cynthia bot for an official variant name, a variant JSON path, or a config dict.

    Returns (bot, battle_variant_name). For custom configs the name is the config's own
    "variant" field (else the file stem; for a dict, sha1 of json.dumps(cfg, sort_keys=True)),
    which is what tools/custom_variant.py passes to Battle(variant=...) on the vendor engine.
    """
    if isinstance(variant, dict):
        name = str(variant.get("variant", hashlib.sha1(json.dumps(variant, sort_keys=True).encode()).hexdigest()))
        return CynthiaBot(variant=name, params=variant), name
    if _is_custom_variant(variant):
        path = Path(variant)
        if not path.is_absolute() and not path.is_file():
            alt = REPO / path
            if alt.is_file():
                path = alt
        with open(path, "r", encoding="utf-8") as f:
            name = str(json.load(f).get("variant", path.stem))
        return CynthiaBot(variant=name, config_path=path), name
    return CynthiaBot(variant=variant), variant


def run_battle(
    team_json: Union[str, Path, Dict[str, Any], List[Dict[str, Any]]],
    seed: int,
    variant: VariantSpec = "public",
    policy: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    debug: bool = False,
) -> Dict[str, Any]:
    """Run a single battle between participant team and Cynthia.

    Same signature/return as engine.runner.run_battle. fastsim extension: `variant` may also be
    a path to a variant JSON file or a variant config dict (see make_cynthia).

    Returns:
      dict with 'result' ('win' or 'loss'), 'winner', 'turns', 'end_reason', and 'log'.
      If team is illegal, returns dict with 'error' and 'errors'.
    """
    data = _get_data()
    team = parse_team(team_json)

    # 1. Validate team
    is_legal, errors = _validate_cached(team, data)
    if not is_legal:
        return {
            "error": "illegal_team",
            "is_legal": False,
            "errors": errors,
        }

    # 2. Setup Cynthia bot and policy
    if _is_custom_variant(variant):
        cynthia, variant = make_cynthia(variant)
    else:
        if policy is not None and variant == "public":
            variant = "policy"
        cynthia = CynthiaBot(variant=variant)

    return _play(team, cynthia, cynthia.team_for_seed(seed), seed, variant, policy, debug, data)


def run_battle_teams(
    team_a: Union[str, Path, Dict[str, Any], List[Dict[str, Any]]],
    team_b: Optional[List[Dict[str, Any]]],
    seed: int,
    variant_cfg: VariantSpec = "public",
    policy: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    debug: bool = False,
    validate: bool = False,
) -> Dict[str, Any]:
    """Low-level entry point: any team_a (1-6 mons, NOT validated unless validate=True) vs
    team_b (list of {"species", "moves"}; used in the given order, no lead shuffle) played by
    the Cynthia AI configured by `variant_cfg` (official name, JSON path, or dict).
    team_b=None means the variant's own team, ordered by team_for_seed(seed).
    Same return dict as run_battle. Use for 1v1 / 2v2 matchup tables."""
    data = _get_data()
    team = parse_team(team_a)
    if validate:
        is_legal, errors = _validate_cached(team, data)
        if not is_legal:
            return {"error": "illegal_team", "is_legal": False, "errors": errors}
    cynthia, name = make_cynthia(variant_cfg)
    tb = cynthia.team_for_seed(seed) if team_b is None else [dict(p) for p in parse_team(team_b)]
    return _play(team, cynthia, tb, seed, name, policy, debug, data)


def _play(
    team: List[Dict[str, Any]],
    cynthia: CynthiaBot,
    team_b: List[Dict[str, Any]],
    seed: int,
    variant: str,
    policy: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]],
    debug: bool,
    data: GameData,
) -> Dict[str, Any]:
    if policy is None:
        policy = baseline_choose_move

    # 3. Setup Battle
    battle = Battle(team_a=team, team_b=team_b, seed=seed, data=data, debug=debug, variant=variant)

    # 4. Battle loop
    policy_fallbacks: List[Dict[str, Any]] = []

    def _call_policy(obs: Dict[str, Any], forced_switch: bool = False) -> Dict[str, Any]:
        if hasattr(policy, "last_fallback_reason"):
            policy.last_fallback_reason = None  # type: ignore[attr-defined]
        act = policy(obs)
        reason = getattr(policy, "last_fallback_reason", None)
        if reason:
            if len(policy_fallbacks) < 50:
                policy_fallbacks.append({"turn": battle.turn, "reason": reason})
            return act
        if forced_switch:
            legal_switches = [a["index"] for a in obs.get("legal_actions", []) if a.get("action") == "switch"]
            if not isinstance(act, dict) or act.get("action") != "switch" or act.get("index") not in legal_switches:
                if len(policy_fallbacks) < 50:
                    policy_fallbacks.append({"turn": battle.turn, "reason": f"illegal_switch: {act}"})
                return baseline_choose_move(obs)
        else:
            if not battle._is_legal("a", act):
                if len(policy_fallbacks) < 50:
                    policy_fallbacks.append({"turn": battle.turn, "reason": f"illegal_action: {act}"})
                return baseline_choose_move(obs)
        return act

    while not battle.is_over:
        # Check if either side needs replacement
        if battle.needs_replacement("a"):
            obs_a = battle.observation("a")
            action_a = _call_policy(obs_a, forced_switch=True)
            legal_switches_a = [act["index"] for act in obs_a.get("legal_actions", []) if act.get("action") == "switch"]
            idx_a = action_a.get("index") if action_a.get("action") == "switch" else None
            if idx_a not in legal_switches_a:
                idx_a = legal_switches_a[0] if legal_switches_a else 0
            battle.replace("a", idx_a)

        if battle.needs_replacement("b"):
            obs_b = battle.observation("b")
            action_b = cynthia.choose_move(obs_b)
            legal_switches_b = [act["index"] for act in obs_b.get("legal_actions", []) if act.get("action") == "switch"]
            idx_b = action_b.get("index") if action_b.get("action") == "switch" else None
            if idx_b not in legal_switches_b:
                idx_b = legal_switches_b[0] if legal_switches_b else 0
            battle.replace("b", idx_b)

        if battle.is_over:
            break

        if not battle.needs_replacement("a") and not battle.needs_replacement("b"):
            obs_a = battle.observation("a")
            obs_b = battle.observation("b")
            act_a = _call_policy(obs_a, forced_switch=False)
            act_b = cynthia.choose_move(obs_b)
            battle.step(act_a, act_b)

    return {
        "result": "win" if battle.winner == "a" else "loss",
        "winner": battle.winner,
        "turns": battle.turn,
        "end_reason": battle.end_reason,
        "variant": variant,
        "policy_fallbacks": policy_fallbacks,
        "first_faint_a": battle.first_faint.get("a"),
        "first_faint_b": battle.first_faint.get("b"),
        "survivors_hp": {
            "a": {p.species: p.current_hp for p in battle.teams["a"] if not p.fainted},
            "b": {p.species: p.current_hp for p in battle.teams["b"] if not p.fainted},
        },
        "log": battle.log,
    }


def evaluate(
    team_json: Union[str, Path, Dict[str, Any], List[Dict[str, Any]]],
    seeds: Optional[Iterable[int]] = None,
    variant: str = "public",
    policy: Optional[Callable[[Dict[str, Any]], Dict[str, Any]]] = None,
    total_seeds: Optional[int] = None,
) -> Dict[str, Any]:
    """Evaluate team across multiple seeds. Keeps debug=False for maximum performance.
    
    Returns:
      dict with 'win_rate', 'avg_turns_in_wins', 'losses', 'per_seed', and 'first_faint_a_summary'.
    """
    from collections import Counter

    data = _get_data()
    team = parse_team(team_json)

    is_legal, errors = validate_team(team, data=data)
    if not is_legal:
        return {
            "error": "illegal_team",
            "is_legal": False,
            "errors": errors,
        }

    if seeds is None:
        if total_seeds is not None:
            seed_list = list(range(total_seeds))
        else:
            seed_list = list(range(100))
    elif total_seeds is not None:
        seed_list = list(range(total_seeds))
    else:
        seed_list = list(seeds)
    per_seed: List[Dict[str, Any]] = []
    losses: List[int] = []
    wins_turns: List[int] = []

    for s in seed_list:
        res = run_battle(team, seed=s, variant=variant, policy=policy, debug=False)
        result_str = res["result"]
        turns = res["turns"]
        per_seed.append({
            "seed": s,
            "result": result_str,
            "winner": res["winner"],
            "turns": turns,
            "end_reason": res["end_reason"],
            "first_faint_a": res.get("first_faint_a"),
            "first_faint_b": res.get("first_faint_b"),
            "survivors_hp": res.get("survivors_hp"),
        })
        if result_str == "win":
            wins_turns.append(turns)
        else:
            losses.append(s)

    total = len(seed_list)
    win_rate = (len(wins_turns) / total * 100.0) if total > 0 else 0.0
    avg_turns = (sum(wins_turns) / len(wins_turns)) if wins_turns else 0.0

    faints_a = [r["first_faint_a"] for r in per_seed if r.get("first_faint_a")]
    first_faint_a_summary = None
    if faints_a:
        common_sp, count = Counter(faints_a).most_common(1)[0]
        first_faint_a_summary = {
            "species": common_sp,
            "count": count,
            "percent": round(count / total * 100.0, 1),
        }

    return {
        "win_rate": round(win_rate, 3),
        "total_battles": total,
        "wins": len(wins_turns),
        "losses": losses,
        "avg_turns_in_wins": round(avg_turns, 2),
        "per_seed": per_seed,
        "first_faint_a_summary": first_faint_a_summary,
    }


def format_text_log(res: Any, seed: int = 0, variant: str = "default") -> str:
    """Format a battle result dictionary or raw event log list into a clear, human-readable text log."""
    lines: List[str] = []
    lines.append(f"=== Cynthia's Gauntlet Battle Log ===")
    lines.append(f"Seed: {seed} | Variant: {variant}")
    if isinstance(res, dict):
        lines.append(f"Result: {res.get('result', '').upper()} (Winner: Side {str(res.get('winner', '')).upper()}) in {res.get('turns', 0)} turns")
        lines.append(f"End Reason: {res.get('end_reason', '')}")
        events = res.get("log", [])
    elif isinstance(res, list):
        events = res
    else:
        events = []
    lines.append("-" * 50)

    for ev in events:
        t = ev.get("turn", 0)
        etype = ev.get("type", "")

        if etype == "battle_start":
            team_a_names = [e.get("species", "") for e in ev.get("team_a", [])]
            lines.append(f"[Start] Side A Team: {', '.join(team_a_names)}")
            if ev.get("team_b"):
                team_b_names = [e.get("species", "") for e in ev.get("team_b", [])]
                lines.append(f"[Start] Side B (Cynthia) Team: {', '.join(team_b_names)}")
            else:
                lines.append(f"[Start] Side B (Cynthia) Team: [Hidden Variant]")
        elif etype == "turn_start":
            lines.append(f"\n--- Turn {t} ---")
        elif etype == "switch":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            lines.append(f"[{side_str}] Sent out {str(ev.get('pokemon', '')).upper()}!")
        elif etype == "move_used":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            order_info = f" ({ev.get('order_reason')})" if ev.get("order_reason") else ""
            lines.append(f"[{side_str}] {str(ev.get('pokemon', '')).upper()} used {str(ev.get('move', '')).upper()}{order_info} (PP: {ev.get('pp_left')})")
        elif etype == "struggle":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            lines.append(f"[{side_str}] {str(ev.get('pokemon', '')).upper()} has no moves left and used STRUGGLE!")
        elif etype == "miss":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            roll_info = f" (Roll {ev.get('accuracy_roll')}/{ev.get('effective_accuracy')})" if "accuracy_roll" in ev else ""
            lines.append(f"[{side_str}] {str(ev.get('pokemon', '')).upper()}'s attack missed!{roll_info}")
        elif etype == "damage":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            crit_str = " [CRITICAL HIT!]" if ev.get("crit") else ""
            eff = ev.get("effectiveness", 1.0)
            eff_str = ""
            if eff == 0:
                eff_str = " (No effect!)"
            elif eff > 1.0:
                eff_str = f" (Super effective! {eff}x)"
            elif 0 < eff < 1.0:
                eff_str = f" (Not very effective... {eff}x)"
            hit_str = f" [Hit {ev.get('hit_index')}/{ev.get('total_hits')}]" if ev.get("hit_index") else ""
            note_str = f" [{ev.get('note')}]" if ev.get("note") else ""
            lines.append(f"[{side_str}] {str(ev.get('pokemon', '')).upper()} took {ev.get('amount')} dmg{crit_str}{eff_str}{hit_str}{note_str} (HP: {ev.get('hp_after')}/{ev.get('hp_max')})")
        elif etype == "heal":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            lines.append(f"[{side_str}] {str(ev.get('pokemon', '')).upper()} restored {ev.get('amount')} HP! (HP: {ev.get('hp_after')}/{ev.get('hp_max')})")
        elif etype == "faint":
            side_str = "Player (A)" if ev.get("side") == "a" else "Cynthia (B)"
            lines.append(f"[{side_str}] {str(ev.get('pokemon', '')).upper()} fainted!")
        elif etype == "battle_end":
            winner_str = "Player (A)" if ev.get("winner") == "a" else "Cynthia (B)"
            lines.append(f"\n[Battle Over] Winner: {winner_str} via {ev.get('reason')} on turn {t}")

    return "\n".join(lines)


if __name__ == "__main__":
    import argparse
    import sys

    parser = argparse.ArgumentParser(description="Run a Cynthia's Gauntlet battle from CLI")
    parser.add_argument("--team", type=str, default="config/team.json", help="Path to team JSON file or JSON string")
    parser.add_argument("--seed", type=int, default=7, help="RNG seed (default: 7)")
    parser.add_argument("--variant", type=str, default=None, help="Cynthia bot variant (default: public, or 'policy' when --policy is used)")
    parser.add_argument("--log", type=str, choices=["text", "json"], default="text", help="Output format: text or json (default: text)")
    parser.add_argument("--policy", type=str, default=None, help="Path to participant policy.py (optional; defaults to baseline greedy policy)")
    parser.add_argument("--no-sandbox", action="store_true", default=False, help="Load policy in-process instead of a subprocess sandbox (faster for local dev)")
    parser.add_argument("--eval", action="store_true", default=False, help="Run multi-seed evaluation instead of a single battle")
    parser.add_argument("--seeds", type=int, default=100, help="Number of seeds for --eval mode (default: 100)")

    args = parser.parse_args()

    # If team file doesn't exist, try falling back to sample legal team
    team_path = Path(args.team)
    if not team_path.is_file():
        # Fallback candidate locations
        alt_paths = [
            Path("team.json"),
            Path("config/team.json"),
            Path("../config/team.json"),
        ]
        found = False
        for p in alt_paths:
            if p.is_file():
                team_path = p
                found = True
                break
        if not found:
            # Inline fallback legal team
            team_data = [
                {"species": "hariyama", "moves": ["close-combat", "earthquake", "iron-head", "strength"]},
                {"species": "kadabra", "moves": ["psychic", "energy-ball", "shadow-ball", "signal-beam"]},
                {"species": "sealeo", "moves": ["ice-beam", "surf", "earthquake", "signal-beam"]},
                {"species": "plusle", "moves": ["thunderbolt", "signal-beam", "iron-tail", "headbutt"]},
                {"species": "murkrow", "moves": ["drill-peck", "dark-pulse", "psychic", "heat-wave"]},
                {"species": "primeape", "moves": ["close-combat", "earthquake", "gunk-shot", "overheat"]},
            ]
        else:
            with open(team_path, "r", encoding="utf-8") as f:
                team_data = json.load(f)
    else:
        with open(team_path, "r", encoding="utf-8") as f:
            team_data = json.load(f)

    # Load participant policy (or fall back to baseline)
    policy_fn = None
    if args.policy:
        from fastsim.policy import load_policy_callable
        sandbox = not args.no_sandbox
        try:
            policy_fn = load_policy_callable(Path(args.policy), sandbox=sandbox)
            print(f"[Policy] Loaded: {args.policy} (sandbox={sandbox})", file=sys.stderr, flush=True)
        except (FileNotFoundError, ValueError, AttributeError) as exc:
            print(f"[Policy] ERROR loading policy — using baseline. Reason: {exc}", file=sys.stderr, flush=True)

    variant = args.variant if args.variant is not None else ("policy" if policy_fn is not None else "public")
    try:
        if args.eval:
            res = evaluate(team_data, total_seeds=args.seeds, variant=variant, policy=policy_fn)
            print(json.dumps(res, indent=2))
        else:
            res = run_battle(team_data, seed=args.seed, variant=variant, policy=policy_fn, debug=True)
            if args.log == "json":
                print(json.dumps(res, indent=2))
            else:
                print(format_text_log(res, seed=args.seed, variant=variant))
    finally:
        if policy_fn is not None and hasattr(policy_fn, "close"):
            policy_fn.close()
