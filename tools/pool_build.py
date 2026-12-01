"""Build the opponent pool (pool/tier1, pool/tier2, pool/tier3, pool/manifest.json).

Tier 1/2: byte-exact copies of the official variant configs (vendor/sim/variants*/).
Tier 3: synthetic Cynthias = hand-built Gen 1-4 teams (legendaries allowed for the opponent;
every move is in the species' Gen 4 learnset per vendor/sim/cynthia_data/learnsets.csv and is
NOT in config/unsupported_moves.json) + AI parameters sampled from the ranges seen across the
official variant files, with a fixed RNG seed (reproducible).

    python tools/pool_build.py            # (re)writes pool/ ; deterministic
    python tools/pool_build.py --check    # validate only
"""
from __future__ import annotations

import json
import os
import random
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
POOL = REPO / "pool"
SAMPLER_SEED = 20261130

TIER1 = ["public", "aggressive", "patient"]
TIER2 = ["offensive", "defensive", "speed", "status", "policy"]

# ---------------------------------------------------------------------------
# Team archetypes: (name, description, closer, [(species, [4 moves])...])
# ---------------------------------------------------------------------------
CYN_PUBLIC = [
    ("spiritomb", ["dark-pulse", "shadow-ball", "silver-wind", "psychic"]),
    ("roserade", ["sludge-bomb", "energy-ball", "shadow-ball", "extrasensory"]),
    ("gastrodon", ["earthquake", "surf", "ice-beam", "sludge-bomb"]),
    ("lucario", ["aura-sphere", "dragon-pulse", "flash-cannon", "extreme-speed"]),
    ("milotic", ["hydro-pump", "surf", "ice-beam", "dragon-pulse"]),
    ("garchomp", ["earthquake", "dragon-claw", "stone-edge", "brick-break"]),
]
CYN_AGGRESSIVE = [
    ("salamence", ["earthquake", "stone-edge", "flamethrower", "dragon-claw"]),
    ("infernape", ["flare-blitz", "brick-break", "earthquake", "stone-edge"]),
    ("electivire", ["thunderbolt", "earthquake", "flamethrower", "ice-punch"]),
    ("tyranitar", ["stone-edge", "earthquake", "crunch", "fire-blast"]),
    ("metagross", ["meteor-mash", "earthquake", "psychic", "shadow-ball"]),
    ("gengar", ["shadow-ball", "sludge-bomb", "thunderbolt", "focus-blast"]),
]
CYN_PATIENT = [
    ("gliscor", ["earthquake", "stone-edge", "x-scissor", "aerial-ace"]),
    ("skarmory", ["brave-bird", "steel-wing", "rock-slide", "x-scissor"]),
    ("vaporeon", ["surf", "ice-beam", "shadow-ball", "signal-beam"]),
    ("umbreon", ["dark-pulse", "shadow-ball", "iron-tail", "headbutt"]),
    ("forretress", ["earthquake", "signal-beam", "rock-slide", "flash-cannon"]),
    ("hippowdon", ["earthquake", "stone-edge", "crunch", "iron-head"]),
]
# Giratina team from variants/policy.json, with the unsupported shadow-force replaced by shadow-ball.
CYN_GIRATINA = [("giratina-altered", ["shadow-ball", "dragon-claw", "aura-sphere", "earth-power"])] + CYN_PUBLIC[1:]

