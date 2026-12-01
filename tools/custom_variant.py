"""Run a battle on the ORIGINAL simulator (vendor/sim) against an arbitrary Cynthia variant config.

The engine is not modified. `run_battle_cfg` is a line-for-line copy of `engine.runner.run_battle`'s
loop with exactly one change: CynthiaBot is built with `config_path=<file>` instead of a variant
name lookup in variants/ or variants_private/.

How the variant name is used by the engine (checked in vendor/sim/engine):
  * `CynthiaBot.variant = params.get("variant", variant)`; the lead shuffle seed string is
    f"lead-{self.variant}-{seed}", so the config's own "variant" field decides the shuffle.
  * `Battle(variant=...)`: "policy" turns on boss mode (damage multipliers on ~30% of seeds),
    "public" only changes the debug battle_start log entry. Every other name is neutral.
  * runner.run_battle passes its `variant` argument (not the config's field) to Battle; for the
    official configs the two are equal. Here Battle gets the config's "variant" field.
Synthetic configs therefore must use unique names, never "public" or "policy".

Usage:
    from tools.custom_variant import run_battle_cfg
    r = run_battle_cfg(team, seed, "pool/tier3/t3_dragons.json")      # or a dict
    python tools/custom_variant.py --selftest --n 50                   # parity vs run_battle
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

_RESERVED = {"public", "policy"}
_CFG_CACHE: Dict[str, Path] = {}
_TMPDIR: Optional[Path] = None


def _enter_vendor() -> None:
    """vendor/sim's load_all() reads the relative path 'cynthia_data', so cwd must be vendor/sim."""
    p = str(VENDOR)
    if p not in sys.path:
        sys.path.insert(0, p)
    if Path.cwd() != VENDOR:
        os.chdir(VENDOR)


def official_config_path(name: str) -> Path:
    for d in ("variants", "variants_private"):
        p = VENDOR / d / f"{name}.json"
        if p.is_file():
            return p
    raise FileNotFoundError(name)


def resolve_cfg(cfg: Union[str, Path, Dict[str, Any]]) -> Path:
    """Return an absolute JSON path for a config given as a path, an official name, or a dict."""
    global _TMPDIR
    if isinstance(cfg, dict):
        blob = json.dumps(cfg, sort_keys=True).encode()
        key = hashlib.sha1(blob).hexdigest()
        if key not in _CFG_CACHE:
            if _TMPDIR is None:
                _TMPDIR = Path(tempfile.mkdtemp(prefix="cyn_cfg_"))
            p = _TMPDIR / f"{key}.json"
            p.write_text(json.dumps(cfg))
            _CFG_CACHE[key] = p
        return _CFG_CACHE[key]
    p = Path(cfg)
    if not p.is_absolute():
        p = (REPO / p) if (REPO / p).is_file() else p.resolve()
    if p.is_file():
        return p
    return official_config_path(str(cfg))  # bare official name like "public"


def cfg_variant_name(cfg_path: Path) -> str:
    with open(cfg_path, "r", encoding="utf-8") as f:
        return str(json.load(f).get("variant", cfg_path.stem))


def run_battle_cfg(
    team_json: Any,
    seed: int,
    cfg: Union[str, Path, Dict[str, Any]],
    debug: bool = False,
    allow_reserved: bool = False,
    team_b: Any = None,
) -> Dict[str, Any]:
    """engine.runner.run_battle with CynthiaBot(config_path=cfg). policy is always the baseline.
    team_b: optional explicit Cynthia team order (Phase 4 forced-lead variants); None = cynthia.team_for_seed(seed)."""
    cfg_path = resolve_cfg(cfg)
    _enter_vendor()
    from engine.baseline_policy import choose_move as baseline_choose_move
    from engine.battle import Battle
    from engine.cynthia import CynthiaBot
    from engine.runner import _get_data, parse_team
    from engine.validator import validate_team

    variant = cfg_variant_name(cfg_path)
    if variant in _RESERVED and not allow_reserved:
        official = VENDOR / "variants" / f"{variant}.json"
        if cfg_path.resolve() != official.resolve():
            raise ValueError(f"custom config {cfg_path} uses reserved variant name '{variant}'")

    data = _get_data()
    team = parse_team(team_json)

    # 1. Validate team
    is_legal, errors = validate_team(team, data=data)
    if not is_legal:
        return {"error": "illegal_team", "is_legal": False, "errors": errors}

    # 2. Setup Cynthia bot and policy  (the ONLY change vs runner.run_battle)
    cynthia = CynthiaBot(variant=variant, config_path=cfg_path)
    policy: Callable[[Dict[str, Any]], Dict[str, Any]] = baseline_choose_move

    # 3. Setup Battle
    tb = cynthia.team_for_seed(seed) if team_b is None else [dict(p) for p in team_b]
    battle = Battle(team_a=team, team_b=tb, seed=seed, data=data, debug=debug, variant=variant)

    # 4. Battle loop (copied from engine/runner.py)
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


def log_hash(log: List[Dict[str, Any]]) -> str:
    return hashlib.sha1(json.dumps(log, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _selftest(n: int, seed_start: int, teams: List[str]) -> int:
    """Compare run_battle_cfg(official json) with engine.runner.run_battle(name) bit-for-bit."""
    _enter_vendor()
    from engine.runner import run_battle
    official = ["public", "offensive", "defensive", "speed", "status", "policy", "aggressive", "patient"]
    total = bad = 0
    for tp in teams:
        team = json.loads((REPO / tp).read_text())
        for v in official:
            vb = 0
            for s in range(seed_start, seed_start + n):
                a = run_battle(team, seed=s, variant=v, debug=True)  # policy=None (never pass policy=)
                b = run_battle_cfg(team, s, official_config_path(v), debug=True, allow_reserved=True)
                same = (a["winner"] == b["winner"] and a["turns"] == b["turns"]
                        and a["end_reason"] == b["end_reason"] and log_hash(a["log"]) == log_hash(b["log"]))
                total += 1
                if not same:
                    bad += 1
                    vb += 1
            print(f"{tp:28s} {v:11s} mismatches {vb}/{n}", flush=True)
    print(f"TOTAL {total - bad}/{total} identical (winner, turns, end_reason, full-log hash)")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--seed-start", type=int, default=0)
    ap.add_argument("--teams", default="baselines/meomeow.json,baselines/datasage.json")
    ap.add_argument("--team")
    ap.add_argument("--cfg")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    if a.selftest:
        sys.exit(_selftest(a.n, a.seed_start, a.teams.split(",")))
    team = json.loads((REPO / a.team).read_text()) if not Path(a.team).is_absolute() else json.loads(Path(a.team).read_text())
    r = run_battle_cfg(team, a.seed, a.cfg)
    print({k: r[k] for k in ("winner", "turns", "end_reason", "variant")})
