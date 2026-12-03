"""S7 step 2: build the team pool for racing on S: sacrifice builds (2 cheap fodder leads + 4 sweepers/pillars)
plus non-sac references (our verified teams, top earlier teams, the rivals' teams).

  python tools/s7_pool.py --n-sac 600 --out checkpoints/S7/pool_r1.json
Sets come from data/candidates.json (pilot-optimal sets) plus the sets of our and the rivals' teams.
Every team is checked with the organizers' validator (vendor/sim/engine/validator.py).
"""
import argparse
import itertools
import json
import random
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(VENDOR))
from engine.data import load_all  # noqa: E402
from engine.validator import validate_team  # noqa: E402

PROVEN = {"slaking": 4, "garchomp": 4, "gliscor": 3, "weavile": 3, "alakazam": 2, "starmie": 2, "delibird": 2,
          "ludicolo": 1.5, "sneasel": 1.5, "swinub": 1.5}


def sets_by_species():
    cands = json.load(open(REPO / "data" / "candidates.json"))["candidates"]
    out = {}
    for c in cands:
        out.setdefault(c["species"], [])
        for s in c.get("sets", [])[:2]:
            if s["moves"] not in out[c["species"]]:
                out[c["species"]].append(s["moves"])
    extra = [REPO / "submission" / "team.json", REPO / "submission" / "team_with_policy.json"] + \
        sorted((REPO / "jobs" / "org").glob("team_*.json"))
    for p in extra:
        for m in json.load(open(p))["pokemon"]:
            out.setdefault(m["species"], [])
            if m["moves"] not in out[m["species"]]:
                out[m["species"]].insert(0, m["moves"])
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-sac", type=int, default=600); ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="checkpoints/S7/pool_r1.json")
    a = ap.parse_args()
    import os
    cwd = os.getcwd(); os.chdir(VENDOR); data = load_all(); os.chdir(cwd)
    import csv
    cost = {r["identifier"]: int(r["cost"]) for r in csv.DictReader(open(VENDOR / "cynthia_data" / "costs.csv"))}
    sets = {s: v for s, v in sets_by_species().items() if s in cost and v}
    fodder = [s for s in sets if cost[s] <= 3]
    rest = [s for s in sets if cost[s] >= 4]
    rng = random.Random(a.seed)
    pool, seen = [], set()

    def add(name, mons, tags):
        team = [{"species": s, "moves": m} for s, m in mons]
        ok, _ = validate_team(team, data=data)
        key = json.dumps(team, sort_keys=True)
        if ok and key not in seen:
            seen.add(key)
            pool.append({"name": name, "team": team, "tags": tags})
            return True
        return False

    # non-sac references
    for p in [REPO / "submission" / "team.json", REPO / "submission" / "team_with_policy.json"] + sorted((REPO / "jobs" / "org").glob("team_*.json")):
        add(f"ref:{p.stem}", [(m["species"], m["moves"]) for m in json.load(open(p))["pokemon"]], ["nonsac", "ref"])
    s5 = REPO / "checkpoints" / "S5_G" / "candidates.json"
    if s5.exists():
        raw = json.load(open(s5))
        items = raw.items() if isinstance(raw, dict) else enumerate(raw)
        for k, v in items:
            t = v.get("team") if isinstance(v, dict) else None
            if t:
                add(f"s5:{k}", [(m["species"], m["moves"]) for m in t], ["nonsac", "s5"])
    # sacrifice builds: 2 fodder leads (cost 1-3) + 4 others, >= 2 of them pillars (cost >= 8), budget 36-40
    wts = [PROVEN.get(s, 1.0) for s in rest]
    tries = 0
    while sum("sac" in t["tags"] for t in pool) < a.n_sac and tries < 200000:
        tries += 1
        f1, f2 = rng.sample(fodder, 2)
        pick = set()
        while len(pick) < 4:
            pick.add(rng.choices(rest, weights=wts)[0])
        pick = sorted(pick, key=lambda s: -cost[s])
        tot = cost[f1] + cost[f2] + sum(cost[s] for s in pick)
        if not (36 <= tot <= 40) or sum(cost[s] >= 8 for s in pick) < 2:
            continue
        mons = [(f1, rng.choice(sets[f1])), (f2, rng.choice(sets[f2]))] + [(s, rng.choice(sets[s])) for s in pick]
        add(f"sac:{len(pool)}", mons, ["sac"])
    # 1-sacrifice builds: one fodder (cost 1-3) + 5 others; lead = fodder ("sac1") or a pillar with fodder in slot 2 ("sacmid")
    for kind, want in (("sac1", a.n_sac // 3), ("sacmid", a.n_sac // 6)):
        made, tries = 0, 0
        while made < want and tries < 200000:
            tries += 1
            f1 = rng.choice(fodder)
            pick = set()
            while len(pick) < 5:
                pick.add(rng.choices(rest, weights=wts)[0])
            pick = sorted(pick, key=lambda s: -cost[s])
            tot = cost[f1] + sum(cost[s] for s in pick)
            if not (36 <= tot <= 40) or sum(cost[s] >= 8 for s in pick) < 2:
                continue
            others = [(s, rng.choice(sets[s])) for s in pick]
            fm = (f1, rng.choice(sets[f1]))
            mons = [fm] + others if kind == "sac1" else others[:2] + [fm] + others[2:]
            made += add(f"{kind}:{len(pool)}", mons, [kind])
    made, tries = 0, 0  # non-sac: no fodder at all (every member costs >= 4)
    while made < a.n_sac // 3 and tries < 200000:
        tries += 1
        pick = set()
        while len(pick) < 6:
            pick.add(rng.choices(rest, weights=wts)[0])
        pick = sorted(pick, key=lambda s: -cost[s])
        if not (36 <= sum(cost[s] for s in pick) <= 40):
            continue
        made += add(f"nonsac:{len(pool)}", [(s, rng.choice(sets[s])) for s in pick], ["nonsac"])
    json.dump(pool, open(REPO / a.out, "w"), indent=0)
    print(f"[pool] {len(pool)} teams ({sum('sac' in t['tags'] for t in pool)} sac, {sum('nonsac' in t['tags'] for t in pool)} non-sac); "
          f"fodder species {len(fodder)}, others {len(rest)}")


if __name__ == "__main__":
    main()
