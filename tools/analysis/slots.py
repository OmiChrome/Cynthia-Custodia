#!/usr/bin/env python3
"""Per-slot contribution (Stage 7, analyst).

1. Leave-one-out swap tests. For each slot i, the mon in slot i is replaced by a neutral 1-point
   filler with the same role, and every other slot keeps its species, moves and order. The
   swapped team is evaluated on the same seeds as the base team (CRN), so the comparison is paired.

   Operational definitions (first pass; change them in one place if the orchestrator wants others):
   * role of a mon = the majority damage class (physical / special) of its four moves, from
     vendor data; a tie goes to physical.
   * neutral filler = the first candidate in data/candidates.json (sorted by species name) with
     cost 1 whose kept move set has the same role, is not already on the team, and is legal.
     Its move set is used in its pilot order. "Neutral" here means cheap and not chosen for any
     property; it is not an optimum, and the swap effect is the effect of removing that slot's
     contribution and replacing it with a cost-1 mon.
   * the swapped team keeps the lead rule: slot 0 stays slot 0 when it is not the one swapped.
2. Per-slot telemetry from the base team's summary rows: KOs, damage dealt, turns active, the share
   of battles in which that slot's mon fainted first, and the share of its faints caused by each killer.
3. SHAP on the orchestrator's surrogate (search/surrogate.py): stub only (shap_contributions).

Paired statistics per (slot, variant): b = base wins only, c = swapped wins only,
z = (c - b) / sqrt(b + c) (McNemar form; positive z = the swapped team wins more). The reported
delta is the swapped minus base win rate in percentage points, with the paired-difference 95% CI.

CLI:
  python tools/analysis/slots.py --team X.json --name NAME [--seeds 100000:101000] [--workers 4] [--no-run]
Output: checkpoints/analysis/NAME/slots.json, slots.md; battles of each swap in results/runs/S2_analysis_NAME_slot<i>.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.analysis import telem  # noqa: E402
from tools.analysis.common import TIER1, mcnemar_z, md_table, out_dir, write_json  # noqa: E402


def move_category(move_id: str) -> str:
    from fastsim.data import get_data
    m = get_data().moves[move_id.lower()]
    return "special" if str(m.category).lower() == "special" else "physical"


def role_of(moves: Sequence[str]) -> str:
    cats = collections.Counter(move_category(m) for m in moves if m)
    return "special" if cats["special"] > cats["physical"] else "physical"


def pick_filler(role: str, team_species: Sequence[str]) -> Optional[Dict[str, Any]]:
    """First cost-1 kept candidate (sorted by species) with a set of the same role, not on the team.
    team_species must include the mon being replaced (a filler equal to it would be a no-op).
    If no same-role filler exists, falls back to any cost-1 set (role_match = False)."""
    cand = json.loads((REPO / "data" / "candidates.json").read_text(encoding="utf-8"))["candidates"]
    cheap = [c for c in sorted(cand, key=lambda c: c["species"]) if c["cost"] == 1 and c["species"] not in team_species]
    for c in cheap:
        for s in c.get("sets", []):
            moves = list(s["moves"])
            if len(moves) == 4 and role_of(moves) == role:
                return {"species": c["species"], "moves": moves, "set_name": s.get("name"), "role_match": True}
    for c in cheap:
        for s in c.get("sets", []):
            moves = list(s["moves"])
            if len(moves) == 4:
                return {"species": c["species"], "moves": moves, "set_name": s.get("name"), "role_match": False}
    return None


def swapped_team(team: List[Dict[str, Any]], slot: int, filler: Dict[str, Any]) -> List[Dict[str, Any]]:
    out = [dict(p, moves=list(p["moves"])) for p in team]
    out[slot] = {"species": filler["species"], "moves": list(filler["moves"])}
    return out


def _legal(team):
    from fastsim.data import get_data
    from fastsim.validator import validate_team
    ok, errors = validate_team(team, data=get_data())
    return ok, list(errors)


def swap_results(team, name: str, slot: int, filler, variants: Sequence[str], seeds: Sequence[int], workers: int):
    """Evaluate the swapped team (battles only, no telemetry) on the same seeds as the base."""
    from tools import simapi
    alt = swapped_team(team, slot, filler)
    run = f"S2_analysis_{name}_slot{slot}"
    tasks = [(alt, v, s) for v in variants for s in seeds]
    with simapi.Evaluator(workers=workers, run=run, telemetry=False) as ev:
        rows = ev.evaluate(tasks)
    return alt, rows


def paired(base_wins: Dict[Tuple[str, int], int], alt_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Per-variant paired stats. base_wins: (variant, seed) -> win; alt_rows: evaluator rows."""
    by_v: Dict[str, Dict[str, Any]] = {}
    for r in alt_rows:
        v = r["variant"]
        d = by_v.setdefault(v, {"b": 0, "c": 0, "same": 0, "diffs": [], "alt_k": 0, "base_k": 0, "n": 0})
        bw = base_wins[(v, int(r["seed"]))]
        aw = int(r["win"])
        d["n"] += 1
        d["alt_k"] += aw
        d["base_k"] += bw
        if bw == 1 and aw == 0:
            d["b"] += 1
        elif bw == 0 and aw == 1:
            d["c"] += 1
        else:
            d["same"] += 1
        d["diffs"].append(aw - bw)
    out = {}
    for v, d in by_v.items():
        diffs = d["diffs"]
        n = len(diffs)
        m = sum(diffs) / n
        var = sum((x - m) ** 2 for x in diffs) / (n - 1) if n > 1 else 0.0
        se = math.sqrt(var / n) if n > 1 else 0.0
        out[v] = {"n": n, "base_win": d["base_k"] / n, "alt_win": d["alt_k"] / n,
                  "delta_pp": 100 * m, "delta_ci_pp": [100 * (m - 1.96 * se), 100 * (m + 1.96 * se)],
                  "b_base_only": d["b"], "c_alt_only": d["c"], "z_alt_minus_base": mcnemar_z(d["b"], d["c"])}
    return out


