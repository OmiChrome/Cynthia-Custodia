#!/usr/bin/env python3
"""Stage 6 adversary: one-sided double oracle against OUR top-5 teams (reports/PHASE3_PLAN.md, stage 6).

Opponent genome = a Cynthia variant config:
  * 6 LEGAL Pokemon: default form, not legendary, not mythical, Gen 1-4, any cost, unique species;
  * 4 distinct moves each, from the species' Gen 4 learnset, supported, non-status (fixed-damage and
    OHKO moves are allowed because the engine supports them);
  * AI params sampled from the value ranges of the official variant files (vendor/sim/variants*).
Fitness of an opponent = 1 - mean win rate of our top-5 distinct teams against it, on CRN seeds
(search block 70 = seeds 7,000,000+; the same seeds for every team and every opponent).

Round k (resumable, each generation checkpointed):
  gen 0: 60 random legal opponents; gen 1..15: (mu+lambda) with 57 tournament-selected mutants + 3 random
  immigrants per generation. Every opponent is evaluated at 60 battles per our team.
  final: the top 10 of the whole archive (by the 60-battle fitness) are re-evaluated at 300 battles per team.
  winners = those whose 300-battle mean win rate for our top 5 is < 0.5 (else the 3 strongest) are saved as
  pool/tier3/t3_adv_r<k>_<id>.json (the same JSON as the candidate file, so the Evaluator label is stable).

Usage:
  python3 tools/adversary.py round --round K [--gens 15] [--pop 60] [--minutes 15] [--workers 4]
        exit 0 = round finished (final.json written), exit 3 = time budget spent (resume by re-running)
  python3 tools/adversary.py validate --round K     fresh seeds (block 71, 300 per team) + determinism check
  python3 tools/adversary.py giratina               policy (Giratina) results of our top 5, per round
  python3 tools/adversary.py status
Heavy work goes through tools/jobqueue.py (see STATE.md). Never passes policy= to run_battle.
"""
from __future__ import annotations

import argparse
import copy
import glob
import hashlib
import json
import math
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from fastsim.runner import _get_data  # noqa: E402
from fastsim.data import is_move_supported  # noqa: E402
from fastsim.validator import validate_team  # noqa: E402
from tools.simapi import Evaluator  # noqa: E402
from tools.resultsdb import ResultsDB  # noqa: E402

VENDOR = REPO / "vendor" / "sim"
CKPT = REPO / "checkpoints" / "S2_adv"
CAND = CKPT / "cand"
POOL_T3 = REPO / "pool" / "tier3"
LEADERBOARD = REPO / "checkpoints" / "leaderboard.json"
BOARD_GLOB = str(REPO / "checkpoints" / "S2_race1" / "board_gen*.json")

RUN = "S2_adv"            # search rows (block 70, round evaluations)
VAL_RUN = "S2_adv_val"    # fresh-seed validation rows (block 71)
BLOCK = 100_000
SEARCH_BLOCK = 70
VAL_BLOCK = 71
SEEDS60 = list(range(SEARCH_BLOCK * BLOCK, SEARCH_BLOCK * BLOCK + 60))
SEEDS300 = list(range(SEARCH_BLOCK * BLOCK, SEARCH_BLOCK * BLOCK + 300))
VAL_SEEDS300 = list(range(VAL_BLOCK * BLOCK, VAL_BLOCK * BLOCK + 300))
T1 = ("public", "aggressive", "patient")
WIN_THR = 0.5
IMMIG = 3
P_DEPTH1 = 0.15          # probability of search_depth=1 in a sampled/mutated opponent
NAME_RE = re.compile(r"^t3_adv_r(\d+)_(\d+)$")
FLOAT_KEYS = ("switch_threshold", "danger_threshold", "weak_offense_threshold", "aggression",
              "status_weight", "priority_weight", "endgame_closer_weight", "stall_penalty")
INT_KEYS = ("switch_cooldown",)