TEAMS: Dict[str, Dict[str, Any]] = {
    "cyn_public": dict(desc="Cynthia's public team (Spiritomb/Roserade/Gastrodon/Lucario/Milotic/Garchomp)", closer="garchomp", team=CYN_PUBLIC),
    "cyn_aggressive": dict(desc="The private 'aggressive' team (Salamence/Infernape/Electivire/Tyranitar/Metagross/Gengar)", closer="salamence", team=CYN_AGGRESSIVE),
    "cyn_patient": dict(desc="The private 'patient' team (Gliscor/Skarmory/Vaporeon/Umbreon/Forretress/Hippowdon)", closer="gliscor", team=CYN_PATIENT),
    "cyn_giratina": dict(desc="The 'policy' Giratina team (shadow-force -> shadow-ball), without the policy boss mode", closer="garchomp", team=CYN_GIRATINA),
    "dpp_ou_bulky": dict(desc="DPP OU bulky offense: Tyranitar/Scizor/Heatran/Starmie/Gyarados/Jirachi", closer="scizor", team=[
        ("tyranitar", ["stone-edge", "crunch", "earthquake", "ice-beam"]),
        ("scizor", ["bullet-punch", "x-scissor", "iron-head", "aerial-ace"]),
        ("heatran", ["flamethrower", "earth-power", "flash-cannon", "dragon-pulse"]),
        ("starmie", ["surf", "thunderbolt", "ice-beam", "psychic"]),
        ("gyarados", ["waterfall", "earthquake", "stone-edge", "ice-fang"]),
        ("jirachi", ["iron-head", "zen-headbutt", "thunderbolt", "drain-punch"]),
    ]),
    "dpp_ou_offense": dict(desc="DPP OU hyper offense: Garchomp/Metagross/Latias/Infernape/Jolteon/Weavile", closer="garchomp", team=[
        ("garchomp", ["earthquake", "dragon-claw", "stone-edge", "fire-fang"]),
        ("metagross", ["meteor-mash", "earthquake", "zen-headbutt", "bullet-punch"]),
        ("latias", ["dragon-pulse", "psychic", "surf", "thunderbolt"]),
        ("infernape", ["flare-blitz", "mach-punch", "stone-edge", "earthquake"]),
        ("jolteon", ["thunderbolt", "shadow-ball", "signal-beam", "quick-attack"]),
        ("weavile", ["night-slash", "ice-punch", "brick-break", "quick-attack"]),
    ]),
    "ubers": dict(desc="Uber legendaries: Dialga/Palkia/Darkrai/Mewtwo/Groudon/Rayquaza", closer="rayquaza", team=[
        ("dialga", ["dragon-pulse", "flash-cannon", "fire-blast", "thunderbolt"]),
        ("palkia", ["spacial-rend", "hydro-pump", "thunderbolt", "fire-blast"]),
        ("darkrai", ["dark-pulse", "ice-beam", "thunderbolt", "focus-blast"]),
        ("mewtwo", ["psychic", "aura-sphere", "ice-beam", "fire-blast"]),
        ("groudon", ["earthquake", "stone-edge", "fire-punch", "dragon-claw"]),
        ("rayquaza", ["extreme-speed", "dragon-claw", "earthquake", "fire-blast"]),
    ]),
    "mono_dragon": dict(desc="All-Dragon: Dragonite/Salamence/Garchomp/Flygon/Kingdra/Latios", closer="garchomp", team=[
        ("dragonite", ["dragon-claw", "earthquake", "fire-punch", "thunder-punch"]),
        ("salamence", ["dragon-claw", "earthquake", "fire-blast", "stone-edge"]),
        ("garchomp", ["earthquake", "dragon-claw", "stone-edge", "fire-fang"]),
        ("flygon", ["earthquake", "dragon-claw", "stone-edge", "fire-punch"]),
        ("kingdra", ["hydro-pump", "dragon-pulse", "ice-beam", "waterfall"]),
        ("latios", ["dragon-pulse", "psychic", "surf", "thunderbolt"]),
    ]),
    "mono_steel": dict(desc="All-Steel: Metagross/Scizor/Lucario/Magnezone/Bronzong/Empoleon", closer="metagross", team=[
        ("metagross", ["meteor-mash", "earthquake", "zen-headbutt", "bullet-punch"]),
        ("scizor", ["bullet-punch", "x-scissor", "iron-head", "night-slash"]),
        ("lucario", ["aura-sphere", "flash-cannon", "extreme-speed", "dragon-pulse"]),
        ("magnezone", ["thunderbolt", "flash-cannon", "signal-beam", "discharge"]),
        ("bronzong", ["psychic", "flash-cannon", "earthquake", "shadow-ball"]),
        ("empoleon", ["surf", "flash-cannon", "ice-beam", "aqua-jet"]),
    ]),
    "fast_special": dict(desc="Fast special attackers: Alakazam/Gengar/Jolteon/Starmie/Azelf/Latios", closer="latios", team=[
        ("alakazam", ["psychic", "focus-blast", "shadow-ball", "energy-ball"]),
        ("gengar", ["shadow-ball", "sludge-bomb", "thunderbolt", "focus-blast"]),
        ("jolteon", ["thunderbolt", "shadow-ball", "signal-beam", "quick-attack"]),
        ("starmie", ["surf", "thunderbolt", "ice-beam", "psychic"]),
        ("azelf", ["psychic", "flamethrower", "thunderbolt", "energy-ball"]),
        ("latios", ["dragon-pulse", "psychic", "surf", "thunderbolt"]),
    ]),
    "bulky_stall": dict(desc="Bulky waters/stall: Suicune/Vaporeon/Swampert/Milotic/Slowbro/Blissey", closer="swampert", team=[
        ("suicune", ["surf", "ice-beam", "extrasensory", "shadow-ball"]),
        ("vaporeon", ["surf", "ice-beam", "shadow-ball", "signal-beam"]),
        ("swampert", ["earthquake", "waterfall", "ice-punch", "stone-edge"]),
        ("milotic", ["surf", "ice-beam", "dragon-pulse", "iron-tail"]),
        ("slowbro", ["surf", "psychic", "fire-blast", "ice-beam"]),
        ("blissey", ["ice-beam", "thunderbolt", "flamethrower", "psychic"]),
    ]),
    "ghost_heavy": dict(desc="Ghost-heavy (Normal/Fighting immune): Gengar/Dusknoir/Mismagius/Froslass/Giratina/Drifblim", closer="giratina-altered", team=[
        ("gengar", ["shadow-ball", "sludge-bomb", "thunderbolt", "focus-blast"]),
        ("dusknoir", ["shadow-sneak", "shadow-punch", "earthquake", "ice-punch"]),
        ("mismagius", ["shadow-ball", "thunderbolt", "psychic", "energy-ball"]),
        ("froslass", ["ice-beam", "shadow-ball", "ice-shard", "thunderbolt"]),
        ("giratina-altered", ["shadow-ball", "dragon-claw", "aura-sphere", "earth-power"]),
        ("drifblim", ["shadow-ball", "thunderbolt", "psychic", "silver-wind"]),
    ]),
    "priority_heavy": dict(desc="Priority-heavy: Lucario/Scizor/Infernape/Empoleon/Dusknoir/Togekiss", closer="infernape", team=[
        ("lucario", ["aura-sphere", "flash-cannon", "extreme-speed", "vacuum-wave"]),
        ("scizor", ["bullet-punch", "x-scissor", "iron-head", "aerial-ace"]),
        ("infernape", ["mach-punch", "flare-blitz", "stone-edge", "earthquake"]),
        ("empoleon", ["aqua-jet", "surf", "ice-beam", "flash-cannon"]),
        ("dusknoir", ["shadow-sneak", "shadow-punch", "earthquake", "ice-punch"]),
        ("togekiss", ["extreme-speed", "air-slash", "aura-sphere", "flamethrower"]),
    ]),
    "no_weakness": dict(desc="Few/no weaknesses walls: Spiritomb/Sableye/Bronzong/Skarmory/Umbreon/Empoleon", closer="empoleon", team=[
        ("spiritomb", ["dark-pulse", "shadow-ball", "psychic", "shadow-sneak"]),
        ("sableye", ["shadow-ball", "dark-pulse", "power-gem", "shadow-sneak"]),
        ("bronzong", ["psychic", "flash-cannon", "earthquake", "shadow-ball"]),
        ("skarmory", ["brave-bird", "steel-wing", "rock-slide", "night-slash"]),
        ("umbreon", ["dark-pulse", "shadow-ball", "psychic", "iron-tail"]),
        ("empoleon", ["surf", "flash-cannon", "ice-beam", "aqua-jet"]),
    ]),
    "physical_brutes": dict(desc="Physical brutes: Machamp/Rhyperior/Heracross/Snorlax/Gyarados/Aerodactyl", closer="rhyperior", team=[
        ("machamp", ["dynamic-punch", "stone-edge", "earthquake", "ice-punch"]),
        ("rhyperior", ["earthquake", "stone-edge", "megahorn", "ice-punch"]),
        ("heracross", ["megahorn", "brick-break", "stone-edge", "earthquake"]),
        ("snorlax", ["body-slam", "earthquake", "crunch", "fire-punch"]),
        ("gyarados", ["waterfall", "earthquake", "stone-edge", "ice-fang"]),
        ("aerodactyl", ["stone-edge", "earthquake", "crunch", "aerial-ace"]),
    ]),
    "ohko_gamble": dict(desc="OHKO spam (30% each): Lapras/Walrein/Kingler/Hippowdon/Rhyperior/Gliscor", closer="rhyperior", team=[
        ("lapras", ["sheer-cold", "horn-drill", "surf", "thunderbolt"]),
        ("walrein", ["sheer-cold", "surf", "earthquake", "ice-beam"]),
        ("kingler", ["guillotine", "crabhammer", "x-scissor", "rock-slide"]),
        ("hippowdon", ["fissure", "earthquake", "crunch", "stone-edge"]),
        ("rhyperior", ["horn-drill", "earthquake", "stone-edge", "megahorn"]),
        ("gliscor", ["guillotine", "earthquake", "stone-edge", "x-scissor"]),
    ]),
    "fire_electric": dict(desc="Fire/Electric specials: Magmortar/Electivire/Zapdos/Entei/Raikou/Porygon-Z", closer="zapdos", team=[
        ("magmortar", ["fire-blast", "thunderbolt", "focus-blast", "psychic"]),
        ("electivire", ["thunderbolt", "earthquake", "fire-punch", "ice-punch"]),
        ("zapdos", ["thunderbolt", "heat-wave", "drill-peck", "signal-beam"]),
        ("entei", ["fire-blast", "stone-edge", "extrasensory", "iron-head"]),
        ("raikou", ["thunderbolt", "shadow-ball", "extrasensory", "signal-beam"]),
        ("porygon-z", ["tri-attack", "thunderbolt", "ice-beam", "dark-pulse"]),
    ]),
    "fighting_heavy": dict(desc="Fighting-heavy (anti-Normal/Slaking): Machamp/Lucario/Infernape/Breloom/Heracross/Gallade", closer="lucario", team=[
        ("machamp", ["cross-chop", "stone-edge", "earthquake", "ice-punch"]),
        ("lucario", ["aura-sphere", "extreme-speed", "flash-cannon", "shadow-ball"]),
        ("infernape", ["mach-punch", "flare-blitz", "stone-edge", "earthquake"]),
        ("breloom", ["mach-punch", "seed-bomb", "stone-edge", "sky-uppercut"]),
        ("heracross", ["megahorn", "brick-break", "stone-edge", "earthquake"]),
        ("gallade", ["psycho-cut", "drain-punch", "stone-edge", "x-scissor"]),
    ]),
    "fast_physical": dict(desc="Fast physical: Crobat/Staraptor/Aerodactyl/Weavile/Arcanine/Gliscor", closer="arcanine", team=[
        ("crobat", ["cross-poison", "aerial-ace", "x-scissor", "bite"]),
        ("staraptor", ["brave-bird", "quick-attack", "steel-wing", "aerial-ace"]),
        ("aerodactyl", ["stone-edge", "earthquake", "crunch", "fire-fang"]),
        ("weavile", ["night-slash", "ice-punch", "brick-break", "quick-attack"]),
        ("arcanine", ["extreme-speed", "fire-fang", "iron-head", "thunder-fang"]),
        ("gliscor", ["earthquake", "stone-edge", "x-scissor", "aerial-ace"]),
    ]),
    "legend_mixed": dict(desc="Sub-uber legendaries: Latias/Cresselia/Heatran/Suicune/Zapdos/Shaymin", closer="latias", team=[
        ("latias", ["dragon-pulse", "psychic", "surf", "thunderbolt"]),
        ("cresselia", ["psychic", "ice-beam", "energy-ball", "shadow-ball"]),
        ("heatran", ["flamethrower", "earth-power", "flash-cannon", "dragon-pulse"]),
        ("suicune", ["surf", "ice-beam", "extrasensory", "shadow-ball"]),
        ("zapdos", ["thunderbolt", "heat-wave", "drill-peck", "signal-beam"]),
        ("shaymin-land", ["seed-flare", "earth-power", "psychic", "energy-ball"]),
    ]),
    "fixed_damage": dict(desc="Fixed-damage / chip users: Gengar(night-shade)/Machamp(seismic-toss)/Dusknoir/Dragonite(dragon-rage)/Magnezone(sonic-boom)/Miltank", closer="dragonite", team=[
        ("gengar", ["night-shade", "shadow-ball", "thunderbolt", "focus-blast"]),
        ("machamp", ["seismic-toss", "cross-chop", "stone-edge", "earthquake"]),
        ("dusknoir", ["night-shade", "shadow-sneak", "earthquake", "ice-punch"]),
        ("dragonite", ["dragon-rage", "dragon-claw", "earthquake", "fire-punch"]),
        ("magnezone", ["sonic-boom", "thunderbolt", "flash-cannon", "signal-beam"]),
        ("miltank", ["seismic-toss", "body-slam", "earthquake", "ice-punch"]),
    ]),
}

