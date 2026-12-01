"""Agent C: 1v1 matchup table (candidate moveset x official-variant opponent mon) -> data/matchups_1v1.parquet.

Each cell = one candidate set (data/candidates.json) vs one Pokemon of one official variant's team,
played N times with tools/onevone.run_1v1 (real pilot vs real CynthiaBot with that variant's params)
on the SAME seed list for every cell (common random numbers): seeds seed_start .. seed_start+N-1.

Resumable + shardable:
  python tools/matchups.py run --variants public,aggressive,patient,policy --n 40 --shard 0/1 --workers 1
  python tools/matchups.py build      # merge all shard files -> data/matchups_1v1.parquet (+ .csv.gz)
Per-cell aggregates are appended to checkpoints/C_1v1/<tag>_s<i>of<k>.jsonl (flushed every cell, so a
killed job resumes by skipping cells already present in ANY file under checkpoints/C_1v1/). They are
not written to results/ because results/*.jsonl is reserved for per-battle team rows
(tools/common.done_keys reads every row there and needs team_hash).
For policy, only Giratina-Altered is used (her other 5 mons are the public team with public params;
Battle(variant="policy") keeps boss mode on ~30% of seeds).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

CK = REPO / "checkpoints" / "C_1v1"
# Live output of a running job goes to its own file under checkpoints/C_1v1_live/ and is appended to CK
# (then deleted) when the run ends. If a concurrent `git pull --autostash` ever drops appended lines
# (seen once: 15 lines), re-running the same command recomputes exactly the missing cells.
LIVE = REPO / "checkpoints" / "C_1v1_live"
CAND = REPO / "data" / "candidates.json"
OUT = REPO / "data" / "matchups_1v1.parquet"
SEED_START = 300000  # inside the search-seed range 0..999,999, shared by every cell (CRN)


def load_sets(path: Path = CAND, source: str = "kept", top_per_cost: int = 2) -> List[Dict]:
    """source="kept": every set of every kept candidate. source="pruned": the best set of the top
    `top_per_cost` pruned species per cost (by duel score), to validate the pruning."""
    with open(path) as f:
        d = json.load(f)
    out = []
    if source == "pruned":
        by_cost: Dict[int, List[Dict]] = {}
        for e in d["pruned"]:
            by_cost.setdefault(e["cost"], []).append(e)
        for c in sorted(by_cost):
            for e in sorted(by_cost[c], key=lambda e: -e["best_score"])[:top_per_cost]:
                out.append({"set_id": f"{e['species']}:pruned_best", "species": e["species"], "cost": c,
                            "moves": e["best_set"]})
        return out
    for e in d["candidates"]:
        for s in e["sets"]:
            out.append({"set_id": s["name"], "species": e["species"], "cost": e["cost"], "moves": s["moves"]})
    return out


def load_opps(variants: List[str]) -> List[Dict]:
    from tools.onevone import get_bot
    out = []
    for v in variants:
        bot = get_bot(v)
        for p in bot.team:
            if v == "policy" and p["species"] != "giratina-altered":
                continue
            out.append({"variant": v, "species": p["species"], "moves": list(p["moves"])})
    return out


def cell_key(s: Dict, o: Dict, n: int, seed_start: int, engine: str) -> str:
    return f"{s['set_id']}|{'/'.join(s['moves'])}|{o['variant']}|{o['species']}|{n}|{seed_start}|{engine}"


def done_cells() -> set:
    keys = set()
    for fp in glob.glob(str(CK / "*.jsonl")) + glob.glob(str(LIVE / "*.jsonl")):
        with open(fp) as f:
            for line in f:
                try:
                    keys.add(json.loads(line)["key"])
                except (json.JSONDecodeError, KeyError):
                    pass  # torn last line
    return keys


def run_cell(args: Tuple[Dict, Dict, int, int, str]) -> Dict:
    from tools.onevone import run_1v1
    s, o, n, seed_start, engine = args
    t0 = time.time()
    wins = turns = 0
    hp_a = hp_b = hp_a_win = 0.0
    mv = Counter()
    speed = None
    timeouts = struggles = 0
    for j in range(n):
        r = run_1v1({"species": s["species"], "moves": s["moves"]}, {"species": o["species"], "moves": o["moves"]},
                    seed_start + j, o["variant"], engine)
        wins += r["win"]
        turns += r["turns"]
        hp_a += r["hp_a"]
        hp_b += r["hp_b"]
        hp_a_win += r["hp_a"] if r["win"] else 0.0
        mv.update(r["moves_a"])
        speed = r["speed"]
        timeouts += r["end_reason"] == "turn_limit_reached"
        struggles += r["struggle_a"] > 0
    return {"key": cell_key(s, o, n, seed_start, engine), "set_id": s["set_id"], "species": s["species"],
            "cost": s["cost"], "moves": s["moves"], "opp_variant": o["variant"], "opp_species": o["species"],
            "n": n, "seed_start": seed_start, "engine": engine, "wins": wins, "p_win": wins / n,
            "hp_ours": hp_a / n, "hp_theirs": hp_b / n, "hp_ours_in_wins": hp_a_win / max(1, wins),
            "mean_turns": turns / n, "speed": speed, "timeouts": timeouts, "struggle_battles": struggles,
            "pilot_moves": dict(mv), "secs": round(time.time() - t0, 3)}


def cmd_run(a):
    from tools.onevone import load_engine
    load_engine(a.engine)
    variants = a.variants.split(",")
    sets = load_sets(source=a.source, top_per_cost=a.top_per_cost)
    if a.species:
        keep = set(a.species.split(","))
        sets = [s for s in sets if s["species"] in keep]
    opps = load_opps(variants)
    cells = [(s, o) for s in sets for o in opps]
    i, k = map(int, a.shard.split("/"))
    cells = [c for idx, c in enumerate(cells) if idx % k == i]
    done = done_cells()
    todo = [(s, o, a.n, a.seed_start, a.engine) for s, o in cells if cell_key(s, o, a.n, a.seed_start, a.engine) not in done]
    print(f"sets={len(sets)} opps={len(opps)} shard {i}/{k}: {len(cells)} cells, {len(todo)} to do, N={a.n}", flush=True)
    if a.dry:
        return
    CK.mkdir(parents=True, exist_ok=True)
    LIVE.mkdir(parents=True, exist_ok=True)
    out = LIVE / f"{a.tag}_s{i}of{k}.jsonl"
    t0 = time.time()
    last = t0

    def emit(row, c):
        nonlocal last
        with open(out, "a") as f:
            f.write(json.dumps(row, separators=(",", ":")) + "\n")
        if time.time() - last > 60:
            el = time.time() - t0
            print(f"  {c}/{len(todo)} cells, {el:.0f}s, eta {el / c * (len(todo) - c):.0f}s", flush=True)
            last = time.time()

    if a.workers <= 1:
        for c, t in enumerate(todo, 1):
            emit(run_cell(t), c)
    else:
        from multiprocessing import Pool
        with Pool(a.workers) as pool:
            for c, row in enumerate(pool.imap_unordered(run_cell, todo, chunksize=4), 1):
                emit(row, c)
    if out.is_file():
        good = []
        with open(out) as f:
            for line in f:
                try:
                    json.loads(line)
                    good.append(line if line.endswith("\n") else line + "\n")
                except json.JSONDecodeError:
                    pass
        with open(CK / out.name, "a") as f:
            f.writelines(good)
        out.unlink()
    print(f"done {len(todo)} cells in {time.time() - t0:.0f}s", flush=True)


def load_table():
    import pandas as pd
    rows = {}
    for fp in sorted(glob.glob(str(CK / "*.jsonl")) + glob.glob(str(LIVE / "*.jsonl"))):
        with open(fp) as f:
            for line in f:
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                rows[r["key"]] = r
    df = pd.DataFrame(list(rows.values()))
    if len(df):
        df["moves"] = df["moves"].map(lambda m: "/".join(m))
        df["pilot_moves"] = df["pilot_moves"].map(lambda d: json.dumps(d, sort_keys=True))
    return df


def cmd_build(a):
    df = load_table()
    if not len(df):
        print("no cells yet")
        return
    df = df.drop(columns=["key"]).sort_values(["species", "set_id", "opp_variant", "opp_species"])
    try:
        df.to_parquet(OUT, index=False, compression="zstd")
        print(f"wrote {OUT} ({len(df)} cells)")
    except Exception as e:  # pyarrow missing
        print(f"parquet failed ({e}); writing csv.gz only")
    df.to_csv(OUT.with_suffix(".csv.gz"), index=False, compression="gzip")
    print(f"wrote {OUT.with_suffix('.csv.gz')}")


MARK = "<!-- 1v1-summary (generated by tools/matchups.py report; everything below is overwritten) -->"


def cmd_report(a):
    """Summary tables -> reports/candidates.md (below MARK)."""
    import numpy as np
    import pandas as pd
    df = load_table()
    df = df[df["engine"] == a.engine]
    with open(CAND) as f:
        cj = json.load(f)
    pool = [(o["variant"], o["species"]) for o in cj["meta"]["pool"]]
    duel = {}
    for e in cj["candidates"]:
        for st in e["sets"]:
            for (v, sp), x in zip(pool, st["duel_vec"]):
                duel[(st["name"], v, sp)] = x
    # pool over seed blocks (same set/opp, different seed_start) weighted by n
    g = df.groupby(["set_id", "species", "cost", "moves", "opp_variant", "opp_species"])
    agg = g.apply(lambda x: pd.Series({"n": x["n"].sum(), "p_win": (x["p_win"] * x["n"]).sum() / x["n"].sum(),
                                       "hp_ours": (x["hp_ours"] * x["n"]).sum() / x["n"].sum(),
                                       "speed": x["speed"].iloc[0]}), include_groups=False).reset_index()
    L = [MARK, "", f"Engine: `{a.engine}`. Cells: {len(agg)}; battles: {int(agg['n'].sum())}; "
         f"N per cell: {sorted(agg['n'].unique().tolist())}; seeds {SEED_START}.. (CRN, same list for every cell).", ""]
    kept = agg[~agg["set_id"].str.endswith(":pruned_best")]
    t1 = kept[kept["opp_variant"].isin(["public", "aggressive", "patient"])]
    tm = t1.groupby(["set_id", "species", "cost", "moves", "opp_variant"])["p_win"].mean().unstack("opp_variant")
    hm = t1.groupby(["set_id", "species", "cost", "moves", "opp_variant"])["hp_ours"].mean().unstack("opp_variant")
    tm["tier1"] = tm[["public", "aggressive", "patient"]].mean(axis=1)
    gir = kept[kept["opp_species"] == "giratina-altered"].set_index("set_id")["p_win"]
    tm = tm.reset_index()
    tm["giratina"] = tm["set_id"].map(gir)
    for v in ("public", "aggressive", "patient", "tier1"):
        L += [f"### Top 15 species vs {v} ({'mean of the 3 Tier-1 team means' if v == 'tier1' else 'mean P(win) over its 6 mons'}), best set per species", "",
              "| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |", "|---|---|---|---|---|---|---|---|---|"]
        best = tm.sort_values(v, ascending=False).drop_duplicates("species").head(15)
        for i, r in enumerate(best.itertuples(), 1):
            hl = hm.loc[(r.set_id, r.species, r.cost, r.moves)][v] if v != "tier1" else float(hm.loc[(r.set_id, r.species, r.cost, r.moves)].mean())
            L.append(f"| {i} | {r.species} | {r.cost} | {r.moves.replace('/', ', ')} | {getattr(r, v):.2f} | {r.public:.2f} | {r.aggressive:.2f} | {r.patient:.2f} | {hl:.2f} |")
        L.append("")
    L += ["### Threat -> top 5 answers by cost", "",
          "Per opponent mon: species (best set) with P(win) >= 0.75, cheapest first (ties: higher P(win)); "
          "if fewer than 5 qualify, filled with the highest P(win). Format `species(cost) P(win)`.", "",
          "| opponent | answers |", "|---|---|"]
    for (v, sp) in pool:
        c = kept[(kept["opp_variant"] == v) & (kept["opp_species"] == sp)].sort_values("p_win", ascending=False).drop_duplicates("species")
        good = c[c["p_win"] >= 0.75].sort_values(["cost", "p_win"], ascending=[True, False])
        pick = pd.concat([good.head(5), c[~c["species"].isin(good["species"])].head(max(0, 5 - len(good.head(5))))])
        L.append(f"| {v}/{sp} | " + ", ".join(f"{r.species}({r.cost}) {r.p_win:.2f}" for r in pick.itertuples()) + " |")
    L.append("")
    # hardest opponents
    hard = kept.groupby(["opp_variant", "opp_species"])["p_win"].agg(["mean", "max", lambda x: int((x >= 0.75).sum())])
    hard.columns = ["mean_pwin_all_sets", "best_pwin", "n_sets_pwin>=0.75"]
    L += ["### Opponent difficulty (over all kept sets)", "", "| opponent | mean P(win) over all sets | best P(win) | sets with P(win) >= 0.75 |", "|---|---|---|---|"]
    for (v, sp), r in hard.sort_values("mean_pwin_all_sets").iterrows():
        L.append(f"| {v}/{sp} | {r.iloc[0]:.3f} | {r.iloc[1]:.3f} | {int(r.iloc[2])} |")
    L.append("")
    # heuristic validation
    kk = kept.copy()
    kk["duel"] = [duel.get((r.set_id, r.opp_variant, r.opp_species), np.nan) for r in kk.itertuples()]
    kk = kk.dropna(subset=["duel"])
    if len(kk):
        sp_c = kk[["duel", "p_win"]].rank().corr().iloc[0, 1]
        acc = ((kk["duel"] > 0.5) == (kk["p_win"] > 0.5)).mean()
        L += ["### Check of the pruning heuristic (deterministic expected duel) against the real 1v1", "",
              f"Spearman(duel score, P(win)) over {len(kk)} cells = {sp_c:.3f}; win/loss call agreement = {acc:.3f}.", ""]
    pr = agg[agg["set_id"].str.endswith(":pruned_best") & agg["opp_variant"].isin(["public", "aggressive", "patient"])]
    if len(pr):
        kept_species = set(tm["species"])
        pm = pr.groupby(["species", "cost", "opp_variant"])["p_win"].mean().unstack().reset_index()
        pm["tier1"] = pm[["public", "aggressive", "patient"]].mean(axis=1)
        pm["rescued"] = pm["species"].isin(kept_species)
        best_kept = tm.sort_values("tier1", ascending=False).drop_duplicates("species")

        def kb(c):
            k = best_kept[best_kept["cost"] <= c]
            return (k["species"].iloc[0], float(k["tier1"].iloc[0])) if len(k) else ("-", float("nan"))
        n_beat = sum(1 for r in pm.itertuples() if not r.rescued and r.tier1 > kb(r.cost)[1] + 0.02)
        L += ["### Pruning validation (real 1v1 of the best set of EVERY pruned species)", "",
              f"{len(pm)} pruned species re-run (best duel set, N=200 per cell, Tier-1 mons). Rescued back into the "
              f"candidate list (rule in `tools/candidates.py:RESCUED`): {', '.join(sorted(pm[pm.rescued]['species']))}. "
              f"Still-pruned species whose Tier-1 1v1 mean beats the best kept species at <= their cost by > 0.02: {n_beat}.", "",
              "Top 20 pruned species by Tier-1 1v1 mean:", "",
              "| species | cost | Tier-1 | public | aggr | patient | best kept at <= cost (Tier-1) | status |", "|---|---|---|---|---|---|---|---|"]
        for r in pm.sort_values("tier1", ascending=False).head(20).itertuples():
            ks, kv = kb(r.cost)
            L.append(f"| {r.species} | {r.cost} | {r.tier1:.3f} | {r.public:.3f} | {r.aggressive:.3f} | {r.patient:.3f} | "
                     f"{ks} {kv:.3f} | {'rescued' if r.rescued else 'pruned'} |")
        L.append("")
    t2 = df[df["opp_variant"].isin(["offensive", "defensive", "speed", "status"])]
    if len(t2):
        base = df[df["opp_variant"] == "public"].set_index(["set_id", "opp_species", "n", "seed_start"])
        same = tot = 0
        maxd = 0.0
        for r in t2.itertuples():
            k = (r.set_id, r.opp_species, r.n, r.seed_start)
            if k in base.index:
                b = base.loc[k]
                tot += 1
                same += int(b["wins"] == r.wins and abs(b["mean_turns"] - r.mean_turns) < 1e-9)
                maxd = max(maxd, abs(b["p_win"] - r.p_win))
        L += ["### Tier-2 variants (same team as public, different AI params) in 1v1", "",
              f"{same}/{tot} cells are identical to the public cell (same wins and turns on the same seeds); "
              f"max |P(win) difference| = {maxd:.3f}.", ""]
    # per-set full summary file
    tm.round(3).to_csv(REPO / "data" / "matchups_1v1_setsummary.csv", index=False)
    rep = REPO / "reports" / "candidates.md"
    head = rep.read_text().split(MARK)[0] if rep.is_file() else "# Candidates & 1v1 matchups (Agent C)\n\n"
    rep.write_text(head + "\n".join(L) + "\n")
    print(f"wrote {rep} and data/matchups_1v1_setsummary.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--variants", default="public,aggressive,patient,policy")
    r.add_argument("--n", type=int, default=40)
    r.add_argument("--seed-start", type=int, default=SEED_START)
    r.add_argument("--shard", default="0/1")
    r.add_argument("--workers", type=int, default=1)
    r.add_argument("--engine", default="vendor", choices=["vendor", "fast"])
    r.add_argument("--species", default="", help="comma list to restrict (testing)")
    r.add_argument("--tag", default="t1")
    r.add_argument("--source", default="kept", choices=["kept", "pruned"])
    r.add_argument("--top-per-cost", type=int, default=2)
    r.add_argument("--dry", action="store_true")
    r.set_defaults(func=cmd_run)
    b = sub.add_parser("build")
    b.set_defaults(func=cmd_build)
    rp = sub.add_parser("report")
    rp.add_argument("--engine", default="fast")
    rp.set_defaults(func=cmd_report)
    a = ap.parse_args()
    a.func(a)
