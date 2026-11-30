"""Tests for stat stages, stage multipliers, stage naming scheme consistency,
and OHKO accuracy rules.
"""

import math
import unittest
from pathlib import Path

from engine.battle import Battle
from engine.config import get_mechanics
from engine.damage import calculate_damage
from engine.data import load_all
from engine.stats import (
    STAGE_TO_STAT,
    STAT_STAGE_MAP,
    STAT_TO_STAGE,
    accuracy_stage_multiplier,
    calc_stats,
    stage_multiplier,
)


class TestStatStages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all(Path("cynthia_data"))
        cls.config = get_mechanics()

    def test_stat_to_stage_and_stage_to_stat_mapping_constants(self):
        """Verify the bijective mapping constants in engine/stats.py."""
        expected_stat_to_stage = {
            "atk": "attack",
            "def": "defense",
            "spa": "sp_atk",
            "spd": "sp_def",
            "spe": "speed",
        }
        self.assertEqual(STAT_TO_STAGE, expected_stat_to_stage)
        self.assertEqual(STAT_STAGE_MAP, expected_stat_to_stage)

        expected_stage_to_stat = {
            "attack": "atk",
            "defense": "def",
            "sp_atk": "spa",
            "sp_def": "spd",
            "speed": "spe",
        }
        self.assertEqual(STAGE_TO_STAT, expected_stage_to_stat)

        # Bijective check
        for stat, stage in STAT_TO_STAGE.items():
            self.assertEqual(STAGE_TO_STAT[stage], stat)

    def test_physical_damage_attack_stages(self):
        """With attack stage +2 physical damage equals expected value for multiplier (2+2)/2 = 2.0
        and with -1 it is 2/3.
        """
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        earthquake = self.data.moves["earthquake"]

        # Base stats: Garchomp Atk 150, Lucario Def 90
        # Neutral EQ (roll=100):
        # A = 150, D = 90
        # level_term = 22, power = 100
        # step1 = floor(floor(22 * 100 * 150 / 90) / 50) = floor(3666 / 50) = 73
        # step3 = 75
        # STAB = floor(75 * 1.5) = 112
        # 2x type effectiveness = floor(112 * 2.0) = 224
        dmg_neutral = calculate_damage(garchomp, lucario, earthquake, self.data.type_chart, roll=100)
        self.assertEqual(dmg_neutral, 224)

        # Attack stage +2: multiplier is (2+2)/2 = 2.0
        # A = floor(150 * 2.0) = 300
        # step1 = floor(floor(22 * 100 * 300 / 90) / 50) = floor(7333 / 50) = 146
        # step3 = 148
        # STAB = floor(148 * 1.5) = 222
        # 2x = floor(222 * 2.0) = 444
        dmg_atk_p2 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": 2}, roll=100
        )
        self.assertEqual(dmg_atk_p2, 444)

        # Attack stage -1: multiplier is 2/(2 - (-1)) = 2/3
        # A = floor(150 * (2/3)) = 100
        # step1 = floor(floor(22 * 100 * 100 / 90) / 50) = floor(2444 / 50) = 48
        # step3 = 50
        # STAB = floor(50 * 1.5) = 75
        # 2x = floor(75 * 2.0) = 150
        dmg_atk_m1 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": -1}, roll=100
        )
        self.assertEqual(dmg_atk_m1, 150)

    def test_physical_damage_defense_stages(self):
        """With defense stage +2 physical damage equals expected value for multiplier 2.0
        and with -1 it is 2/3.
        """
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        earthquake = self.data.moves["earthquake"]

        # Defense stage +2: multiplier is (2+2)/2 = 2.0
        # D = floor(90 * 2.0) = 180
        # step1 = floor(floor(22 * 100 * 150 / 180) / 50) = floor(1833 / 50) = 36
        # step3 = 38
        # STAB = floor(38 * 1.5) = 57
        # 2x = floor(57 * 2.0) = 114
        dmg_def_p2 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": 2}, roll=100
        )
        self.assertEqual(dmg_def_p2, 114)

        # Defense stage -1: multiplier is 2/3
        # D = floor(90 * (2/3)) = 60
        # step1 = floor(floor(22 * 100 * 150 / 60) / 50) = floor(5500 / 50) = 110
        # step3 = 112
        # STAB = floor(112 * 1.5) = 168
        # 2x = floor(168 * 2.0) = 336
        dmg_def_m1 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": -1}, roll=100
        )
        self.assertEqual(dmg_def_m1, 336)

    def test_special_damage_sp_atk_and_sp_def_stages(self):
        """With sp_atk and sp_def stages +2 the special damage equals the expected value
        for multiplier (2+2)/2 = 2.0 and with -1 it is 2/3.
        """
        lucario = self.data.pokemon["lucario"]  # SpA 135
        garchomp = self.data.pokemon["garchomp"]  # SpD 105
        dragon_pulse = self.data.moves["dragon-pulse"]  # Power 85, Dragon type, 2x vs Garchomp

        # Neutral:
        # A = 135, D = 105
        # step1 = floor(floor(22 * 85 * 135 / 105) / 50) = floor(2404 / 50) = 48
        # step3 = 50 -> no STAB -> 2x = 100 (if power 85)
        # Note: In Gen 4 dragon pulse power is 90:
        # step1 = floor(floor(22 * 90 * 135 / 105) / 50) = floor(2545 / 50) = 50
        # step3 = 52 -> 2x = 104
        dmg_neutral = calculate_damage(lucario, garchomp, dragon_pulse, self.data.type_chart, roll=100)
        self.assertEqual(dmg_neutral, 104)

        # sp_atk stage +2 (multiplier 2.0):
        # A = floor(135 * 2.0) = 270
        # step1 = floor(floor(22 * 90 * 270 / 105) / 50) = floor(5091 / 50) = 101
        # step3 = 103 -> 2x = 206
        dmg_spa_p2 = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            attacker_stages={"sp_atk": 2}, roll=100
        )
        self.assertEqual(dmg_spa_p2, 206)

        # sp_atk stage -1 (multiplier 2/3):
        # A = floor(135 * (2/3)) = 90
        # step1 = floor(floor(22 * 90 * 90 / 105) / 50) = floor(1697 / 50) = 33
        # step3 = 35 -> 2x = 70
        dmg_spa_m1 = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            attacker_stages={"sp_atk": -1}, roll=100
        )
        self.assertEqual(dmg_spa_m1, 70)

        # sp_def stage +2 (multiplier 2.0):
        # D = floor(105 * 2.0) = 210
        # step1 = floor(floor(22 * 90 * 135 / 210) / 50) = floor(1272 / 50) = 25
        # step3 = 27 -> 2x = 54
        dmg_spd_p2 = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            defender_stages={"sp_def": 2}, roll=100
        )
        self.assertEqual(dmg_spd_p2, 54)

        # sp_def stage -1 (multiplier 2/3):
        # D = floor(105 * (2/3)) = 70
        # step1 = floor(floor(22 * 90 * 135 / 70) / 50) = floor(3818 / 50) = 76
        # step3 = 78 -> 2x = 156
        dmg_spd_m1 = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            defender_stages={"sp_def": -1}, roll=100
        )
        self.assertEqual(dmg_spd_m1, 156)

    def test_critical_hit_ignores_negative_attack_and_positive_defense_stages(self):
        """A critical hit ignores the attacker's negative attack stage and defender's positive defense stage."""
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        earthquake = self.data.moves["earthquake"]

        dmg_crit_neutral = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            is_crit=True, roll=100
        )
        self.assertEqual(dmg_crit_neutral, 450)

        # Attacker at -2 attack stage: non-crit is reduced, crit ignores it
        dmg_normal_neg_atk = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": -2}, is_crit=False, roll=100
        )
        dmg_crit_neg_atk = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": -2}, is_crit=True, roll=100
        )
        self.assertLess(dmg_normal_neg_atk, 224)
        self.assertEqual(dmg_crit_neg_atk, 450)

        # Defender at +2 defense stage: non-crit is reduced, crit ignores it
        dmg_normal_pos_def = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": 2}, is_crit=False, roll=100
        )
        dmg_crit_pos_def = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": 2}, is_crit=True, roll=100
        )
        self.assertLess(dmg_normal_pos_def, 224)
        self.assertEqual(dmg_crit_pos_def, 450)

        # Both: attacker at -3, defender at +3
        dmg_crit_both = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": -3}, defender_stages={"defense": 3},
            is_crit=True, roll=100
        )
        self.assertEqual(dmg_crit_both, 450)

        # Special moves: Lucario vs Garchomp Dragon Pulse
        dragon_pulse = self.data.moves["dragon-pulse"]
        dmg_sp_crit_neutral = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            is_crit=True, roll=100
        )
        # Attacker at -2 sp_atk
        dmg_sp_crit_neg_spa = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            attacker_stages={"sp_atk": -2}, is_crit=True, roll=100
        )
        self.assertEqual(dmg_sp_crit_neg_spa, dmg_sp_crit_neutral)

        # Defender at +2 sp_def
        dmg_sp_crit_pos_spd = calculate_damage(
            lucario, garchomp, dragon_pulse, self.data.type_chart,
            defender_stages={"sp_def": 2}, is_crit=True, roll=100
        )
        self.assertEqual(dmg_sp_crit_pos_spd, dmg_sp_crit_neutral)

        # Positive attack stage is NOT ignored by crit
        dmg_crit_pos_atk = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": 2}, is_crit=True, roll=100
        )
        self.assertGreater(dmg_crit_pos_atk, 450)

        # Negative defense stage is NOT ignored by crit
        dmg_crit_neg_def = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": -2}, is_crit=True, roll=100
        )
        self.assertGreater(dmg_crit_neg_def, 450)

    def test_stage_clamping_at_plus_and_minus_six(self):
        """Stage values must clamp at +6 and -6 for both regular and accuracy/evasion multipliers."""
        # Regular stat multiplier
        self.assertEqual(stage_multiplier(6), 4.0)
        self.assertEqual(stage_multiplier(7), 4.0)
        self.assertEqual(stage_multiplier(10), 4.0)
        self.assertEqual(stage_multiplier(99), 4.0)

        self.assertEqual(stage_multiplier(-6), 0.25)
        self.assertEqual(stage_multiplier(-7), 0.25)
        self.assertEqual(stage_multiplier(-10), 0.25)
        self.assertEqual(stage_multiplier(-99), 0.25)

        # Accuracy / evasion multiplier
        self.assertEqual(accuracy_stage_multiplier(6), 3.0)
        self.assertEqual(accuracy_stage_multiplier(7), 3.0)
        self.assertEqual(accuracy_stage_multiplier(10), 3.0)

        self.assertEqual(accuracy_stage_multiplier(-6), 3.0 / 9.0)
        self.assertEqual(accuracy_stage_multiplier(-7), 3.0 / 9.0)
        self.assertEqual(accuracy_stage_multiplier(-10), 3.0 / 9.0)

        # In damage calculation: +8 stage deals exact same damage as +6 stage
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        earthquake = self.data.moves["earthquake"]

        dmg_p6 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": 6}, roll=100
        )
        dmg_p8 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": 8}, roll=100
        )
        self.assertEqual(dmg_p6, dmg_p8)

        dmg_m6 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": -6}, roll=100
        )
        dmg_m8 = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            attacker_stages={"attack": -8}, roll=100
        )
        self.assertEqual(dmg_m6, dmg_m8)

    def test_accuracy_stages_change_hit_chance_in_battle(self):
        """Accuracy stages change hit chance in battle."""
        # Team A: Abomasnow with Blizzard (accuracy 70)
        # Team B: Snorlax
        team_a = [{"species": "abomasnow", "moves": ["blizzard", "ice-beam", "wood-hammer", "earthquake"]}] * 6
        team_b = [{"species": "snorlax", "moves": ["body-slam", "earthquake", "crunch", "surf"]}] * 6

        # Case 1: Attacker at +6 accuracy stage -> effective accuracy is floor(70 * 3.0) = 210 -> 100% hit chance
        b1 = Battle(team_a, team_b, seed=42, data=self.data, debug=True)
        b1.active_mon("a").stat_stages["accuracy"] = 6
        b1.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        # Check that blizzard hit and did not miss
        miss_events_1 = [e for e in b1.log if e["type"] == "miss" and e["side"] == "a"]
        self.assertEqual(len(miss_events_1), 0)
        dmg_events_1 = [e for e in b1.log if e["type"] == "damage" and e["side"] == "b"]
        self.assertGreater(len(dmg_events_1), 0)

        # Case 2: Defender at +6 evasion stage -> effective accuracy is floor(70 * 3/9) = 23 -> very high miss chance
        # We test that effective accuracy in debug miss event is exactly 23
        b2 = Battle(team_a, team_b, seed=42, data=self.data, debug=True)
        b2.active_mon("b").stat_stages["evasion"] = 6
        b2.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        # Check effective_accuracy logged
        move_events_2 = [e for e in b2.log if e.get("effective_accuracy") is not None]
        self.assertGreater(len(move_events_2), 0)
        self.assertEqual(move_events_2[0]["effective_accuracy"], 23)

    def test_ohko_accuracy_stays_30_at_any_stage(self):
        """OHKO moves must ignore accuracy and evasion stages: accuracy is exactly config.ohko_accuracy (30)."""
        # Team A: Dugtrio with Fissure (OHKO move)
        # Team B: Snorlax
        team_a = [{"species": "dugtrio", "moves": ["fissure", "earthquake", "rock-slide", "slash"]}] * 6
        team_b = [{"species": "snorlax", "moves": ["body-slam", "earthquake", "crunch", "surf"]}] * 6

        # Test at various accuracy and evasion stages:
        # 1. Attacker at +6 accuracy
        b1 = Battle(team_a, team_b, seed=1, data=self.data, debug=True)
        b1.active_mon("a").stat_stages["accuracy"] = 6
        b1.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        fissure_events_1 = [e for e in b1.log if e.get("effective_accuracy") is not None and (e.get("move") == "fissure" or e.get("move_identifier") == "fissure")]
        self.assertGreater(len(fissure_events_1), 0)
        self.assertEqual(fissure_events_1[0]["effective_accuracy"], 30)

        # 2. Defender at +6 evasion
        b2 = Battle(team_a, team_b, seed=1, data=self.data, debug=True)
        b2.active_mon("b").stat_stages["evasion"] = 6
        b2.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        fissure_events_2 = [e for e in b2.log if e.get("effective_accuracy") is not None and (e.get("move") == "fissure" or e.get("move_identifier") == "fissure")]
        self.assertGreater(len(fissure_events_2), 0)
        self.assertEqual(fissure_events_2[0]["effective_accuracy"], 30)

        # 3. Attacker at -6 accuracy, Defender at +6 evasion
        b3 = Battle(team_a, team_b, seed=1, data=self.data, debug=True)
        b3.active_mon("a").stat_stages["accuracy"] = -6
        b3.active_mon("b").stat_stages["evasion"] = 6
        b3.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        fissure_events_3 = [e for e in b3.log if e.get("effective_accuracy") is not None and (e.get("move") == "fissure" or e.get("move_identifier") == "fissure")]
        self.assertGreater(len(fissure_events_3), 0)
        self.assertEqual(fissure_events_3[0]["effective_accuracy"], 30)

        # 4. Attacker at +6 accuracy, Defender at -6 evasion
        b4 = Battle(team_a, team_b, seed=1, data=self.data, debug=True)
        b4.active_mon("a").stat_stages["accuracy"] = 6
        b4.active_mon("b").stat_stages["evasion"] = -6
        b4.step({"action": "move", "index": 0}, {"action": "move", "index": 0})
        fissure_events_4 = [e for e in b4.log if e.get("effective_accuracy") is not None and (e.get("move") == "fissure" or e.get("move_identifier") == "fissure")]
        self.assertGreater(len(fissure_events_4), 0)
        self.assertEqual(fissure_events_4[0]["effective_accuracy"], 30)

    def test_struggle_uses_canonical_stages(self):
        """Struggle must use canonical attack and defense stages via STAT_TO_STAGE."""
        team_a = [{"species": "garchomp", "moves": ["earthquake", "dragon-claw", "crunch", "stone-edge"]}] * 6
        team_b = [{"species": "lucario", "moves": ["aura-sphere", "flash-cannon", "dragon-pulse", "dark-pulse"]}] * 6

        b = Battle(team_a, team_b, seed=42, data=self.data, debug=True)
        # Deplete PP of all moves to force Struggle
        mon_a = b.active_mon("a")
        for m in mon_a.moves:
            m.pp = 0

        # Run struggle neutral
        b._execute_struggle("a", "b")
        dmg_event_neutral = [e for e in b.log if e["type"] == "damage" and e["side"] == "b"][-1]
        dmg_neutral = dmg_event_neutral["amount"]

        # Run struggle with attacker attack stage +2
        b2 = Battle(team_a, team_b, seed=42, data=self.data, debug=True)
        mon_a2 = b2.active_mon("a")
        for m in mon_a2.moves:
            m.pp = 0
        mon_a2.stat_stages["attack"] = 2
        b2._execute_struggle("a", "b")
        dmg_event_p2 = [e for e in b2.log if e["type"] == "damage" and e["side"] == "b"][-1]
        dmg_p2 = dmg_event_p2["amount"]

        # Attack +2 should substantially increase struggle damage
        self.assertGreater(dmg_p2, dmg_neutral)

    def test_effective_speed_uses_canonical_speed_stage(self):
        """Speed calculation must use canonical speed stage via STAT_TO_STAGE."""
        team_a = [{"species": "garchomp", "moves": ["earthquake", "dragon-claw", "crunch", "stone-edge"]}] * 6
        team_b = [{"species": "lucario", "moves": ["aura-sphere", "flash-cannon", "dragon-pulse", "dark-pulse"]}] * 6

        b = Battle(team_a, team_b, seed=42, data=self.data)
        mon_a = b.active_mon("a")  # Garchomp base speed 102 -> level 50 stat = 122
        neutral_spe = b._get_effective_speed("a")
        self.assertEqual(neutral_spe, 122)

        # Stage +2: multiplier 2.0 -> 244
        mon_a.stat_stages["speed"] = 2
        self.assertEqual(b._get_effective_speed("a"), 244)

        # Stage -1: multiplier 2/3 -> floor(122 * 2/3) = 81
        mon_a.stat_stages["speed"] = -1
        self.assertEqual(b._get_effective_speed("a"), 81)


if __name__ == "__main__":
    unittest.main()
