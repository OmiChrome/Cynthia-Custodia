"""Warm-start teams for the archive: baselines + CP-SAT coverage solutions over the 1v1 table (fastsim, N=200).

Model: pick moveset x_s (<= 1 per species), exactly 6 species, cost <= 40. Opponent mon m (Tier 1 teams + Giratina) is
"answered" by set s if P_1v1(s beats m) >= thr. Maximize sum_m w_m * min(2, #answers(m)) (+ tiny tie-break on mean P),
with >= 1 answer to Garchomp and to Lucario (mandatory per plan). Variants: Slaking forced / forbidden, two thresholds,
diverse solutions via no-good cuts. Each solution is emitted with several leads (lead matters: fixed Salamence/Gliscor leads).
Usage: python search/warmstart.py --out checkpoints/S2_warmstart.json
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd
from ortools.sat.python import cp_model

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.genome import BUDGET, Pool, from_json, legal, to_json, thash  # noqa: E402

T1 = ("public", "aggressive", "patient")


def load_table(pool: Pool) -> pd.DataFrame:
    d = pd.read_parquet(REPO / "data" / "matchups_1v1.parquet")
    d = d[(d.engine == "fast") & d.opp_variant.isin(T1 + ("policy",))]
    d = d[(d.opp_variant != "policy") | (d.opp_species == "giratina-altered")]
    d = d[d.species.isin(pool.inside)]
    d["key"] = d.opp_variant + ":" + d.opp_species
    return d


def solve(pool: Pool, d: pd.DataFrame, thr: float, slaking: str, n_sol: int, time_s: float = 20.0):
    sets = sorted(d.set_id.unique())
    sp_of = dict(zip(d.set_id, d.species))
    mv_of = dict(zip(d.set_id, d.moves))
    P = d.pivot_table(index="set_id", columns="key", values="p_win").fillna(0.0)
    opps = list(P.columns)
    w = {m: (0.5 if m.endswith("giratina-altered") else 1.0) for m in opps}
    meanp = P[[c for c in opps if not c.startswith("policy")]].mean(axis=1)
    sols = []
    cuts = []
    for _ in range(n_sol):
        mdl = cp_model.CpModel()
        x = {s: mdl.NewBoolVar(s) for s in sets}
        species = sorted({sp_of[s] for s in sets})
        ys = {sp: mdl.NewBoolVar("y_" + sp) for sp in species}
        for sp in species:
            mdl.Add(sum(x[s] for s in sets if sp_of[s] == sp) == ys[sp])
        mdl.Add(sum(ys.values()) == 6)
        mdl.Add(sum(pool.cost[sp] * ys[sp] for sp in species) <= BUDGET)
        if "slaking" in ys:
            if slaking == "force":
                mdl.Add(ys["slaking"] == 1)
            elif slaking == "forbid":
                mdl.Add(ys["slaking"] == 0)
        obj = []
        for m in opps:
            ans = [x[s] for s in sets if P.at[s, m] >= thr]
            z = mdl.NewIntVar(0, 2, "z_" + m)
            mdl.Add(z <= sum(ans)) if ans else mdl.Add(z == 0)
            if m in ("public:garchomp", "public:lucario"):
                mdl.Add(sum(ans) >= 1) if ans else None
            obj.append(int(100 * w[m]) * z)
        obj.append(sum(int(10 * meanp[s]) * x[s] for s in sets))
        for cut in cuts:  # different species set
            mdl.Add(sum(ys[sp] for sp in cut) <= 4)
        mdl.Maximize(sum(obj))
        sv = cp_model.CpSolver()
        sv.parameters.max_time_in_seconds = time_s
        sv.parameters.num_workers = 1
        st = sv.Solve(mdl)
        if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            break
        chosen = [s for s in sets if sv.Value(x[s])]
        cuts.append([sp_of[s] for s in chosen])
        sols.append({"sets": chosen, "obj": sv.ObjectiveValue(), "thr": thr, "slaking": slaking,
                     "team": [(sp_of[s], tuple(mv_of[s].split("/"))) for s in chosen]})
    return sols, P


def lead_orders(sol, P, n_leads: int = 3):
    """Order: lead by fixed-lead matchups (Salamence, Gliscor) + mean vs public; bench by mean Tier-1 P descending."""
    pubc = [c for c in P.columns if c.startswith("public:")]
    t1c = [c for c in P.columns if not c.startswith("policy")]
    slots = list(zip(sol["sets"], sol["team"]))
    sl = {sid: P.at[sid, "aggressive:salamence"] + P.at[sid, "patient:gliscor"] + P.loc[sid, pubc].mean() for sid, _ in slots}
    sb = {sid: P.loc[sid, t1c].mean() for sid, _ in slots}
    out = []
    for lead in sorted(slots, key=lambda z: -sl[z[0]])[:n_leads]:
        bench = sorted([z for z in slots if z[0] != lead[0]], key=lambda z: -sb[z[0]])
        out.append(tuple([lead[1]] + [z[1] for z in bench]))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "checkpoints" / "S2_warmstart.json"))
    ap.add_argument("--n-sol", type=int, default=6)
    a = ap.parse_args()
    pool = Pool()
    d = load_table(pool)
    teams = []
    for name in ("meomeow", "datasage"):
        teams.append({"src": f"baseline:{name}", "team": to_json(from_json(json.load(open(REPO / "baselines" / f"{name}.json"))))})
    for thr in (0.75, 0.6):
        for sl in ("force", "forbid"):
            sols, P = solve(pool, d, thr, sl, a.n_sol)
            for k, s in enumerate(sols):
                for j, t in enumerate(lead_orders(s, P)):
                    if legal(pool, t):
                        teams.append({"src": f"cpsat:thr{thr}:{sl}:{k}:lead{j}", "obj": s["obj"], "team": to_json(t)})
    seen, out = set(), []
    for t in teams:
        h = thash(from_json(t["team"]))
        if h not in seen:
            seen.add(h)
            t["hash"] = h
            out.append(t)
    json.dump(out, open(a.out, "w"), indent=1)
    print(f"{len(out)} warm-start teams -> {a.out}")
    for t in out[:8]:
        print(t["src"], [p["species"] for p in t["team"]])


if __name__ == "__main__":
    main()