# (config name, team key, forced overrides). Everything not overridden is sampled.
CONFIGS: List[tuple] = [
    ("t3_cyn_public_a", "cyn_public", {}),
    ("t3_cyn_public_b", "cyn_public", {}),
    ("t3_cyn_public_c", "cyn_public", {"style": "aggressive"}),
    ("t3_cyn_public_d1", "cyn_public", {"search_depth": 1, "level": 6}),
    ("t3_cyn_aggressive_a", "cyn_aggressive", {"style": "balanced"}),
    ("t3_cyn_aggressive_b", "cyn_aggressive", {}),
    ("t3_cyn_patient_a", "cyn_patient", {"style": "defensive"}),
    ("t3_cyn_patient_b", "cyn_patient", {}),
    ("t3_cyn_giratina", "cyn_giratina", {}),
    ("t3_dpp_ou_bulky", "dpp_ou_bulky", {}),
    ("t3_dpp_ou_offense", "dpp_ou_offense", {}),
    ("t3_dpp_ou_offense_d1", "dpp_ou_offense", {"search_depth": 1, "level": 6}),
    ("t3_ubers", "ubers", {}),
    ("t3_ubers_d1", "ubers", {"search_depth": 1, "level": 6}),
    ("t3_mono_dragon", "mono_dragon", {}),
    ("t3_mono_dragon_aggr", "mono_dragon", {"style": "aggressive"}),
    ("t3_mono_steel", "mono_steel", {}),
    ("t3_fast_special", "fast_special", {}),
    ("t3_bulky_stall", "bulky_stall", {"style": "patient"}),
    ("t3_ghost_heavy", "ghost_heavy", {}),
    ("t3_priority_heavy", "priority_heavy", {"style": "speed"}),
    ("t3_no_weakness", "no_weakness", {"style": "defensive"}),
    ("t3_physical_brutes", "physical_brutes", {}),
    ("t3_ohko_gamble", "ohko_gamble", {}),
    ("t3_fire_electric", "fire_electric", {}),
    ("t3_fighting_heavy", "fighting_heavy", {}),
    ("t3_fast_physical", "fast_physical", {"style": "aggressive"}),
    ("t3_legend_mixed", "legend_mixed", {}),
    ("t3_fixed_damage", "fixed_damage", {}),
    ("t3_legend_mixed_d1", "legend_mixed", {"search_depth": 1, "level": 6}),
]

