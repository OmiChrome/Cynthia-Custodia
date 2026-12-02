"""Fresh generalization pool G: 100 Cynthia teams never used before (Session 5).

Recipe (different from tools/pool_build.py, which hand-picks T3 archetypes with sampler seed 20261130):
  * generator seed 40_000_000; species drawn at random from the Gen 1-4 fully evolved (plus a few middle-stage)
    species, filtered by archetype:
      offense  (max(Atk, SpA) >= 100)      bulky (HP+Def+SpD >= 270)      speed (Spe >= 95)
      mono     (all 6 share one type)      balanced (any)
  * cost: 90 teams with a sampled budget in [30, 60] (costs.csv, non-legendary), 10 UNCAPPED teams (legendaries allowed).
  * movesets: 4 damaging moves from the supported Gen 4 learnset: best STAB move per own type (power x accuracy, in the
    mon's better attacking category), then coverage moves that hit the most new types super-effectively.
  * AI params: each numeric parameter drawn uniformly between the min and max seen across ALL variant files
    (variants/ + variants_private/); style from the styles seen there; shuffle_lead 70%; closer = highest-BST mon.
  python tools/pool_fresh.py   ->  pool/fresh/g_XXX.json + pool/fresh/manifest.json
"""
from __future__ import annotations

import csv
import glob
import json
import random
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SIM = REPO / "vendor" / "sim"
OUT = REPO / "pool" / "fresh"
SEED = 40_000_000

TYPES = ["normal", "fire", "water", "electric", "grass", "ice", "fighting", "poison", "ground", "flying", "psychic",
         "bug", "rock", "ghost", "dragon", "dark", "steel"]


def load():
    mons = {}
    for r in csv.DictReader(open(SIM / "cynthia_data" / "pokemon.csv")):
        if r["is_default_form"] != "1" or int(r["generation"]) > 4:
            continue
        mons[r["identifier"]] = {"types": [t for t in (r["type1"], r["type2"]) if t], "hp": int(r["hp"]), "atk": int(r["attack"]),
                                 "def": int(r["defense"]), "spa": int(r["sp_atk"]), "spd": int(r["sp_def"]), "spe": int(r["speed"]),
                                 "bst": int(r["bst"]), "leg": r["is_legendary"] == "1" or r["is_mythical"] == "1",
                                 "baby": r["is_baby"] == "1", "final": r["fully_evolved"] == "1"}
    cost = {r["identifier"]: int(r["cost"]) for r in csv.DictReader(open(SIM / "cynthia_data" / "costs.csv"))}
    moves = {}
    for r in csv.DictReader(open(SIM / "cynthia_data" / "moves.csv")):
        if r["power"] and float(r["power"] or 0) > 0 and r["category"] in ("physical", "special"):
            moves[r["identifier"]] = {"type": r["type"], "cat": r["category"], "pow": float(r["power"]),
                                      "acc": float(r["accuracy"] or 100), "prio": int(r["priority"] or 0),
                                      "special": r["needs_special_handling"] == "1"}
    u = json.load(open(SIM / "config" / "unsupported_moves.json"))["unsupported_moves"]
    unsup = {x if isinstance(x, str) else x.get("move", x.get("identifier")) for x in u}
    learn = defaultdict(set)
    for r in csv.DictReader(open(REPO / "data" / "cynthia_data_v2" / "learnsets.csv")):
        if r["move"] in moves and r["move"] not in unsup and not moves[r["move"]]["special"]:
            learn[r["pokemon"]].add(r["move"])
    chart = defaultdict(lambda: 1.0)
    for r in csv.DictReader(open(SIM / "cynthia_data" / "type_chart.csv")):
        k = list(r.keys())
        chart[(r[k[0]], r[k[1]])] = float(r[k[2]]) / 100
    return mons, cost, moves, learn, chart


def moveset(sp, m, moves, learn, chart):
    cat = "physical" if m["atk"] >= m["spa"] else "special"
    val = lambda mv: moves[mv]["pow"] * moves[mv]["acc"] / 100 * (1.0 if moves[mv]["cat"] == cat else 0.75)
    pool = [mv for mv in learn.get(sp, ()) if moves[mv]["pow"] < 150 and moves[mv]["acc"] >= 70]
    picked = []
    for t in m["types"]:  # best STAB per type
        c = sorted([mv for mv in pool if moves[mv]["type"] == t], key=lambda mv: -val(mv) * 1.5)
        if c:
            picked.append(c[0])
    while len(picked) < 4:
        covered = {d for mv in picked for d in TYPES if chart[(moves[mv]["type"], d)] > 1}
        used_types = {moves[mv]["type"] for mv in picked}
        cands = [mv for mv in pool if mv not in picked and moves[mv]["type"] not in used_types]
        if not cands:
            cands = [mv for mv in pool if mv not in picked]
        if not cands:
            break
        picked.append(max(cands, key=lambda mv: (len({d for d in TYPES if chart[(moves[mv]["type"], d)] > 1} - covered), val(mv))))
    return picked if len(picked) == 4 else None


