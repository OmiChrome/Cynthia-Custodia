#!/usr/bin/env python3
"""Build assets/stats.json, the single source of truth for project numbers.

Reads, never writes elsewhere:
  * tools/simcount.py total           battle totals (GRAND TOTAL, splits, per-kind table)
  * checkpoints/actions/minutes.jsonl Actions runs, jobs, minutes
  * checkpoints/actions/ingested.json Actions battles per run-name prefix
  * checkpoints/stats/runs_summary.json  sqlite battles per run (from tools/combinatorics.py)
  * submission/team.json, docs/reports/FINAL_v2.md, assets/final_scores.json (final team, holdout)
  * checkpoints/S5_G/results.json     fresh-pool G for the final team
  * baselines/*.json, checkpoints/progress.jsonl
  * checkpoints/S6/{holdout,policy_ab,luck,cotune,tune_best}.json (policy block; null when absent)
  * assets/replay.json and CURATED_FACTS (README figures, each checked against its source text)
  * assets/combinatorics.json, embedded (built by tools/combinatorics.py)

Usage:
  python tools/build_stats.py            # build assets/stats.json
  python tools/build_stats.py --refresh-db   # re-scan the sqlite index (slow) before building
"""
from __future__ import annotations

import argparse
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
REPLAY = REPO / "assets" / "replay.json"
S6_KEYS = ("holdout", "policy_ab", "luck", "cotune", "tune_best")

# Figures quoted in README.md that no tool computes yet. Each must appear verbatim in its cited
# source file; the build fails if it does not, so a stale number cannot drift into the README.
CURATED_FACTS = {
    "fire_punch_first_public_pp": {
        "value": -28.5, "source": "docs/reports/SESSION3.md",
        "needle": "B6 move order (Slaking Fire Punch in slot 1 / others) | −28.5"},
    "pillar_loss_pp": {
        "value": [25, 42], "source": "docs/reports/SESSION3.md", "needle": "−25 to −42 pp without them"},
    "scout_loss_pp": {
        "value": [23, 42], "source": "docs/reports/SESSION3.md", "needle": "all lose 23–42 pp"},
    "public_before_fillers": {
        "value": 85.23, "source": "docs/reports/SESSION3.md", "needle": "public 85.23 → **89.86**"},
    "competitor_claim_pct": {
        "value": 98, "source": "CLAUDE.md", "needle": '"98%" claims'},
}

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


def policy_section() -> dict:
    """Policy block from checkpoints/S6/. Each file is read only if it exists; otherwise its key is null."""
    out: Dict[str, Any] = {}
    for key in S6_KEYS:
        p = S6_DIR / f"{key}.json"
        out[key] = _read_json(p) if p.exists() else None
    out["source"] = "checkpoints/S6/{holdout,policy_ab,luck,cotune,tune_best}.json (null = not produced yet)"
    return out


def _v21():
    """v2.1 = v2 with Alakazam -> Primeape (submission/team_v2_1.json), adopted on a paired holdout vs v2
    (seeds 80,000,000+, original sim, sandboxed, same seeds; checkpoints/org/paired_paired80.json)."""
    p = REPO / "checkpoints" / "org" / "paired_paired80.json"
    r = REPO / "checkpoints" / "org" / "rank_paired80_primeape.json"
    if not p.exists() or not r.exists():
        return None
    d, rk = _read_json(p), _read_json(r)
    b = d["primeape"]
    return {"S": round(b["S_fit"], 2), "S_v2_same_seeds": round(d["v2"]["S_fit"], 2), "dS_pp": round(d["dS_pp"], 2),
            "z": d["z"], "worst": round(b["worst"], 2), "worst_v2": round(d["v2"]["worst"], 2), "dWorst_pp": round(d["dWorst_pp"], 2),
            "aggressive": b["per"]["aggressive"], "aggressive_v2": d["v2"]["per"]["aggressive"],
            "patient": b["per"]["patient"], "n_per_variant": 10000, "seed_start": 80000000,
            "p_rank1_pct": round(100 * rk["p_rank1_strict"], 2)}


