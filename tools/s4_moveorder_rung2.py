"""S4 Step 1b: analyse the filler move-order sweep at rung 2 (240 seeds x 6 forced leads + agg/pat) straight from
the results DB (race_pub's in-memory duplicate collapse got OOM-killed at 20M rows). Streams one team at a time.
  python tools/s4_moveorder_rung2.py -> checkpoints/S4/moveorder_rung2.json
"""
import hashlib, json, math, sqlite3, sys
from collections import defaultdict
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
PARENT = "e96a4919c79cee4d"
c = sqlite3.connect(REPO / "results" / "index.sqlite")
cur = c.execute("select team_hash, variant, seed, win from battles where run=? order by team_hash, variant, seed",
                ("S4_cands_moveorder_r2",))
teams, groups = {}, defaultdict(list)
def flush(th, rows):
    pub = [w for v, s, w in rows if v.startswith("public_lead:")]
    agg = [w for v, s, w in rows if v == "aggressive"]; pat = [w for v, s, w in rows if v == "patient"]
    key = hashlib.md5(bytes(w for _, _, w in rows)).hexdigest()
    teams[th] = {"n": len(rows), "public": sum(pub) / len(pub), "agg": sum(agg) / len(agg), "pat": sum(pat) / len(pat),
                 "vec": key, "pubvec": bytes(pub)}
    groups[key].append(th)
prev, rows = None, []
for th, v, s, w in cur:
    if th != prev and prev is not None:
        flush(prev, rows); rows = []
    prev = th; rows.append((v, s, w))
flush(prev, rows)
p = teams[PARENT]
classes = []
for key, ths in groups.items():
    t = teams[ths[0]]
    d = [a - b for a, b in zip(t["pubvec"], p["pubvec"])]
    m = sum(d) / len(d); sd = math.sqrt(sum((x - m) ** 2 for x in d) / max(1, len(d) - 1)) / math.sqrt(len(d))
    classes.append({"size": len(ths), "example": ths[0], "public": t["public"], "agg": t["agg"], "pat": t["pat"],
                    "d_public_pp": 100 * m, "z": m / sd if sd > 0 else 0.0, "parent_class": PARENT in ths})
classes.sort(key=lambda r: -r["public"])
out = {"teams": len(teams), "behaviour_classes": len(classes), "parent": {k: p[k] for k in ("public", "agg", "pat", "n")},
       "parent_class_size": next(r["size"] for r in classes if r["parent_class"]), "top": classes[:15]}
json.dump(out, open(REPO / "checkpoints" / "S4" / "moveorder_rung2.json", "w"), indent=1)
print(f"{out['teams']} teams -> {out['behaviour_classes']} behaviour classes; parent class size {out['parent_class_size']}; "
      f"parent public {100*p['public']:.2f}")
for r in classes[:6]:
    print(f"  size {r['size']:5d} public {100*r['public']:.2f} agg {100*r['agg']:.1f} pat {100*r['pat']:.1f} "
          f"d {r['d_public_pp']:+.2f}pp z {r['z']:+.1f} {'PARENT' if r['parent_class'] else ''}")
