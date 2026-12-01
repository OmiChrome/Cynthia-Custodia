"""Stage 5: telemetry-guided fine-tuning of the top teams (lead x bench order x move order). Resumable.

For each team (first-improvement local search, paired tests on shared seeds of a dedicated block):
  neighbours = 5 lead swaps
             + move-slot swaps ONLY for (mon, slot pair) seen tied in telemetry (pilot tie events), most frequent first
             + adjacent bench swaps ONLY if replacement ties were logged (tie kind != 'move')
  screen at 1000/variant: keep if paired mean diff > 0 and z > 1; confirm at 4000/variant: accept if z >= 2.
Paired z over the 3*n (variant, seed) outcomes: z = (c - b) / sqrt(b + c), b/c = discordant counts (McNemar).

  python search/finetune.py --run S2_ft1 --teams checkpoints/S2_race1/board_gen012.json --top 30 --block 60
"""
from __future__ import annotations

import argparse
import collections
import glob
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.backend import get_evaluator  # noqa: E402
from search.genome import Pool, from_json, legal, thash, to_json  # noqa: E402
from search.objectives import T1  # noqa: E402


def seeds_of(block, n):
    return list(range(block * 100_000, block * 100_000 + n))


def outcomes(ev, team, block, n):
    sd = seeds_of(block, n)
    rows = ev.evaluate([(to_json(team), v, s) for v in T1 for s in sd])
    return np.array([r["win"] for r in rows], dtype=np.int8)


def mcnemar(base, alt):
    b = int(((base == 1) & (alt == 0)).sum())
    c = int(((base == 0) & (alt == 1)).sum())
    return b, c, ((c - b) / math.sqrt(b + c) if b + c else 0.0)


def tie_stats(h):
    """-> (Counter of (slot_mon_index? no: species, (slotA, slotB)) for move ties, n non-move ties) from local telemetry."""
    pairs, other = collections.Counter(), 0
    for f in glob.glob(str(REPO / "telemetry" / "summary" / "*" / "part-*.parquet")):
        try:
            d = pd.read_parquet(f, columns=["team_hash", "tie_list"], filters=[("team_hash", "=", h)])
        except Exception:
            continue
        for tl in d.tie_list:
            for ev in (json.loads(tl) if isinstance(tl, str) else (tl or [])):
                _, mon, kind, tied, _chosen = ev
                if kind != "move":
                    other += 1
                    continue
                if any(not isinstance(s, int) for s, _ in tied):  # a switch candidate tied with moves
                    other += 1
                slots = sorted(s for s, _ in tied if isinstance(s, int))
                for i in range(len(slots)):
                    for j in range(i + 1, len(slots)):
                        pairs[(mon, slots[i], slots[j])] += 1
    return pairs, other


def neighbours(team, pairs, other, max_moves=8):
    out = []
    for j in range(1, 6):  # lead swaps
        t = list(team); t[0], t[j] = t[j], t[0]
        out.append(("lead", j, tuple(t)))
    for (mon, a, b), cnt in pairs.most_common(max_moves):
        for i, (sp, mv) in enumerate(team):
            if sp == mon and max(a, b) < 4:
                m = list(mv); m[a], m[b] = m[b], m[a]
                t = list(team); t[i] = (sp, tuple(m))
                out.append((f"moves:{sp}:{a}<->{b}(ties {cnt})", i, tuple(t)))
    if other:
        for j in range(1, 5):
            t = list(team); t[j], t[j + 1] = t[j + 1], t[j]
            out.append(("bench", j, tuple(t)))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="S2_ft1")
    ap.add_argument("--teams", required=True, help="board json (list with 'team') or a team json")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--block", type=int, default=60)
    ap.add_argument("--screen", type=int, default=1000)
    ap.add_argument("--confirm", type=int, default=4000)
    ap.add_argument("--max-steps", type=int, default=4)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    pool = Pool()
    src = json.load(open(a.teams))
    teams = [from_json(e["team"]) for e in src][: a.top] if isinstance(src, list) and src and "team" in src[0] else [from_json(src)]
    cdir = REPO / "checkpoints" / a.run
    cdir.mkdir(parents=True, exist_ok=True)
    logp = cdir / "finetune.jsonl"
    done = {}
    if logp.exists():
        for line in open(logp):
            e = json.loads(line)
            if e.get("final"):
                done[e["start_hash"]] = e
    with get_evaluator(workers=a.workers, run=a.run) as ev:
        for t0team in teams:
            h0 = thash(t0team)
            if h0 in done:
                continue
            cur, steps, t0 = t0team, 0, time.time()
            base_c = outcomes(ev, cur, a.block, a.confirm)
            hist = []
            while steps < a.max_steps:
                pairs, other = tie_stats(thash(cur))
                improved = False
                for kind, idx, nb in neighbours(cur, pairs, other):
                    if not legal(pool, nb):
                        continue
                    base_s = base_c[np.r_[0:a.screen, a.confirm:a.confirm + a.screen, 2 * a.confirm:2 * a.confirm + a.screen]]
                    alt_s = outcomes(ev, nb, a.block, a.screen)
                    b, c, z = mcnemar(base_s, alt_s)
                    rec = {"start_hash": h0, "step": steps, "kind": kind, "n": a.screen, "b": b, "c": c, "z": round(z, 2)}
                    if z > 1:
                        alt_c = outcomes(ev, nb, a.block, a.confirm)
                        b, c, z = mcnemar(base_c, alt_c)
                        rec.update(n=a.confirm, b=b, c=c, z=round(z, 2),
                                   L_base=round(float(base_c.mean()), 4), L_alt=round(float(alt_c.mean()), 4))
                        if z >= 2:
                            rec["accepted"] = True
                            hist.append(rec)
                            with open(logp, "a") as f:
                                f.write(json.dumps(rec) + "\n")
                            cur, base_c, improved = nb, alt_c, True
                            print(f"[ft] {h0} accept {kind}: L {rec['L_base']} -> {rec['L_alt']} (z={z:.2f})", flush=True)
                            break
                    with open(logp, "a") as f:
                        f.write(json.dumps(rec) + "\n")
                steps += 1
                if not improved:
                    break
            per = {v: float(base_c[k * a.confirm:(k + 1) * a.confirm].mean()) for k, v in enumerate(T1)}
            fin = {"final": True, "start_hash": h0, "hash": thash(cur), "team": to_json(cur), "L": round(float(base_c.mean()), 5),
                   "per_variant": per, "n": a.confirm, "seeds": [seeds_of(a.block, 1)[0], seeds_of(a.block, a.confirm)[-1]],
                   "accepted": len(hist), "sec": round(time.time() - t0, 1)}
            with open(logp, "a") as f:
                f.write(json.dumps(fin) + "\n")
            print("[ft]", json.dumps({k: fin[k] for k in ("start_hash", "hash", "L", "accepted", "sec")}), flush=True)


if __name__ == "__main__":
    main()
