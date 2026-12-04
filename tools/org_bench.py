"""Benchmark (team, policy) entries on the organizers' real setup (vendor/sim; GitHub Actions only).

Spec (JSON): {"name", "seed_start", "n", "chunk", "entries": [{"id", "team": path, "policy": path|null}], "opps": [...]}
Opponents: public_canonical (public.json renamed: no Giratina swap), the 4 Glaceon/Salamence swaps, offensive,
defensive, speed, status, aggressive, patient, and "public" (runner swap -> Giratina boss when a policy is given).
Policies load ONLY via engine.policy.load_policy_callable(path, sandbox=True), re-created every 25 battles
(the sandbox caps cumulative policy time per process).
  python tools/org_bench.py --spec jobs/org/BENCH.json --shard 0 --of 40 --out org_out
"""
import argparse
import json
import os
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from org_repro import ROOT, RELOAD, build_sim, _init  # noqa: E402

CORE = ["public_canonical", "glaceon", "salamence", "glaceon_salamence", "glaceon_for_roserade_salamence",
        "offensive", "defensive", "speed", "status"]
SIDE = ["aggressive", "patient"]
# Objective S = the fitted board mix (tools/mix_fit.py, checkpoints/org/mix_fit.json; RMSE 0.11 pp over the 4 entrants
# with known board scores): k=9 equal-weight variants, 1,800 battles = 9 x 200.
FIT_MIX = ["defensive", "glaceon_salamence", "offensive", "offensive", "public_canonical", "public_canonical",
           "public_canonical", "speed", "speed"]
S_WEIGHTS = {o: FIT_MIX.count(o) / len(FIT_MIX) for o in CORE + SIDE}
# Steering-update S, kept for reporting: 0.6*public + 0.3*mean(8 others) + 0.1*mean(aggressive, patient)
S_STEER = {"public_canonical": 0.6, **{o: 0.3 / 8 for o in CORE[1:]}, **{o: 0.1 / 2 for o in SIDE}}


def units(spec):
    s0, n, ch = spec["seed_start"], spec["n"], spec.get("chunk", 250)
    return [(e["id"], e["team"], e.get("policy"), o, s, min(ch, s0 + e.get("n", n) - s))
            for e in spec["entries"] for o in e.get("opps", spec["opps"]) for s in range(s0, s0 + e.get("n", n), ch)]


def run_unit(u):
    eid, team_path, pol, opp, s0, cnt = u
    from engine.policy import load_policy_callable
    from engine.runner import run_battle
    team = json.loads((ROOT / team_path).read_text())
    rows, fn = [], None
    for i, seed in enumerate(range(s0, s0 + cnt)):
        if pol and i % RELOAD == 0:
            if fn is not None and hasattr(fn, "close"):
                fn.close()
            fn = load_policy_callable(ROOT / pol, sandbox=True)
        r = run_battle(team, seed=seed, variant=opp, policy=fn if pol else None)
        fbs = r.get("policy_fallbacks") or []
        rows.append({"id": eid, "opp": opp, "seed": seed, "win": int(r.get("winner") == "a"), "turns": r.get("turns"),
                     "fb": len(fbs), "fbr": sorted({f["reason"].split(":")[0] for f in fbs})})
    if fn is not None and hasattr(fn, "close"):
        fn.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True); ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--of", type=int, default=1); ap.add_argument("--out", default="org_out")
    ap.add_argument("--workers", type=int, default=0)
    a = ap.parse_args()
    spec = json.load(open(ROOT / a.spec))
    mine = units(spec)[a.shard::a.of]
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    sim = build_sim(Path(tempfile.mkdtemp()))
    for ex in spec.get("extra_variants", []):  # e.g. pool/fresh/*.json, copied into the temp sim (vendor/sim untouched)
        exp = ROOT / ex
        (sim / "variants" / f"{json.loads(exp.read_text())['variant']}.json").write_text(exp.read_text())
    with Pool(a.workers or os.cpu_count(), initializer=_init, initargs=(str(sim),)) as pool, \
            open(out / f"shard-{a.shard}.jsonl", "w") as f:
        for rows in pool.imap_unordered(run_unit, mine):
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.flush()
    print(f"[bench] shard {a.shard}: {len(mine)} units done", flush=True)


if __name__ == "__main__":
    main()
