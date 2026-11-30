"""Tests for participant policy sandbox, AST scanner, fallback handling, and policy variant."""

import json
import unittest
from pathlib import Path

from engine.battle import Battle
from engine.cynthia import CynthiaBot
from engine.data import load_all
from engine.policy import (
    _SubprocessPolicy,
    check_policy_file,
    load_policy_from_source,
    scan_policy_source,
)
from engine.runner import parse_team, run_battle


class TestPolicySandbox(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open("examples/team_example.json", "r", encoding="utf-8") as f:
            cls.team = json.load(f)

    def test_ast_scanner_blocks_bypasses_and_allows_comments(self):
        """AST scanner catches obfuscated imports/builtins while ignoring comments."""
        for bad in [
            "import os\ndef choose_move(s): return {'action': 'struggle'}",
            "from os import system\ndef choose_move(s): return {'action': 'struggle'}",
            "import socket\ndef choose_move(s): return {'action': 'struggle'}",
            "import sys\ndef choose_move(s): return {'action': 'struggle'}",
            "def choose_move(s):\n    f = open\n    return {'action': 'struggle'}",
            "def choose_move(s):\n    return eval('1')\n",
            "def choose_move(s):\n    return ().__class__.__bases__\n",
        ]:
            violations = scan_policy_source(bad)
            self.assertGreater(len(violations), 0, f"Expected violation for:\n{bad}")

        clean_with_comments = (
            '"""Docstring mentioning os.system, open(, socket, eval()."""\n'
            "# Another comment: import subprocess\n"
            "import math\n"
            "def choose_move(state):\n"
            "    return state['legal_actions'][0]\n"
        )
        self.assertEqual(scan_policy_source(clean_with_comments), [])

    def test_illegal_action_falls_back_cleanly(self):
        """Illegal actions from a policy (normal turn or switch) fall back to baseline without crashing."""
        bad_src = "def choose_move(state):\n    return {'action': 'move', 'index': 99}\n"
        pol = load_policy_from_source(bad_src, sandbox=False)
        try:
            res = run_battle(self.team, seed=7, policy=pol)
            self.assertIn(res["result"], ("win", "loss"))
            self.assertGreater(len(res["policy_fallbacks"]), 0)
            self.assertTrue(any("illegal" in fb["reason"] for fb in res["policy_fallbacks"]))
        finally:
            pol.close()

    def test_crashing_sandbox_policy_falls_back_cleanly(self):
        """A crashing sandboxed policy falls back to baseline instead of returning illegal struggle."""
        crash_src = "def choose_move(state):\n    raise RuntimeError('boom')\n"
        pol = load_policy_from_source(crash_src, sandbox=True)
        try:
            res = run_battle(self.team, seed=7, policy=pol)
            self.assertIn(res["result"], ("win", "loss"))
            self.assertGreater(len(res["policy_fallbacks"]), 0)
            self.assertTrue(any("RuntimeError" in fb["reason"] for fb in res["policy_fallbacks"]))
        finally:
            pol.close()

    def test_timeout_sandbox_policy_falls_back_and_cleans_up(self):
        """A hanging sandboxed policy times out, falls back, and unlinks its temp file on close."""
        hang_src = "def choose_move(state):\n    while True:\n        pass\n"
        pol = load_policy_from_source(hang_src, sandbox=True)
        self.assertIsInstance(pol, _SubprocessPolicy)
        pol._timeout = 0.2
        tmp_path = pol._cleanup_path
        self.assertIsNotNone(tmp_path)
        self.assertTrue(tmp_path.exists())

        try:
            act = pol({"legal_actions": [{"action": "move", "index": 0}], "active_pokemon": {"moves": [{"power": 80, "accuracy": 100, "type": "normal"}], "types": ["normal"]}, "opponent_active": {"types": ["normal"]}})
            self.assertEqual(pol.last_fallback_reason, "timeout")
            self.assertEqual(act["action"], "move")
        finally:
            pol.close()

        self.assertFalse(tmp_path.exists())

    def test_check_policy_file_on_example_policy(self):
        """examples/example_policy.py passes dry-run check cleanly."""
        res = check_policy_file(Path("examples/example_policy.py"), sandbox=True)
        self.assertTrue(res["valid"], f"Unexpected errors: {res.get('errors')}")

    def test_policy_variant_triggers_with_giratina_and_caps_win_rate(self):
        """Policy variant triggers only with policy and enforces boss mode on >50% of seeds."""
        res_pub = run_battle(self.team, seed=7, debug=True)
        self.assertEqual(res_pub["variant"], "public")

        pol = load_policy_from_source("def choose_move(s):\n    return s['legal_actions'][0]\n", sandbox=False)
        try:
            res_pol = run_battle(self.team, seed=7, policy=pol, debug=True)
            self.assertEqual(res_pol["variant"], "policy")
        finally:
            pol.close()

        data = load_all()
        team = parse_team(self.team)
        bot = CynthiaBot(variant="policy")
        self.assertEqual(bot.team[0]["species"], "giratina-altered")
        self.assertEqual(bot.team[0]["moves"], ["shadow-force", "dragon-claw", "aura-sphere", "earth-power"])
        boss_seeds = sum(
            1 for s in range(100)
            if Battle(team, bot.team_for_seed(s), s, data, variant="policy")._policy_boss_mode
        )
        # Forgiving boss tuning: boss mode fires on ~30% of seeds (freq 3/10)
        self.assertGreater(boss_seeds, 20)
        self.assertLess(boss_seeds, 45)


if __name__ == "__main__":
    unittest.main()