def _gen():
    """Generalization of the team + policy picks (checkpoints/org/gen_gen90.json, tools/gen_analyze.py)."""
    p = REPO / "checkpoints" / "org" / "gen_gen90.json"
    if not p.exists():
        return None
    g = _read_json(p)
    return {"entries": g, "seed_start": 90000000, "safe_pick": "hera", "leaderboard_pick": "v21",
            "safe_minus_leaderboard_G_pp": round(g["hera"]["G"] - g["v21"]["G"], 2),
            "safe_minus_leaderboard_S_pp": round(g["hera"]["S_fit_S8"] - g["v21"]["S_fit_S8"], 2)}


def v2_section() -> dict:
    """v2 = team + policy under the organizers' real setup (docs/POSTMORTEM.md section 4): holdout bench
    checkpoints/org/holdout.json (seeds 60,000,000+, original sim, sandboxed) and rank bootstrap rank_holdout_v2sac.json.
    Only the numbers quoted in README.md and on the site are copied here (the full tables stay in checkpoints/org/)."""
    hold = REPO / "checkpoints" / "org" / "holdout.json"
    rank = REPO / "checkpoints" / "org" / "rank_holdout_v2sac.json"
    if not hold.exists() or not rank.exists():
        return None
    h, r = _read_json(hold), _read_json(rank)
    team = _read_json(REPO / "submission" / "team_v2.json")
    me = h["v2sac"]["per_variant"]
    return {"team": [m["species"] for m in team["pokemon"]],
            "entries": {k: {"S": v["S"], "S_ci95": v["S_ci95"], "turns_win": round(v["turns_win_public"] + 1e-9, 1),
                            "n": v["n"]} for k, v in h.items()},
            "S": h["v2sac"]["S"], "board_top": r["board_top"], "board_battles": 1800, "holdout_seed_start": 60000000,
            "bootstrap_samples": r["B"], "p_rank1": r["p_rank1_strict"], "p_rank1_pct": round(100 * r["p_rank1_strict"], 1),
            "weak_spots": {"patient": me["pat"], "glaceon_for_roserade_salamence": me["g1s5"]},
            "v21": _v21(),
            "gen": _gen(),
            "source": "checkpoints/org/holdout.json; checkpoints/org/rank_holdout_v2sac.json; submission/team_v2.json"}


def facts_section(final: dict, leads: dict, luck: dict, progress: List[dict]) -> dict:
    """Numbers quoted in README.md: team costs and BST, exploit figures, where we lose, glow-up, replay."""
    data = comb.load_sim_data()
    members = []
    for m in final["team"]:
        p = data.pokemon[m["species"]]
        members.append({"species": m["species"], "name": p.name, "cost": int(data.costs[m["species"]]),
                        "bst": int(p.bst), "moves": m["moves"]})
    curated = {}
    for key, spec in CURATED_FACTS.items():
        text = (REPO / spec["source"]).read_text(encoding="utf-8")
        if spec["needle"] not in text:
            raise ValueError(f"curated fact {key}: {spec['needle']!r} not found in {spec['source']}")
        curated[key] = {"value": spec["value"], "source": spec["source"]}
    public_before = curated["public_before_fillers"]["value"]
    luck_pp, struct_pp = luck["luck_pp"], luck["struct_pp"]
    milestones, best = [], None
    for row in progress:  # keep only the rows that raised the best L (the glow-up breaking points)
        if best is None or row["best_L"] > best:
            best = row["best_L"]
            milestones.append({"battles": row["battles"], "best_L": row["best_L"], "note": row["note"]})
    replay = None
    if REPLAY.exists():
        rp = _read_json(REPLAY)
        replay = {k: rp[k] for k in ("seed", "turns", "variant", "winner", "source")}
    return {
        "team": {"members": members, "total_cost": sum(x["cost"] for x in members)},
        "exploits": {k: v["value"] for k, v in curated.items()},
        "exploit_sources": {k: v["source"] for k, v in curated.items()},
        "babies_public_gain_pp": round(final["scores"]["public"] - public_before, 1),
        "where_we_lose": {
            "garchomp_lead_pct": leads["garchomp"],
            "crit_miss_share_pct": round(100 * luck_pp / (luck_pp + struct_pp)),
            "ceiling_L": luck["ceiling_L"],
            "source": "assets/final_scores.json (luck_pp, struct_pp, ceiling_L, leads)",
        },
        "glowup": milestones,
        "reference_L": progress[0]["best_L"] if progress else None,
        "replay": replay,
    }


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
    progress = progress_section()
    facts = facts_section(final, leads, luck, progress)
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
        "progress": progress,
        "policy": policy,
        "v2": v2_section(),
        "facts": facts,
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