# ---------------------------------------------------------------------------- official ranges
def official_ranges() -> Dict[str, Any]:
    """Value ranges read from the 8 official variant files (vendor/sim/variants*/)."""
    vals: Dict[str, List[Any]] = {}
    styles = set()
    files = sorted(glob.glob(str(VENDOR / "variants" / "*.json"))) + sorted(glob.glob(str(VENDOR / "variants_private" / "*.json")))
    for f in files:
        cfg = json.loads(Path(f).read_text())
        for k in FLOAT_KEYS + INT_KEYS:
            if k in cfg:
                vals.setdefault(k, []).append(cfg[k])
        if "style" in cfg:
            styles.add(cfg["style"])
    out: Dict[str, Any] = {"float": {}, "int_choices": {}, "styles": sorted(styles)}
    for k in FLOAT_KEYS:
        out["float"][k] = (float(min(vals[k])), float(max(vals[k])))
    for k in INT_KEYS:
        out["int_choices"][k] = sorted(set(int(v) for v in vals[k]))
    return out


R = official_ranges()


# ---------------------------------------------------------------------------- legal building blocks
_LEGAL: Optional[List[str]] = None


def damaging_moves(data, species: str) -> List[str]:
    """Supported non-status moves of the species' Gen 4 learnset, sorted (deterministic)."""
    out = []
    for m in sorted(data.learnsets.get(species, ())):
        mv = data.moves.get(m)
        if mv is None or mv.category == "status" or not is_move_supported(mv):
            continue
        out.append(m)
    return out


def legal_species(data=None) -> List[str]:
    """Species allowed for OUR opponent: base form, not legendary/mythical, Gen 1-4, >= 4 damaging moves."""
    global _LEGAL
    if _LEGAL is None:
        data = data or _get_data()
        out = []
        for ident in sorted(data.pokemon):
            pk = data.pokemon[ident]
            if not pk.is_default_form or pk.is_legendary or pk.is_mythical or not (1 <= pk.generation <= 4):
                continue
            if len(damaging_moves(data, ident)) >= 4:
                out.append(ident)
        _LEGAL = out
    return _LEGAL


def _move_weight(data, species_types: Sequence[str], m: str) -> float:
    mv = data.moves[m]
    w = 3.0 if mv.type in species_types else 1.0          # STAB
    if (mv.accuracy or 100) >= 90:
        w *= 1.5
    if (mv.power or 60) >= 80:
        w *= 1.5
    if (mv.priority or 0) > 0:
        w *= 1.3
    return w


def pick_moves(rng: random.Random, data, species: str, k: int = 4, exclude: Sequence[str] = ()) -> List[str]:
    """k distinct damaging moves, weighted towards STAB, accuracy, power and priority."""
    pool = [m for m in damaging_moves(data, species) if m not in exclude]
    types = data.pokemon[species].types
    chosen: List[str] = []
    for _ in range(k):
        ws = [_move_weight(data, types, m) for m in pool]
        i = rng.choices(range(len(pool)), weights=ws)[0]
        chosen.append(pool.pop(i))
    return chosen


def sample_params(rng: random.Random, species: Sequence[str]) -> Dict[str, Any]:
    p: Dict[str, Any] = {"style": rng.choice(R["styles"])}
    for k, (lo, hi) in R["float"].items():
        p[k] = round(rng.uniform(lo, hi), 2)
    p["switch_cooldown"] = rng.choice(R["int_choices"]["switch_cooldown"])
    p["shuffle_lead"] = rng.random() < 0.5
    lead = list(range(6))
    rng.shuffle(lead)
    p["lead_order"] = lead
    p["closer_species"] = rng.choice(list(species))
    p["level"] = 6
    p["search_depth"] = 1 if rng.random() < P_DEPTH1 else 0
    p["node_budget"] = 500
    p["time_budget_ms"] = 50.0
    p["p_predict"] = 0.0
    return p


