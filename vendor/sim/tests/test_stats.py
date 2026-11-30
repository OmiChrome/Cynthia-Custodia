"""Tests for Pokémon stat calculations and stage multipliers."""

import unittest
from pathlib import Path

from engine.data import load_all
from engine.stats import (
    accuracy_stage_multiplier,
    calc_stats,
    stage_multiplier,
)


class TestStats(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all(Path("cynthia_data"))

    def test_hand_calculated_stats_exact_match(self):
        """Verify hand-calculated Level 50, IV 31, EV 0 stats for key Pokémon match exactly."""
        test_cases = [
            ("garchomp", {"hp": 183, "atk": 150, "def": 115, "spa": 100, "spd": 105, "spe": 122}),
            ("lucario", {"hp": 145, "atk": 130, "def": 90, "spa": 135, "spd": 90, "spe": 110}),
            ("milotic", {"hp": 170, "atk": 80, "def": 99, "spa": 120, "spd": 145, "spe": 101}),
            ("spiritomb", {"hp": 125, "atk": 112, "def": 128, "spa": 112, "spd": 128, "spe": 55}),
            ("pikachu", {"hp": 110, "atk": 75, "def": 50, "spa": 70, "spd": 60, "spe": 110}),
            ("gastrodon", {"hp": 186, "atk": 103, "def": 88, "spa": 112, "spd": 102, "spe": 59}),
        ]

        for ident, expected_stats in test_cases:
            mon = self.data.pokemon[ident]
            stats = calc_stats(mon)
            for stat_name, expected_val in expected_stats.items():
                self.assertEqual(
                    stats[stat_name],
                    expected_val,
                    f"{ident} stat '{stat_name}' expected {expected_val}, got {stats[stat_name]}",
                )

    def test_shedinja_hp(self):
        """Shedinja must have exactly 1 HP."""
        shedinja = self.data.pokemon.get("shedinja")
        if shedinja:
            stats = calc_stats(shedinja)
            self.assertEqual(stats["hp"], 1)

    def test_stage_multiplier(self):
        """Check stat stage multiplier formula and -6..+6 clamping."""
        # Neutral
        self.assertAlmostEqual(stage_multiplier(0), 1.0)

        # Positive stages: (2 + s) / 2
        self.assertAlmostEqual(stage_multiplier(1), 1.5)
        self.assertAlmostEqual(stage_multiplier(2), 2.0)
        self.assertAlmostEqual(stage_multiplier(3), 2.5)
        self.assertAlmostEqual(stage_multiplier(4), 3.0)
        self.assertAlmostEqual(stage_multiplier(5), 3.5)
        self.assertAlmostEqual(stage_multiplier(6), 4.0)

        # Clamping above +6
        self.assertAlmostEqual(stage_multiplier(7), 4.0)
        self.assertAlmostEqual(stage_multiplier(10), 4.0)

        # Negative stages: 2 / (2 - s)
        self.assertAlmostEqual(stage_multiplier(-1), 2.0 / 3.0)
        self.assertAlmostEqual(stage_multiplier(-2), 0.5)
        self.assertAlmostEqual(stage_multiplier(-3), 2.0 / 5.0)
        self.assertAlmostEqual(stage_multiplier(-4), 2.0 / 6.0)
        self.assertAlmostEqual(stage_multiplier(-5), 2.0 / 7.0)
        self.assertAlmostEqual(stage_multiplier(-6), 0.25)

        # Clamping below -6
        self.assertAlmostEqual(stage_multiplier(-7), 0.25)
        self.assertAlmostEqual(stage_multiplier(-10), 0.25)

    def test_accuracy_stage_multiplier(self):
        """Check accuracy/evasion 3-based stage multiplier formula and clamping."""
        self.assertAlmostEqual(accuracy_stage_multiplier(0), 1.0)

        # Positive: (3 + s) / 3
        self.assertAlmostEqual(accuracy_stage_multiplier(1), 4.0 / 3.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(2), 5.0 / 3.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(3), 2.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(6), 3.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(8), 3.0)  # clamped

        # Negative: 3 / (3 - s)
        self.assertAlmostEqual(accuracy_stage_multiplier(-1), 3.0 / 4.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(-2), 3.0 / 5.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(-6), 3.0 / 9.0)
        self.assertAlmostEqual(accuracy_stage_multiplier(-8), 3.0 / 9.0)  # clamped


if __name__ == "__main__":
    unittest.main()
