#!/usr/bin/env python3
"""Oracle checks for the mechanics replicas against the ORIGINAL vendor/sim engine.

    python3 tools/mech_oracle.py pilot  --pkl checkpoints/mech/obs_X.pkl [--limit N] [--out ...]
    python3 tools/mech_oracle.py cynthia --pkl checkpoints/mech/obs_X.pkl [--limit N]

pilot:   for each recorded pilot observation, run vendor engine.baseline_policy.choose_move(obs)
         (the ground truth) and tools/pilot_model.pilot_decide(obs); count agreement on
         (action, index). Also checks the fastsim-recorded action equals the vendor one.
cynthia: for each recorded Cynthia observation, run the vendor CynthiaBot (cooldown set to the
         value recorded before the call) and tools/cynthia_model.cynthia_decide(obs, state);
         compare the action type (switch / not) and the switch index, and the cooldown after.
"""
from __future__ import annotations

import argparse
import os
import pickle
import sys
import time
from collections import Counter
from pathlib import Path

START = os.getcwd()
REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(VENDOR))
os.chdir(VENDOR)  # vendor data loader reads cynthia_data relative to the CWD


def pilot_check(recs, limit, out_bad):
    from engine.baseline_policy import choose_move as vendor_choose
    import pilot_model as pm
    n = agree = fs_agree = 0
    forced_n = forced_ok = 0
    bad = []
    by_variant = Counter()
    by_variant_ok = Counter()
    t0 = time.time()
    for r in recs[:limit] if limit else recs:
        obs = r["obs"]
        v = vendor_choose(obs)
        mine = pm.pilot_decide(obs)
        n += 1
        ok = pm.canon(mine) == pm.canon(v)
        agree += ok
        fs_agree += (pm.canon(r["action"]) == pm.canon(v))
        by_variant[r["variant"]] += 1
        by_variant_ok[r["variant"]] += ok
        if r["forced"]:
            forced_n += 1
            forced_ok += ok
        if not ok and len(bad) < 50:
            bad.append({"team": r.get("team"), "variant": r.get("variant"), "seed": r.get("seed"),
                        "turn": obs.get("turn"), "vendor": v, "replica": mine, "obs": obs})
    dt = time.time() - t0
    res = {"n": n, "agree": agree, "agree_pct": 100.0 * agree / max(1, n),
           "fastsim_vs_vendor_agree": fs_agree, "forced_n": forced_n, "forced_agree": forced_ok,
           "by_variant": {k: [by_variant_ok[k], by_variant[k]] for k in sorted(by_variant)},
           "secs": round(dt, 1)}
    if bad:
        with open(out_bad, "wb") as f:
            pickle.dump(bad, f)
    return res


def cynthia_check(recs, limit):
    from engine.cynthia import CynthiaBot as VCB
    import cynthia_model as cm
    bots = {}
    n = ok_switch = ok_full = 0
    n_sw = 0
    mism = []
    t0 = time.time()
    for r in recs[:limit] if limit else recs:
        v = r["variant"]
        if v not in bots:
            bots[v] = VCB(variant=v)
        bot = bots[v]
        bot.cooldown = r["cd_before"]
        vact = bot.choose_move(r["obs"])
        vcd = bot.cooldown
        n += 1
        state = {"cooldown": r["cd_before"], "switch_cooldown_max": r["switch_cooldown_max"], "style": r["style"],
                 "danger_threshold": r["danger_threshold"], "weak_offense_threshold": r["weak_offense_threshold"]}
        mact, mcd = cm.cynthia_decide(r["obs"], state)
        vs = vact.get("index") if vact.get("action") == "switch" else None
        ms = mact.get("index") if mact.get("action") == "switch" else None
        n_sw += vs is not None
        same_sw = (vs is None) == (ms is None)
        same_target = vs == ms
        ok_switch += (same_sw and same_target)
        # non-switch decisions: the move choice is not replicated, only "not a switch" is compared
        full = same_sw and same_target and (vcd == mcd)
        ok_full += full
        if not full and len(mism) < 50:
            mism.append({"variant": v, "vendor": vact, "replica": mact, "vcd": vcd, "mcd": mcd, "cd_before": r["cd_before"],
                         "obs": r["obs"]})
    res = {"n": n, "switch_decision_and_target_agree": ok_switch, "pct": 100.0 * ok_switch / max(1, n),
           "full_action_and_cooldown_agree": ok_full, "vendor_switches": n_sw, "secs": round(time.time() - t0, 1)}
    return res, mism


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["pilot", "cynthia"])
    ap.add_argument("--pkl", action="append", required=True)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--bad-out", default=str(REPO / "checkpoints" / "mech" / "pilot_mismatches.pkl"))
    a = ap.parse_args()
    recs = []
    for p in a.pkl:
        p = p if os.path.isabs(p) else os.path.join(START, p)
        with open(p, "rb") as f:
            d = pickle.load(f)
        recs += d["pilot"] if a.mode == "pilot" else d["cyn"]
    if a.mode == "pilot":
        res = pilot_check(recs, a.limit, a.bad_out)
    else:
        res, mism = cynthia_check(recs, a.limit)
        if mism:
            with open(REPO / "checkpoints" / "mech" / "cynthia_mismatches.pkl", "wb") as f:
                pickle.dump(mism, f)
    import json
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
