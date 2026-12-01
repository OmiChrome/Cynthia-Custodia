#!/usr/bin/env python3
"""Collect real decision observations from fastsim battles (oracle inputs for the mechanics replicas).

Monkeypatches fastsim's pilot entry point (fastsim.runner uses the module global
`baseline_choose_move`) and fastsim's CynthiaBot.choose_move to RECORD every (observation,
action, Cynthia cooldown before/after) without changing any value or RNG draw.
`battle_history` is dropped from observations (neither AI reads it).

    python3 tools/mech_collect.py --out checkpoints/mech/obs_teams.pkl --seeds 0:40 \
        --teams random:60 --variants public,aggressive,patient,offensive,defensive,speed,status,policy

Teams: baselines (meomeow, datasage, example_best_team) plus `random:K` legal teams drawn from
data/candidates.json (6 distinct species, 4 candidate sets each, cost <= 40, RNG seeded).
"""
from __future__ import annotations

import argparse
import copy
import json
import pickle
import random
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import fastsim.runner as fr  # noqa: E402
from fastsim.cynthia import CynthiaBot  # noqa: E402

PILOT_REC: list = []
CYN_REC: list = []
CUR: dict = {}  # battle tag stamped onto every record
_orig_pilot = fr.baseline_choose_move
_orig_cyn = CynthiaBot.choose_move


def _strip(obs):
    o = dict(obs)
    o.pop("battle_history", None)
    return copy.deepcopy(o)


def pilot_wrapper(obs):
    act = _orig_pilot(obs)
    PILOT_REC.append({**CUR, "obs": _strip(obs), "action": dict(act) if isinstance(act, dict) else act,
                      "forced": not any(a.get("action") in ("move", "struggle") for a in obs.get("legal_actions", []))})
    return act


def cyn_wrapper(self, obs):
    cd_before = getattr(self, "cooldown", None)
    act = _orig_cyn(self, obs)
    cfg = self.ai_config
    CYN_REC.append({
        **CUR, "obs": _strip(obs), "action": dict(act) if isinstance(act, dict) else act,
        "variant": self.variant, "style": cfg.style, "danger_threshold": cfg.danger_threshold,
        "weak_offense_threshold": cfg.weak_offense_threshold, "switch_cooldown_max": self.switch_cooldown_max,
        "cd_before": cd_before, "cd_after": getattr(self, "cooldown", None),
    })
    return act


fr.baseline_choose_move = pilot_wrapper
CynthiaBot.choose_move = cyn_wrapper


def baseline_teams():
    out = {}
    for name, path in [("meomeow", "baselines/meomeow.json"), ("datasage", "baselines/datasage.json"),
                       ("example_best", "baselines/example_best_team.json")]:
        d = json.load(open(REPO / path))
        out[name] = d["pokemon"] if isinstance(d, dict) and "pokemon" in d else d
    return out


def random_teams(k: int, seed: int = 20270101):
    cands = json.load(open(REPO / "data" / "candidates.json"))["candidates"]
    rng = random.Random(seed)
    teams = []
    while len(teams) < k:
        pool = rng.sample(cands, 6)
        if sum(c["cost"] for c in pool) > 40:
            continue
        team = []
        for c in pool:
            s = rng.choice(c["sets"])
            team.append({"species": c["species"], "moves": list(s["moves"])})
        teams.append({"name": f"rnd{len(teams):03d}", "team": team})
    return teams


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--seeds", default="0:40")
    ap.add_argument("--teams", default="random:20")
    ap.add_argument("--variants", default="public,aggressive,patient,offensive,defensive,speed,status,policy")
    ap.add_argument("--seed-base", type=int, default=0, help="offset added to seeds (use distinct blocks)")
    a = ap.parse_args()
    lo, hi = (int(x) for x in a.seeds.split(":"))
    teams = [{"name": k, "team": v} for k, v in baseline_teams().items()]
    if a.teams.startswith("random:"):
        teams += random_teams(int(a.teams.split(":")[1]))
    variants = a.variants.split(",")
    t0 = time.time()
    n_b = 0
    for t in teams:
        for v in variants:
            for s in range(lo, hi):
                seed = a.seed_base + s
                CUR.clear()
                CUR.update({"team": t["name"], "variant": v, "seed": seed})
                r = fr.run_battle(t["team"], seed=seed, variant=v)
                n_b += 1
                if "error" in r:
                    raise SystemExit(f"illegal team {t['name']}: {r['errors']}")
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "wb") as f:
        pickle.dump({"pilot": PILOT_REC, "cyn": CYN_REC, "meta": {"battles": n_b, "teams": [t["name"] for t in teams],
                                                                  "variants": variants, "seeds": [lo, hi], "seed_base": a.seed_base}}, f)
    print(f"battles={n_b} pilot_decisions={len(PILOT_REC)} cynthia_decisions={len(CYN_REC)} "
          f"forced_pilot={sum(r['forced'] for r in PILOT_REC)} secs={time.time()-t0:.1f} -> {out}")


if __name__ == "__main__":
    main()
