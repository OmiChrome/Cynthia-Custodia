"""Refresh the live numbers in README.md (battle counter badge + BY THE NUMBERS block). Idempotent.

Replaces the text between <!-- COUNTER --> and <!-- /COUNTER --> and the battles badge.
  python tools/readme_counter.py
"""
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def numbers():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "simcount.py"), "total"], capture_output=True, text=True).stdout
    total = int(re.search(r"GRAND TOTAL[^:]*:\s*([\d,]+)", out).group(1).replace(",", ""))
    actions = int(re.search(r"Actions counted:\s*([\d,]+)", out).group(1).replace(",", ""))
    runs = [json.loads(l) for l in open(REPO / "checkpoints" / "actions" / "minutes.jsonl") if l.strip()]
    g = {}
    gp = REPO / "checkpoints" / "S5_G" / "results.json"
    if gp.exists():
        r = next(t for t in json.load(open(gp))["teams"] if t["hash"] == "e96a4919c79cee4d")
        g = {"G": 100 * r["G"], "G25": 100 * r["worst25"]}
    return {**g, "total": total, "actions": actions, "minutes": sum(r["minutes"] for r in runs), "runs": len(runs),
            "jobs": sum(r.get("jobs", 0) for r in runs)}


def render(n):
    return (f"| 🧮 battles simulated | **{n['total']:,}** |\n|---|---|\n"
            f"| ☁️ on GitHub Actions | {n['actions']:,} ({100 * n['actions'] / n['total']:.0f}%) |\n"
            f"| ⏱️ Actions minutes | {n['minutes']:,.0f} over {n['runs']} workflow runs ({n['jobs']:,} runner jobs, 4 vCPU each) |\n"
            + (f"| 🆕 unseen opponents (100 fresh teams) | {n['G']:.1f}% win (worst quarter of opponents: {n['G25']:.1f}%) |\n" if n.get("G") else "")
            + f"| 🔒 final check | 50,000 battles per official variant on fresh seeds, original simulator |\n")


def main():
    n = numbers()
    p = REPO / "README.md"
    s = p.read_text()
    s = re.sub(r"<!-- COUNTER -->.*?<!-- /COUNTER -->", "<!-- COUNTER -->\n" + render(n) + "<!-- /COUNTER -->", s, flags=re.S)
    s = re.sub(r"battles%20simulated-[\d.]+M", f"battles%20simulated-{n['total'] / 1e6:.1f}M", s)
    p.write_text(s)
    print(f"[readme] {n['total']:,} battles, {n['minutes']:.0f} Actions min")


if __name__ == "__main__":
    main()
