"""Reproduce the organizers' leaderboard setup (vendor/sim only; meant for GitHub Actions).

Setups per team:
  A  team only, baseline AI           opponents: public, aggressive, patient, 4 Glaceon/Salamence swaps of public
  B  policy, runner swap active       'public' -> runner turns it into 'policy' (Giratina boss team + boss tuning)
  C  policy, no swap                  'public_canonical' (= public.json copied under another name)
  B and C share the non-public opponents (the runner swap only fires on variant == 'public').
Policies are third-party code: loaded ONLY via engine.policy.load_policy_callable(path, sandbox=True).
vendor/sim is copied to a temp dir; extra variant files go into the copy (the repo's vendor/sim is untouched).
The sandbox caps cumulative policy time per process (600 s), so the callable is re-created every RELOAD battles.

  python tools/org_repro.py --shard 0 --of 40 --out org_out
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEEDS = range(0, 2000)
CHUNK = 250
RELOAD = 25
SWAPS = {  # copied from Better-Than-You/pcsd-victim-cg tools/official_bench.py (CUSTOM_SPEC / SWAP_SPECIES)
    "glaceon": [(0, "glaceon")],
    "salamence": [(5, "salamence")],
    "glaceon_salamence": [(0, "glaceon"), (5, "salamence")],
    "glaceon_for_roserade_salamence": [(1, "glaceon"), (5, "salamence")],
}
SWAP_SPECIES = {
    "glaceon": {"species": "glaceon", "moves": ["ice-beam", "shadow-ball", "water-pulse", "quick-attack"]},
    "salamence": {"species": "salamence", "moves": ["dragon-claw", "aerial-ace", "fire-blast", "earthquake"]},
}
BASE_OPP = ["aggressive", "patient", *SWAPS]
TEAMS = {
    "pcsd": "jobs/org/team_pcsd.json", "meomeow": "jobs/org/team_meomeow.json", "datasage": "jobs/org/team_datasage.json",
    "e96a49": "submission/team.json", "a46047": "submission/team_with_policy.json",
}
POLICIES = {"pcsd": "policies/rivals/pcsd_policy.py", "meomeow": "policies/rivals/meomeow_policy.py",
            "datasage": "policies/rivals/datasage_policy.py", "e96a49": "submission/policy.py", "a46047": "submission/policy.py"}


def units():
    out = []
    for t in TEAMS:
        for opp in ["public", *BASE_OPP]:
            out.append((t, None, opp))
        for opp in ["public", "public_canonical", *BASE_OPP]:
            out.append((t, POLICIES[t], opp))
    return [(t, p, o, s) for t, p, o in out for s in range(SEEDS.start, SEEDS.stop, CHUNK)]


def build_sim(tmp: Path) -> Path:
    sim = tmp / "sim"
    shutil.copytree(ROOT / "vendor" / "sim", sim, ignore=shutil.ignore_patterns("pokemon", "ui", "__pycache__", ".git*"))
    pub = json.loads((sim / "variants" / "public.json").read_text())
    (sim / "variants" / "public_canonical.json").write_text(json.dumps({**pub, "variant": "public_canonical"}))
    for name, sw in SWAPS.items():
        team = [dict(p) for p in pub["team"]]
        for idx, key in sw:
            team[idx] = dict(SWAP_SPECIES[key])
        (sim / "variants" / f"{name}.json").write_text(json.dumps({**pub, "variant": name, "team": team}))
    return sim


_SIM = None


def _init(sim):
    global _SIM
    _SIM = sim
    sys.path.insert(0, sim)
    os.chdir(sim)


def run_unit(u):
    team_key, pol, opp, s0 = u
    from engine.policy import load_policy_callable
    from engine.runner import run_battle
    team = json.loads((ROOT / TEAMS[team_key]).read_text())
    rows, fn = [], None
    for i, seed in enumerate(range(s0, s0 + CHUNK)):
        if pol and i % RELOAD == 0:
            if fn is not None and hasattr(fn, "close"):
                fn.close()
            fn = load_policy_callable(ROOT / pol, sandbox=True)
        r = run_battle(team, seed=seed, variant=opp, policy=fn if pol else None)
        rows.append({"team": team_key, "policy": bool(pol), "opp": opp, "ran_as": r.get("variant"), "seed": seed,
                     "win": int(r.get("winner") == "a"), "turns": r.get("turns"),
                     "fallbacks": len(r.get("policy_fallbacks") or []),
                     "fb_reasons": sorted({f["reason"].split(":")[0] for f in (r.get("policy_fallbacks") or [])})})
    if fn is not None and hasattr(fn, "close"):
        fn.close()
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shard", type=int, default=0); ap.add_argument("--of", type=int, default=1)
    ap.add_argument("--out", default="org_out"); ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--limit", type=int, default=0, help="debug: only the first N units of this shard")
    a = ap.parse_args()
    mine = units()[a.shard::a.of]
    if a.limit:
        mine = mine[: a.limit]
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp())
    sim = build_sim(tmp)
    with Pool(a.workers or os.cpu_count(), initializer=_init, initargs=(str(sim),)) as pool, \
            open(out / f"shard-{a.shard}.jsonl", "w") as f:
        for rows in pool.imap_unordered(run_unit, mine):
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.flush()
            print(f"[org] {rows[0]['team']} pol={rows[0]['policy']} {rows[0]['opp']} seeds {rows[0]['seed']}+: "
                  f"{sum(r['win'] for r in rows)}/{len(rows)}", flush=True)


if __name__ == "__main__":
    main()