# Official Cynthia sets copied verbatim even where the learnset disagrees (the organizers' own data).
OFFICIAL_EXEMPT = {("roserade", "extrasensory")}

# Ranges observed across variants/*.json and variants_private/*.json (min, max).
STYLES = ["balanced", "offensive", "defensive", "speed", "status", "aggressive", "patient"]
RANGES = {
    "switch_threshold": (1.3, 4.5),       # inert in the engine (read but never used)
    "danger_threshold": (0.45, 0.85),
    "weak_offense_threshold": (0.2, 0.6),
    "aggression": (0.65, 1.8),
    "status_weight": (0.5, 1.8),
    "priority_weight": (0.9, 1.8),
    "endgame_closer_weight": (1.0, 1.6),
    "stall_penalty": (0.5, 0.9),
}
COOLDOWN = (2, 6)


def sample_params(rng: random.Random, closer: str, overrides: Dict[str, Any]) -> Dict[str, Any]:
    p: Dict[str, Any] = {}
    p["shuffle_lead"] = rng.random() < 0.6
    p["level"] = rng.choice([1, 6])
    p["style"] = rng.choice(STYLES)
    p["search_depth"] = 0
    p["node_budget"] = 500
    p["time_budget_ms"] = 50.0
    p["p_predict"] = 0.0
    for k, (lo, hi) in RANGES.items():
        p[k] = round(rng.uniform(lo, hi), 2)
    p["switch_cooldown"] = rng.randint(*COOLDOWN)
    p["closer_species"] = closer
    lead = list(range(6))
    rng.shuffle(lead)
    p["lead_order"] = lead
    p.update(overrides)
    return p


