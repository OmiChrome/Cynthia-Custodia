"""Tests for Gen 4 damage calculation in Cynthia's Gauntlet."""

import unittest
from pathlib import Path

from engine.damage import (
    calculate_damage,
    calculate_damage_with_rng,
    is_fixed_damage_move,
    is_ohko_move,
)
from engine.data import load_all
from engine.rng import BattleRNG


class TestDamageCalculation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all(Path("cynthia_data"))

    def test_spec_damage_cases(self):
        """Test all hand-calculated cases from the spec and prompt:
        - garchomp earthquake vs lucario: roll 100 -> 224, roll 85 -> 188 (2x, Ground STAB)
        - garchomp outrage vs milotic: roll 100 -> 123, roll 85 -> 103
        - milotic surf vs garchomp: roll 100 -> 73, roll 85 -> 61
        - garchomp earthquake vs spiritomb: roll 100 -> 79, roll 85 -> 67
        - garchomp earthquake vs lucario, crit, roll 100 -> 450
        - garchomp earthquake vs lucario, burned attacker, roll 100 -> 114
        - lucario close-combat vs spiritomb -> 0 (Ghost immunity)
        - pikachu thunderbolt vs gastrodon -> 0 (Ground immunity)
        """
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        milotic = self.data.pokemon["milotic"]
        spiritomb = self.data.pokemon["spiritomb"]
        pikachu = self.data.pokemon["pikachu"]
        gastrodon = self.data.pokemon["gastrodon"]

        earthquake = self.data.moves["earthquake"]
        outrage = self.data.moves["outrage"]
        surf = self.data.moves["surf"]
        close_combat = self.data.moves["close-combat"]
        thunderbolt = self.data.moves["thunderbolt"]

        # Case 1: Garchomp Earthquake vs Lucario (2x, Ground STAB)
        dmg_eq_100 = calculate_damage(garchomp, lucario, earthquake, self.data.type_chart, roll=100)
        self.assertEqual(dmg_eq_100, 224, "Garchomp EQ vs Lucario roll 100 should be 224")

        dmg_eq_85 = calculate_damage(garchomp, lucario, earthquake, self.data.type_chart, roll=85)
        self.assertEqual(dmg_eq_85, 188, "Garchomp EQ vs Lucario roll 85 should be 188")

        # Case 2: Garchomp Outrage vs Milotic
        dmg_out_100 = calculate_damage(garchomp, milotic, outrage, self.data.type_chart, roll=100)
        self.assertEqual(dmg_out_100, 123, "Garchomp Outrage vs Milotic roll 100 should be 123")

        dmg_out_85 = calculate_damage(garchomp, milotic, outrage, self.data.type_chart, roll=85)
        self.assertEqual(dmg_out_85, 103, "Garchomp Outrage vs Milotic roll 85 should be 103")

        # Case 3: Milotic Surf vs Garchomp
        dmg_surf_100 = calculate_damage(milotic, garchomp, surf, self.data.type_chart, roll=100)
        self.assertEqual(dmg_surf_100, 73, "Milotic Surf vs Garchomp roll 100 should be 73")

        dmg_surf_85 = calculate_damage(milotic, garchomp, surf, self.data.type_chart, roll=85)
        self.assertEqual(dmg_surf_85, 61, "Milotic Surf vs Garchomp roll 85 should be 61")

        # Case 4: Garchomp Earthquake vs Spiritomb
        dmg_sp_100 = calculate_damage(garchomp, spiritomb, earthquake, self.data.type_chart, roll=100)
        self.assertEqual(dmg_sp_100, 79, "Garchomp EQ vs Spiritomb roll 100 should be 79")

        dmg_sp_85 = calculate_damage(garchomp, spiritomb, earthquake, self.data.type_chart, roll=85)
        self.assertEqual(dmg_sp_85, 67, "Garchomp EQ vs Spiritomb roll 85 should be 67")

        # Case 5: Garchomp Earthquake vs Lucario, crit, roll 100
        dmg_crit = calculate_damage(garchomp, lucario, earthquake, self.data.type_chart, is_crit=True, roll=100)
        self.assertEqual(dmg_crit, 450, "Garchomp EQ vs Lucario (crit, roll 100) should be 450")

        # Case 6: Garchomp Earthquake vs Lucario, burned attacker, roll 100
        dmg_burned = calculate_damage(garchomp, lucario, earthquake, self.data.type_chart, attacker_burned=True, roll=100)
        self.assertEqual(dmg_burned, 114, "Garchomp EQ vs Lucario (burned, roll 100) should be 114")

        # Case 7: Lucario Close Combat vs Spiritomb (Ghost immunity)
        dmg_ghost_imm = calculate_damage(lucario, spiritomb, close_combat, self.data.type_chart, roll=100)
        self.assertEqual(dmg_ghost_imm, 0, "Close Combat vs Spiritomb must be 0 due to Ghost immunity")

        # Case 8: Pikachu Thunderbolt vs Gastrodon (Ground immunity)
        dmg_ground_imm = calculate_damage(pikachu, gastrodon, thunderbolt, self.data.type_chart, roll=100)
        self.assertEqual(dmg_ground_imm, 0, "Thunderbolt vs Gastrodon must be 0 due to Ground immunity")

    def test_stab_present_and_absent(self):
        """Test STAB vs non-STAB move on neutral target."""
        garchomp = self.data.pokemon["garchomp"]
        milotic = self.data.pokemon["milotic"]
        # Dragon Claw: Dragon (STAB), Power 80, Physical
        # Strength: Normal (Non-STAB), Power 80, Physical
        dragon_claw = self.data.moves["dragon-claw"]
        strength = self.data.moves["strength"]

        # Dragon Claw gets 1.5x STAB; Strength does not
        dmg_stab = calculate_damage(garchomp, milotic, dragon_claw, self.data.type_chart, roll=100)
        dmg_nostab = calculate_damage(garchomp, milotic, strength, self.data.type_chart, roll=100)

        # base = floor(floor(22 * 80 * 150 / 99) / 50) = floor(2666 / 50) = 53
        # step3 = 55
        # step5 (roll 100) = 55
        # dragon_claw: step6 (STAB x1.5) = floor(55 * 1.5) = 82
        # strength: step6 (no STAB) = 55
        self.assertEqual(dmg_nostab, 55)
        self.assertEqual(dmg_stab, 82)
        self.assertGreater(dmg_stab, dmg_nostab)

    def test_resisted_hit(self):
        """Test a resisted hit (e.g. 0.5x or 0.25x)."""
        lucario = self.data.pokemon["lucario"]
        garchomp = self.data.pokemon["garchomp"]
        dragon_claw = self.data.moves["dragon-claw"]  # Dragon vs Steel/Fighting -> Steel resists Dragon (0.5x)

        # Lucario resists Dragon (0.5x)
        dmg = calculate_damage(garchomp, lucario, dragon_claw, self.data.type_chart, roll=100)
        # Garchomp Dragon Claw vs Lucario:
        # base = floor(floor(22 * 80 * 150 / 90) / 50) = floor(2933 / 50) = 58
        # step3 = 60
        # step5 = 60
        # step6 (STAB 1.5) = floor(60 * 1.5) = 90
        # step7 (0.5x) = floor(90 * 0.5) = 45
        self.assertEqual(dmg, 45)

    def test_crit_ignores_positive_defense_stage(self):
        """A critical hit must ignore the defender's positive defense stages."""
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        earthquake = self.data.moves["earthquake"]

        # Defender Lucario at +2 Defense stage (supports both canonical 'defense' and legacy 'def')
        dmg_normal = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": 2}, is_crit=False, roll=100
        )
        dmg_crit = calculate_damage(
            garchomp, lucario, earthquake, self.data.type_chart,
            defender_stages={"defense": 2}, is_crit=True, roll=100
        )

        # Normal damage is reduced by +2 defense stage (stage 2 = 2.0x defense)
        # D = 90 * 2 = 180
        # base = floor(floor(22 * 100 * 150 / 180) / 50) = floor(1833 / 50) = 36
        # step3 = 38 -> step5 = 38 -> STAB = 57 -> 2x = 114
        self.assertEqual(dmg_normal, 114)
        # Crit ignores +2 defense stage, so damage should be exactly identical to crit without stages (450)
        self.assertEqual(dmg_crit, 450)

    def test_fixed_damage_moves(self):
        """Test fixed damage moves: seismic-toss (level=50), night-shade (level=50),
        sonic-boom (20), dragon-rage (40), and immunities."""
        pikachu = self.data.pokemon["pikachu"]
        lucario = self.data.pokemon["lucario"]
        spiritomb = self.data.pokemon["spiritomb"]

        seismic_toss = self.data.moves["seismic-toss"]
        night_shade = self.data.moves["night-shade"]
        sonic_boom = self.data.moves["sonic-boom"]
        dragon_rage = self.data.moves["dragon-rage"]

        self.assertTrue(is_fixed_damage_move(seismic_toss))
        self.assertTrue(is_fixed_damage_move(night_shade))
        self.assertTrue(is_fixed_damage_move(sonic_boom))
        self.assertTrue(is_fixed_damage_move(dragon_rage))

        # Seismic toss (Fighting type) deals level (50) to Lucario, 0 to Spiritomb (Ghost)
        self.assertEqual(calculate_damage(pikachu, lucario, seismic_toss, self.data.type_chart), 50)
        self.assertEqual(calculate_damage(pikachu, spiritomb, seismic_toss, self.data.type_chart), 0)

        # Night Shade (Ghost type) deals level (50) to Lucario, 0 to Normal type (e.g. Bibarel)
        bibarel = self.data.pokemon["bibarel"]
        self.assertEqual(calculate_damage(pikachu, lucario, night_shade, self.data.type_chart), 50)
        self.assertEqual(calculate_damage(pikachu, bibarel, night_shade, self.data.type_chart), 0)

        # Sonic boom deals 20 to Lucario, 0 to Spiritomb (Normal vs Ghost)
        self.assertEqual(calculate_damage(pikachu, lucario, sonic_boom, self.data.type_chart), 20)
        self.assertEqual(calculate_damage(pikachu, spiritomb, sonic_boom, self.data.type_chart), 0)

        # Dragon rage deals 40 to Lucario
        self.assertEqual(calculate_damage(pikachu, lucario, dragon_rage, self.data.type_chart), 40)

    def test_ohko_moves(self):
        """Test OHKO moves: sheer-cold, fissure, guillotine, horn-drill."""
        pikachu = self.data.pokemon["pikachu"]
        lucario = self.data.pokemon["lucario"]  # Max HP 145 at L50
        staraptor = self.data.pokemon["staraptor"]  # Flying type

        fissure = self.data.moves["fissure"]  # Ground type OHKO
        sheer_cold = self.data.moves["sheer-cold"]  # Ice type OHKO

        self.assertTrue(is_ohko_move(fissure))
        self.assertTrue(is_ohko_move(sheer_cold))

        # Fissure vs Lucario deals Lucario's max HP (145)
        self.assertEqual(calculate_damage(pikachu, lucario, fissure, self.data.type_chart), 145)
        # Fissure vs Staraptor deals 0 because Staraptor is Flying (Ground immunity)
        self.assertEqual(calculate_damage(pikachu, staraptor, fissure, self.data.type_chart), 0)
        # Sheer Cold vs Staraptor deals Staraptor's max HP (160)
        self.assertEqual(calculate_damage(pikachu, staraptor, sheer_cold, self.data.type_chart), 160)

    def test_calculate_damage_with_rng(self):
        """Test random damage calculation with BattleRNG."""
        garchomp = self.data.pokemon["garchomp"]
        lucario = self.data.pokemon["lucario"]
        earthquake = self.data.moves["earthquake"]

        rng = BattleRNG(seed=123)
        dmg, is_crit = calculate_damage_with_rng(garchomp, lucario, earthquake, self.data.type_chart, rng)
        self.assertIsInstance(dmg, int)
        self.assertIsInstance(is_crit, bool)
        # Damage should be within legal bounds: [min roll 85 non-crit 188, max roll 100 crit 450]
        self.assertGreaterEqual(dmg, 188)
        self.assertLessEqual(dmg, 450)


if __name__ == "__main__":
    unittest.main()