def random_genome(rng: random.Random, data) -> Dict[str, Any]:
    L = legal_species(data)
    sp: List[str] = []
    while len(sp) < 6:
        c = rng.choice(L)
        if c not in sp:
            sp.append(c)
    moves = [pick_moves(rng, data, s) for s in sp]
    return {"species": sp, "moves": moves, "params": sample_params(rng, sp)}


def config_of(g: Dict[str, Any], name: str) -> Dict[str, Any]:
    """Genome -> variant JSON in the same layout as pool/tier3/*.json (team in base order, lead_order applied by the AI)."""
    cfg: Dict[str, Any] = {
        "variant": name,
        "archetype": "adv",
        "description": "adversarial opponent (stage 6, one-sided double oracle vs our top 5)",
        "team": [{"species": s, "moves": list(m)} for s, m in zip(g["species"], g["moves"])],
    }
    cfg.update(g["params"])
    return cfg


def genome_of(cfg: Dict[str, Any]) -> Dict[str, Any]:
    keys = set(FLOAT_KEYS) | set(INT_KEYS) | {"style", "shuffle_lead", "lead_order", "closer_species", "level",
                                              "search_depth", "node_budget", "time_budget_ms", "p_predict"}
    return {"species": [t["species"] for t in cfg["team"]], "moves": [list(t["moves"]) for t in cfg["team"]],
            "params": {k: cfg[k] for k in keys if k in cfg}}


def ghash(g: Dict[str, Any]) -> str:
    """Content hash of a genome (ignores the variant name): dedupes the archive."""
    s = json.dumps({"species": g["species"], "moves": g["moves"], "params": g["params"]}, sort_keys=True)
    return hashlib.sha1(s.encode()).hexdigest()[:16]


# ---------------------------------------------------------------------------- legality checker
def check_config(cfg: Dict[str, Any], data=None) -> List[str]:
    """Explicit legality rules for an OPPONENT config. Returns a list of errors (empty = legal).

    Our team is validated by the engine; Cynthia's team is not, so every rule is checked here:
    name, 6 unique base-form species, not legendary/mythical, Gen 1-4, 4 distinct supported non-status moves
    from the Gen 4 learnset; plus parameter types and ranges from the official files.
    """
    data = data or _get_data()
    errs: List[str] = []
    name = cfg.get("variant")
    if not isinstance(name, str) or not NAME_RE.match(name):
        errs.append(f"variant {name!r} must match t3_adv_r<round>_<k>")
    team = cfg.get("team")
    if not isinstance(team, list) or len(team) != 6:
        return errs + ["team must be a list of exactly 6 Pokemon"]
    members = []
    for t in team:
        if not isinstance(t, dict):
            return errs + ["team entries must be dicts"]
        members.append({"species": t.get("species"), "moves": t.get("moves", [])})
    ok, verrs = validate_team(members, data=data, budget_cap=10 ** 9)  # all engine rules except the cost cap
    errs += [f"validator: {e}" for e in verrs]
    species = [t.get("species") for t in team]
    for t in team:
        s = t.get("species")
        if s not in data.pokemon:
            continue
        pk = data.pokemon[s]
        if not (1 <= pk.generation <= 4):
            errs.append(f"{s}: generation {pk.generation} (must be Gen 1-4)")
        if pk.is_legendary or pk.is_mythical:
            errs.append(f"{s}: legendary/mythical")
        if not pk.is_default_form:
            errs.append(f"{s}: not a base form")
        moves = t.get("moves", [])
        if len(set(moves)) != 4 or len(moves) != 4:
            errs.append(f"{s}: needs exactly 4 distinct moves")
        for m in moves:
            mv = data.moves.get(m)
            if mv is None:
                errs.append(f"{s}: unknown move {m}")
            elif mv.category == "status":
                errs.append(f"{s}: {m} is a status move")
            elif m not in data.learnsets.get(s, set()):
                errs.append(f"{s}: {m} not in the Gen 4 learnset")
            elif not is_move_supported(mv):
                errs.append(f"{s}: {m} unsupported by the simulator")
    lead = cfg.get("lead_order")
    if not isinstance(lead, list) or sorted(lead) != list(range(6)):
        errs.append("lead_order must be a permutation of 0..5")
    if not isinstance(cfg.get("shuffle_lead"), bool):
        errs.append("shuffle_lead must be a bool")
    if cfg.get("style") not in R["styles"]:
        errs.append(f"style {cfg.get('style')!r} not in official styles {R['styles']}")
    if cfg.get("closer_species") not in species:
        errs.append("closer_species must be one of the team's species")
    for k, (lo, hi) in R["float"].items():
        v = cfg.get(k)
        if not isinstance(v, (int, float)) or isinstance(v, bool) or not (lo - 1e-9 <= v <= hi + 1e-9):
            errs.append(f"{k}={v!r} outside official range [{lo}, {hi}]")
    for k in INT_KEYS:
        if cfg.get(k) not in R["int_choices"][k]:
            errs.append(f"{k}={cfg.get(k)!r} not in official values {R['int_choices'][k]}")
    if cfg.get("search_depth") not in (0, 1):
        errs.append("search_depth must be 0 or 1")
    if cfg.get("node_budget") != 500:
        errs.append("node_budget must be 500 (official)")
    return errs


