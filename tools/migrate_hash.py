"""Re-key results rows from team_hash v1 (move-order-insensitive) to v2 (order-sensitive).

Only rows whose v1 hash maps to exactly ONE known team file (baselines/, tests/fixtures/, pool/, submission/,
or extra paths given on the CLI) and that carry no `order_key` (B's move-order experiments) are rewritten.
Idempotent: rows already carrying `"hv": 2` are left alone.  Usage: python tools/migrate_hash.py [team.json ...]
"""
import glob, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import REPO, RESULTS, canonical_team, team_hash, team_hash_v1

def known_teams(extra):
    files = extra + [f for d in ("baselines", "tests/fixtures", "submission") for f in glob.glob(str(REPO / d / "**/*.json"), recursive=True)]
    m = {}
    for f in files:
        try:
            t = canonical_team(f)
            if len(t) != 6: continue
        except Exception:
            continue
        m.setdefault(team_hash_v1(t), set()).add(team_hash(t))
    return {k: next(iter(v)) for k, v in m.items() if len(v) == 1}

if __name__ == "__main__":
    mp = known_teams(sys.argv[1:])
    for fp in sorted(glob.glob(str(RESULTS / "**/*.jsonl"), recursive=True)):
        rows, changed = [], 0
        for line in open(fp):
            if not line.strip(): continue
            try: r = json.loads(line)
            except json.JSONDecodeError: continue
            if r.get("hv") != 2 and "order_key" not in r and r.get("team_hash") in mp:
                r["team_hash"] = mp[r["team_hash"]]; r["hv"] = 2; changed += 1
            rows.append(r)
        if changed:
            tmp = fp + ".tmp"
            with open(tmp, "w") as f:
                f.writelines(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
            os.replace(tmp, fp)
        print(f"{os.path.relpath(fp, REPO)}: {changed}/{len(rows)} rows re-keyed")
