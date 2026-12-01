#!/usr/bin/env python3
"""Move-order rules for a moveset (S2 mechanics task 4), plus team builders.

order_moves(species, moves, rule) -> reordered list of move identifiers. Rules:
  given        : unchanged (control)
  mean_desc    : mean over the 18 Tier-1 Cynthia mons of E[dmg], descending
  cap_mean     : mean of min(E,100) over the pool, descending, then mean E (the pilot's cap is
                 at 100, so a saturated move ties with others and the LOWEST slot wins; ordering
                 by capped value first makes the slot-0 move the one the pilot will really use)
  prio_cap     : priority moves first (priority > 0), then cap_mean
  acc_cap      : accuracy desc (None = 100), then cap_mean
  pp_cap       : max PP desc, then cap_mean
  ko_count     : number of pool mons with E >= 100 (a KO in the pilot's model), desc, then cap_mean
Ties keep the original slot order (stable sort).

Team builders (`build` subcommand): MEOMEOW and DataSage (baselines) plus three greedy
candidate teams (cost <= 40, distinct species, maximize mean over the 19 pool opponents of the best
member's `duel_vec` score in data/candidates.json; different starting species give 3 teams).
Writes team JSONs (pokemon lists) under checkpoints/mech/order/ (small, local).

    python3 tools/mech_order.py build
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import pilot_model as pm  # noqa: E402

POOL = []
for v in ("public", "aggressive", "patient"):
    p = REPO / "vendor" / "sim" / "variants" / f"{v}.json"
    if not p.exists():
        p = REPO / "vendor" / "sim" / "variants_private" / f"{v}.json"
    POOL += [m["species"] for m in json.load(open(p))["team"]]

RULES = ["given", "mean_desc", "cap_mean", "prio_cap", "acc_cap", "pp_cap", "ko_count"]


def _stats(species, mid):
    m = pm._move(mid)
    es = [pm.expected_damage(species, mid, d) for d in POOL]
    return {
        "cap": sum(min(e, 100.0) for e in es) / len(es),
        "mean": sum(es) / len(es),
        "ko": sum(1 for e in es if e >= 100.0),
        "prio": (getattr(m, "priority", 0) or 0),
        "acc": 100 if getattr(m, "accuracy", None) is None else m.accuracy,
        "pp": getattr(m, "pp", 0) or 0,
    }


def order_moves(species: str, moves: list, rule: str = "cap_mean") -> list:
    if rule == "given":
        return list(moves)
    st = {m: _stats(species, m) for m in moves}
    idx = {m: i for i, m in enumerate(moves)}
    key = {
        "mean_desc": lambda m: (-st[m]["mean"], idx[m]),
        "cap_mean": lambda m: (-st[m]["cap"], -st[m]["mean"], idx[m]),
        "prio_cap": lambda m: (-(1 if st[m]["prio"] > 0 else 0), -st[m]["cap"], -st[m]["mean"], idx[m]),
        "acc_cap": lambda m: (-st[m]["acc"], -st[m]["cap"], -st[m]["mean"], idx[m]),
        "pp_cap": lambda m: (-st[m]["pp"], -st[m]["cap"], -st[m]["mean"], idx[m]),
        "ko_count": lambda m: (-st[m]["ko"], -st[m]["cap"], -st[m]["mean"], idx[m]),
    }[rule]
    return sorted(moves, key=key)


def apply_rule(team: list, rule: str) -> list:
    return [{"species": p["species"], "moves": order_moves(p["species"], p["moves"], rule)} for p in team]


def _load_candidates():
    return json.load(open(REPO / "data" / "candidates.json"))["candidates"]


def greedy_team(cands, start_species: str):
    """Greedy coverage team: start from one species, add the cost-feasible species with the best
    marginal coverage; each member uses its best (by duel_vec mean) set."""
    by_sp = {}
    for c in cands:
        best = max(c["sets"], key=lambda s: sum(s["duel_vec"]) / len(s["duel_vec"]))
        by_sp[c["species"]] = (c["cost"], best)
    team = [start_species]
    cost = by_sp[start_species][0]
    def cover(sps):
        vecs = [by_sp[s][1]["duel_vec"] for s in sps]
        return sum(max(v[i] for v in vecs) for i in range(19)) / 19
    while len(team) < 6:
        best = None  # marginal coverage; cheap species are feasible for the last slots
        for sp, (c, _) in by_sp.items():
            # feasibility: the remaining slots must still fit at cost >= 1 each
            if sp in team or cost + c + (6 - len(team) - 1) > 40:
                continue
            val = cover(team + [sp])
            if best is None or val > best[0]:
                best = (val, sp)
        if best is None:
            break
        team.append(best[1])
        cost += by_sp[best[1]][0]
    return [{"species": s, "moves": list(by_sp[s][1]["moves"])} for s in team], cost, cover(team)


def build():
    out = REPO / "checkpoints" / "mech" / "order"
    out.mkdir(parents=True, exist_ok=True)
    teams = {
        "meomeow": json.load(open(REPO / "baselines" / "meomeow.json"))["pokemon"],
        "datasage": json.load(open(REPO / "baselines" / "datasage.json"))["pokemon"],
    }
    cands = _load_candidates()
    for i, sp in enumerate(["slaking", "garchomp", "swampert"]):
        t, cost, cov = greedy_team(cands, sp)
        teams[f"greedy{i}"] = t
        print(f"greedy{i} start={sp} cost={cost} coverage={cov:.3f} members={[m['species'] for m in t]}")
    for name, t in teams.items():
        json.dump({"team_name": name, "pokemon": t}, open(out / f"{name}.json", "w"), indent=1)
    print("wrote", sorted(teams))


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        build()
    elif len(sys.argv) > 1 and sys.argv[1] == "experiment":
        # one team file per (team, rule) under checkpoints/mech/order/ for the paired eval
        out = REPO / "checkpoints" / "mech" / "order"
        files = []
        for name in ["meomeow", "datasage", "greedy0", "greedy1", "greedy2"]:
            base = json.load(open(out / f"{name}.json"))["pokemon"]
            for rule in RULES:
                tt = base if rule == "given" else apply_rule(base, rule)
                f = out / f"t_{name}_{rule}.json"
                json.dump({"team_name": f"{name}|{rule}", "pokemon": tt}, open(f, "w"), indent=1)
                files.append(str(f.relative_to(REPO)))
        print(" ".join(f"--team {f}" for f in files))
    else:
        print(__doc__)
