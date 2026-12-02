#!/usr/bin/env python3
"""Exact team-space counts and the checked-battle summary for Cynthia's Gauntlet.

Writes assets/combinatorics.json. Everything is exact Python int arithmetic:

* Legality follows engine/validator.py: default base form, Gen 1-4, not legendary or mythical,
  a cost in cynthia_data/costs.csv, and move legality from learnsets.csv that passes
  engine.data.is_move_supported (config/unsupported_moves.json + learnable_in_gen4).
* Full space: unordered 6-species sets with total cost <= 40 (DP over cost), weighted by the
  ordered 4-move sets m!/(m-4)! of each member, times 6! slot orders.
* Pruned space: data/candidates.json (83 species, 292 sets), weighted by the number of sets per
  species, times 6! slot orders (move order inside a set is fixed).
* CHECKED: battle and unique-team counts from results/index.sqlite, cached in
  checkpoints/stats/runs_summary.json. The cache is reused unless --refresh is given.

Usage:
  python tools/combinatorics.py               # use cached DB summary if present
  python tools/combinatorics.py --refresh     # re-scan results/index.sqlite (minutes, 18 GB)
  python tools/combinatorics.py --skip-db     # team-space numbers only, no DB section
"""
from __future__ import annotations

import argparse
import json
import math
import os
import sqlite3
import sys
import time
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, getcontext
from itertools import combinations
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
SIM = REPO / "vendor" / "sim"
CANDIDATES = REPO / "data" / "candidates.json"
DB = REPO / "results" / "index.sqlite"
RUNS_CACHE = REPO / "checkpoints" / "stats" / "runs_summary.json"
OUT = REPO / "assets" / "combinatorics.json"

TEAM_SIZE = 6
MOVES_PER_MON = 4
BUDGET = 40
ORDERINGS = math.factorial(TEAM_SIZE)  # 720 slot orders

# Fun-line constants (brief, Section 8 and the stage-F throughput notes).
BATTLES_PER_TEAM = 3000            # 3 variants x 1000 battles
CORES = 4
BATTLES_PER_CORE_S = 179           # fastsim throughput per core
UNIVERSE_AGE_YEARS = 13.8e9
SECONDS_PER_YEAR = 3.156e7

# Stage mapping for run names. Order matters only for documentation; both the Python
# and the SQL form use the same globs, so they cannot disagree.
STAGES: "OrderedDict[str, Tuple[str, Tuple[str, ...]]]" = OrderedDict([
    ("S1", ("S1 (1v1 tables, audits)", ("S1_*", "A_*", "B_*", "C_*", "D_*"))),
    ("S2", ("S2 search (CP-SAT, MAP-Elites, racing, surrogate)", ("S2_*",))),
    ("S3", ("S3 (filler races, Stage C)", ("S3_*",))),
    ("S4", ("S4 (Roserade race, move orders)", ("S4_*",))),
    ("S5", ("S5 fresh pool", ("S5_*",))),
    ("S6", ("S6 policy tuning", ("S6_*",))),
    ("other", ("other", ())),
])


