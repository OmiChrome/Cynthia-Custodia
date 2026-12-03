"""S7 step 3: targeted pool around the race-r1 leaders: every lead and fodder placement (front sac, 2-sac front,
fodder in the middle, fodder last) of the top-K teams of a race file.  -> checkpoints/S7/pool_r2.json
  python tools/s7_pool2.py --race checkpoints/S7/race_r1.json --k 6
"""
import argparse
import csv
import json
import os
from pathlib import Path
import sys

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(VENDOR))
from engine.data import load_all  # noqa: E402
from engine.validator import validate_team  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--race", default="checkpoints/S7/race_r1.json"); ap.add_argument("--k", type=int, default=6)
    ap.add_argument("--out", default="checkpoints/S7/pool_r2.json")
    a = ap.parse_args()
    cwd = os.getcwd(); os.chdir(VENDOR); data = load_all(); os.chdir(cwd)
    cost = {r["identifier"]: int(r["cost"]) for r in csv.DictReader(open(VENDOR / "cynthia_data" / "costs.csv"))}
    race = json.load(open(REPO / a.race))
    nmax = max(x["n"] for x in race)
    top = [x for x in race if x["n"] == nmax][: a.k] if len([x for x in race if x["n"] == nmax]) >= a.k else \
        sorted(race, key=lambda x: (-x["n"], -x["S"]))[: a.k]
    pool, seen = [], set()

    def add(name, team, tags):
        ok, _ = validate_team(team, data=data)
        key = json.dumps(team, sort_keys=True)
        if ok and key not in seen:
            seen.add(key); pool.append({"name": name, "team": team, "tags": tags})

    for i, t in enumerate(top):
        team = t["team"]
        fod = [m for m in team if cost[m["species"]] <= 3]
        big = [m for m in team if cost[m["species"]] > 3]
        add(f"t{i}:orig", team, ["orig"] + t.get("tags", []))
        for j in range(6):  # every lead, rest in original order
            add(f"t{i}:lead{j}", [team[j]] + [m for k, m in enumerate(team) if k != j], ["lead"])
        for f in fod:  # 1 sacrifice lead, big ones next
            rest = [m for m in team if m is not f]
            add(f"t{i}:sac1_{f['species']}", [f] + big + [m for m in fod if m is not f], ["sac1"])
            add(f"t{i}:mid_{f['species']}", big[:1] + [f] + [m for m in rest if m is not big[0]], ["sacmid"])
            add(f"t{i}:last_{f['species']}", rest + [f], ["saclast"])
        for x in fod:
            for y in fod:
                if x is not y:
                    add(f"t{i}:sac2_{x['species']}_{y['species']}", [x, y] + big + [m for m in fod if m is not x and m is not y], ["sac2"])
    json.dump(pool, open(REPO / a.out, "w"), indent=0)
    print(f"[pool2] {len(pool)} teams from top {len(top)}")


if __name__ == "__main__":
    main()