# ---------------------------------------------------------------------------- operators
def _resample_one(rng: random.Random, g: Dict[str, Any], key: str) -> None:
    p = g["params"]
    if key in R["float"]:
        lo, hi = R["float"][key]
        p[key] = round(rng.uniform(lo, hi), 2)
    elif key == "style":
        p["style"] = rng.choice(R["styles"])
    elif key == "switch_cooldown":
        p["switch_cooldown"] = rng.choice(R["int_choices"]["switch_cooldown"])
    elif key == "shuffle_lead":
        p["shuffle_lead"] = not p["shuffle_lead"]
    elif key == "closer_species":
        p["closer_species"] = rng.choice(g["species"])
    elif key == "search_depth":
        p["search_depth"] = 1 if rng.random() < P_DEPTH1 else 0


RESAMPLE_KEYS = list(FLOAT_KEYS) + ["style", "switch_cooldown", "shuffle_lead", "closer_species", "search_depth"]


def mutate(rng: random.Random, g: Dict[str, Any], data) -> Dict[str, Any]:
    """One mutation (swap species / swap move / re-sample AI params / reorder). Re-tries until legal."""
    for _ in range(50):
        h = copy.deepcopy(g)
        op = rng.choices(["swap_species", "swap_move", "resample", "reorder"], weights=[2, 3, 3, 2])[0]
        if op == "swap_species":
            i = rng.randrange(6)
            cands = [s for s in legal_species(data) if s not in h["species"]]
            s = rng.choice(cands)
            h["species"][i] = s
            h["moves"][i] = pick_moves(rng, data, s)
            if h["params"]["closer_species"] not in h["species"]:
                h["params"]["closer_species"] = s if h["params"]["closer_species"] == g["species"][i] else rng.choice(h["species"])
        elif op == "swap_move":
            i = rng.randrange(6)
            j = rng.randrange(4)
            s = h["species"][i]
            new = pick_moves(rng, data, s, k=1, exclude=h["moves"][i])[0]
            h["moves"][i][j] = new
        elif op == "resample":
            for key in rng.sample(RESAMPLE_KEYS, rng.randint(1, 3)):
                _resample_one(rng, h, key)
        else:
            if rng.random() < 0.7:
                a, b = rng.sample(range(6), 2)
                lo = h["params"]["lead_order"]
                lo[a], lo[b] = lo[b], lo[a]
            else:
                h["params"]["shuffle_lead"] = not h["params"]["shuffle_lead"]
        if not check_config(config_of(h, "t3_adv_r0_0"), data):
            return h
    return copy.deepcopy(g)