def slot_telemetry(df) -> Dict[int, Dict[str, Any]]:
    """Per slot of the base team: KOs, damage dealt, turns active, faint-first share, killers of that slot."""
    n = len(df)
    stats: Dict[int, Dict[str, Any]] = {}
    for _, r in df.iterrows():
        mons = r["mons_a"]
        fainted = [(m["faint_turn"], i) for i, m in enumerate(mons) if m.get("faint_turn") is not None]
        first_slot = min(fainted)[1] if fainted else None
        for i, m in enumerate(mons):
            s = stats.setdefault(i, {"species": m["species"], "kos": 0, "dmg": 0, "turns_active": 0,
                                     "faint_first": 0, "fainted": 0, "killers": collections.Counter(), "n": 0})
            s["n"] += 1
            s["kos"] += m["kos"]
            s["dmg"] += m["dmg_dealt"]
            s["turns_active"] += m["turns_active"]
            if first_slot == i:
                s["faint_first"] += 1
            if m.get("faint_turn") is not None:
                s["fainted"] += 1
                s["killers"][f'{m.get("killer_species")} {m.get("killer_move")}'] += 1
    out = {}
    for i, s in stats.items():
        out[i] = {"species": s["species"], "kos_per_battle": round(s["kos"] / n, 3),
                  "dmg_per_battle": round(s["dmg"] / n, 1), "turns_active_per_battle": round(s["turns_active"] / n, 2),
                  "first_faint_share": round(s["faint_first"] / n, 3), "faint_share": round(s["fainted"] / n, 3),
                  "top_killers": s["killers"].most_common(3)}
    return out


