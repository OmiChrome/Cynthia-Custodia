#!/usr/bin/env python3
"""Parity gate: vendor/sim (ground truth) vs fastsim, bit-exact.

For every (team, variant, seed) it compares winner, turns, end_reason, survivors_hp,
first_faint_a/b, policy_fallbacks, variant and the FULL debug=True log, via sha256 of the
canonical JSON (sort_keys, compact separators) of each. Vendor results are stored once in
an append-only reference file and reused (resumable); fastsim results are recomputed.

Usage:
  python tools/parity.py fixtures                      # (re)generate tests/fixtures/{rand_*.json, synth_*.json}
  python tools/parity.py run --seeds 0:100 --workers 2 # official variants x 5 teams
  python tools/parity.py run --seeds 0:300 --custom    # synthetic variant configs (dict + path)
  python tools/parity.py summary                       # table from the reference + check files

Files (append-only JSONL, one line per battle):
  checkpoints/parity/vendor_ref.jsonl   {"k": "team|variant|seed", "res": sha, "log": sha, "w":, "t":, "e":}
  checkpoints/parity/check.jsonl        {"k": ..., "ok": bool, "diff": [fields]}  (fastsim vs ref)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any, Dict, List, Tuple

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
FIX = REPO / "tests" / "fixtures"
PDIR = REPO / "checkpoints" / "parity"
REF = PDIR / "vendor_ref.jsonl"
CHECK = PDIR / "check.jsonl"

TEAMS = {
    "meomeow": REPO / "baselines" / "meomeow.json",
    "datasage": REPO / "baselines" / "datasage.json",
    "example": REPO / "baselines" / "example_best_team.json",
    "rand_a": FIX / "rand_a.json",
    "rand_edge": FIX / "rand_edge.json",
}
VARIANTS = ["public", "offensive", "defensive", "speed", "status", "policy", "aggressive", "patient"]
CUSTOM = {  # name -> how it is passed to fastsim ("dict" or "path")
    "synth_dict": "dict",
    "synth_search": "path",
    "synth_aggro": "path",
}
COMPARED = ["winner", "turns", "end_reason", "survivors_hp", "first_faint_a", "first_faint_b",
            "policy_fallbacks", "variant"]


def sha(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


def digest(r: Dict[str, Any]) -> Dict[str, Any]:
    if "error" in r:
        return {"res": sha(r), "log": "", "w": None, "t": None, "e": "error", "f": {"error": sha(r)}}
    return {"res": sha(r), "log": sha(r["log"]), "w": r["winner"], "t": r["turns"], "e": r["end_reason"],
            "f": {k: sha(r.get(k)) for k in COMPARED}}


# ---------------------------------------------------------------------------- fixtures
EDGE = {"double-slap", "comet-punch", "double-kick", "fury-attack", "twineedle", "pin-missile", "spike-cannon",
        "barrage", "fury-swipes", "bonemerang", "bone-rush", "arm-thrust", "bullet-seed", "icicle-spear",
        "rock-blast", "double-hit", "take-down", "double-edge", "submission", "absorb", "mega-drain",
        "leech-life", "giga-drain", "volt-tackle", "flare-blitz", "drain-punch", "brave-bird", "wood-hammer",
        "head-smash", "quick-attack", "mach-punch", "extreme-speed", "vacuum-wave", "bullet-punch", "ice-shard",
        "shadow-sneak", "aqua-jet", "guillotine", "horn-drill", "sonic-boom", "seismic-toss", "dragon-rage",
        "fissure", "night-shade", "sheer-cold", "swift", "aerial-ace", "shadow-punch", "magnet-bomb",
        "slash", "cross-chop", "stone-edge", "night-slash", "focus-blast", "blizzard", "thunder", "hydro-pump"}


def _vendor_env() -> None:
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    if str(REPO) not in sys.path:
        sys.path.insert(0, str(REPO))
    os.chdir(VENDOR)  # vendor load_all() reads the relative path "cynthia_data"


def make_fixtures() -> None:
    _vendor_env()
    from engine.data import load_all, is_move_supported
    from engine.validator import validate_team
    data = load_all()
    rng = random.Random(20261130)
    legal = sorted(p.identifier for p in data.pokemon.values()
                   if p.is_default_form and not p.is_legendary and not p.is_mythical and p.generation <= 4)

    def moves_for(sp: str, edge: bool) -> List[str]:
        pool = sorted(m for m in data.learnsets.get(sp, set())
                      if m in data.moves and is_move_supported(data.moves[m]))
        if len(pool) < 4:
            return []
        if edge:
            e = [m for m in pool if m in EDGE]
            rng.shuffle(e)
            rest = [m for m in pool if m not in e[:3]]
            return e[:3] + rng.sample(rest, 4 - len(e[:3]))
        return rng.sample(pool, 4)

    def build(edge: bool, name: str) -> Dict[str, Any]:
        for _ in range(100000):
            sps = rng.sample(legal, 6)
            if sum(data.costs.get(s, 99) for s in sps) > 40:
                continue
            if len({data.pokemon[s].species_id for s in sps}) < 6:
                continue
            team = [{"species": s, "moves": moves_for(s, edge)} for s in sps]
            if any(len(t["moves"]) != 4 for t in team):
                continue
            if edge and sum(m in EDGE for t in team for m in t["moves"]) < 10:
                continue
            ok, errs = validate_team(team, data=data)
            if ok:
                return {"team_name": name, "pokemon": team}
        raise RuntimeError("no legal team found")

    FIX.mkdir(parents=True, exist_ok=True)
    for name, edge in (("rand_a", False), ("rand_edge", True)):
        t = build(edge, name)
        (FIX / f"{name}.json").write_text(json.dumps(t, indent=1) + "\n")
        print(name, [(p["species"], p["moves"]) for p in t["pokemon"]])

    # Synthetic Cynthia configs (custom-variant code path). Names are unique (never public/policy).
    dragons = [
        {"species": "dragonite", "moves": ["outrage", "extreme-speed", "earthquake", "fire-punch"]},
        {"species": "salamence", "moves": ["dragon-claw", "earthquake", "flamethrower", "aerial-ace"]},
        {"species": "flygon", "moves": ["dragon-claw", "earthquake", "stone-edge", "fire-punch"]},
        {"species": "kingdra", "moves": ["dragon-pulse", "surf", "ice-beam", "signal-beam"]},
        {"species": "altaria", "moves": ["dragon-pulse", "flamethrower", "earthquake", "ice-beam"]},
        {"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "brick-break"]},
    ]
    steel = [
        {"species": "metagross", "moves": ["meteor-mash", "earthquake", "ice-punch", "bullet-punch"]},
        {"species": "scizor", "moves": ["bullet-punch", "x-scissor", "night-slash", "aerial-ace"]},
        {"species": "skarmory", "moves": ["drill-peck", "steel-wing", "night-slash", "aerial-ace"]},
        {"species": "lucario", "moves": ["aura-sphere", "dragon-pulse", "flash-cannon", "extreme-speed"]},
        {"species": "empoleon", "moves": ["surf", "ice-beam", "flash-cannon", "grass-knot"]},
        {"species": "magnezone", "moves": ["thunderbolt", "flash-cannon", "magnet-bomb", "hidden-power"]},
    ]
    with open(VENDOR / "variants" / "public.json") as f:
        pub = json.load(f)
    synth_dict = dict(pub, variant="synth_dict", team=dragons, style="defensive", shuffle_lead=True,
                      switch_threshold=1.5, switch_cooldown=2, danger_threshold=0.5, closer_species="dragonite")
    synth_search = dict(pub, variant="synth_search", style="offensive", shuffle_lead=True,
                        search_depth=2, node_budget=120, p_predict=0.5, aggression=1.3)
    synth_aggro = {"variant": "synth_aggro", "team": steel[:5] + [dragons[5]], "lead_order": [5, 4, 3, 2, 1, 0],
                   "shuffle_lead": False, "style": "aggressive", "switch_threshold": 2.0, "switch_cooldown": 3}
    for name, cfg in (("synth_dict", synth_dict), ("synth_search", synth_search), ("synth_aggro", synth_aggro)):
        (FIX / f"{name}.json").write_text(json.dumps(cfg, indent=1) + "\n")
    # Every synthetic team must be buildable by the engine (moves exist).
    for name in CUSTOM:
        cfg = json.loads((FIX / f"{name}.json").read_text())
        for p in cfg["team"]:
            assert p["species"] in data.pokemon, p
            for m in p["moves"]:
                assert m in data.moves, (name, m)
    print("fixtures written to", FIX)


# ---------------------------------------------------------------------------- vendor custom runner
def vendor_run_cfg(team: Any, seed: int, cfg_path: Path, debug: bool) -> Dict[str, Any]:
    """engine.runner.run_battle with CynthiaBot(variant=<cfg 'variant'>, config_path=cfg_path).
    Same convention as tools/custom_variant.py (Agent D). Loop copied from vendor runner."""
    from engine.baseline_policy import choose_move as baseline_choose_move
    from engine.battle import Battle
    from engine.cynthia import CynthiaBot
    from engine.runner import _get_data, parse_team
    from engine.validator import validate_team

    with open(cfg_path) as f:
        variant = str(json.load(f).get("variant", cfg_path.stem))
    data = _get_data()
    team = parse_team(team)
    ok, errors = validate_team(team, data=data)
    if not ok:
        return {"error": "illegal_team", "is_legal": False, "errors": errors}
    cynthia = CynthiaBot(variant=variant, config_path=cfg_path)
    policy = baseline_choose_move
    battle = Battle(team_a=team, team_b=cynthia.team_for_seed(seed), seed=seed, data=data, debug=debug,
                    variant=variant)
    policy_fallbacks: List[Dict[str, Any]] = []

    def _call_policy(obs, forced_switch=False):
        act = policy(obs)
        if forced_switch:
            legal = [a["index"] for a in obs.get("legal_actions", []) if a.get("action") == "switch"]
            if not isinstance(act, dict) or act.get("action") != "switch" or act.get("index") not in legal:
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
            ls = [a["index"] for a in obs_a.get("legal_actions", []) if a.get("action") == "switch"]
            idx = action_a.get("index") if action_a.get("action") == "switch" else None
            battle.replace("a", idx if idx in ls else (ls[0] if ls else 0))
        if battle.needs_replacement("b"):
            obs_b = battle.observation("b")
            action_b = cynthia.choose_move(obs_b)
            ls = [a["index"] for a in obs_b.get("legal_actions", []) if a.get("action") == "switch"]
            idx = action_b.get("index") if action_b.get("action") == "switch" else None
            battle.replace("b", idx if idx in ls else (ls[0] if ls else 0))
        if battle.is_over:
            break
        if not battle.needs_replacement("a") and not battle.needs_replacement("b"):
            obs_a = battle.observation("a")
            obs_b = battle.observation("b")
            act_a = _call_policy(obs_a)
            act_b = cynthia.choose_move(obs_b)
            battle.step(act_a, act_b)
    return {
        "result": "win" if battle.winner == "a" else "loss", "winner": battle.winner, "turns": battle.turn,
        "end_reason": battle.end_reason, "variant": variant, "policy_fallbacks": policy_fallbacks,
        "first_faint_a": battle.first_faint.get("a"), "first_faint_b": battle.first_faint.get("b"),
        "survivors_hp": {"a": {p.species: p.current_hp for p in battle.teams["a"] if not p.fainted},
                         "b": {p.species: p.current_hp for p in battle.teams["b"] if not p.fainted}},
        "log": battle.log,
    }


# ---------------------------------------------------------------------------- worker
_W: Dict[str, Any] = {}


def _winit() -> None:
    _vendor_env()
    from engine.runner import run_battle as vrun
    from fastsim.runner import run_battle as frun
    _W["v"], _W["f"] = vrun, frun
    _W["teams"] = {k: json.loads(Path(p).read_text()) for k, p in TEAMS.items()}
    _W["cfg"] = {k: json.loads((FIX / f"{k}.json").read_text()) for k in CUSTOM if (FIX / f"{k}.json").is_file()}


def _job(args: Tuple[str, str, List[int], Dict[str, Dict[str, Any]], bool, bool]) -> List[Tuple[str, Dict, Dict, float, float, Any]]:
    team_id, variant, seeds, have_ref, vendor_too, telem = args
    team = _W["teams"][team_id]
    out = []
    for s in seeds:
        k = f"{team_id}|{variant}|{s}"
        tv = 0.0
        ref = have_ref.get(k)
        vdig = None
        if ref is None or vendor_too:
            t0 = time.perf_counter()
            if variant in CUSTOM:
                r = vendor_run_cfg(team, s, FIX / f"{variant}.json", debug=True)
            else:
                r = _W["v"](team, seed=s, variant=variant, debug=True)
            tv = time.perf_counter() - t0
            vdig = digest(r)
            if ref is None:
                ref = vdig
        t0 = time.perf_counter()
        if variant in CUSTOM:
            how = CUSTOM[variant]
            spec = _W["cfg"][variant] if how == "dict" else str(FIX / f"{variant}.json")
        else:
            spec = variant
        if telem:
            # Telemetry on (fastsim/telemetry.py): the battle must be identical to the vendor reference.
            from fastsim import telemetry as T
            with T.recording() as rec:
                r2 = _W["f"](team, seed=s, variant=spec, debug=True)
            T.summarize(r2, rec, team_id, variant, s, "parity_telem")  # must not raise
        else:
            r2 = _W["f"](team, seed=s, variant=spec, debug=True)
        tf = time.perf_counter() - t0
        out.append((k, ref, digest(r2), tv, tf, vdig))
    return out


def load_jsonl(p: Path) -> Dict[str, Dict[str, Any]]:
    d: Dict[str, Dict[str, Any]] = {}
    if p.is_file():
        for line in p.open():
            try:
                o = json.loads(line)
                d[o["k"]] = o
            except (json.JSONDecodeError, KeyError):
                pass  # torn last line
    return d


def run(seeds: List[int], workers: int, custom: bool, teams: List[str], chunk: int,
        tag: str = "", vendor_too: bool = False, telemetry: bool = False) -> int:
    """tag: write checks to check_<tag>.jsonl (e.g. "pypy"). vendor_too: also re-run the vendor
    engine in this interpreter and compare it with the stored (CPython) reference."""
    PDIR.mkdir(parents=True, exist_ok=True)
    if telemetry and not tag:
        tag = "telem"  # separate check file: the telemetry-on gate never mixes with the plain gate
    check_path = PDIR / f"check_{tag}.jsonl" if tag else CHECK
    ref = load_jsonl(REF)
    done = {k for k, o in load_jsonl(check_path).items() if o.get("ok")}
    variants = list(CUSTOM) if custom else VARIANTS
    jobs = []
    for t in teams:
        for v in variants:
            todo = [s for s in seeds if f"{t}|{v}|{s}" not in done]
            for i in range(0, len(todo), chunk):
                part = todo[i:i + chunk]
                jobs.append((t, v, part, {f"{t}|{v}|{s}": ref[f"{t}|{v}|{s}"] for s in part if f"{t}|{v}|{s}" in ref},
                             vendor_too, telemetry))
    total = sum(len(j[2]) for j in jobs)
    print(f"[parity] {total} battles to check ({len(jobs)} jobs, {workers} workers)", flush=True)
    n = bad = 0
    tv = tf = 0.0
    nv = 0
    t_start = time.time()
    with Pool(workers, initializer=_winit) as pool, REF.open("a") as fr, check_path.open("a") as fc:
        for res in pool.imap_unordered(_job, jobs):
            for k, r_ref, r_fast, a, b, vdig in res:
                if k not in ref:
                    slim = {kk: vv for kk, vv in r_ref.items() if kk != "f"}  # compact on disk
                    fr.write(json.dumps(dict(slim, k=k), separators=(",", ":")) + "\n")
                    ref[k] = r_ref
                if vdig is not None:
                    tv += a
                    nv += 1
                if "f" in r_ref:
                    diff = [f for f in r_ref["f"] if r_ref["f"][f] != r_fast["f"].get(f)]
                else:  # stored refs keep only res/log/w/t/e
                    diff = [f for f in ("w", "t", "e") if r_ref[f] != r_fast[f]]
                if r_ref["log"] != r_fast["log"]:
                    diff.append("log")
                if r_ref["res"] != r_fast["res"]:
                    diff.append("res")
                if vdig is not None and vdig["res"] != r_ref["res"]:
                    diff.append("vendor_vs_ref")
                ok = not diff
                fc.write(json.dumps({"k": k, "ok": ok, **({} if ok else {"diff": diff})}, separators=(",", ":")) + "\n")
                n += 1
                tf += b
                if not ok:
                    bad += 1
                    print(f"[parity] MISMATCH {k} {diff}", flush=True)
            fr.flush()
            fc.flush()
            if n and (n % 2000 < len(res)):
                el = time.time() - t_start
                print(f"[parity] {n}/{total} checked, {bad} mismatches, {el:.0f}s", flush=True)
    sp = f", vendor {tv / nv * 1000:.1f} ms vs fast {tf / max(n, 1) * 1000:.1f} ms (debug=True)" if nv else ""
    print(f"[parity] DONE: {n} checked, {bad} mismatches{sp}", flush=True)
    try:  # simulation counter: every fast battle and every vendor battle run here
        sys.path.insert(0, str(REPO))
        from tools import simcount
        simcount.add("parity", n + nv)
        simcount.flush()
    except Exception as exc:
        print(f"[parity] simcount not updated: {exc}", flush=True)
    return bad


def summary(tag: str = "") -> None:
    chk = load_jsonl(PDIR / f"check_{tag}.jsonl" if tag else CHECK)
    from collections import defaultdict
    agg: Dict[Tuple[str, str], List[int]] = defaultdict(lambda: [0, 0, 10**9, -1])
    for k, o in chk.items():
        t, v, s = k.split("|")
        a = agg[(t, v)]
        a[0] += 1
        a[1] += 0 if o["ok"] else 1
        a[2] = min(a[2], int(s))
        a[3] = max(a[3], int(s))
    teams = sorted({t for t, _ in agg})
    vs = [v for v in VARIANTS + list(CUSTOM) if any(v == vv for _, vv in agg)]
    print("| team | " + " | ".join(vs) + " |")
    print("|---|" + "---|" * len(vs))
    for t in teams:
        cells = []
        for v in vs:
            a = agg.get((t, v))
            cells.append(f"{a[0] - a[1]}/{a[0]}" if a else "-")
        print(f"| {t} | " + " | ".join(cells) + " |")
    tot = sum(a[0] for a in agg.values())
    badn = sum(a[1] for a in agg.values())
    print(f"\nTOTAL {tot} battles compared, {badn} mismatches")


def parse_seeds(s: str) -> List[int]:
    a, b = s.split(":")
    return list(range(int(a), int(b)))


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("fixtures")
    r = sub.add_parser("run")
    r.add_argument("--seeds", default="0:100")
    r.add_argument("--workers", type=int, default=2)
    r.add_argument("--custom", action="store_true")
    r.add_argument("--teams", default=",".join(TEAMS))
    r.add_argument("--chunk", type=int, default=25)
    r.add_argument("--tag", default="", help="checks go to check_<tag>.jsonl (e.g. pypy)")
    r.add_argument("--vendor-too", action="store_true", help="re-run vendor here and compare with stored ref")
    r.add_argument("--telemetry", action="store_true",
                   help="fastsim runs with telemetry recording on (checks -> check_telem.jsonl unless --tag)")
    sm = sub.add_parser("summary")
    sm.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.cmd == "fixtures":
        make_fixtures()
    elif a.cmd == "run":
        bad = run(parse_seeds(a.seeds), a.workers, a.custom, a.teams.split(","), a.chunk, a.tag, a.vendor_too,
                  a.telemetry)
        sys.exit(1 if bad else 0)
    else:
        summary(a.tag)


if __name__ == "__main__":
    main()
