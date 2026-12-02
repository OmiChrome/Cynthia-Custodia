"""Refresh the live numbers in README.md from assets/stats.json. Idempotent, no simulator calls.

Rewrites the table between <!-- COUNTER --> and <!-- /COUNTER -->, the win-rate badge (L) and the
battles badge (grand total in M). Run tools/build_stats.py first to refresh assets/stats.json.
  python tools/build_stats.py && python tools/readme_counter.py
"""
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
STATS = REPO / "assets" / "stats.json"
README = REPO / "README.md"


def numbers(stats: dict) -> dict:
    f, a, g, c = stats["final"], stats["actions"], stats["fresh_pool_G"], stats["combinatorics"]
    return {
        "total": stats["battles"]["grand_total"],
        "L": f["scores"]["L"],
        "minutes": a["minutes"],
        "runs": a["runs"],
        "jobs": a["jobs"],
        "unique_teams": c["checked"]["unique_teams_total"],
        "holdout_n": f["holdout"]["n_per_variant_tier1"],
        "seed_start": f["holdout"]["seed_start"],
        "G": 100 * g["G"],
        "G25": 100 * g["worst25"],
        "opponents": g["opponents"],
    }


def render(n: dict) -> str:
    return (
        f"| 🧮 battles simulated (grand total) | **{n['total']:,}** |\n"
        "|---|---|\n"
        f"| ⏱️ Actions minutes | {n['minutes']:,.0f} over {n['runs']} workflow runs ({n['jobs']:,} runner jobs) |\n"
        f"| 🧠 unique teams checked | **{n['unique_teams']:,}** |\n"
        f"| 🔒 holdout size | {n['holdout_n']:,} battles per official variant, seeds {n['seed_start']:,}+, original simulator |\n"
        f"| 🆕 fresh-pool G | **{n['G']:.1f}%** over {n['opponents']} unseen Cynthia teams (worst quarter: {n['G25']:.1f}%) |\n"
    )


def main() -> int:
    if not STATS.exists():
        print("[readme] assets/stats.json missing; run tools/build_stats.py")
        return 0
    n = numbers(json.loads(STATS.read_text(encoding="utf-8")))
    s = README.read_text(encoding="utf-8")
    s = re.sub(r"<!-- COUNTER -->.*?<!-- /COUNTER -->",
               lambda _m: "<!-- COUNTER -->\n" + render(n) + "<!-- /COUNTER -->", s, flags=re.S)
    s = re.sub(r"battles%20simulated-[\d.]+M", f"battles%20simulated-{n['total'] / 1e6:.1f}M", s)
    s = re.sub(r"win%20rate-[\d.]+%25", f"win%20rate-{n['L']:.1f}%25", s)
    README.write_text(s, encoding="utf-8")
    print(f"[readme] {n['total']:,} battles, L {n['L']:.1f}, {n['minutes']:,.0f} Actions min")
    return 0


if __name__ == "__main__":
    sys.exit(main())
