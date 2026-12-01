"""Collect the top-N rung-4 teams across all race boards (latest evaluation per hash) -> fine-tuning input."""
import glob, json, sys
from pathlib import Path
REPO = Path(__file__).resolve().parent.parent
n = int(sys.argv[1]) if len(sys.argv) > 1 else 30
out = sys.argv[2] if len(sys.argv) > 2 else str(REPO / "checkpoints" / "S2_ft_input.json")
by = {}
for f in sorted(glob.glob(str(REPO / "checkpoints" / "S2_race*" / "board_gen*.json"))):
    for e in json.load(open(f)):
        if e.get("rung") == 4:
            by[e["hash"]] = e
top = sorted(by.values(), key=lambda e: -e["L"])[:n]
json.dump([{"hash": e["hash"], "team": e["team"], "L": e["L"], "R": e.get("R"), "block": e["block"]} for e in top], open(out, "w"), indent=1)
print(f"{len(top)} teams -> {out}; L range {top[-1]['L']:.4f}..{top[0]['L']:.4f}")
