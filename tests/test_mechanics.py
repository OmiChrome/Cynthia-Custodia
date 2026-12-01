"""Smoke tests for the mechanics replicas (S2 stage 1). Uses the local observation dump if present.

Full oracle (vendor engine on every recorded decision): tools/mech_oracle.py pilot|cynthia.
"""
import pickle
import random
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
import pilot_model as pm  # noqa: E402
import cynthia_model as cm  # noqa: E402
import mech_order as mo  # noqa: E402

DUMP = REPO / "checkpoints" / "mech" / "obs_smoke.pkl"


@pytest.mark.skipif(not DUMP.exists(), reason="local observation dump not present")
def test_pilot_replica_matches_recorded_actions():
    recs = pickle.load(open(DUMP, "rb"))["pilot"]
    random.Random(1).shuffle(recs)
    recs = recs[:400]
    bad = [r for r in recs if pm.canon(pm.pilot_decide(r["obs"])) != pm.canon(r["action"])]
    assert not bad, f"{len(bad)} mismatches vs recorded (vendor-identical) actions"


@pytest.mark.skipif(not DUMP.exists(), reason="local observation dump not present")
def test_cynthia_replica_matches_recorded_switches():
    recs = pickle.load(open(DUMP, "rb"))["cyn"][:600]
    bad = 0
    for r in recs:
        st = {"cooldown": r["cd_before"], "switch_cooldown_max": r["switch_cooldown_max"], "style": r["style"],
              "danger_threshold": r["danger_threshold"], "weak_offense_threshold": r["weak_offense_threshold"]}
        act, cd = cm.cynthia_decide(r["obs"], st)
        rec_sw = r["action"].get("index") if r["action"].get("action") == "switch" else None
        my_sw = act.get("index") if act.get("action") == "switch" else None
        bad += (rec_sw != my_sw) or (cd != r["cd_after"])
    assert bad == 0


def test_order_rules_are_permutations():
    moves = ["earthquake", "ice-punch", "thunder-punch", "shadow-claw"]
    for rule in mo.RULES:
        out = mo.order_moves("slaking", moves, rule)
        assert sorted(out) == sorted(moves), rule
