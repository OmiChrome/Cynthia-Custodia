"""Stage 6 re-race: the fine-tuned top 30 on the updated pool, on a FRESH search block (default 61).

Tier 1: 4000 per variant; T2 + T3core + stretch + adv: 300 per config. Gates: every Tier-1 variant >= 75%, policy reported.
Output: checkpoints/S2_final/board.json (ranked by L) + candidates for the verifier (top 5 by L, top 3 by R).
  python search/rerace.py --ft checkpoints/S2_ft1/finetune.jsonl --block 61
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.backend import get_evaluator  # noqa: E402
from search.genome import from_json, thash, to_json  # noqa: E402
from search.objectives import T1, pool_variants, score, wilson  # noqa: E402


def seeds(block, n):
    return list(range(block * 100_000, block * 100_000 + n))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ft", default=str(REPO / "checkpoints" / "S2_ft1" / "finetune.jsonl"))
    ap.add_argument("--extra", default=str(REPO / "checkpoints" / "S2_ft_input.json"), help="also include these (pre-finetune) teams")
    ap.add_argument("--block", type=int, default=61)
    ap.add_argument("--n1", type=int, default=4000)
    ap.add_argument("--nr", type=int, default=300)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    teams = {}
    if Path(a.ft).exists():
        for line in open(a.ft):
            e = json.loads(line)
            if e.get("final"):
                teams[e["hash"]] = from_json(e["team"])
    if Path(a.extra).exists():
        for e in json.load(open(a.extra)):
            teams.setdefault(e["hash"], from_json(e["team"]))
    buckets = pool_variants()
    cfgs = [(v, v) for v in T1] + [(v, v) for v, _ in buckets["t2"]] + buckets["t3core"] + buckets["stretch"] + buckets["adv"]
    out_dir = REPO / "checkpoints" / "S2_final"
    out_dir.mkdir(parents=True, exist_ok=True)
    board = []
    with get_evaluator(workers=a.workers, run="S2_final_rerace") as ev:
        for h, t in teams.items():
            tasks, spans = [], []
            for name, var in cfgs:
                n = a.n1 if name in T1 else a.nr
                spans.append((name, len(tasks), n))
                tasks += [(to_json(t), var, s) for s in seeds(a.block, n)]
            rows = ev.evaluate(tasks)
            wr = {name: (sum(r["win"] for r in rows[i:i + n]), n) for name, i, n in spans}
            sc = score(wr, buckets)
            gate = all(wr[v][0] / wr[v][1] >= 0.75 for v in T1)
            e = {"hash": h, "team": to_json(t), "block": a.block, "seeds": [seeds(a.block, 1)[0], seeds(a.block, a.n1)[-1]],
                 "wr": {k: list(v) for k, v in wr.items()}, "ci": {v: [round(x, 4) for x in wilson(*wr[v])] for v in T1 + ("policy",)},
                 "gate_t1_75": gate, **{k: (round(v, 5) if isinstance(v, float) else v) for k, v in sc.items()}}
            board.append(e)
            print(f"[rerace] {h} L={sc['L']:.4f} R={sc['R']:.4f} gate={gate}", flush=True)
            json.dump(sorted(board, key=lambda b: -b["L"]), open(out_dir / "board.json", "w"), indent=1)
    board.sort(key=lambda b: -b["L"])
    ok = [b for b in board if b["gate_t1_75"]]
    topL = ok[:5]
    topR = sorted(ok, key=lambda b: -b["R"])[:3]
    cand = {"top5_L": [b["hash"] for b in topL], "top3_R": [b["hash"] for b in topR],
            "teams": {b["hash"]: b["team"] for b in topL + topR}}
    json.dump(cand, open(out_dir / "verifier_candidates.json", "w"), indent=1)
    print("[rerace] top L:", [(b["hash"], round(b["L"], 4)) for b in topL])
    print("[rerace] top R:", [(b["hash"], round(b["R"], 4)) for b in topR])


if __name__ == "__main__":
    main()