def tournament(rng: random.Random, pop: List[Dict[str, Any]], k: int = 3) -> Dict[str, Any]:
    cands = [pop[rng.randrange(len(pop))] for _ in range(k)]
    return max(cands, key=lambda r: (r["fit"], r["name"]))


# ---------------------------------------------------------------------------- our top 5
def our_top5() -> List[Dict[str, Any]]:
    """Our top-5 distinct teams by L (mean win rate vs public, aggressive, patient), from the leaderboard and
    the race boards. A team's most-tested record is used (largest n)."""
    recs: Dict[str, Dict[str, Any]] = {}

    def add(h, team, L, n, src, policy):
        if L is None or n is None:
            return
        cur = recs.get(h)
        if cur is None or n > cur["n"]:
            recs[h] = {"hash": h, "team": team, "L": float(L), "n": int(n), "src": src,
                       "policy": cur["policy"] if cur and cur["policy"] and not policy else policy}
        elif policy and not cur["policy"]:
            cur["policy"] = policy

    if LEADERBOARD.exists():
        for e in json.loads(LEADERBOARD.read_text()):
            pv = e.get("per_variant", {})
            n = max((pv[v]["n"] for v in T1 if v in pv), default=None)
            pol = pv.get("policy")
            policy = [round(pol["win_rate"] * pol["n"]), pol["n"]] if pol else None
            add(e["hash"], e["team"], e.get("L"), n, "leaderboard.json", policy)
    for f in sorted(glob.glob(BOARD_GLOB)):
        for e in json.loads(Path(f).read_text()):
            wr = e.get("wr", {})
            n = e.get("n")
            policy = wr.get("policy")
            add(e["hash"], e["team"], e.get("L"), n, Path(f).name, policy)
    ranked = sorted(recs.values(), key=lambda r: (-r["L"], -r["n"], r["hash"]))
    return ranked[:5]


def _snapshot(rdir: Path) -> List[Dict[str, Any]]:
    p = rdir / "our_top5.json"
    if p.exists():
        return json.loads(p.read_text())
    top = our_top5()
    _write_json(p, top)
    return top


# ---------------------------------------------------------------------------- io helpers
def _write_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1) + "\n")
    tmp.replace(path)


def _cand_path(name: str) -> Path:
    return CAND / f"{name}.json"


def _write_cand(name: str, g: Dict[str, Any]) -> Path:
    p = _cand_path(name)
    if not p.exists():
        _write_json(p, config_of(g, name))
    return p


def _fit(rec: Dict[str, Any]) -> float:
    """1 - mean win rate of our teams against the opponent (60-battle archive value)."""
    return 1.0 - sum(k / n for k, n in zip(rec["k"], rec["n"])) / len(rec["k"])


def _evaluate(ev: Evaluator, recs: List[Dict[str, Any]], our: List[Dict[str, Any]], seeds: Sequence[int],
              field: str) -> None:
    """Fill rec[field] = per-team wins and rec[field+'_n'] = per-team battles (rec-major, team-major)."""
    tasks = []
    for r in recs:
        spec = f"file:{REPO / r['file']}"  # absolute: never resolved against the CWD
        for t in our:
            for s in seeds:
                tasks.append((t["team"], spec, s))
    rows = ev.evaluate(tasks) if tasks else []
    p = 0
    for r in recs:
        ks, ns = [], []
        for _ in our:
            ks.append(sum(int(row["win"]) for row in rows[p:p + len(seeds)]))
            ns.append(len(seeds))
            p += len(seeds)
        r[field] = ks
        r[field + "_n"] = ns


def _load_archive(rdir: Path) -> Dict[str, Dict[str, Any]]:
    p = rdir / "archive.json"
    if not p.exists():
        return {}
    return {r["hash"]: r for r in json.loads(p.read_text())}


