#!/usr/bin/env python3
"""Phantom-KO / voluntary pilot switch analysis (S2 mechanics task 3).

A VOLUNTARY pilot switch = the pilot returned a switch action on a normal turn (not a forced
replacement). We record the pilot's features at that decision (from tools/pilot_model.py, the
exact replica), then follow the battle debug log from that switch until our switched-in mon
leaves the field (it switches out, faints, or the battle ends).

Outcome of the switched-in mon M (side a):
  KO_SURVIVE  : M KOs >= 1 Cynthia mon and is not fainted when it leaves   ("better matchup")
  KO_FAINT    : M KOs >= 1 Cynthia mon and then faints                       (trade)
  FREE_KO     : M faints without KOing anything                              ("free KO" for Cynthia)
  SWITCH_OUT  : M leaves alive without KOing (we pivot again / no KO)
  BATTLE_END  : the battle ends while M is active (counted separately)

Battles: the three Tier-1 variants x the 2 baselines + 10 random legal candidate teams,
seeds from block 1 (100000+), via fastsim (bit-exact with vendor), debug=True.
Output: results/S2_mech_phantom.jsonl (one row per voluntary switch) and a summary on stdout.

    python3 tools/mech_phantom.py --seeds 100000:100100 --random 10 --out results/S2_mech_phantom.jsonl
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

import fastsim.runner as fr  # noqa: E402
import pilot_model as pm  # noqa: E402

PENDING = {}  # set per battle: list of voluntary switch decisions
DEC = []


def _hook(obs):
    act = _orig(obs)
    legal = obs.get("legal_actions", [])
    forced = not any(a.get("action") in ("move", "struggle") for a in legal)
    if act.get("action") == "switch" and not forced:
        own = obs["active_pokemon"]
        opp = obs["opponent_active"]
        cand = pm._bench_mon(obs, act.get("index"))
        thr_a, off_a, _ = pm.compute_matchup(own, opp)
        c_thr, c_off, c_fast = pm.compute_matchup(cand, opp)
        spe_own = pm.get_effective_speed(own, own.get("stat_stages"), own.get("status"))
        spe_opp = pm.get_effective_speed(opp, opp.get("stat_stages"), opp.get("status"))
        DEC.append({
            "turn": obs["turn"], "from": own["species"], "to": cand["species"],
            "threat_active": round(thr_a, 4), "offense_active": round(off_a, 4),
            "cand_threat": round(c_thr, 4), "cand_offense": round(c_off, 4), "cand_faster": bool(c_fast),
            "active_faster": spe_own > spe_opp, "opp_known_n": len(opp.get("known_moves", [])),
            "opp_remaining": obs.get("opponent_remaining_count", 6),
            "active_hp_pct": own.get("hp_percent", 100.0), "cand_hp_pct": cand.get("hp_percent", 100.0),
            "cand_closer": cand["species"] == "garchomp",
        })
    return act


_orig = fr.baseline_choose_move


def classify(log, decision):
    """Follow the debug log after the voluntary switch and classify the switched-in mon."""
    target = decision["to"]
    t0 = decision["turn"]
    # locate the switch event for side a at turn t0 to the target
    start = None
    for i, e in enumerate(log):
        if e.get("type") == "switch" and e.get("side") == "a" and e.get("turn") == t0 and e.get("pokemon") == target:
            start = i
            break
    if start is None:
        return None
    kos = 0
    fainted = False
    end = "BATTLE_END"
    for e in log[start + 1:]:
        typ = e.get("type")
        if typ == "damage" and e.get("side") == "b" and e.get("hp_after", 1) == 0 and e.get("attacker_species") == target:
            kos += 1
        if typ == "faint" and e.get("side") == "a" and e.get("pokemon") == target:
            fainted = True
            end = "FAINT"
            break
        if typ == "switch" and e.get("side") == "a":
            end = "SWITCH_OUT"
            break
        if typ == "battle_end":
            end = "BATTLE_END"
            break
    if kos and not fainted:
        out = "KO_SURVIVE" if end != "BATTLE_END" else "KO_SURVIVE_END"
    elif kos and fainted:
        out = "KO_FAINT"
    elif fainted:
        out = "FREE_KO"
    elif end == "BATTLE_END":
        out = "BATTLE_END_NO_KO"
    else:
        out = "SWITCH_OUT_NO_KO"
    return out


def random_teams(k, seed):
    cands = json.load(open(REPO / "data" / "candidates.json"))["candidates"]
    rng = random.Random(seed)
    teams = []
    while len(teams) < k:
        pool = rng.sample(cands, 6)
        if sum(c["cost"] for c in pool) > 40:
            continue
        teams.append({"name": f"rnd{len(teams):02d}",
                      "team": [{"species": c["species"], "moves": list(rng.choice(c["sets"])["moves"])} for c in pool]})
    return teams


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="100000:100100")
    ap.add_argument("--random", type=int, default=10)
    ap.add_argument("--variants", default="public,aggressive,patient")
    ap.add_argument("--out", default=str(REPO / "results" / "S2_mech_phantom.jsonl"))
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split(":"))
    teams = [{"name": n, "team": json.load(open(REPO / p))["pokemon"]}
             for n, p in [("meomeow", "baselines/meomeow.json"), ("datasage", "baselines/datasage.json")]]
    teams += random_teams(a.random, 20280101)
    fr.baseline_choose_move = _hook
    rows = []
    n_battles = 0
    n_ended = Counter()
    for t in teams:
        for v in a.variants.split(","):
            for seed in range(lo, hi):
                DEC.clear()
                r = fr.run_battle(t["team"], seed=seed, variant=v, debug=True)
                n_battles += 1
                if "error" in r:
                    raise SystemExit(f"illegal {t['name']}: {r['errors']}")
                for d in DEC:
                    out = classify(r["log"], d)
                    if out is None:
                        continue
                    rows.append({"team": t["name"], "variant": v, "seed": seed, **d, "outcome": out})
                    n_ended[out] += 1
    outp = Path(a.out)
    outp.parent.mkdir(parents=True, exist_ok=True)
    with open(outp, "w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")
    print(f"battles={n_battles} voluntary_switches={len(rows)} outcomes={dict(n_ended)} -> {outp}")


if __name__ == "__main__":
    main()
