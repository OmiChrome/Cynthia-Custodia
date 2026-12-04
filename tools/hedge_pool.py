"""Robustness hedge pool around v2: 1-slot swaps (cost-neutral or cheaper, every legal species, its first known set),
lead orders (Swinub / Sneasel / Ralts lead) and policy guard thresholds (policies/hedge/*.py). -> checkpoints/S8/pool.json
  python tools/hedge_pool.py
"""
import csv
import json
import os
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(VENDOR)); sys.path.insert(0, str(REPO / "tools"))
from engine.data import load_all  # noqa: E402
from engine.validator import validate_team  # noqa: E402
from s7_pool import sets_by_species  # noqa: E402

BASE_POL = "submission/policy_v2.py"


def main():
    cwd = os.getcwd(); os.chdir(VENDOR); data = load_all(); os.chdir(cwd)
    cost = {r["identifier"]: int(r["cost"]) for r in csv.DictReader(open(VENDOR / "cynthia_data" / "costs.csv"))}
    sets = {s: v for s, v in sets_by_species().items() if s in cost and v}
    base = json.load(open(REPO / "submission" / "team_v2.json"))["pokemon"]
    names = [m["species"] for m in base]
    pool, seen = [], set()

    def add(name, team, tags, pol=BASE_POL):
        ok, _ = validate_team(team, data=data)
        key = json.dumps([team, pol], sort_keys=True)
        if ok and key not in seen:
            seen.add(key); pool.append({"name": name, "team": team, "tags": tags, "policy": pol})

    add("v2", base, ["base"])
    for lead in ("sneasel", "ralts"):
        i = names.index(lead)
        add(f"lead_{lead}", [base[i]] + [m for j, m in enumerate(base) if j != i], ["lead"])
    for p in sorted((REPO / "policies" / "hedge").glob("*.py")):
        add(f"pol_{p.stem}", base, ["policy"], str(p.relative_to(REPO)))
    budget = 40 - sum(cost[s] for s in names)
    for i, m in enumerate(base):
        for s in sorted(sets):
            if s in names or cost[s] > cost[m["species"]] + budget:
                continue
            team = [dict(x) for x in base]
            team[i] = {"species": s, "moves": sets[s][0]}
            add(f"swap{i}_{m['species']}->{s}", team, ["swap"])
    (REPO / "checkpoints" / "S8").mkdir(parents=True, exist_ok=True)
    json.dump(pool, open(REPO / "checkpoints" / "S8" / "pool.json", "w"), indent=0)
    print(f"[hedge] {len(pool)} entries ({sum('swap' in t['tags'] for t in pool)} swaps)")


if __name__ == "__main__":
    main()