def ai_params(rng):
    files = glob.glob(str(SIM / "variants" / "*.json")) + glob.glob(str(SIM / "variants_private" / "*.json"))
    num, styles = defaultdict(list), []
    for f in files:
        d = json.load(open(f))
        styles.append(d.get("style", "balanced"))
        for k, v in d.items():
            if isinstance(v, (int, float)) and not isinstance(v, bool) and k not in ("level", "search_depth", "node_budget"):
                num[k].append(v)
    p = {"level": 6, "search_depth": 0, "node_budget": 500, "style": rng.choice(sorted(set(styles))),
         "shuffle_lead": rng.random() < 0.7}
    for k, vs in num.items():
        lo, hi = min(vs), max(vs)
        p[k] = rng.randint(int(lo), int(hi)) if all(isinstance(v, int) for v in vs) else round(rng.uniform(lo, hi), 2)
    return p


ARCH = {"offense": lambda m: max(m["atk"], m["spa"]) >= 100, "bulky": lambda m: m["hp"] + m["def"] + m["spd"] >= 270,
        "speed": lambda m: m["spe"] >= 95, "balanced": lambda m: True, "mono": lambda m: True}


def build():
    mons, cost, moves, learn, chart = load()
    rng = random.Random(SEED)
    sets = {sp: moveset(sp, m, moves, learn, chart) for sp, m in mons.items() if not m["baby"]}
    sets = {k: v for k, v in sets.items() if v and k in cost}
    t3 = set()
    for f in glob.glob(str(REPO / "pool" / "tier*" / "**" / "*.json"), recursive=True):
        try:
            t3.add(tuple(sorted(x["species"] for x in json.load(open(f))["team"])))
        except Exception:
            pass
    OUT.mkdir(parents=True, exist_ok=True)
    manifest, i, tries = [], 0, 0
    while i < 100 and tries < 200_000:
        tries += 1
        uncapped = i >= 90
        arch = list(ARCH)[i % 5]
        budget = None if uncapped else rng.randint(30, 60)
        cand = [sp for sp in sets if (uncapped or not mons[sp]["leg"]) and ARCH[arch](mons[sp]) and (mons[sp]["final"] or rng.random() < (0.6 if (budget or 99) < 42 else 0.15))]
        if arch == "mono":
            t = rng.choice(TYPES)
            cand = [sp for sp in cand if t in mons[sp]["types"]]
        if len(cand) < 6:
            continue
        team = rng.sample(cand, 6)
        c = sum(cost[s] for s in team)
        if budget is not None and not (budget - 6 <= c <= budget):
            continue
        if tuple(sorted(team)) in t3:
            continue
        name = f"g_{i:03d}_{arch}" + ("_uncapped" if uncapped else "")
        p = ai_params(rng)
        lead = list(range(6)); rng.shuffle(lead)
        cfg = {"variant": name, "archetype": arch, "cost": c, "uncapped": uncapped,
               "description": f"fresh pool (seed {SEED}): {arch}, cost {c}", "lead_order": lead,
               "closer_species": max(team, key=lambda s: mons[s]["bst"]),
               "team": [{"species": s, "moves": sets[s]} for s in team], **p}
        json.dump(cfg, open(OUT / f"{name}.json", "w"), indent=1)
        manifest.append({"name": name, "file": f"pool/fresh/{name}.json", "archetype": arch, "cost": c, "style": p["style"]})
        i += 1
    json.dump({"seed": SEED, "n": len(manifest), "entries": manifest}, open(OUT / "manifest.json", "w"), indent=1)
    return manifest


if __name__ == "__main__":
    m = build()
    from collections import Counter
    print(len(m), "teams;", dict(Counter(e["archetype"] for e in m)), "cost range",
          min(e["cost"] for e in m), max(e["cost"] for e in m), dict(Counter(e["style"] for e in m)))
