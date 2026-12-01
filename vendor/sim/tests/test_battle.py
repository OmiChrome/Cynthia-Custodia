"""Tests for the Battle engine turn loop (engine/battle.py)."""

import json
import time
import unittest
from pathlib import Path

from engine.battle import Battle
from engine.config import get_mechanics
from engine.data import load_all


class TestBattle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all(Path("cynthia_data"))
        cls.config = get_mechanics()

        # Reusable standard teams
        cls.team_a = [
            {"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "brick-break"]},
            {"species": "lucario", "moves": ["aura-sphere", "close-combat", "extreme-speed", "shadow-ball"]},
            {"species": "staraptor", "moves": ["brave-bird", "close-combat", "quick-attack", "aerial-ace"]},
            {"species": "milotic", "moves": ["surf", "ice-beam", "hydro-pump", "dragon-pulse"]},
            {"species": "spiritomb", "moves": ["dark-pulse", "shadow-ball", "silver-wind", "psychic"]},
            {"species": "gastrodon", "moves": ["surf", "earthquake", "ice-beam", "sludge-bomb"]},
        ]
        cls.team_b = [
            {"species": "lucario", "moves": ["close-combat", "aura-sphere", "extreme-speed", "quick-attack"]},
            {"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "brick-break"]},
            {"species": "milotic", "moves": ["surf", "ice-beam", "hydro-pump", "dragon-pulse"]},
            {"species": "spiritomb", "moves": ["dark-pulse", "shadow-ball", "silver-wind", "psychic"]},
            {"species": "roserade", "moves": ["energy-ball", "sludge-bomb", "shadow-ball", "extrasensory"]},
            {"species": "gastrodon", "moves": ["surf", "earthquake", "ice-beam", "sludge-bomb"]},
        ]

    def test_speed_and_speed_tie(self):
        """Faster Pokémon moves first; speed tie resolved by RNG and reproducible by seed."""
        # Garchomp (spe 122) vs Lucario (spe 110)
        # Garchomp moves first
        b = Battle(self.team_a, self.team_b, seed=42, data=self.data)
        b.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        # First move_used event should be Garchomp (side 'a')
        move_events = [e for e in b.log if e["type"] == "move_used"]
        self.assertGreater(len(move_events), 0)
        self.assertEqual(move_events[0]["side"], "a")
        self.assertEqual(move_events[0]["pokemon"], "garchomp")

        # Speed tie: Garchomp vs Garchomp
        team_garchomp = [
            {"species": "garchomp", "moves": ["dragon-claw", "earthquake", "stone-edge", "brick-break"]}
        ] * 6

        # Find two seeds: one where side 'a' wins the tie, one where side 'b' wins the tie
        seed_a_first = None
        seed_b_first = None
        for s in range(50):
            bt = Battle(team_garchomp, team_garchomp, seed=s, data=self.data)
            bt.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
            first_side = [e for e in bt.log if e["type"] == "move_used"][0]["side"]
            if first_side == "a" and seed_a_first is None:
                seed_a_first = s
            elif first_side == "b" and seed_b_first is None:
                seed_b_first = s
            if seed_a_first is not None and seed_b_first is not None:
                break

        self.assertIsNotNone(seed_a_first)
        self.assertIsNotNone(seed_b_first)

        # Verify reproducibility with seed_a_first
        bt1 = Battle(team_garchomp, team_garchomp, seed=seed_a_first, data=self.data)
        bt1.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        self.assertEqual([e for e in bt1.log if e["type"] == "move_used"][0]["side"], "a")

        # Verify reproducibility with seed_b_first
        bt2 = Battle(team_garchomp, team_garchomp, seed=seed_b_first, data=self.data)
        bt2.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        self.assertEqual([e for e in bt2.log if e["type"] == "move_used"][0]["side"], "b")

    def test_priority_move_beats_faster_pokemon(self):
        """Quick Attack / Extreme Speed (+1 priority or higher) beats a faster Pokémon's normal move."""
        # Team A lead is Lucario (spe 110, moves: Quick Attack is index 3)
        # Team B lead is Garchomp (spe 122, moves: Earthquake is index 0)
        team_luc = [
            {"species": "lucario", "moves": ["close-combat", "aura-sphere", "extreme-speed", "quick-attack"]}
        ] * 6
        team_gar = [
            {"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "brick-break"]}
        ] * 6

        b = Battle(team_luc, team_gar, seed=1, data=self.data)
        # Lucario uses Quick Attack (index 3, priority +1)
        # Garchomp uses Earthquake (index 0, priority 0)
        b.step({"action": "move", "index": 3}, {"action": "move", "index": 0})

        move_events = [e for e in b.log if e["type"] == "move_used"]
        self.assertEqual(move_events[0]["side"], "a")
        self.assertEqual(move_events[0]["move"], "quick-attack")
        self.assertEqual(move_events[1]["side"], "b")
        self.assertEqual(move_events[1]["move"], "earthquake")

    def test_switch_resolves_before_attack_and_hits_new_pokemon(self):
        """A switch resolves before the opponent's attack, and the attack hits the new Pokémon."""
        # Side A switches from Garchomp to Staraptor (index 2, Flying type - immune to Ground)
        # Side B (Garchomp lead) uses Earthquake (Ground type, move index 0)
        b = Battle(self.team_a, self.team_a, seed=7, data=self.data)
        # Side A switches to Staraptor (index 2)
        # Side B uses Earthquake (index 0)
        b.step({"action": "switch", "index": 2}, {"action": "move", "index": 0})

        # Switch should be logged before move_used
        log_types = [e["type"] for e in b.log]
        switch_idx = log_types.index("switch")
        move_idx = log_types.index("move_used")
        self.assertLess(switch_idx, move_idx)

        # Damage should be dealt to Staraptor (side A) with 0 effectiveness (Flying immune to Ground)
        dmg_events = [e for e in b.log if e["type"] == "damage"]
        self.assertEqual(len(dmg_events), 1)
        self.assertEqual(dmg_events[0]["side"], "a")
        self.assertEqual(dmg_events[0]["pokemon"], "staraptor")
        self.assertEqual(dmg_events[0]["amount"], 0)
        self.assertEqual(dmg_events[0]["effectiveness"], 0.0)

    def test_pokemon_ko_before_moving_does_not_move(self):
        """A Pokémon KO'd before moving does not move."""
        # Garchomp (Side A) uses Earthquake (index 0) against Lucario (Side B)
        # Garchomp is faster (122 vs 110) and KO's Lucario in one hit (min damage 188 > Lucario HP 145)
        # Lucario selected Close Combat, but should never move
        b = Battle(self.team_a, self.team_b, seed=42, data=self.data)
        b.step({"action": "move", "index": 0}, {"action": "move", "index": 0})

        # Check faint event for Lucario
        faint_events = [e for e in b.log if e["type"] == "faint"]
        self.assertEqual(len(faint_events), 1)
        self.assertEqual(faint_events[0]["side"], "b")
        self.assertEqual(faint_events[0]["pokemon"], "lucario")

        # Check move_used events: only Garchomp moved!
        move_events = [e for e in b.log if e["type"] == "move_used"]
        self.assertEqual(len(move_events), 1)
        self.assertEqual(move_events[0]["side"], "a")
        self.assertEqual(move_events[0]["pokemon"], "garchomp")

        # Garchomp took zero damage
        garchomp = b.active_mon("a")
        self.assertEqual(garchomp.current_hp, garchomp.max_hp)

    def test_struggle_when_out_of_pp_and_recoil(self):
        """PP runs out, then Struggle is the only legal action, then recoil applies."""
        b = Battle(self.team_a, self.team_b, seed=42, data=self.data)
        active_a = b.active_mon("a")

        # Deplete all PP for active A
        for m in active_a.moves:
            m.pp = 0

        # Also set bench to fainted so only Struggle is possible
        for p in b.teams["a"][1:]:
            p.fainted = True

        legal = b.legal_actions("a")
        self.assertEqual(legal, [{"action": "struggle"}])

        prev_hp_a = active_a.current_hp
        # Execute turn with struggle
        b.step({"action": "struggle"}, {"action": "move", "index": 0})

        struggle_events = [e for e in b.log if e["type"] == "struggle"]
        self.assertEqual(len(struggle_events), 1)
        self.assertEqual(struggle_events[0]["side"], "a")

        # Recoil damage applied to attacker: exactly floor(max_hp / 4)
        expected_recoil = active_a.max_hp // 4
        dmg_a = [e for e in b.log if e["type"] == "damage" and e["side"] == "a"]
        # Find recoil event
        self.assertTrue(any(e["amount"] == expected_recoil for e in dmg_a))

    def test_faint_forces_replacement_and_double_faint(self):
        """A faint forces replacement; double faint handled."""
        b = Battle(self.team_a, self.team_b, seed=42, data=self.data)
        # Turn 1: Garchomp KOs Lucario
        b.step({"action": "move", "index": 0}, {"action": "move", "index": 0})

        self.assertTrue(b.needs_replacement("b"))
        self.assertFalse(b.needs_replacement("a"))

        # Calling step before replacement must raise ValueError
        with self.assertRaises(ValueError):
            b.step({"action": "move", "index": 0}, {"action": "move", "index": 0})

        # Replace with index 1 (Garchomp)
        b.replace("b", 1)
        self.assertFalse(b.needs_replacement("b"))
        self.assertEqual(b.active_mon("b").species, "garchomp")

        # Now test double faint
        b_double = Battle(self.team_a, self.team_b, seed=42, data=self.data)
        # Manually set both active Pokémon to 1 HP
        b_double.active_mon("a").current_hp = 1
        b_double.active_mon("b").current_hp = 1
        # Also set move PP to 0 so both use struggle and both faint
        for m in b_double.active_mon("a").moves:
            m.pp = 0
        for m in b_double.active_mon("b").moves:
            m.pp = 0

        # Turn: Side A uses struggle, dealing damage to B (KOing B), and takes recoil (KOing A)
        b_double.step({"action": "struggle"}, {"action": "struggle"})

        self.assertTrue(b_double.needs_replacement("a"))
        self.assertTrue(b_double.needs_replacement("b"))

        # Both must replace
        b_double.replace("a", 1)
        self.assertFalse(b_double.needs_replacement("a"))
        self.assertTrue(b_double.needs_replacement("b"))

        b_double.replace("b", 1)
        self.assertFalse(b_double.needs_replacement("b"))

        # Can now step normally
        b_double.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        self.assertEqual(b_double.turn, 3)

    def test_200_turn_limit_is_loss_for_side_a(self):
        """The 200-turn limit is a loss for side A."""
        b = Battle(self.team_a, self.team_b, seed=42, data=self.data)
        # Advance turn counter to 200
        b.turn = 200

        # Execute turn 200
        b.step({"action": "move", "index": 1}, {"action": "move", "index": 1})

        self.assertTrue(b.is_over)
        self.assertEqual(b.winner, "b")
        self.assertEqual(b.end_reason, "turn_limit_reached")

        end_events = [e for e in b.log if e["type"] == "battle_end"]
        self.assertEqual(len(end_events), 1)
        self.assertEqual(end_events[0]["winner"], "b")
        self.assertEqual(end_events[0]["reason"], "turn_limit_reached")

    def test_same_seed_same_actions_gives_identical_log(self):
        """Same seed, same actions twice gives an identical log (compared as JSON)."""
        actions_seq = [
            ({"action": "move", "index": 0}, {"action": "move", "index": 1}),
            ({"action": "move", "index": 1}, {"action": "move", "index": 0}),
            ({"action": "move", "index": 2}, {"action": "move", "index": 2}),
        ]

        # Run 1
        b1 = Battle(self.team_a, self.team_b, seed=12345, data=self.data)
        for a_act, b_act in actions_seq:
            if b1.is_over:
                break
            b1.step(a_act, b_act)
            if b1.needs_replacement("a"):
                b1.replace("a", 1)
            if b1.needs_replacement("b"):
                b1.replace("b", 1)

        # Run 2
        b2 = Battle(self.team_a, self.team_b, seed=12345, data=self.data)
        for a_act, b_act in actions_seq:
            if b2.is_over:
                break
            b2.step(a_act, b_act)
            if b2.needs_replacement("a"):
                b2.replace("a", 1)
            if b2.needs_replacement("b"):
                b2.replace("b", 1)

        log1_json = json.dumps(b1.log, sort_keys=True)
        log2_json = json.dumps(b2.log, sort_keys=True)
        self.assertEqual(log1_json, log2_json)

    def test_clone_independence(self):
        """Step a clone and the original is completely unchanged."""
        b = Battle(self.team_a, self.team_b, seed=999, data=self.data)
        original_hp_a = b.active_mon("a").current_hp
        original_log_len = len(b.log)

        b_clone = b.clone()
        b_clone.step({"action": "move", "index": 0}, {"action": "move", "index": 0})

        # Cloned battle has changed
        self.assertGreater(len(b_clone.log), original_log_len)
        # Original battle is completely unchanged
        self.assertEqual(len(b.log), original_log_len)
        self.assertEqual(b.turn, 1)
        self.assertEqual(b.active_mon("a").current_hp, original_hp_a)
        self.assertFalse(b.is_over)

    def test_clone_then_identical_actions_gives_identical_results(self):
        """Clone then identical actions gives identical results to the original."""
        b = Battle(self.team_a, self.team_b, seed=555, data=self.data)
        b.step({"action": "move", "index": 1}, {"action": "move", "index": 1})

        b_clone = b.clone()

        # Execute next action on both
        b.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        b_clone.step({"action": "move", "index": 0}, {"action": "move", "index": 0})

        self.assertEqual(json.dumps(b.log, sort_keys=True), json.dumps(b_clone.log, sort_keys=True))

    def test_leak_free_observation(self):
        """observation(side) never contains the opponent's bench, unrevealed moves, seed, or exact HP."""
        b = Battle(self.team_a, self.team_b, seed=777, data=self.data)
        obs = b.observation("a")

        # Top level keys
        self.assertNotIn("seed", obs)
        self.assertNotIn("opponent_bench", obs)
        self.assertIn("active_pokemon", obs)
        self.assertIn("bench", obs)
        self.assertIn("opponent_active", obs)
        self.assertIn("opponent_remaining_count", obs)
        self.assertIn("legal_actions", obs)

        # Opponent active assertions
        opp_act = obs["opponent_active"]
        self.assertNotIn("current_hp", opp_act)
        self.assertNotIn("max_hp", opp_act)
        self.assertNotIn("stats", opp_act)
        self.assertNotIn("moves", opp_act)  # Only known_moves allowed
        self.assertIn("hp_percent", opp_act)
        self.assertIn("known_moves", opp_act)
        self.assertIn("species", opp_act)
        self.assertIn("types", opp_act)

        # Before any moves used, known_moves is empty
        self.assertEqual(opp_act["known_moves"], [])

        # Execute a turn where side B uses move index 0 (close-combat)
        b.step({"action": "move", "index": 1}, {"action": "move", "index": 0})
        obs2 = b.observation("a")
        self.assertIn("close-combat", obs2["opponent_active"]["known_moves"])
        self.assertEqual(len(obs2["opponent_active"]["known_moves"]), 1)

    def test_random_battle_performance_under_50ms(self):
        """A full random-vs-random battle runs to completion in under 50 ms on average over 200 seeds."""
        total_seeds = 200
        start_time = time.perf_counter()

        for seed in range(total_seeds):
            b = Battle(self.team_a, self.team_b, seed=seed, data=self.data)
            while not b.is_over:
                if b.needs_replacement("a"):
                    # Pick first unfainted
                    for idx, p in enumerate(b.teams["a"]):
                        if not p.fainted and idx != b.active_idx["a"]:
                            b.replace("a", idx)
                            break
                if b.needs_replacement("b"):
                    for idx, p in enumerate(b.teams["b"]):
                        if not p.fainted and idx != b.active_idx["b"]:
                            b.replace("b", idx)
                            break
                if b.is_over:
                    break

                leg_a = b.legal_actions("a")
                leg_b = b.legal_actions("b")
                if not leg_a or not leg_b:
                    break

                act_a = b.rng.choice(leg_a)
                act_b = b.rng.choice(leg_b)
                b.step(act_a, act_b)

        elapsed = time.perf_counter() - start_time
        avg_ms = (elapsed / total_seeds) * 1000.0

        print(f"\n[PERFORMANCE] 200 random battles completed in {elapsed:.3f}s (Average: {avg_ms:.2f} ms per battle)")
        self.assertLess(avg_ms, 50.0, f"Average battle time {avg_ms:.2f} ms exceeds 50 ms limit!")


if __name__ == "__main__":
    unittest.main()
