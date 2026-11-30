"""Tests for the battle runner and evaluator (engine/runner.py)."""

import json
import unittest
from pathlib import Path

from engine.runner import evaluate, run_battle


class TestRunner(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example_team_path = Path("examples/team_example.json")
        with open(cls.example_team_path, "r", encoding="utf-8") as f:
            cls.example_team = json.load(f)

    def test_runner_determinism(self):
        """The runner gives the exact same result and log twice for the same seed."""
        res1 = run_battle(self.example_team, seed=42)
        res2 = run_battle(self.example_team, seed=42)

        self.assertEqual(res1["result"], res2["result"])
        self.assertEqual(res1["winner"], res2["winner"])
        self.assertEqual(res1["turns"], res2["turns"])
        self.assertEqual(res1["end_reason"], res2["end_reason"])
        self.assertEqual(json.dumps(res1["log"]), json.dumps(res2["log"]))

    def test_illegal_team_returns_errors_and_does_not_crash(self):
        """An illegal team returns errors and does not crash."""
        illegal_team = {
            "team_name": "Illegal Team",
            "pokemon": [
                {"species": "mewtwo", "moves": ["psychic", "shadow-ball", "ice-beam", "aura-sphere"]}
            ]  # Only 1 mon, plus legendary
        }
        res = run_battle(illegal_team, seed=42)
        self.assertIn("error", res)
        self.assertEqual(res["error"], "illegal_team")
        self.assertFalse(res["is_legal"])
        self.assertIsInstance(res["errors"], list)
        self.assertGreater(len(res["errors"]), 0)

        # evaluate should also return errors cleanly
        eval_res = evaluate(illegal_team, seeds=[1, 2, 3])
        self.assertIn("error", eval_res)
        self.assertFalse(eval_res["is_legal"])

    def test_evaluate_output_fields(self):
        """The evaluate output has all required fields."""
        eval_res = evaluate(self.example_team, seeds=range(5))

        self.assertIn("win_rate", eval_res)
        self.assertIn("avg_turns_in_wins", eval_res)
        self.assertIn("losses", eval_res)
        self.assertIn("per_seed", eval_res)
        self.assertIn("total_battles", eval_res)
        self.assertEqual(eval_res["total_battles"], 5)
        self.assertIsInstance(eval_res["win_rate"], float)
        self.assertIsInstance(eval_res["losses"], list)
        self.assertIsInstance(eval_res["per_seed"], list)
        self.assertEqual(len(eval_res["per_seed"]), 5)

    def test_default_player_policy_uses_shared_decision_engine(self):
        """Default baseline policy executes using shared decision engine and returns legal actions."""
        from engine.baseline_policy import choose_move as baseline_choose_move
        obs = {
            "turn": 1,
            "active_pokemon": {
                "species": "lucario",
                "types": ["fighting", "steel"],
                "current_hp": 145,
                "max_hp": 145,
                "moves": [
                    {"identifier": "aura-sphere", "power": 80, "accuracy": 100, "type": "fighting", "category": "special", "pp": 20},
                    {"identifier": "extreme-speed", "power": 80, "accuracy": 100, "type": "normal", "category": "physical", "pp": 5},
                ],
            },
            "opponent_active": {
                "species": "snorlax",
                "types": ["normal"],
                "hp_percent": 100.0,
            },
            "bench": [],
            "opponent_remaining_count": 6,
            "legal_actions": [
                {"action": "move", "index": 0},
                {"action": "move", "index": 1},
            ],
        }
        act = baseline_choose_move(obs)
        self.assertIn(act, obs["legal_actions"])
        # Fighting move against normal Snorlax is super-effective
        self.assertEqual(act["index"], 0)

    def test_default_player_policy_safe_fallback_on_error(self):
        """Baseline policy catches any unexpected exceptions and returns a safe legal action."""
        from engine.baseline_policy import choose_move as baseline_choose_move
        # Malformed observation with non-dict active_pokemon
        obs = {
            "legal_actions": [{"action": "move", "index": 0}],
            "active_pokemon": None,
        }
        act = baseline_choose_move(obs)
        self.assertEqual(act, {"action": "move", "index": 0})


if __name__ == "__main__":
    unittest.main()
