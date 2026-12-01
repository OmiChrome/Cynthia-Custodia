#!/usr/bin/env python3
"""Lead analysis, Ice-ablation and +2 priority teams (S2 mechanics tasks 5 and 6).

Lead (task 5): ten best distinct species by 1v1 score (data/matchups_1v1.parquet, fastsim N=200):
  score = mean(P(win) vs Salamence [aggressive lead], P(win) vs Gliscor [patient lead],
                mean P(win) vs the six public leads). Best set per species. Each lead replaces
  SLOT 0 of DataSage and of MEOMEOW (the other five members and their order stay). Illegal teams are
  skipped and reported.
Ice-ablation (task 5 hypothesis): MEOMEOW with Weavile's Ice Punch (slot 0) replaced by Aerial Ace.
Priority (task 6): DataSage with Makuhita:safe (Feint +2, Bullet Punch +1) in slot 4 (for Swinub) or
  slot 1 (for Weavile). Control: the same set with Feint replaced by Cross Chop (no +2 move; Bullet
  Punch kept, so only the +2 move changes).

    python3 tools/mech_lead.py build      # writes checkpoints/mech/lead/*.json, prints eval args
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import pandas as pd  # noqa: E402
import pilot_model as pm  # noqa: E402
from engine.validator import validate_team  # noqa: E402

OUT = REPO / "checkpoints" / "mech" / "lead"


def lead_ranking():
    d = pd.read_parquet(REPO / "data" / "matchups_1v1.parquet")
    d = d[(d.engine == "fast") & (~d.set_id.str.endswith("pruned_best"))]
    sal = d[(d.opp_variant == "aggressive") & (d.opp_species == "salamence")].set_index("set_id").p_win
    gli = d[(d.opp_variant == "patient") & (d.opp_species == "gliscor")].set_index("set_id").p_win
    pub = d[d.opp_variant == "public"].groupby("set_id").p_win.agg(["mean", "count"])
    df = pd.concat([sal.rename("sal"), gli.rename("gli"), pub["mean"].rename("pub"), pub["count"].rename("npub")], axis=1).dropna()
    df = df[df.npub >= 6]
    df["score"] = (df.sal + df.gli + df.pub) / 3
    df["species"] = [i.split(":")[0] for i in df.index]
    df["moves"] = None
    c = json.load(open(REPO / "data" / "candidates.json"))["candidates"]
    moves = {}
    for x in c:
        for s in x["sets"]:
            moves[f"{x['species']}:{s['name'].split(':')[-1]}"] = s["moves"]
    df["moves"] = [moves.get(i) for i in df.index]
    best = df.sort_values("score", ascending=False).drop_duplicates("species")
    return best


def write(name, team):
    ok, errs = validate_team(team, data=pm.data())
    if not ok:
        return None, errs
    OUT.mkdir(parents=True, exist_ok=True)
    f = OUT / f"{name}.json"
    json.dump({"team_name": name, "pokemon": team}, open(f, "w"), indent=1)
    return str(f.relative_to(REPO)), None


def build():
    ds = json.load(open(REPO / "baselines" / "datasage.json"))["pokemon"]
    meo = json.load(open(REPO / "baselines" / "meomeow.json"))["pokemon"]
    files, skipped = [], []
    for name, base in [("ds", ds), ("meo", meo)]:
        f, e = write(f"{name}_base", base)
        files.append(f)
    best = lead_ranking()
    leads = []
    for sid, row in best.iterrows():
        if len(leads) >= 10:
            break
        sp, mv = row["species"], row["moves"]
        if not mv or sp == "slaking":  # slaking is DataSage's own lead
            continue
        got = []
        for name, base in [("ds", ds), ("meo", meo)]:
            team = [{"species": sp, "moves": list(mv)}] + [dict(p) for p in base[1:]]
            if len({p["species"] for p in team}) < 6:
                skipped.append((f"{name}_lead_{sp}", "duplicate species")); continue
            f, e = write(f"{name}_lead_{sp}", team)
            if f is None:
                skipped.append((f"{name}_lead_{sp}", e)); continue
            got.append(f)
        if len(got) == 2:  # keep a lead only if it is legal for both teams
            files += got
            leads.append({"set_id": sid, "score": round(float(row["score"]), 3), "sal": round(float(row["sal"]), 3), "gli": round(float(row["gli"]), 3), "pub": round(float(row["pub"]), 3)})
    # Ice ablation: Weavile (slot 0 of MEOMEOW) Ice Punch -> Aerial Ace
    abl = [dict(p) for p in meo]
    abl[0] = {"species": "weavile", "moves": ["aerial-ace", "night-slash", "brick-break", "x-scissor"]}
    f, e = write("meo_noice", abl)
    files.append(f) if f else skipped.append(("meo_noice", e))
    # Priority: DataSage with Makuhita:safe in slot 5 (replacing Ralts) or slot 1 (replacing Weavile)
    mk_plus = ["feint", "bullet-punch", "seismic-toss", "brick-break"]
    mk_ctrl = ["cross-chop", "bullet-punch", "seismic-toss", "brick-break"]
    for slot in (4, 1):
        for tag, mv in [("plus2", mk_plus), ("ctrl", mk_ctrl)]:
            team = [dict(p) for p in ds]
            team[slot] = {"species": "makuhita", "moves": list(mv)}
            f, e = write(f"ds_mak{slot}_{tag}", team)
            files.append(f) if f else skipped.append((f"ds_mak{slot}_{tag}", e))
    print("leads:", json.dumps(leads, indent=0))
    print("skipped:", skipped)
    files = [f for f in files if f]
    print("TEAMS " + " ".join(f"--team {f}" for f in files))
    return files


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "build":
        build()
    else:
        print(__doc__)