def shap_contributions(model, X):
    """Stage 7 SHAP on the surrogate (search/surrogate.py, Stage 4). Not implemented yet: the
    surrogate does not exist until Stage 4 has produced about 2,000 evaluated teams."""
    raise NotImplementedError("SHAP needs the Stage-4 surrogate (search/surrogate.py); add it after Stage 4.")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--team", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--variants", default="tier1")
    ap.add_argument("--seeds", default="100000:101000")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-run", action="store_true")
    a = ap.parse_args()
    from tools.common import canonical_team
    name = a.name or Path(a.team).stem
    variants = list(TIER1) if a.variants == "tier1" else a.variants.split(",")
    lo, hi = (int(x) for x in a.seeds.split(":"))
    seeds = list(range(lo, hi))
    team = canonical_team(a.team)
    if not a.no_run:
        print("[slots] base:", json.dumps(telem.ensure(team, name, variants, seeds, a.workers), default=str)[:300], flush=True)
    base = telem.load(name, team, variants, seeds)
    base_wins = {(r["variant"], int(r["seed"])): int(r["win"]) for _, r in base.iterrows()}
    tel = slot_telemetry(base)
    result = {"name": name, "seeds": [lo, hi], "variants": variants, "base": {}, "slots": {}}
    for v in variants:
        g = base[base["variant"] == v]
        result["base"][v] = {"n": len(g), "wins": int(g["win"].sum())}
    for slot in range(len(team)):
        role = role_of(team[slot]["moves"])
        filler = pick_filler(role, [p["species"] for p in team])
        if filler is None:
            result["slots"][slot] = {"error": "no filler"}
            continue
        alt = swapped_team(team, slot, filler)
        ok, errs = _legal(alt)
        if not ok:
            result["slots"][slot] = {"error": f"illegal swap: {errs}"}
            continue
        if not a.no_run:
            _, rows = swap_results(team, name, slot, filler, variants, seeds, a.workers)
        else:
            from tools.resultsdb import ResultsDB
            from tools.common import team_hash
            db = ResultsDB()
            rows = []
            for v in variants:
                from tools.simapi import _norm_variant
                lab = _norm_variant(v)[0]
                got = db.get_rows(team_hash(alt), lab, seeds, "search")
                rows += list(got.values())
            db.close()
        p = paired(base_wins, rows)
        result["slots"][slot] = {"replaced": team[slot]["species"], "role": role,
                                 "filler": filler["species"], "filler_set": filler["moves"],
                                 "filler_set_name": filler["set_name"], "filler_role_match": filler["role_match"], "paired": p,
                                 "telemetry": tel.get(slot)}
    write_json(out_dir(name) / "slots.json", result)
    lines = [f"### Per-slot swap tests: {name} (seeds {lo}:{hi}, paired on shared seeds)", ""]
    header = ["slot", "replaced", "role", "filler", "public delta pp", "aggressive delta pp", "patient delta pp",
              "mean delta pp", "z (public)", "z (aggr.)", "z (patient)"]
    rows_md = []
    for slot in sorted(result["slots"]):
        s = result["slots"][slot]
        if "paired" not in s:
            rows_md.append([slot, s.get("error", "?")] + [""] * (len(header) - 2))
            continue
        d = [s["paired"].get(v, {}).get("delta_pp", float("nan")) for v in variants]
        z = [s["paired"].get(v, {}).get("z_alt_minus_base", float("nan")) for v in variants]
        mean_d = sum(d) / len(d)
        rows_md.append([slot, s["replaced"], s["role"], s["filler"]] + [f"{x:+.1f}" for x in d] + [f"{mean_d:+.1f}"]
                       + [f"{x:+.1f}" for x in z])
    lines += [md_table(header, rows_md), ""]
    lines += ["Positive delta = the swapped team (1-point filler in that slot) wins MORE, i.e. the mon was hurting us.", ""]
    lines += ["**Per-slot telemetry of the base team (per battle, all Tier 1 battles)**", ""]
    t_rows = []
    for slot in sorted(tel):
        s = tel[slot]
        t_rows.append([slot, s["species"], s["kos_per_battle"], s["dmg_per_battle"], s["turns_active_per_battle"],
                       s["first_faint_share"], s["faint_share"],
                       "; ".join(f"{k} ({v})" for k, v in s["top_killers"])])
    lines += [md_table(["slot", "species", "KOs/battle", "dmg/battle", "turns active/battle", "faints first",
                        "fainted", "top killers (count)"], t_rows), ""]
    md = "\n".join(lines)
    (out_dir(name) / "slots.md").write_text(md, encoding="utf-8")
    print(md)


if __name__ == "__main__":
    main()
