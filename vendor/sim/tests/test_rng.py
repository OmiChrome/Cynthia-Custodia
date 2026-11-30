"""Tests for the seeded BattleRNG wrapper."""

import unittest
from engine.rng import BattleRNG


class TestBattleRNG(unittest.TestCase):
    def test_determinism_across_instances(self):
        """Two instances initialized with the same seed must produce identical sequences."""
        seed = 42
        rng1 = BattleRNG(seed)
        rng2 = BattleRNG(seed)

        # Check random() sequence
        for _ in range(20):
            self.assertEqual(rng1.random(), rng2.random())

        # Check randint sequence
        for _ in range(20):
            self.assertEqual(rng1.randint(1, 100), rng2.randint(1, 100))

        # Check choice sequence
        choices = ["earthquake", "surf", "flamethrower", "thunderbolt", "ice-beam"]
        for _ in range(20):
            self.assertEqual(rng1.choice(choices), rng2.choice(choices))

        # Check chance sequence
        for p in [10, 25, 50, 75, 90, 33.3]:
            self.assertEqual(rng1.chance(p), rng2.chance(p))

    def test_seed_property(self):
        """The seed property should return the initialized seed."""
        rng = BattleRNG(12345)
        self.assertEqual(rng.seed, 12345)

    def test_choice_empty_sequence_raises(self):
        """Choice on empty sequence must raise IndexError."""
        rng = BattleRNG(1)
        with self.assertRaises(IndexError):
            rng.choice([])

    def test_chance_bounds(self):
        """Chance <= 0 is always False, >= 100 is always True."""
        rng = BattleRNG(999)
        self.assertFalse(rng.chance(0))
        self.assertFalse(rng.chance(-10))
        self.assertTrue(rng.chance(100))
        self.assertTrue(rng.chance(150))


if __name__ == "__main__":
    unittest.main()
