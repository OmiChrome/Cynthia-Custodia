"""Parity tests verifying that debug=True produces identical outcomes and RNG sequence as debug=False across seeds,
and verifying determinism across time monkeypatching and PYTHONHASHSEED variations.
"""

import json
import os
import random
import subprocess
import sys
import unittest
from unittest.mock import patch

from engine.runner import run_battle

SAMPLE_TEAM = [
    {"species": "lucario", "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "brick-break"]},
    {"species": "medicham", "moves": ["brick-break", "drain-punch", "strength", "swift"]},
    {"species": "quagsire", "moves": ["earthquake", "surf", "aqua-tail", "stone-edge"]},
    {"species": "bibarel", "moves": ["surf", "strength", "aqua-tail", "pluck"]},
    {"species": "staraptor", "moves": ["aerial-ace", "wing-attack", "pluck", "u-turn"]},
    {"species": "pikachu", "moves": ["quick-attack", "shock-wave", "brick-break", "slam"]},
]

BASE_EVENT_KEYS = {
    "turn_start": {"turn", "type"},
    "switch": {"turn", "type", "side", "pokemon", "pokemon_id"},
    "move_used": {"turn", "type", "side", "pokemon", "pokemon_id", "move", "pp_left"},
    "miss": {"turn", "type", "side", "pokemon", "move"},
    "struggle": {"turn", "type", "side", "pokemon"},
    "damage": {"turn", "type", "side", "pokemon", "amount", "hp_after", "hp_max", "crit", "effectiveness"},
    "heal": {"turn", "type", "side", "pokemon", "amount", "hp_after", "hp_max"},
    "faint": {"turn", "type", "side", "pokemon", "pokemon_id"},
    "forced_switch": {"turn", "type", "side"},
    "battle_end": {"turn", "type", "winner", "reason"},
}


class TestDebugParity(unittest.TestCase):
    def test_200_seeds_parity(self):
        """Verify that across 200 seeds, debug=True produces identical results and logs."""
        for s in range(200):
            res_no_debug = run_battle(SAMPLE_TEAM, seed=s, debug=False)
            res_debug = run_battle(SAMPLE_TEAM, seed=s, debug=True)

            self.assertEqual(
                res_no_debug["result"],
                res_debug["result"],
                f"Seed {s}: result mismatch",
            )
            self.assertEqual(
                res_no_debug["winner"],
                res_debug["winner"],
                f"Seed {s}: winner mismatch",
            )
            self.assertEqual(
                res_no_debug["turns"],
                res_debug["turns"],
                f"Seed {s}: turn count mismatch",
            )
            self.assertEqual(
                res_no_debug["end_reason"],
                res_debug["end_reason"],
                f"Seed {s}: end_reason mismatch",
            )

            # Strip 'battle_start' from debug log as it is only emitted on debug=True
            debug_events = [e for e in res_debug["log"] if e.get("type") != "battle_start"]
            no_debug_events = res_no_debug["log"]

            self.assertEqual(
                len(no_debug_events),
                len(debug_events),
                f"Seed {s}: log length mismatch ({len(no_debug_events)} vs {len(debug_events)})",
            )

            for i, (ev_base, ev_dbg) in enumerate(zip(no_debug_events, debug_events)):
                self.assertEqual(
                    ev_base.get("type"),
                    ev_dbg.get("type"),
                    f"Seed {s}, event {i}: type mismatch",
                )
                self.assertEqual(
                    ev_base.get("turn"),
                    ev_dbg.get("turn"),
                    f"Seed {s}, event {i}: turn mismatch",
                )
                etype = ev_base.get("type", "")
                keys_to_check = BASE_EVENT_KEYS.get(etype, set(ev_base.keys()))
                for k in keys_to_check:
                    self.assertEqual(
                        ev_base.get(k),
                        ev_dbg.get(k),
                        f"Seed {s}, event {i}, key '{k}' mismatch: {ev_base.get(k)} != {ev_dbg.get(k)}",
                    )

    def test_50_seeds_debug_parity(self):
        """Explicitly verify 50 seeds with debug on and off and assert identical turns, winner, and log events."""
        for s in range(50):
            res_no_debug = run_battle(SAMPLE_TEAM, seed=s, debug=False)
            res_debug = run_battle(SAMPLE_TEAM, seed=s, debug=True)

            self.assertEqual(res_no_debug["winner"], res_debug["winner"], f"Seed {s}: winner mismatch")
            self.assertEqual(res_no_debug["turns"], res_debug["turns"], f"Seed {s}: turns mismatch")
            self.assertEqual(res_no_debug["end_reason"], res_debug["end_reason"], f"Seed {s}: end_reason mismatch")

            debug_events = [e for e in res_debug["log"] if e.get("type") != "battle_start"]
            no_debug_events = res_no_debug["log"]
            self.assertEqual(len(no_debug_events), len(debug_events), f"Seed {s}: log event count mismatch")

            for i, (ev_base, ev_dbg) in enumerate(zip(no_debug_events, debug_events)):
                self.assertEqual(ev_base.get("type"), ev_dbg.get("type"), f"Seed {s}, ev {i}: type mismatch")
                self.assertEqual(ev_base.get("turn"), ev_dbg.get("turn"), f"Seed {s}, ev {i}: turn mismatch")
                for k in BASE_EVENT_KEYS.get(ev_base.get("type", ""), set(ev_base.keys())):
                    self.assertEqual(ev_base.get(k), ev_dbg.get(k), f"Seed {s}, ev {i}, key '{k}' mismatch")

    def test_monkeypatch_time_perf_counter_invariance(self):
        """Monkeypatch time.perf_counter to return random/huge values and assert identical battle logs."""
        seeds = [1, 2, 3, 5, 10, 25, 42, 51, 99, 137]
        baseline_results = [run_battle(SAMPLE_TEAM, seed=s, debug=False) for s in seeds]

        fake_rng = random.Random(999)

        def fake_perf_counter():
            return 9999999.0 + fake_rng.random() * 1000.0

        def fake_time():
            return 123456789.0 + fake_rng.random() * 500.0

        with patch("time.perf_counter", side_effect=fake_perf_counter), patch("time.time", side_effect=fake_time):
            patched_results = [run_battle(SAMPLE_TEAM, seed=s, debug=False) for s in seeds]

        for s, res_base, res_patched in zip(seeds, baseline_results, patched_results):
            self.assertEqual(res_base["winner"], res_patched["winner"], f"Seed {s}: winner mismatch under monkeypatch")
            self.assertEqual(res_base["turns"], res_patched["turns"], f"Seed {s}: turns mismatch under monkeypatch")
            self.assertEqual(res_base["end_reason"], res_patched["end_reason"], f"Seed {s}: end_reason mismatch under monkeypatch")
            self.assertEqual(res_base["log"], res_patched["log"], f"Seed {s}: log mismatch under monkeypatch")

    def test_pythonhashseed_parity(self):
        """Run parity test under two different PYTHONHASHSEED values and assert identical outcomes."""
        script = """
import json, sys
from engine.runner import run_battle

SAMPLE_TEAM = [
    {"species": "lucario", "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "brick-break"]},
    {"species": "medicham", "moves": ["brick-break", "drain-punch", "strength", "swift"]},
    {"species": "quagsire", "moves": ["earthquake", "surf", "aqua-tail", "stone-edge"]},
    {"species": "bibarel", "moves": ["surf", "strength", "aqua-tail", "pluck"]},
    {"species": "staraptor", "moves": ["aerial-ace", "wing-attack", "pluck", "u-turn"]},
    {"species": "pikachu", "moves": ["quick-attack", "shock-wave", "brick-break", "slam"]},
]

results = []
for s in range(25):
    res = run_battle(SAMPLE_TEAM, seed=s, debug=False)
    results.append({
        "seed": s,
        "winner": res["winner"],
        "turns": res["turns"],
        "end_reason": res["end_reason"],
        "log": res["log"],
    })
print(json.dumps(results))
"""
        env1 = os.environ.copy()
        env1["PYTHONHASHSEED"] = "0"
        proc1 = subprocess.run([sys.executable, "-c", script], env=env1, capture_output=True, text=True, check=True)
        res1 = json.loads(proc1.stdout)

        env2 = os.environ.copy()
        env2["PYTHONHASHSEED"] = "1337"
        proc2 = subprocess.run([sys.executable, "-c", script], env=env2, capture_output=True, text=True, check=True)
        res2 = json.loads(proc2.stdout)

        self.assertEqual(res1, res2, "Battles differed under different PYTHONHASHSEED values!")


if __name__ == "__main__":
    unittest.main()