def _save_archive(rdir: Path, archive: Dict[str, Dict[str, Any]]) -> None:
    _write_json(rdir / "archive.json", sorted(archive.values(), key=lambda r: r["name"]))


def _new_recs(gens_genomes: List[Dict[str, Any]], next_id: int, rnd: int) -> Tuple[List[Dict[str, Any]], int]:
    recs = []
    for g in gens_genomes:
        name = f"t3_adv_r{rnd}_{next_id}"
        next_id += 1
        recs.append({"name": name, "hash": ghash(g), "genome": g, "file": str(_write_cand(name, g).relative_to(REPO))})
    return recs, next_id


def _ensure_names_unique(recs):
    for r in recs:
        assert NAME_RE.match(r["name"]), r["name"]


# ---------------------------------------------------------------------------- the round
def run_round(rnd: int, gens: int, pop_size: int, minutes: float, workers: int) -> int:
    t0 = time.time()
    rdir = CKPT / f"round{rnd}"
    rdir.mkdir(parents=True, exist_ok=True)
    CAND.mkdir(parents=True, exist_ok=True)
    if (rdir / "final.json").exists():
        print(f"[adv r{rnd}] done (final.json present)")
        return 0
    our = _snapshot(rdir)
    data = _get_data()
    print(f"[adv r{rnd}] our top {len(our)}: " + ", ".join(f"{o['hash']} L={o['L']:.3f} ({o['src']})" for o in our), flush=True)

    archive = _load_archive(rdir)
    gfiles = sorted(rdir.glob("gen_*.json"))
    with Evaluator(workers=workers, run=RUN, telemetry=False) as ev:
        if gfiles:
            st = json.loads(gfiles[-1].read_text())
            g_done, pop, next_id = st["gen"], st["pop"], st["next_id"]
            print(f"[adv r{rnd}] resume after gen {g_done} (pop {len(pop)}, archive {len(archive)})", flush=True)
        else:
            rng = random.Random(f"adv-r{rnd}-g0")
            genomes = []
            seen = set()
            while len(genomes) < pop_size:
                g = random_genome(rng, data)
                if ghash(g) not in seen:
                    seen.add(ghash(g))
                    genomes.append(g)
            recs, next_id = _new_recs(genomes, 1, rnd)
            _evaluate(ev, recs, our, SEEDS60, "k")
            for r in recs:
                r["fit"] = _fit({"k": r["k"], "n": r["k_n"]})
                archive[r["hash"]] = r
            pop = sorted(recs, key=lambda r: (-r["fit"], r["name"]))
            g_done = 0
            _save_archive(rdir, archive)
            _write_json(rdir / "gen_0000.json", {"gen": 0, "next_id": next_id, "pop": pop, "elapsed_s": time.time() - t0})
            print(f"[adv r{rnd}] gen 0: best fit {pop[0]['fit']:.3f} mean {sum(r['fit'] for r in pop)/len(pop):.3f}", flush=True)

        while g_done < gens:
            if time.time() - t0 > minutes * 60:
                print(f"[adv r{rnd}] time budget spent after gen {g_done}; re-run to resume", flush=True)
                return 3
            g = g_done + 1
            rng = random.Random(f"adv-r{rnd}-g{g}")
            seen = {r["hash"] for r in pop} | set(archive)
            genomes: List[Dict[str, Any]] = []
            attempts = 0
            while len(genomes) < pop_size - IMMIG and attempts < 20000:
                attempts += 1
                parent = tournament(rng, pop)
                child = mutate(rng, parent["genome"], data)
                h = ghash(child)
                if h in seen:
                    continue
                seen.add(h)
                genomes.append(child)
            while len(genomes) < pop_size:  # immigrants (and any shortfall from the mutation loop)
                child = random_genome(rng, data)
                h = ghash(child)
                if h not in seen:
                    seen.add(h)
                    genomes.append(child)
            recs, next_id = _new_recs(genomes, next_id, rnd)
            _evaluate(ev, recs, our, SEEDS60, "k")
            for r in recs:
                r["fit"] = _fit({"k": r["k"], "n": r["k_n"]})
                archive[r["hash"]] = r
            # (mu + lambda): keep the best pop_size of parents + offspring
            merged = sorted(pop + recs, key=lambda r: (-r["fit"], r["name"]))
            pop = merged[:pop_size]
            g_done = g
            _save_archive(rdir, archive)
            _write_json(rdir / f"gen_{g:04d}.json", {"gen": g, "next_id": next_id, "pop": pop,
                                                      "elapsed_s": time.time() - t0})
            print(f"[adv r{rnd}] gen {g}: new {len(recs)} best fit {pop[0]['fit']:.3f} "
                  f"mean {sum(r['fit'] for r in pop)/len(pop):.3f} archive {len(archive)} "
                  f"elapsed {time.time()-t0:.0f}s", flush=True)

        # final: top 10 of the archive by the 60-battle fitness -> 300 battles per team
        top = sorted(archive.values(), key=lambda r: (-r["fit"], r["name"]))[:10]
        for r in top:
            r.pop("k300", None)
        _evaluate(ev, top, our, SEEDS300, "k300")
        for r in top:
            r["fit300"] = 1.0 - sum(k / n for k, n in zip(r["k300"], r["k300_n"])) / len(our)
        top = sorted(top, key=lambda r: (-r["fit300"], r["name"]))
        win = [r for r in top if 1.0 - r["fit300"] < WIN_THR]
        if not win:
            win = top[:3]
        winners = []
        for r in win:
            cfg = config_of(r["genome"], r["name"])
            errs = check_config(cfg, data)
            if errs:
                raise SystemExit(f"winner {r['name']} is illegal: {errs}")
            _write_json(POOL_T3 / f"{r['name']}.json", cfg)
            winners.append({"name": r["name"], "hash": r["hash"], "file": f"pool/tier3/{r['name']}.json",
                            "our_top5_mean_wr_300": round(1.0 - r["fit300"], 4), "k300": r["k300"], "k300_n": r["k300_n"]})
        final = {"round": rnd, "our_top5": [o["hash"] for o in our], "gens": gens, "pop": pop_size,
                 "seeds": {"search_block": SEARCH_BLOCK, "n60": 60, "n300": 300},
                 "top10": [{"name": r["name"], "hash": r["hash"], "mean_wr_60": round(1 - r["fit"], 4),
                            "mean_wr_300": round(1 - r["fit300"], 4), "k60": r["k"], "k300": r["k300"]} for r in top],
                 "winners": winners, "winner_rule": f"5-team mean win rate < {WIN_THR} (else 3 strongest)",
                 "archive_size": len(archive), "next_id": next_id}
        _write_json(rdir / "final.json", final)
        _save_archive(rdir, archive)
        print(f"[adv r{rnd}] final: {len(winners)} winners: " +
              ", ".join(f"{w['name']} ({w['our_top5_mean_wr_300']:.3f})" for w in winners), flush=True)
    return 0


