"""Phase 4 Stage F: assemble the verifier's candidate list (decided BEFORE looking at holdout).

  top 5 by L (rung-5 records of the S3_C race boards, distinct hashes)
  top 3 by R (checkpoints/S3_D2/pareto.json)
  best non-Slaking by L (S3_D1 boards)
  reference: the current submission/team.json (same holdout seeds -> paired comparison with the old best)
-> checkpoints/S3_final/verifier_candidates.json {groups: {...}, teams: {hash: team}}
"""
import glob
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
from common import team_hash  # noqa: E402


def best_records(pattern):
    recs = {}
    for f in glob.glob(str(REPO / pattern)):
        for r in json.load(open(f)):
            r.setdefault("L", (r["public"] + r["aggressive"] + r["patient"]) / 3)  # boards before the L field
            if r["rung"] >= 5 and (r["hash"] not in recs or r["n"] > recs[r["hash"]]["n"]):
                recs[r["hash"]] = r
    return recs


c = best_records("checkpoints/S3_C/race_*.json")
topL = sorted(c.values(), key=lambda r: -r["L"])[:5]
par = json.load(open(REPO / "checkpoints" / "S3_D2" / "pareto.json"))
topR = sorted([r for r in par if r.get("R") is not None and r.get("hash")], key=lambda r: -r["R"])[:3]
d1 = best_records("checkpoints/S3_D1/race_*.json")
ns = max(d1.values(), key=lambda r: r["L"])
ref = json.load(open(REPO / "submission" / "team.json"))["pokemon"]
groups = {"top5_L": [r["hash"] for r in topL], "top3_R": [r["hash"] for r in topR], "no_slaking": [ns["hash"]],
          "reference_old_best": [team_hash(ref)]}
teams = {r["hash"]: r["team"] for r in topL + topR + [ns]}
teams[team_hash(ref)] = ref
out = REPO / "checkpoints" / "S3_final" / "verifier_candidates.json"
out.parent.mkdir(parents=True, exist_ok=True)
json.dump({"groups": groups, "teams": teams}, open(out, "w"), indent=1)
print(json.dumps(groups, indent=1), f"\n{len(teams)} unique teams -> {out}")
