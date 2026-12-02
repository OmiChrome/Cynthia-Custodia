#!/usr/bin/env python3
"""Build assets/stats.json, the single source of truth for project numbers.

Reads, never writes elsewhere:
  * tools/simcount.py total           battle totals (GRAND TOTAL, splits, per-kind table)
  * checkpoints/actions/minutes.jsonl Actions runs, jobs, minutes
  * checkpoints/actions/ingested.json Actions battles per run-name prefix
  * checkpoints/stats/runs_summary.json  sqlite battles per run (from tools/combinatorics.py)
  * submission/team.json, docs/reports/FINAL_v2.md, assets/final_scores.json (final team, holdout)
  * checkpoints/S5_G/results.json     fresh-pool G for the final team
  * baselines/*.json, checkpoints/progress.jsonl, checkpoints/S6/*.json (optional policy block)
  * assets/combinatorics.json, embedded (built by tools/combinatorics.py)

Usage:
  python tools/build_stats.py            # build assets/stats.json
  python tools/build_stats.py --refresh-db   # re-scan the sqlite index (slow) before building
"""
from __future__ import annotations

import argparse
import glob
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import combinatorics as comb  # noqa: E402  (tools/combinatorics.py)

OUT = REPO / "assets" / "stats.json"
COMB_JSON = REPO / "assets" / "combinatorics.json"
ACTIONS_MINUTES = REPO / "checkpoints" / "actions" / "minutes.jsonl"
ACTIONS_INGESTED = REPO / "checkpoints" / "actions" / "ingested.json"
FINAL_TEAM = REPO / "submission" / "team.json"
FINAL_REPORT = REPO / "docs" / "reports" / "FINAL_v2.md"
FINAL_SCORES = REPO / "assets" / "final_scores.json"
S5G = REPO / "checkpoints" / "S5_G" / "results.json"
PROGRESS = REPO / "checkpoints" / "progress.jsonl"
S6_DIR = REPO / "checkpoints" / "S6"
S1_RECON = REPO / "checkpoints" / "simcount" / "S1_reconstructed.json"

FINAL_HASH = "e96a4919c79cee4d"
HOLDOUT_SEED_START = 20_000_000
HOLDOUT_N_TIER1 = 50_000

# Measured throughput, as recorded in the project notes (docs/reports/SESSION3.md and the brief).
THROUGHPUT = {
    "stock_python_s_per_battle": [0.05, 0.10],
    "stock_battles_per_s_per_core_approx": 13,
    "fastsim_battles_per_s_per_core": 179,
    "actions_shard_battles_per_s": [350, 590],
    "source": "docs/reports/SESSION3.md; project brief Section 3 and 8",
}

# Measured baseline pool scores, N = 300 battles per variant, seeds 50000-50299.
BASELINES = {
    "N": 300,
    "seeds": [50000, 50299],
    "source": "project brief Section 2 (measured table)",
    "teams": [
        {"name": "shiroanon/MEOMEOW", "public": 34, "aggressive": 100, "patient": 76},
        {"name": "DataSage-Parth/Cynthia-Gauntlet", "public": 52, "aggressive": 69, "patient": 73},
        {"name": "examples/best_team.json (starter)", "public": 3, "aggressive": 0, "patient": 0},
    ],
}

REQUIRED_TOP_KEYS = [
    "generated_at", "battles", "actions", "sessions", "throughput", "final", "fresh_pool_G",
    "per_lead_public", "luck_split", "baselines", "progress", "policy", "combinatorics",
]


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------
def _int(s: str) -> int:
    return int(s.replace(",", ""))


def _read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def _read_jsonl(path: Path) -> List[dict]:
    rows = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


