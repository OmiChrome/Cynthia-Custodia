"""Trace a (sandboxed) policy's decisions next to the baseline pilot's choice on the same observation.

GitHub Actions only for third-party policies. Spec: {"entries": [{"id", "team", "policy"}], "opps": [...], "seed_start", "n"}
Each decision row: id, opp, seed, turn, forced, me/opp species and HP%, the policy action and the baseline action
(as move names / bench species), plus the battle result. -> org_out/trace-<shard>.jsonl
  python tools/org_trace.py --spec jobs/org/TRACE.json --shard 0 --of 10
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


def _name(obs, act):
    if not isinstance(act, dict):
        return str(act)
    if act.get("action") == "move":
        mv = obs["active_pokemon"]["moves"]
        i = act.get("index")
        return "M:" + (mv[i]["identifier"] if isinstance(i, int) and 0 <= i < len(mv) else str(i))
    if act.get("action") == "switch":
        b = {x["index"]: x["species"] for x in obs.get("bench", [])}
        return "S:" + str(b.get(act.get("index"), act.get("index")))
    return act.get("action", "?")


def run_unit(u):
    eid, team_path, pol, opp, s0, cnt = u
    from engine.baseline_policy import choose_move as base
    from engine.policy import load_policy_callable
    from engine.runner import run_battle
    team = json.loads((ROOT / team_path).read_text())
    out, fn = [], None
    for i, seed in enumerate(range(s0, s0 + cnt)):
        if i % RELOAD == 0:
            if fn is not None and hasattr(fn, "close"):
                fn.close()
            fn = load_policy_callable(ROOT / pol, sandbox=True)
        rows = []

        def wrapped(obs, _fn=fn, _rows=rows):
            act = _fn(obs)
            me, op = obs.get("active_pokemon") or {}, obs.get("opponent_active") or {}
            forced = not any(a.get("action") == "move" for a in obs.get("legal_actions", []))
            _rows.append({"turn": obs.get("turn"), "forced": forced, "me": me.get("species"),
                          "me_hp": round(100 * me.get("current_hp", 0) / max(1, me.get("max_hp", 1))),
                          "opp": op.get("species"), "opp_hp": op.get("hp_percent"),
                          "act": _name(obs, act), "base": _name(obs, base(obs))})
            return act
        r = run_battle(team, seed=seed, variant=opp, policy=wrapped)
        for x in rows:
            x.update(id=eid, variant=opp, seed=seed, win=int(r.get("winner") == "a"), turns=r.get("turns"))
        out += rows
    if fn is not None and hasattr(fn, "close"):
        fn.close()
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True); ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--of", type=int, default=1); ap.add_argument("--out", default="org_out")
    a = ap.parse_args()
    spec = json.load(open(ROOT / a.spec))
    s0, n, ch = spec["seed_start"], spec["n"], spec.get("chunk", 50)
    units = [(e["id"], e["team"], e["policy"], o, s, min(ch, s0 + n - s))
             for e in spec["entries"] for o in spec["opps"] for s in range(s0, s0 + n, ch)][a.shard::a.of]
    out = Path(a.out).resolve(); out.mkdir(parents=True, exist_ok=True)
    sim = build_sim(Path(tempfile.mkdtemp()))
    with Pool(os.cpu_count(), initializer=_init, initargs=(str(sim),)) as pool, open(out / f"trace-{a.shard}.jsonl", "w") as f:
        for rows in pool.imap_unordered(run_unit, units):
            for r in rows:
                f.write(json.dumps(r) + "\n")


if __name__ == "__main__":
    main()
