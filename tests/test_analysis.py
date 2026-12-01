"""Stage 7 analyst acceptance tests. Run: python -m pytest -q tests/test_analysis.py

What is checked (all within one core, a couple of minutes):
  1. The counterfactual patch is OFF unless asked for: with removed = () the replay equals fastsim
     (full debug log, 30 battles) and the ORIGINAL vendor/sim (winner, turns, end_reason; 30 battles, subprocess).
  2. With the patch ON (all three removed), a debug battle log shows 0 crits, 0 misses and only the
     fixed damage roll (FIXED_ROLL), while the battle still runs to its end.
  3. The patch is restored after the context (also after an exception), and the next plain battle
     is identical to the unpatched reference: nothing leaks to later battles or tests.
  4. Small pure-logic checks: Wilson interval, McNemar z, per-battle parsing and loss taxonomy on a
     hand-made telemetry frame.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(REPO))

from fastsim import battle as FB  # noqa: E402
from fastsim.rng import BattleRNG  # noqa: E402
from fastsim.runner import run_battle  # noqa: E402
from tools.analysis import counterfactual as CF  # noqa: E402
from tools.analysis import common as C  # noqa: E402

MEO = json.loads((REPO / "baselines" / "meomeow.json").read_text())["pokemon"]
DS = json.loads((REPO / "baselines" / "datasage.json").read_text())["pokemon"]
SEEDS = list(range(100000, 100010))


def _vendor_results(team, seeds, variant):
    """Ground truth from the ORIGINAL vendor/sim, in a subprocess (its data path is relative to its cwd)."""
    code = (
        "import json,sys\n"
        "from engine.runner import run_battle\n"
        f"team=json.loads({json.dumps(json.dumps(team))})\n"
        f"out=[]\n"
        f"for s in {list(seeds)!r}:\n"
        f"    r=run_battle(team, seed=s, variant={variant!r})\n"
        "    out.append([r['winner'], r['turns'], r['end_reason']])\n"
        "print(json.dumps(out))\n"
    )
    env = dict(os.environ, PYTHONPATH=str(VENDOR))
    res = subprocess.run([sys.executable, "-c", code], cwd=str(VENDOR), env=env, capture_output=True, text=True,
                         timeout=600)
    assert res.returncode == 0, res.stderr[-2000:]
    return json.loads(res.stdout.strip().splitlines()[-1])


# ---------------------------------------------------------------------------- 1. patch off = ground truth
@pytest.mark.parametrize("team,variant", [(MEO, "public"), (DS, "patient")])
def test_patch_off_matches_fastsim_full_log(team, variant):
    for s in SEEDS[:15]:
        ref = run_battle(team, seed=s, variant=variant, debug=True)
        with CF.counterfactual(()) as cnt:
            got = run_battle(team, seed=s, variant=variant, debug=True)
        assert got["winner"] == ref["winner"] and got["turns"] == ref["turns"]
        assert got["end_reason"] == ref["end_reason"]
        assert got["log"] == ref["log"], f"log differs at seed {s}"
        assert cnt == {"crit": 0, "miss": 0, "roll": 0}


@pytest.mark.parametrize("team,variant", [(MEO, "public"), (DS, "aggressive")])
def test_patch_off_matches_vendor_sim(team, variant):
    vend = _vendor_results(team, SEEDS[:15], variant)
    for s, (w, turns, end) in zip(SEEDS[:15], vend):
        with CF.counterfactual(()):
            r = run_battle(team, seed=s, variant=variant, debug=False)
        assert r["winner"] == w and r["turns"] == turns and r["end_reason"] == end, f"seed {s}"


# ---------------------------------------------------------------------------- 2. patch on = what it says
def test_patch_on_removes_crits_misses_and_fixes_roll(monkeypatch):
    rolls = []
    crits = []
    real_calc = FB.calculate_damage

    def spy(**kw):
        rolls.append(kw["roll"])
        crits.append(kw["is_crit"])
        return real_calc(**kw)

    monkeypatch.setattr(FB, "calculate_damage", spy)
    total_hits = 0
    for s in SEEDS:
        rolls.clear()
        crits.clear()
        with CF.counterfactual(CF.FACTORS) as cnt:
            r = run_battle(MEO, seed=s, variant="public", debug=True)
        log = r["log"]
        assert not any(ev.get("type") == "miss" for ev in log), f"a miss survived at seed {s}"
        assert not any(ev.get("type") == "damage" and ev.get("crit") for ev in log), f"a crit survived at seed {s}"
        assert all(x == CF.FIXED_ROLL for x in rolls), f"non-fixed roll at seed {s}: {set(rolls)}"
        assert not any(crits), f"crit flag reached damage calc at seed {s}"
        total_hits += len(rolls)
        assert cnt["crit"] >= 0 and cnt["miss"] >= 0
    assert total_hits > 0


def test_patch_on_replays_are_complete_battles_and_count_removals():
    """With the patch on, every replay still ends (a winner and a reason), and the counters are non-negative."""
    for s in SEEDS:
        b = CF.replay(MEO, s, "public", CF.FACTORS)
        assert b["win"] in (0, 1) and b["turns"] > 0 and b["end_reason"]
        assert all(v >= 0 for v in b["removed"].values())


# ---------------------------------------------------------------------------- 3. restore / no leak
def test_patch_is_restored_after_context_and_after_exception():
    ref = run_battle(MEO, seed=SEEDS[0], variant="public", debug=True)
    with CF.counterfactual(CF.FACTORS):
        assert FB.BattleRNG is CF.CFRNG
    assert FB.BattleRNG is BattleRNG
    assert CF.CFRNG.removed == frozenset()
    with pytest.raises(RuntimeError):
        with CF.counterfactual(CF.FACTORS):
            raise RuntimeError("boom")
    assert FB.BattleRNG is BattleRNG and CF.CFRNG.removed == frozenset()
    after = run_battle(MEO, seed=SEEDS[0], variant="public", debug=True)
    assert after["log"] == ref["log"] and after["winner"] == ref["winner"]


def test_draw_sites_are_the_expected_six():
    kinds = CF._KINDS
    assert sorted(kinds.values()) == ["crit", "crit", "miss", "miss", "roll", "roll"]
    lines = Path(FB.__file__).read_text(encoding="utf-8").splitlines()
    for ln, k in kinds.items():
        assert "self.rng." in lines[ln - 1], (ln, k)


def test_unknown_factor_rejected():
    with pytest.raises(ValueError):
        with CF.counterfactual(("crit", "luck")):
            pass


# ---------------------------------------------------------------------------- 4. pure logic
def test_wilson_and_mcnemar():
    p, lo, hi = C.wilson(50, 100)
    assert abs(p - 0.5) < 1e-12 and 0.39 < lo < 0.41 and 0.59 < hi < 0.61
    assert C.mcnemar_z(0, 0) == 0.0
    assert abs(C.mcnemar_z(10, 30) - (30 - 10) / (40 ** 0.5)) < 1e-12


def _fake_summary(win, faint_turn_slot0, killer):
    mons_a = [{"species": "weavile", "dmg_dealt": 40, "dmg_taken": 0, "recoil": 0, "turns_active": 3, "kos": 1,
               "faint_turn": faint_turn_slot0, "killer_species": killer, "killer_move": "earthquake", "hp_left": 0},
              {"species": "garchomp", "dmg_dealt": 90, "dmg_taken": 10, "recoil": 0, "turns_active": 5, "kos": 2,
               "faint_turn": None, "killer_species": None, "killer_move": None, "hp_left": 50}]
    return {"variant": "public", "seed": 1, "win": win, "turns": 9, "cynthia_lead": "garchomp", "our_lead": "weavile",
            "kos_a": 3, "kos_b": 1, "vol_switches": 1, "vol_switches_phantom": 1, "vol_switches_b": 0,
            "tie_count": 1, "tie_list": [[3, "weavile", "move", [[0, "ice-punch"], [1, "x"]], 0]],
            "pp_exhausted": 0, "struggle_uses": 0, "timeout": 0, "end_reason": "fainted_all",
            "mons_a": mons_a, "mons_b": []}


def test_losses_taxonomy_on_handmade_rows():
    import pandas as pd
    from tools.analysis import losses
    rows = [_fake_summary(1, None, None), _fake_summary(0, 4, "garchomp"), _fake_summary(0, 2, "garchomp")]
    df = pd.DataFrame(rows)
    df["seed"] = [1, 2, 3]
    T, pb = losses.analyze(df, ["public"])
    assert T["N"] == 3
    assert T["winrate"]["per_variant"]["public"] == [1, 3]
    assert pb.loc[pb["win"] == 0, "first_faint_turn"].tolist() == [4, 2]
    killers = dict((r[0], r[1]) for r in T["killers"]["rows"])
    assert killers["garchomp earthquake"] == 2
    assert T["phantom_switches"]["mean_phantom_losses"] == 1.0


# ---------------------------------------------------------------------------- 5. forced-lead labels (Phase 4)
@pytest.mark.parametrize("lead", ["garchomp", "lucario"])
def test_patch_off_forced_lead_matches_run_any(lead):
    """The counterfactual replay with no patch equals the normal forced-lead run (tools/variants_ext.run_any)."""
    sys.path.insert(0, str(REPO / "tools"))
    from variants_ext import run_any
    label = f"public_lead:{lead}"
    for s in SEEDS[:10]:
        ref = run_any(MEO, label, s, "fast", debug=True)
        with CF.counterfactual(()) as cnt:
            got = run_any(MEO, label, s, "fast", debug=True)
        assert got["log"] == ref["log"] and got["winner"] == ref["winner"], f"{label} seed {s}"
        assert cnt == {"crit": 0, "miss": 0, "roll": 0}
        r = CF.replay(MEO, s, label, ())
        assert r["win"] == (1 if ref["winner"] == "a" else 0) and r["turns"] == ref["turns"]