# ---------------------------------------------------------------------------
# Battles (tools/simcount.py is the counter of record)
# ---------------------------------------------------------------------------
def simcount_totals() -> dict:
    """Run `simcount.py total` and parse its GRAND TOTAL, splits and per-kind table."""
    proc = subprocess.run(
        [sys.executable, str(TOOLS / "simcount.py"), "total"],
        cwd=str(REPO), capture_output=True, text=True, check=True,
    )
    text = proc.stdout + proc.stderr
    vals: Dict[str, int] = {}
    kinds: Dict[str, Dict[str, int]] = {}
    for line in text.splitlines():
        line = line.rstrip()
        m = re.match(r"^\[simcount\] (.*): ([\d,]+)$", line)
        if m:
            vals[m.group(1)] = _int(m.group(2))
            continue
        m = re.match(r"^(search|official|parity|onevone|analysis|probe|adversary|actions)\s+([\d,]+)\s+([\d,]+)$", line)
        if m:
            kinds[m.group(1)] = {"shards": _int(m.group(2)), "s1_reconstructed": _int(m.group(3))}
    def pick(prefix: str) -> int:
        for k, v in vals.items():
            if k.startswith(prefix):
                return v
        raise KeyError(f"simcount output has no line starting {prefix!r}")
    local = pick("local S2/S3 counted")
    actions = pick("Actions counted")
    s1 = pick("S1 reconstructed")
    grand = pick("GRAND TOTAL")
    if s1 + local + actions != grand:
        raise ValueError(f"simcount split does not add up: {s1} + {local} + {actions} != {grand}")
    return {
        "grand_total": grand,
        "split": {
            "S1_reconstructed": s1,
            "local_S2_S3": local,
            "actions": actions,
        },
        "by_kind": kinds,
        "method": "python tools/simcount.py total (per-process shards + S1 reconstruction, lower bound)",
    }


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------
def actions_section(simcount_actions: int) -> dict:
    rows = _read_jsonl(ACTIONS_MINUTES)
    minutes = sum(float(r["minutes"]) for r in rows)
    jobs = sum(int(r["jobs"]) for r in rows)
    ingested = _read_json(ACTIONS_INGESTED)
    by_prefix: Dict[str, dict] = {}
    for rec in ingested.values():
        p = rec["name"].split("_")[0]
        d = by_prefix.setdefault(p, {"battles_run": 0, "battles_new": 0, "runs": 0})
        d["battles_run"] += int(rec["battles"])
        d["battles_new"] += int(rec["new"])
        d["runs"] += 1
    new_total = sum(d["battles_new"] for d in by_prefix.values())
    if new_total != simcount_actions:
        raise ValueError(f"Actions ingested new battles {new_total} != simcount Actions counted {simcount_actions}")
    return {
        "runs": len(rows),
        "jobs": jobs,
        "minutes": round(minutes, 1),
        "hours": round(minutes / 60, 1),
        "battles_counted": simcount_actions,
        "by_name_prefix": dict(sorted(by_prefix.items())),
        "source": "checkpoints/actions/minutes.jsonl, checkpoints/actions/ingested.json",
    }


# ---------------------------------------------------------------------------
# Sessions: S1 from the reconstruction, S2..S5 (and the rest) from the sqlite summary
# ---------------------------------------------------------------------------
def sessions_section(runs_summary: dict, actions: dict, s1_reconstructed: int) -> dict:
    by_stage_sqlite = {}
    for key, (label, _g) in comb.STAGES.items():
        st = runs_summary["stages"].get(key, {"battles": 0, "unique_teams": 0})
        by_stage_sqlite[key] = {"label": label, "sqlite_battles": st["battles"],
                                "sqlite_unique_teams": st["unique_teams"]}
    actions_by_prefix = actions["by_name_prefix"]
    return {
        "note": ("sqlite battles are the results/index.sqlite rows per stage (S1 = A-D and S1 runs); "
                 "actions_* are GitHub Actions battles ingested under each run-name prefix."),
        "S1_reconstructed_battles": s1_reconstructed,
        "by_stage": by_stage_sqlite,
        "actions_by_name_prefix": actions_by_prefix,
        "sqlite_battles_total": runs_summary["battles_total"],
        "sqlite_unique_teams_total": runs_summary["unique_teams_total"],
    }


# ---------------------------------------------------------------------------
# Final team, holdout scores, fresh pool, leads, luck
# ---------------------------------------------------------------------------
def _parse_final_row(text: str, team_hash: str) -> Optional[dict]:
    """Parse the FINAL_v2.md headline row for team_hash (column order is fixed)."""
    for line in text.splitlines():
        if not line.startswith("|") or f"`{team_hash}`" not in line:
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 14:
            continue
        m = re.search(r"\*\*([\d.]+)\*\*\s*\[([\d.]+),\s*([\d.]+)\]", cells[2])
        if not m:
            continue
        return {
            "L": float(m.group(1)),
            "L_ci95": [float(m.group(2)), float(m.group(3))],
            "public": float(cells[3]),
            "aggressive": float(cells[4]),
            "patient": float(cells[5]),
            "gate": cells[6],
            "T2": float(cells[7]),
            "policy_giratina": float(cells[8]),
            "T3core": float(cells[9]),
            "stretch": float(cells[10]),
            "adv": float(cells[11]),
            "R": float(cells[12]),
            "turns_in_wins_T1_mean": float(cells[13]),
            "row_group": cells[1],
        }
    return None


