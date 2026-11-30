"""Tests for configuration loading and validation in Cynthia's Gauntlet."""

import json
import tempfile
import unittest
from pathlib import Path

from engine.config import (
    MechanicsConfig,
    get_mechanics,
    load_mechanics_config,
)


class TestConfig(unittest.TestCase):
    def setUp(self):
        self.config_path = Path("config/mechanics.json")
        self.unsupported_path = Path("config/unsupported_moves.json")

    def test_load_mechanics_config_success(self):
        """Mechanics configuration should load cleanly with all expected fields."""
        cfg = load_mechanics_config(self.config_path)
        self.assertIsInstance(cfg, MechanicsConfig)
        self.assertEqual(cfg.level, 50)
        self.assertEqual(cfg.iv, 31)
        self.assertEqual(cfg.ev, 0)
        self.assertEqual(cfg.turn_limit, 200)
        self.assertEqual(cfg.budget_cap, 40)
        self.assertEqual(cfg.moves_per_pokemon, 4)
        self.assertEqual(cfg.team_size, 6)
        self.assertEqual(cfg.crit_multiplier, 2.0)
        self.assertEqual(cfg.damage_roll_min, 85)
        self.assertEqual(cfg.damage_roll_max, 100)
        self.assertEqual(cfg.stab_multiplier, 1.5)
        self.assertEqual(cfg.burn_damage_fraction, 0.125)
        self.assertEqual(cfg.burn_physical_attack_multiplier, 0.5)
        self.assertEqual(cfg.paralysis_speed_multiplier, 0.25)
        self.assertEqual(cfg.paralysis_fully_paralyzed_chance, 25)
        self.assertEqual(cfg.freeze_thaw_chance, 20)
        self.assertEqual(cfg.confusion_min_turns, 2)
        self.assertEqual(cfg.confusion_max_turns, 5)
        self.assertEqual(cfg.confusion_self_hit_chance, 50)
        self.assertEqual(cfg.confusion_self_hit_power, 40)
        self.assertEqual(cfg.sleep_min_turns, 1)
        self.assertEqual(cfg.sleep_max_turns, 5)
        self.assertEqual(cfg.struggle_power, 50)
        self.assertEqual(cfg.struggle_recoil_fraction, 0.25)
        self.assertEqual(cfg.ohko_accuracy, 30)
        self.assertEqual(
            cfg.crit_stage_probabilities,
            [1 / 16, 1 / 8, 1 / 4, 1 / 3, 1 / 2],
        )

    def test_get_mechanics_singleton(self):
        """get_mechanics() should return the cached configuration object."""
        cfg1 = get_mechanics()
        cfg2 = get_mechanics()
        self.assertIs(cfg1, cfg2)

    def test_missing_file_raises_error(self):
        """Loading a non-existent file path must raise FileNotFoundError."""
        with self.assertRaises(FileNotFoundError):
            load_mechanics_config("config/non_existent_file.json")

    def test_missing_key_raises_key_error(self):
        """Missing required key must fail fast with KeyError."""
        with open(self.config_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        # Remove a key
        del data["crit_multiplier"]

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump(data, tmp)
            tmp_path = tmp.name

        try:
            with self.assertRaises(KeyError) as ctx:
                load_mechanics_config(tmp_path)
            self.assertIn("crit_multiplier", str(ctx.exception))
        finally:
            Path(tmp_path).unlink(missing_ok=True)

    def test_unsupported_moves_list(self):
        """config/unsupported_moves.json should contain the 266 banned moves."""
        self.assertTrue(self.unsupported_path.is_file())
        with open(self.unsupported_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        unsupported = data.get("unsupported_moves") if isinstance(data, dict) else data
        self.assertIsInstance(unsupported, list)
        self.assertEqual(len(unsupported), 266)
        # Sample check of expected banned moves across all categories under relaxed rule
        expected_banned = [
            # Original banned / unmodelled moves
            "counter", "mirror-coat", "bide", "flail", "reversal",
            "return", "frustration", "low-kick", "magnitude", "present",
            "curse", "protect", "substitute", "struggle",
            # Status moves
            "swords-dance", "thunder-wave", "toxic", "yawn", "hypnosis",
            # User stat penalty moves (benefit user if ignored)
            "close-combat", "superpower", "overheat", "draco-meteor", "leaf-storm",
            # Healing moves (healing > 0)
            "roost", "recover", "soft-boiled", "synthesis",
            # 100% target stat drop moves
            "icy-wind", "mud-slap", "rock-tomb", "mud-shot",
            # Conditional moves (including dream-eater, triple-kick, beat-up which remain banned)
            "fake-out", "sucker-punch", "hyper-beam", "explosion", "solar-beam",
            "dream-eater", "triple-kick", "beat-up",
            # Newly banned conditional / delayed / special moves
            "high-jump-kick", "false-swipe", "future-sight", "doom-desire",
            # Special typing
            "hidden-power",
        ]
        for m in expected_banned:
            self.assertIn(m, unsupported)


if __name__ == "__main__":
    unittest.main()