def _enter_vendor():
    sys.path.insert(0, str(VENDOR))
    os.chdir(VENDOR)


def validate_team(team: List[tuple]) -> List[str]:
    _enter_vendor()
    from engine.data import load_all, is_move_supported
    d = load_all()
    errs = []
    if len({s for s, _ in team}) != 6 or len(team) != 6:
        errs.append("need 6 distinct species")
    for s, moves in team:
        if s not in d.pokemon:
            errs.append(f"unknown species {s}")
            continue
        if len(set(moves)) != 4:
            errs.append(f"{s}: need 4 distinct moves")
        for m in moves:
            if m not in d.moves:
                errs.append(f"{s}: unknown move {m}")
            elif not is_move_supported(m):
                errs.append(f"{s}: unsupported move {m}")
            elif m not in d.learnsets.get(s, set()) and (s, m) not in OFFICIAL_EXEMPT:
                errs.append(f"{s}: {m} not in Gen 4 learnset")
            elif d.moves[m].category == "status":
                errs.append(f"{s}: {m} is a status move")
    return errs


def build(check_only: bool = False) -> int:
    bad = 0
    for k, t in TEAMS.items():
        e = validate_team(t["team"])
        if e:
            bad += 1
            print(f"[INVALID] {k}: {e}")
    if bad or check_only:
        print("teams invalid" if bad else "all teams valid")
        return 1 if bad else 0

    rng = random.Random(SAMPLER_SEED)
    manifest = {"sampler_seed": SAMPLER_SEED,
                "objective": "J = 0.70*mean(tier1) + 0.15*mean(tier2) + 0.15*CVaR25(tier3)",
                "entries": []}
    for tier, names in (("tier1", TIER1), ("tier2", TIER2)):
        (POOL / tier).mkdir(parents=True, exist_ok=True)
        for n in names:
            src = next(p for p in (VENDOR / "variants" / f"{n}.json", VENDOR / "variants_private" / f"{n}.json") if p.is_file())
            dst = POOL / tier / f"{n}.json"
            shutil.copyfile(src, dst)
            manifest["entries"].append({"name": n, "tier": int(tier[-1]), "file": f"pool/{tier}/{n}.json",
                                        "official": True, "result_variant": n,
                                        "weight": round((0.70 / 3) if tier == "tier1" else (0.15 / 5), 6)})
    (POOL / "tier3").mkdir(parents=True, exist_ok=True)
    for old in (POOL / "tier3").glob("*.json"):
        old.unlink()
    for name, tkey, ov in CONFIGS:
        t = TEAMS[tkey]
        params = sample_params(rng, t["closer"], ov)
        cfg = {"variant": name, "archetype": tkey, "description": t["desc"],
               "team": [{"species": s, "moves": m} for s, m in t["team"]]}
        cfg.update(params)
        (POOL / "tier3" / f"{name}.json").write_text(json.dumps(cfg, indent=2) + "\n")
        manifest["entries"].append({"name": name, "tier": 3, "file": f"pool/tier3/{name}.json",
                                    "official": False, "result_variant": f"file:{name}",
                                    "archetype": tkey, "weight": None})
    (POOL / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    write_readme(manifest)
    print(f"wrote {len(manifest['entries'])} pool entries ({len(CONFIGS)} tier-3)")
    return 0


def write_readme(manifest: Dict[str, Any]) -> None:
    L = ["# Opponent pool", "",
         "Generated by `tools/pool_build.py` (deterministic, sampler seed "
         f"`{SAMPLER_SEED}`). Do not hand-edit the JSON files; edit the builder and re-run it.", "",
         "Objective (`tools/objective.py`): `J = 0.70*mean(Tier1) + 0.15*mean(Tier2) + 0.15*CVaR25(Tier3)`. "
         "Tier 1 is the real score and is always reported separately.", "",
         "Run: official variants via `engine.runner.run_battle(team, seed, variant=name)` (never `policy=`); "
         "tier-3 configs via `tools/custom_variant.run_battle_cfg(team, seed, path)` (vendor/sim, unmodified) "
         "or `tools/pool_eval.py`. Tier-3 results are stored with variant `file:<name>`.", "",
         "## Engine facts that shape the pool (from vendor/sim/engine)",
         "- Only damaging moves are supported (201 Gen-4-learnable moves), so every set is 4 attacks.",
         "- `level`, `switch_threshold` and `time_budget_ms` are read but never used by Cynthia's decision code. "
         "`status_weight`, `stall_penalty` only touch status moves (none exist) or the depth>=1 search eval; "
         "`endgame_closer_weight` only the depth>=1 search eval. Kept for completeness.",
         "- Styles with distinct code paths: `aggressive` (never tactically switches, +0.15 to its highest-power move) "
         "and `patient` (danger threshold -0.15). `balanced/offensive/defensive/speed/status` are labels; "
         "their behaviour comes from the numeric parameters.",
         "- `search_depth=1` runs `SearchAgent` (node-budgeted, deterministic); `_d1` configs use it.",
         "- Lead shuffle seed string is `lead-{variant}-{seed}`; every synthetic config has a unique `variant` name.",
         "- Battle variant `policy` turns on boss mode and `public` changes only the debug log; synthetic names avoid both.",
         "", "## Tier 1 (official score, weight 0.70/3 each)", "",
         "| name | file | team | style | shuffle_lead |", "|---|---|---|---|---|"]
    def team_str(cfg):
        return "/".join(p["species"] for p in cfg["team"])
    for e in manifest["entries"]:
        cfg = json.loads((REPO / e["file"]).read_text())
        if e["tier"] == 1:
            L.append(f"| {e['name']} | `{e['file']}` | {team_str(cfg)} | {cfg.get('style')} | {cfg.get('shuffle_lead')} |")
    L += ["", "## Tier 2 (known variants, weight 0.15/5 each)", "",
          "| name | file | team | style | shuffle_lead |", "|---|---|---|---|---|"]
    for e in manifest["entries"]:
        cfg = json.loads((REPO / e["file"]).read_text())
        if e["tier"] == 2:
            L.append(f"| {e['name']} | `{e['file']}` | {team_str(cfg)} | {cfg.get('style')} | {cfg.get('shuffle_lead')} |")
    L += ["", "Note: `policy` runs in boss mode on ~30% of seeds (crc32(seed)%10 < 3): Cynthia x1.15 damage, us x0.85.",
          "", "## Tier 3 (synthetic, CVaR25 term, weight 0.15)", "",
          "Moves: every move is in the species' Gen 4 learnset and supported, except Roserade's `extrasensory` in "
          "Cynthia's own official set (kept verbatim). Legendaries are allowed for the opponent. "
          "AI params are sampled uniformly from the min-max ranges across the official variant files "
          "(danger 0.45-0.85, weak_offense 0.2-0.6, aggression 0.65-1.8, priority_weight 0.9-1.8, cooldown 2-6, ...); "
          "a few are forced (style or search_depth) to cover each code path.", "",
          "| name | archetype | team | style | depth | shuffle | danger | weak_off | aggr | prio_w | cooldown | lead |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for e in manifest["entries"]:
        if e["tier"] != 3:
            continue
        c = json.loads((REPO / e["file"]).read_text())
        lead = c["team"][c["lead_order"][0]]["species"]
        L.append(f"| {e['name']} | {c['archetype']} | {team_str(c)} | {c['style']} | {c['search_depth']} | "
                 f"{c['shuffle_lead']} | {c['danger_threshold']} | {c['weak_offense_threshold']} | {c['aggression']} | "
                 f"{c['priority_weight']} | {c['switch_cooldown']} | {'shuffled' if c['shuffle_lead'] else lead} |")
    L += ["", "## Archetypes", ""]
    for k, t in TEAMS.items():
        L.append(f"- **{k}**: {t['desc']}. " + "; ".join(f"{s} ({', '.join(m)})" for s, m in t["team"]))
    L += ["", "## Planned", "",
          "- Adversarial Cynthias (one-sided double oracle): once Phase 3 has a best team, evolve opponent teams "
          "against it and append the winners here as `t3_adv_*` (re-run the builder with them added to CONFIGS)."]
    (POOL / "README.md").write_text("\n".join(L) + "\n")


def load_manifest() -> Dict[str, Any]:
    return json.loads((POOL / "manifest.json").read_text())


if __name__ == "__main__":
    sys.exit(build(check_only="--check" in sys.argv))