# ---------------------------------------------------------------------------
# Exact big-number helpers
# ---------------------------------------------------------------------------
def sci(n: int) -> str:
    """Scientific notation 'a.bc x 10^k' (mantissa rounded half-up to 2 decimals, exact integer arithmetic)."""
    if n == 0:
        return "0"
    k = len(str(n)) - 1
    m = (n * 1000 // 10 ** k + 5) // 10  # 3 significant digits, rounded
    if m >= 1000:
        m //= 10; k += 1
    return f"{m // 100}.{m % 100:02d} x 10^{k}"


def big(n: int) -> Dict[str, str]:
    """An exact integer as a string, plus its scientific form."""
    return {"exact": str(n), "sci": sci(n)}


def log10_int(n: int) -> float:
    return math.log10(n)


# ---------------------------------------------------------------------------
# Data and legality (vendor/sim is read-only; we only import it)
# ---------------------------------------------------------------------------
@contextmanager
def _in_dir(path: Path):
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


def load_sim_data(sim_dir: Path = SIM):
    """Load the organizers' GameData from vendor/sim/cynthia_data."""
    sys.path.insert(0, str(sim_dir))
    try:
        from engine.data import load_all  # noqa: WPS433  (import after path setup)
        with _in_dir(sim_dir):
            return load_all(sim_dir / "cynthia_data")
    finally:
        sys.path.remove(str(sim_dir))


def legal_species(data) -> Dict[str, int]:
    """Return {identifier: cost} for every species the validator would accept as a member."""
    out: Dict[str, int] = {}
    for ident, p in sorted(data.pokemon.items()):
        if not p.is_default_form:          # validator rule 4: base forms only
            continue
        if not (1 <= p.generation <= 4):   # Gen 1-4
            continue
        if p.is_legendary or p.is_mythical:  # validator rule 5
            continue
        cost = data.costs.get(ident)       # validator rule 3: costs.csv
        if cost is None:
            continue
        out[ident] = int(cost)
    return out


def supported_legal_moves(data, ident: str) -> List[str]:
    """Learnset moves that are Gen 4 legal and not in unsupported_moves.json (validator rules 2 and 6)."""
    from engine.data import is_move_supported  # imported after load_sim_data put vendor on sys.path
    out = []
    for m in sorted(data.learnsets.get(ident, set())):
        mv = data.moves.get(m)
        if mv is not None and is_move_supported(mv):
            out.append(m)
    return out


# ---------------------------------------------------------------------------
# Counting
# ---------------------------------------------------------------------------
def count_teams_dp(items: Sequence[Tuple[int, int]], team_size: int = TEAM_SIZE, budget: int = BUDGET
                   ) -> Tuple[int, int]:
    """Sum over distinct-species subsets of size team_size with total cost <= budget.

    items: (cost, weight) per species. Returns (number of subsets, sum of product of weights).
    Exact: standard 0/1 knapsack over (members chosen, cost spent), Python ints.
    """
    subsets = [[0] * (budget + 1) for _ in range(team_size + 1)]
    weighted = [[0] * (budget + 1) for _ in range(team_size + 1)]
    subsets[0][0] = 1
    weighted[0][0] = 1
    for cost, w in items:
        if w <= 0 or cost < 0:
            continue
        for k in range(team_size - 1, -1, -1):
            for c in range(budget - cost, -1, -1):
                if subsets[k][c]:
                    subsets[k + 1][c + cost] += subsets[k][c]
                    weighted[k + 1][c + cost] += weighted[k][c] * w
    n_sets = sum(subsets[team_size][c] for c in range(budget + 1))
    n_weighted = sum(weighted[team_size][c] for c in range(budget + 1))
    return n_sets, n_weighted


def count_teams_bruteforce(items: Sequence[Tuple[int, int]], team_size: int = TEAM_SIZE,
                           budget: int = BUDGET) -> Tuple[int, int]:
    """Reference implementation of count_teams_dp for tests on tiny tables."""
    n_sets = 0
    n_weighted = 0
    usable = [(c, w) for c, w in items if w > 0 and c >= 0]  # same exclusion as count_teams_dp
    for combo in combinations(usable, team_size):
        if sum(c for c, _ in combo) <= budget:
            n_sets += 1
            prod = 1
            for _, w in combo:
                prod *= w
            n_weighted += prod
    return n_sets, n_weighted


def ordered_moveset_count(m: int) -> int:
    """m! / (m-4)!: ordered 4-move sets from m legal moves (0 if m < 4)."""
    if m < MOVES_PER_MON:
        return 0
    return math.factorial(m) // math.factorial(m - MOVES_PER_MON)


def unordered_moveset_count(m: int) -> int:
    """C(m, 4): unordered 4-move sets."""
    return math.comb(m, MOVES_PER_MON) if m >= MOVES_PER_MON else 0


def load_candidates(path: Path = CANDIDATES) -> List[dict]:
    with open(path, encoding="utf-8") as f:
        return json.load(f)["candidates"]


# ---------------------------------------------------------------------------
# Team-space section
# ---------------------------------------------------------------------------
def team_space_numbers(data, candidates: Optional[List[dict]] = None) -> dict:
    legal = legal_species(data)
    species_rows = []
    move_counts = []
    items_full: List[Tuple[int, int]] = []
    c4_total = 0
    ordered_total = 0
    for ident, cost in legal.items():
        moves = supported_legal_moves(data, ident)
        m = len(moves)
        move_counts.append(m)
        c4 = unordered_moveset_count(m)
        ordered = ordered_moveset_count(m)
        c4_total += c4
        ordered_total += ordered
        species_rows.append({
            "species": ident,
            "name": data.pokemon[ident].name,
            "cost": cost,
            "legal_moves": m,
            "c4": str(c4),
            "ordered": str(ordered),
        })
        if m >= MOVES_PER_MON:
            items_full.append((cost, ordered))
    n_with_moves = len(items_full)
    n_full_sets, full_weighted = count_teams_dp(items_full)
    full_space = full_weighted * ORDERINGS

    sorted_m = sorted(move_counts)
    median = sorted_m[len(sorted_m) // 2] if len(sorted_m) % 2 else (
        (sorted_m[len(sorted_m) // 2 - 1] + sorted_m[len(sorted_m) // 2]) / 2)

    out = {
        "legal_species": {
            "count": len(legal),
            "with_4_legal_supported_moves": n_with_moves,
            "legal_supported_moves_per_species": {
                "min": min(move_counts), "median": median, "max": max(move_counts),
            },
            "cost_min": min(legal.values()),
            "cost_max": max(legal.values()),
        },
        "moveset_totals": {
            "unordered_C_m_4_sum": big(c4_total),
            "ordered_m_over_m_minus_4_sum": big(ordered_total),
        },
        "six_species_sets_cost_le_40": {
            "count": big(n_full_sets),
        },
        "full_team_space": {
            "orderings_6_factorial": ORDERINGS,
            "sum_of_products_of_ordered_movesets": big(full_weighted),
            "team_space": big(full_space),
        },
        "species": species_rows,
    }

    if candidates is not None:
        items_pruned: List[Tuple[int, int]] = []
        n_sets = 0
        cost_mismatch = 0
        for c in candidates:
            n_sets += len(c["sets"])
            if legal.get(c["species"]) != c["cost"]:
                cost_mismatch += 1
            items_pruned.append((int(c["cost"]), len(c["sets"])))
        pruned_sets, pruned_weighted = count_teams_dp(items_pruned)
        pruned_space = pruned_weighted * ORDERINGS
        out["pruned"] = {
            "source": "data/candidates.json",
            "species": len(candidates),
            "sets": n_sets,
            "cost_mismatch_vs_costs_csv": cost_mismatch,
            "six_species_subsets_cost_le_40": big(pruned_sets),
            "sum_of_products_of_set_counts": big(pruned_weighted),
            "team_space": big(pruned_space),
        }
    return out


def fun_lines(full_space: int, unique_teams: Optional[int]) -> dict:
    """Fraction simulated and brute-force time. Uses Decimal for the large values."""
    getcontext().prec = 60
    out: dict = {}
    if unique_teams:
        x = log10_int(full_space) - log10_int(unique_teams)
        out["fraction_simulated"] = {
            "unique_teams": unique_teams,
            "text": f"1 in 10^{x:.1f}",
            "log10_space_over_unique": round(x, 3),
        }
    rate = Decimal(BATTLES_PER_CORE_S) * CORES
    years = Decimal(full_space) * BATTLES_PER_TEAM / rate / Decimal(str(SECONDS_PER_YEAR))
    ages = years / Decimal(str(UNIVERSE_AGE_YEARS))
    out["brute_force"] = {
        "battles_per_team": BATTLES_PER_TEAM,
        "battles_per_second": int(rate),
        "years": f"{years:.2e}",
        "years_text": sci_decimal(years),
        "multiple_of_universe_age": f"{ages:.2e}",
        "multiple_of_universe_age_text": sci_decimal(ages),
        "universe_age_years": UNIVERSE_AGE_YEARS,
    }
    return out


def sci_decimal(d: Decimal) -> str:
    """Decimal to 'a.bc x 10^k'."""
    s = f"{d:.2e}"
    mant, exp = s.split("e")
    return f"{mant} x 10^{int(exp)}"


# ---------------------------------------------------------------------------
# CHECKED: battle and unique-team summary from results/index.sqlite
# ---------------------------------------------------------------------------
def stage_of(run: str) -> str:
    """Map a run name to its stage key (S1..S6 or other), same rules as the SQL CASE."""
    for key, (_label, globs) in STAGES.items():
        for g in globs:
            if _glob_match(g, run):
                return key
    return "other"


def _glob_match(glob: str, text: str) -> bool:
    import fnmatch
    return fnmatch.fnmatchcase(text, glob)


def stage_label(key: str) -> str:
    return STAGES[key][0]


def stage_sql_case() -> str:
    parts = []
    for key, (_label, globs) in STAGES.items():
        if not globs:
            continue
        cond = " OR ".join(f"run GLOB '{g}'" for g in globs)
        parts.append(f"WHEN {cond} THEN '{key}'")
    return "CASE " + " ".join(parts) + " ELSE 'other' END"


def build_runs_summary(db: Path = DB) -> dict:
    """Three read-only scans over battles: per run, per stage, and overall distinct teams."""
    if not db.exists():
        raise FileNotFoundError(f"missing sqlite index: {db}")
    t0 = time.time()
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.execute("PRAGMA temp_store=FILE")
    con.execute("PRAGMA cache_size=-200000")
    runs = [
        {"run": r[0], "run_class": r[1], "battles": int(r[2]), "unique_teams": int(r[3]),
         "wins": int(r[4] or 0)}
        for r in con.execute(
            "SELECT run, run_class, COUNT(*), COUNT(DISTINCT team_hash), SUM(win) "
            "FROM battles GROUP BY run, run_class ORDER BY run, run_class")
    ]
    stages = {
        r[0]: {"battles": int(r[1]), "unique_teams": int(r[2])}
        for r in con.execute(
            f"SELECT {stage_sql_case()} AS st, COUNT(*), COUNT(DISTINCT team_hash) "
            "FROM battles GROUP BY st")
    }
    total_battles, total_unique = con.execute(
        "SELECT COUNT(*), COUNT(DISTINCT team_hash) FROM battles").fetchone()
    con.close()
    return {
        "db": "results/index.sqlite",
        "built_at": datetime.now().isoformat(timespec="seconds"),
        "scan_seconds": round(time.time() - t0, 1),
        "battles_total": int(total_battles),
        "unique_teams_total": int(total_unique),
        "runs": runs,
        "stages": stages,
    }


def runs_summary(refresh: bool = False, db: Path = DB, cache: Path = RUNS_CACHE) -> dict:
    """Cached build_runs_summary. Re-scans only when refresh is True or no cache exists."""
    if cache.exists() and not refresh:
        with open(cache, encoding="utf-8") as f:
            return json.load(f)
    summary = build_runs_summary(db)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=1)
    os.replace(tmp, cache)
    return summary


def checked_section(summary: dict) -> dict:
    stage_rows = {}
    for key, (label, _globs) in STAGES.items():
        s = summary["stages"].get(key, {"battles": 0, "unique_teams": 0})
        run_rows = [r for r in summary["runs"] if stage_of(r["run"]) == key]
        stage_rows[key] = {
            "label": label,
            "battles": s["battles"],
            "unique_teams": s["unique_teams"],
            "runs": len({r["run"] for r in run_rows}),
        }
    return {
        "source": "results/index.sqlite battles table (GROUP BY run; stages by run prefix)",
        "cache": "checkpoints/stats/runs_summary.json",
        "built_at": summary["built_at"],
        "battles_total": summary["battles_total"],
        "unique_teams_total": summary["unique_teams_total"],
        "runs_total": len({r["run"] for r in summary["runs"]}),
        "stages": stage_rows,
    }


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def build(refresh: bool = False, skip_db: bool = False) -> dict:
    data = load_sim_data()
    cands = load_candidates()
    ts = team_space_numbers(data, cands)
    full_space = int(ts["full_team_space"]["team_space"]["exact"])
    out = {
        "generated_by": "tools/combinatorics.py",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "rules": {
            "team_size": TEAM_SIZE,
            "moves_per_mon": MOVES_PER_MON,
            "budget": BUDGET,
            "legality": "engine/validator.py rules 2-6 on vendor/sim data (costs.csv, learnsets.csv, "
                        "unsupported_moves.json)",
        },
    }
    out.update(ts)
    out["checked"] = None
    unique_total = None
    if not skip_db:
        summary = runs_summary(refresh=refresh)
        out["checked"] = checked_section(summary)
        unique_total = summary["unique_teams_total"]
    out["fun"] = fun_lines(full_space, unique_total)
    return out


def main(argv: Optional[Iterable[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--refresh", action="store_true", help="re-scan results/index.sqlite")
    ap.add_argument("--skip-db", action="store_true", help="skip the CHECKED (sqlite) section")
    ap.add_argument("--out", default=str(OUT))
    args = ap.parse_args(argv)
    res = build(refresh=args.refresh, skip_db=args.skip_db)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1, ensure_ascii=False)
        f.write("\n")
    ls = res["legal_species"]
    print(f"[combinatorics] legal species {ls['count']}, with >=4 moves {ls['with_4_legal_supported_moves']}")
    print(f"[combinatorics] six-species sets (cost<=40): {res['six_species_sets_cost_le_40']['count']['exact']}")
    print(f"[combinatorics] full team space: {res['full_team_space']['team_space']['sci']}")
    if "pruned" in res:
        print(f"[combinatorics] pruned ({res['pruned']['species']} species, {res['pruned']['sets']} sets): "
              f"{res['pruned']['team_space']['sci']}")
    if res["checked"]:
        print(f"[combinatorics] checked battles {res['checked']['battles_total']:,}, "
              f"unique teams {res['checked']['unique_teams_total']:,}")
    print(f"[combinatorics] wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