# ---------------------------------------------------------------------------- validation & reporting
def validate(rnd: int, workers: int) -> int:
    """Fresh seeds (block 71, 300 per team) for each winner of round rnd, and a determinism check."""
    import tempfile
    from fastsim.runner import run_battle
    rdir = CKPT / f"round{rnd}"
    final = json.loads((rdir / "final.json").read_text())
    our = json.loads((rdir / "our_top5.json").read_text())
    out = []
    with Evaluator(workers=workers, run=VAL_RUN, telemetry=False) as ev:
        recs = [{"name": w["name"], "hash": w["hash"], "file": w["file"], "genome": None} for w in final["winners"]]
        _evaluate(ev, recs, our, VAL_SEEDS300, "kv")
        for r, w in zip(recs, final["winners"]):
            kv = r["kv"]
            fresh = sum(k / n for k, n in zip(kv, r["kv_n"])) / len(our)
            reported = w["our_top5_mean_wr_300"]
            out.append({"name": w["name"], "reported_mean_wr_300_block70": reported,
                        "fresh_mean_wr_300_block71": round(fresh, 4), "k_fresh": kv, "n_fresh": r["kv_n"],
                        "fresh_below_reported": fresh < reported})
    # determinism: fastsim direct run on the first 30 seeds of block 71 must equal the Evaluator rows
    det_ok = True
    for w in final["winners"][:3]:
        cfg_path = REPO / w["file"]
        for t in our[:2]:
            seeds = VAL_SEEDS300[:30]
            direct = [run_battle(t["team"], seed=s, variant=str(cfg_path))["winner"] == "a" for s in seeds]
            with tempfile.TemporaryDirectory() as td:
                db = ResultsDB(path=Path(td) / "i.sqlite", runs_dir=Path(td) / "runs", summary_dir=Path(td) / "sum")
                with Evaluator(workers=1, run=RUN, telemetry=False, db=db) as ev2:
                    rows = ev2.evaluate([(t["team"], f"file:{cfg_path}", s) for s in seeds])
            det_ok &= direct == [bool(r["win"]) for r in rows]
    res = {"round": rnd, "block": VAL_BLOCK, "n_per_team": 300, "winners": out, "determinism_direct_vs_evaluator": det_ok}
    _write_json(rdir / "validation.json", res)
    for o in out:
        print(f"{o['name']}: reported {o['reported_mean_wr_300_block70']:.3f} (block 70) fresh {o['fresh_mean_wr_300_block71']:.3f} "
              f"(block 71, {o['n_fresh']}) below={o['fresh_below_reported']}")
    print(f"determinism direct==evaluator: {det_ok}")
    return 0


