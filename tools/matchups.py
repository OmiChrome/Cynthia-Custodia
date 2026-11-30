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
CAND = REPO / "data" / "candidates.json"
OUT = REPO / "data" / "matchups_1v1.parquet"
SEED_START = 300000  # inside the search-seed range 0..999,999, shared by every cell (CRN)


def load_sets(path: Path = CAND) -> List[Dict]:
    with open(path) as f:
        d = json.load(f)
    out = []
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
    for fp in glob.glob(str(CK / "*.jsonl")):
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
    sets = load_sets()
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
    out = CK / f"{a.tag}_s{i}of{k}.jsonl"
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
    print(f"done {len(todo)} cells in {time.time() - t0:.0f}s", flush=True)


def load_table():
    import pandas as pd
    rows = {}
    for fp in sorted(glob.glob(str(CK / "*.jsonl"))):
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
    r.add_argument("--dry", action="store_true")
    r.set_defaults(func=cmd_run)
    b = sub.add_parser("build")
    b.set_defaults(func=cmd_build)
    a = ap.parse_args()
    a.func(a)
