"""Publish search results: checkpoints/leaderboard.json (README), checkpoints/progress.jsonl row, STATE-friendly summary.

Reads every checkpoints/S2_race*/board_gen*.json and checkpoints/S2_ft*/finetune.jsonl (final entries).
Leaderboard = best 3 distinct teams by L (rung 4 / 4000 per variant) + best by R if different.
  python search/publish.py [--note "..."]
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.objectives import T1, T2, wilson  # noqa: E402


def entries():
    out = []
    for f in sorted(glob.glob(str(REPO / "checkpoints" / "S2_race*" / "board_gen*.json"))):
        for e in json.load(open(f)):
            if e.get("rung") == 4:
                e["src"] = str(Path(f).relative_to(REPO))
                out.append(e)
    fb = REPO / "checkpoints" / "S2_final" / "board.json"  # re-race on a fresh block overrides earlier estimates
    if fb.exists():
        for e in json.load(open(fb)):
            e["rung"], e["src"] = 4, str(fb.relative_to(REPO))
            out.append(e)
    return out


def lb_entry(name, e):
    pv = {}
    for v in T1 + ("policy",):
        if v in e["wr"]:
            k, n = e["wr"][v]
            p, lo, hi = wilson(k, n)
            pv[v] = {"win_rate": p, "ci_lo": lo, "ci_hi": hi, "n": n, "seeds": f"{e['seeds'][0]}-{e['seeds'][0] + n - 1}"}
    return {"name": name, "hash": e["hash"], "team": e["team"], "L": e["L"], "L_se": e.get("L_se"), "R": e.get("R"),
            "T2": e.get("T2"), "T3core": e.get("T3core"), "stretch": e.get("stretch"), "adv": e.get("adv"),
            "per_variant": pv, "engine": "fastsim", "src": e["src"],
            "status": "search seeds (not holdout); Stage 8 verification pending"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    es = entries()
    if not es:
        print("[publish] no rung-4 entries yet")
        return
    # latest evaluation per hash (later boards = more recent blocks)
    by = {}
    for e in es:
        by[e["hash"]] = e
    ranked = sorted(by.values(), key=lambda e: -e["L"])
    lb, seen_species = [], []
    for e in ranked:
        sp = tuple(sorted(p["species"] for p in e["team"]))
        if sp in seen_species:  # distinct species sets on the board
            continue
        seen_species.append(sp)
        lb.append(lb_entry(f"best-L #{len(lb) + 1}", e))
        if len(lb) == 3:
            break
    bestR = max((e for e in by.values() if e.get("R") is not None), key=lambda e: e["R"], default=None)
    if bestR and bestR["hash"] not in {x["hash"] for x in lb}:
        lb.append(lb_entry("best-R", bestR))
    json.dump(lb, open(REPO / "checkpoints" / "leaderboard.json", "w"), indent=1)
    out = subprocess.run([sys.executable, str(REPO / "tools" / "simcount.py"), "total"], capture_output=True, text=True).stdout
    m1 = re.search(r"S2 counted: ([\d,]+)", out)
    m2 = re.search(r"S1 reconstructed \(lower bound\): ([\d,]+)", out)
    total = sum(int(m.group(1).replace(",", "")) for m in (m1, m2) if m)
    prog = REPO / "checkpoints" / "progress.jsonl"
    last = [json.loads(l) for l in open(prog)][-1] if prog.exists() else {}
    best = round(100 * lb[0]["L"], 2)
    if last.get("best_L") != best or a.note:
        with open(prog, "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "battles": total, "best_L": best,
                                "note": a.note or f"race best (N=4000/variant, {lb[0]['src']})"}) + "\n")
    print(f"[publish] best L {best}% ({lb[0]['hash']}), best R {round(100*(bestR or {}).get('R', 0), 2)}%, battles {total:,}")


if __name__ == "__main__":
    main()