def giratina() -> int:
    """Policy (Giratina) win rate of our top 5 per round snapshot, from the race boards and the leaderboard."""
    res = []
    for rd in sorted(CKPT.glob("round*")):
        if not (rd / "our_top5.json").exists():
            continue
        for o in json.loads((rd / "our_top5.json").read_text()):
            res.append({"round": rd.name, "hash": o["hash"], "L": round(o["L"], 4), "policy": o.get("policy")})
    _write_json(CKPT / "giratina.json", res)
    for r in res:
        pol = r["policy"]
        print(f"{r['round']} {r['hash']} L={r['L']} policy={pol[0]}/{pol[1]} ({pol[0]/pol[1]:.3f})" if pol else f"{r['round']} {r['hash']} no policy data")
    return 0


def status() -> int:
    for rd in sorted(CKPT.glob("round*")):
        gens = sorted(rd.glob("gen_*.json"))
        fin = (rd / "final.json").exists()
        print(f"{rd.name}: gens={len(gens)} last={gens[-1].name if gens else '-'} final={fin}")
    print(f"candidates: {len(list(CAND.glob('*.json'))) if CAND.exists() else 0}; "
          f"winners in pool: {sorted(p.name for p in POOL_T3.glob('t3_adv_*.json'))}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("round")
    r.add_argument("--round", type=int, required=True)
    r.add_argument("--gens", type=int, default=15)
    r.add_argument("--pop", type=int, default=60)
    r.add_argument("--minutes", type=float, default=15.0)
    r.add_argument("--workers", type=int, default=4)
    v = sub.add_parser("validate")
    v.add_argument("--round", type=int, required=True)
    v.add_argument("--workers", type=int, default=4)
    sub.add_parser("giratina")
    sub.add_parser("status")
    a = ap.parse_args()
    if a.cmd == "round":
        return run_round(a.round, a.gens, a.pop, a.minutes, a.workers)
    if a.cmd == "validate":
        return validate(a.round, a.workers)
    if a.cmd == "giratina":
        return giratina()
    return status()


if __name__ == "__main__":
    sys.exit(main())