def final_section() -> dict:
    team_doc = _read_json(FINAL_TEAM)
    scores = _read_json(FINAL_SCORES)
    if scores["team_hash"] != FINAL_HASH:
        raise ValueError(f"assets/final_scores.json is for {scores['team_hash']}, expected {FINAL_HASH}")
    row = _parse_final_row(FINAL_REPORT.read_text(encoding="utf-8"), FINAL_HASH)
    if row is None:
        raise ValueError(f"no FINAL_v2.md headline row for {FINAL_HASH}")
    ours = scores["ours"]
    if [row["public"], row["aggressive"], row["patient"]] != [float(x) for x in ours] or row["L"] != scores["L"]:
        raise ValueError("FINAL_v2.md row disagrees with assets/final_scores.json")

    legal, errors = _validate_submission(team_doc)
    return {
        "team_hash": FINAL_HASH,
        "team_name": team_doc.get("team_name"),
        "team": team_doc["pokemon"],
        "validator": {"legal": legal, "errors": errors},
        "holdout": {
            "seed_start": HOLDOUT_SEED_START,
            "n_per_variant_tier1": HOLDOUT_N_TIER1,
            "engine": "vendor/sim (original simulator)",
        },
        "scores": {
            "L": row["L"],
            "L_ci95": row["L_ci95"],
            "public": row["public"],
            "aggressive": row["aggressive"],
            "patient": row["patient"],
            "R": row["R"],
            "T2": row["T2"],
            "policy_giratina": row["policy_giratina"],
            "T3core": row["T3core"],
            "stretch": row["stretch"],
            "adv": row["adv"],
            "gate": row["gate"],
            "turns_in_wins_T1_mean": row["turns_in_wins_T1_mean"],
        },
        "source": "docs/reports/FINAL_v2.md; assets/final_scores.json; submission/team.json",
    }


def _validate_submission(team_doc: dict):
    """Run engine/validator.py on the submitted team with the organizers' data."""
    data = comb.load_sim_data()
    sys.path.insert(0, str(comb.SIM))
    try:
        from engine.validator import validate_team
        return validate_team(team_doc, data=data)
    finally:
        if str(comb.SIM) in sys.path:
            sys.path.remove(str(comb.SIM))


def fresh_pool_section() -> dict:
    res = _read_json(S5G)
    rec = next((t for t in res["teams"] if t["hash"] == FINAL_HASH), None)
    if rec is None:
        raise ValueError(f"{FINAL_HASH} not in {S5G}")
    return {
        "team_hash": FINAL_HASH,
        "G": round(rec["G"], 5),
        "worst25": round(rec["worst25"], 5),
        "L_search": round(rec["L_search"], 5),
        "opponents": res["opponents"],
        "n_per_opponent": res["n_per_opponent"],
        "seeds": res["seeds"],
        "source": "checkpoints/S5_G/results.json",
    }


def leads_and_luck() -> tuple:
    scores = _read_json(FINAL_SCORES)
    leads = scores["leads"]
    luck = {
        "luck_pp": scores["luck_pp"],
        "struct_pp": scores["struct_pp"],
        "ceiling_L": scores["ceiling_L"],
        "note": scores["note"],
        "source": "assets/final_scores.json",
    }
    return leads, luck


def baselines_section() -> dict:
    teams = []
    for t in BASELINES["teams"]:
        mean = (t["public"] + t["aggressive"] + t["patient"]) / 3
        teams.append({**t, "mean": round(mean, 2)})
    return {**BASELINES, "teams": teams}


def progress_section() -> List[dict]:
    if not PROGRESS.exists():
        return []
    return _read_jsonl(PROGRESS)


def policy_section() -> Optional[dict]:
    files = sorted(glob.glob(str(S6_DIR / "*.json")))
    if not files:
        return None
    return {"files": [Path(f).name for f in files],
            "data": {Path(f).name: _read_json(Path(f)) for f in files}}


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------
def build(refresh_db: bool = False) -> dict:
    # 1. combinatorics first (writes assets/combinatorics.json), then embed it
    runs_summary = comb.runs_summary(refresh=refresh_db)
    comb_res = comb.build(refresh=False, skip_db=False)
    COMB_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(COMB_JSON, "w", encoding="utf-8") as f:
        json.dump(comb_res, f, indent=1, ensure_ascii=False)
        f.write("\n")

    battles = simcount_totals()
    actions = actions_section(battles["split"]["actions"])
    sessions = sessions_section(runs_summary, actions, battles["split"]["S1_reconstructed"])
    final = final_section()
    fresh = fresh_pool_section()
    leads, luck = leads_and_luck()

    policy = policy_section()
    out = {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "battles": battles,
        "actions": actions,
        "sessions": sessions,
        "throughput": THROUGHPUT,
        "final": final,
        "fresh_pool_G": fresh,
        "per_lead_public": leads,
        "luck_split": luck,
        "baselines": baselines_section(),
        "progress": progress_section(),
        "policy": policy,
        "combinatorics": comb_res,
    }
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--refresh-db", action="store_true", help="re-scan results/index.sqlite first")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    stats = build(refresh_db=args.refresh_db)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(stats, f, indent=1, ensure_ascii=False)
        f.write("\n")
    b = stats["battles"]
    print(f"[stats] battles grand total {b['grand_total']:,} "
          f"(S1 {b['split']['S1_reconstructed']:,}, local {b['split']['local_S2_S3']:,}, "
          f"actions {b['split']['actions']:,})")
    print(f"[stats] final {stats['final']['team_hash']} L {stats['final']['scores']['L']} "
          f"R {stats['final']['scores']['R']} G {stats['fresh_pool_G']['G']}")
    print(f"[stats] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
