"""Tests for the Cynthia's Gauntlet data layer and team validator."""

import unittest
from collections import Counter
from pathlib import Path

from engine.data import (
    GameData,
    Pokemon,
    Move,
    TypeChart,
    get_unsupported_moves,
    is_move_supported,
    load_all,
    supported_moves,
    type_effectiveness,
)
from engine.validator import validate_team


class TestDataLayer(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Load dataset once for test suite
        cls.data_dir = Path("cynthia_data")
        cls.data = load_all(cls.data_dir)

    def test_counts(self):
        """Check exact counts: 505 Pokémon and 467 moves."""
        self.assertEqual(len(self.data.pokemon), 505, "Expected exactly 505 Pokémon rows")
        self.assertEqual(len(self.data.moves), 467, "Expected exactly 467 moves rows")
        self.assertEqual(len(self.data.costs), 505, "Expected exactly 505 cost rows")
        # 17 types in Gen 4 -> 17 * 17 = 289 combinations
        self.assertEqual(len(self.data.type_chart._chart), 289, "Expected 289 type chart pairs")

    def test_type_effectiveness_multiplication(self):
        """Check type_effectiveness(electric, [water, flying]) == 4x."""
        eff = type_effectiveness("electric", ["water", "flying"], type_chart=self.data.type_chart)
        self.assertAlmostEqual(eff, 4.0, places=4, msg="Electric vs [Water, Flying] should be 4x")

        # Test single type effectiveness
        self.assertAlmostEqual(type_effectiveness("electric", ["water"], self.data.type_chart), 2.0)
        self.assertAlmostEqual(type_effectiveness("electric", ["flying"], self.data.type_chart), 2.0)
        self.assertAlmostEqual(type_effectiveness("electric", ["ground"], self.data.type_chart), 0.0)

    def test_steel_resists_ghost_and_dark(self):
        """Check that in Gen 4, Steel resists Ghost and Dark (0.5x each)."""
        ghost_vs_steel = type_effectiveness("ghost", ["steel"], type_chart=self.data.type_chart)
        dark_vs_steel = type_effectiveness("dark", ["steel"], type_chart=self.data.type_chart)
        self.assertAlmostEqual(ghost_vs_steel, 0.5, places=4, msg="Steel must resist Ghost in Gen 4 (0.5x)")
        self.assertAlmostEqual(dark_vs_steel, 0.5, places=4, msg="Steel must resist Dark in Gen 4 (0.5x)")

    def test_stat_changes_parsing(self):
        """Check proper parsing of semicolon-separated stat_changes."""
        ancient_power = self.data.moves.get("ancient-power")
        self.assertIsNotNone(ancient_power)
        sc = {item.stat: item.stages for item in ancient_power.stat_changes}
        self.assertEqual(sc, {"attack": 1, "defense": 1, "sp_atk": 1, "sp_def": 1, "speed": 1})
        self.assertEqual(ancient_power.stat_chance, 10)

        screech = self.data.moves.get("screech")
        self.assertIsNotNone(screech)
        sc_screech = {item.stat: item.stages for item in screech.stat_changes}
        self.assertEqual(sc_screech, {"defense": -2})

    def test_learnsets_methods_parsing(self):
        """Check proper parsing of pipe-separated methods in learnsets."""
        methods = self.data.learnset_details.get(("abomasnow", "blizzard"))
        self.assertIsNotNone(methods)
        self.assertIn("level-up", methods)
        self.assertIn("machine", methods)

    def test_supported_moves(self):
        """Check supported_moves returns exactly 205 moves under the relaxed support rule with drain, recoil, and multi-hit."""
        supp = supported_moves(self.data)
        # Standard pure damage moves should be supported
        self.assertIn("earthquake", supp)
        self.assertIn("surf", supp)
        self.assertIn("brick-break", supp)
        self.assertIn("extreme-speed", supp)
        self.assertIn("stone-edge", supp)

        # Implemented fixed-damage and OHKO moves must be supported
        implemented_special = [
            "sonic-boom", "dragon-rage", "seismic-toss", "night-shade",
            "guillotine", "horn-drill", "fissure", "sheer-cold"
        ]
        for m in implemented_special:
            self.assertIn(m, supp, f"Implemented special move '{m}' should be supported")

        # Chance-based secondary effects on target are NOT banned under relaxed rule
        self.assertIn("thunderbolt", supp)  # 10% paralysis
        self.assertIn("ice-beam", supp)  # 10% freeze
        self.assertIn("flamethrower", supp)  # 10% burn
        self.assertIn("sludge-bomb", supp)  # 30% poison
        self.assertIn("shadow-ball", supp)  # 20% sp_def -1 (< 100%)
        self.assertIn("psychic", supp)  # 10% sp_def -1 (< 100%)
        self.assertIn("rock-slide", supp)  # 30% flinch (< 100%)
        self.assertIn("ancient-power", supp)  # 10% user stat boosts
        self.assertIn("silver-wind", supp)  # 10% user stat boosts

        # Drain, recoil, and multi-hit moves are now SUPPORTED
        self.assertIn("giga-drain", supp)
        self.assertIn("absorb", supp)
        self.assertIn("mega-drain", supp)
        self.assertIn("leech-life", supp)
        self.assertIn("drain-punch", supp)
        self.assertIn("brave-bird", supp)
        self.assertIn("double-edge", supp)
        self.assertIn("flare-blitz", supp)
        self.assertIn("take-down", supp)
        self.assertIn("wood-hammer", supp)
        self.assertIn("head-smash", supp)
        self.assertIn("bullet-seed", supp)
        self.assertIn("icicle-spear", supp)
        self.assertIn("double-kick", supp)
        self.assertIn("bonemerang", supp)
        self.assertIn("fury-swipes", supp)
        self.assertIn("rock-blast", supp)

        # Explicitly banned moves (dream-eater, triple-kick, beat-up stay banned)
        self.assertNotIn("dream-eater", supp)
        self.assertNotIn("triple-kick", supp)
        self.assertNotIn("beat-up", supp)

        # Moves with unmodelled effects, user benefits when ignored, healing must be unsupported
        self.assertNotIn("counter", supp)
        self.assertNotIn("swords-dance", supp)  # status category
        self.assertNotIn("close-combat", supp)  # user stat penalties (benefit if ignored)
        self.assertNotIn("superpower", supp)  # user stat penalties
        self.assertNotIn("overheat", supp)  # user stat penalties
        self.assertNotIn("draco-meteor", supp)  # user stat penalties
        self.assertNotIn("leaf-storm", supp)  # user stat penalties
        self.assertNotIn("roost", supp)  # healing > 0
        self.assertNotIn("fake-out", supp)  # conditional / 100% flinch
        self.assertNotIn("icy-wind", supp)  # 100% target stat drop
        self.assertNotIn("mud-slap", supp)  # 100% target stat drop
        self.assertNotIn("rock-tomb", supp)  # 100% target stat drop
        self.assertNotIn("mud-shot", supp)  # 100% target stat drop
        self.assertNotIn("hidden-power", supp)  # special typing unmodelled
        self.assertNotIn("struggle", supp)  # learnable_in_gen4 == 0

        # Exact supported count: 467 total - 266 unsupported = 201 supported
        self.assertEqual(len(supp), 201, "Expected exactly 201 supported moves")

    def test_supported_moves_effect_categories_and_special_handling_whitelist(self):
        """Every supported move's effect_category must be in {damage, damage-ailment, damage-lower,
        damage-raise, damage-heal, ohko} and no supported move may have needs_special_handling outside the whitelist."""
        allowed_categories = {"damage", "damage-ailment", "damage-lower", "damage-raise", "damage-heal", "ohko"}
        whitelisted_special = {
            "sonic-boom", "dragon-rage", "seismic-toss", "night-shade",
            "guillotine", "horn-drill", "fissure", "sheer-cold"
        }
        supp = supported_moves(self.data)
        self.assertEqual(len(supp), 201)
        for m_id in supp:
            m = self.data.moves[m_id]
            self.assertIn(
                m.effect_category,
                allowed_categories,
                f"Supported move '{m_id}' has unexpected effect_category '{m.effect_category}'"
            )
            if m.needs_special_handling:
                self.assertIn(
                    m_id,
                    whitelisted_special,
                    f"Supported move '{m_id}' has needs_special_handling=True but is not whitelisted"
                )

    def test_unsupported_json_agrees_with_rule(self):
        """Verify that config/unsupported_moves.json exactly agrees with the programmatic relaxed rule criteria."""
        conditional_moves = {
            "fake-out", "sucker-punch", "focus-punch", "dream-eater", "snore", "last-resort",
            "explosion", "self-destruct", "eruption", "water-spout", "hyper-beam", "giga-impact",
            "blast-burn", "hydro-cannon", "frenzy-plant", "roar-of-time", "rock-wrecker",
            "solar-beam", "sky-attack", "razor-wind", "skull-bash", "fly", "dig", "dive",
            "bounce", "shadow-force", "outrage", "thrash", "petal-dance", "uproar", "rollout",
            "ice-ball", "fury-cutter", "facade", "pursuit", "avalanche", "revenge", "payback",
            "assurance", "brine", "knock-off", "thief", "covet", "weather-ball", "beat-up",
            "triple-kick", "jump-kick", "wake-up-slap", "smelling-salts", "vital-throw",
            "magma-storm", "bind", "wrap", "clamp", "fire-spin", "sand-tomb", "whirlpool",
            "high-jump-kick", "false-swipe"
        }
        implemented_special_moves = {
            "sonic-boom", "dragon-rage", "seismic-toss", "night-shade",
            "guillotine", "horn-drill", "fissure", "sheer-cold"
        }
        allowed_categories = {"damage", "damage-ailment", "damage-lower", "damage-raise", "damage-heal", "ohko"}

        rule_unsupported = set()
        for m in self.data.moves.values():
            ident = m.identifier.strip().lower()
            if m.category == "status":
                rule_unsupported.add(ident)
            elif m.effect_category not in allowed_categories:
                rule_unsupported.add(ident)
            elif m.healing > 0:
                rule_unsupported.add(ident)
            elif ident in conditional_moves:
                rule_unsupported.add(ident)
            elif ident == "hidden-power":
                rule_unsupported.add(ident)
            elif not m.learnable_in_gen4:
                rule_unsupported.add(ident)
            elif m.needs_special_handling and ident not in implemented_special_moves:
                rule_unsupported.add(ident)
            elif m.effect_category == "damage-raise" and any(sc.stages < 0 for sc in m.stat_changes):
                rule_unsupported.add(ident)
            elif m.flinch_chance >= 100:
                rule_unsupported.add(ident)
            elif m.effect_category == "damage-lower" and m.stat_chance >= 100:
                rule_unsupported.add(ident)

        json_unsupported = get_unsupported_moves()

        self.assertEqual(
            json_unsupported,
            rule_unsupported,
            f"Mismatch between config/unsupported_moves.json and rule: "
            f"diff={json_unsupported ^ rule_unsupported}"
        )

    def test_every_type_has_at_least_five_supported_moves(self):
        """Every Gen 4 type must have at least 5 supported moves."""
        supp = supported_moves(self.data)
        type_counts = Counter(self.data.moves[m_id].type for m_id in supp)
        gen4_types = {
            "normal", "fire", "water", "grass", "electric", "ice",
            "fighting", "poison", "ground", "flying", "psychic", "bug",
            "rock", "ghost", "dragon", "steel", "dark"
        }
        for t in gen4_types:
            count = type_counts.get(t, 0)
            self.assertGreaterEqual(
                count, 5,
                f"Type '{t}' has only {count} supported moves; expected at least 5."
            )

    def test_cynthia_variant_moves_supported(self):
        """Every move across Cynthia's team variants must pass is_move_supported."""
        from engine.cynthia import CYNTHIA_PUBLIC_TEAM, CynthiaBot
        for pokemon in CYNTHIA_PUBLIC_TEAM:
            for move in pokemon["moves"]:
                self.assertTrue(
                    is_move_supported(move),
                    f"Cynthia public team {pokemon['species']} move '{move}' is not supported."
                )

        bot = CynthiaBot(variant="public")
        for pokemon in bot.team:
            for move in pokemon["moves"]:
                self.assertTrue(
                    is_move_supported(move),
                    f"Cynthia bot variant move '{move}' is not supported."
                )


class TestTeamValidator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all("cynthia_data")
        # Known-good legal team with cost = 40 (Lucario 9, Medicham 6, Quagsire 7, Bibarel 6, Staraptor 8, Pikachu 4)
        # All moves are supported pure damage moves legal in Gen 4.
        cls.known_good_team = [
            {
                "pokemon": "lucario",
                "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "brick-break"]
            },
            {
                "pokemon": "medicham",
                "moves": ["brick-break", "drain-punch", "strength", "swift"]
            },
            {
                "pokemon": "quagsire",
                "moves": ["earthquake", "surf", "aqua-tail", "stone-edge"]
            },
            {
                "pokemon": "bibarel",
                "moves": ["surf", "strength", "aqua-tail", "pluck"]
            },
            {
                "pokemon": "staraptor",
                "moves": ["aerial-ace", "wing-attack", "pluck", "u-turn"]
            },
            {
                "pokemon": "pikachu",
                "moves": ["quick-attack", "shock-wave", "brick-break", "slam"]
            }
        ]

    def test_accepts_known_good_team(self):
        """Validator must accept the constructed known-good team."""
        is_legal, errors = validate_team(self.known_good_team, data=self.data)
        self.assertTrue(is_legal, f"Known-good team was rejected with errors: {errors}")
        self.assertEqual(errors, [])

    def test_rejects_duplicate_species(self):
        """Validator must reject teams with duplicate species."""
        bad_team = [dict(p) for p in self.known_good_team]
        # Replace slot 6 with a duplicate of slot 1 (lucario)
        bad_team[5] = {
            "pokemon": "lucario",
            "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "brick-break"]
        }
        is_legal, errors = validate_team(bad_team, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("duplicate" in err.lower() for err in errors), f"Errors: {errors}")

    def test_rejects_legendaries_and_mythicals(self):
        """Validator must reject Legendary and Mythical Pokémon."""
        bad_team_leg = [dict(p) for p in self.known_good_team]
        # Replace slot 6 with Mewtwo (Legendary)
        bad_team_leg[5] = {
            "pokemon": "mewtwo",
            "moves": ["aura-sphere", "earthquake", "psycho-cut", "brick-break"]
        }
        is_legal, errors = validate_team(bad_team_leg, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("legendary" in err.lower() for err in errors), f"Errors: {errors}")

        # Replace slot 6 with Mew (Mythical)
        bad_team_myth = [dict(p) for p in self.known_good_team]
        bad_team_myth[5] = {
            "pokemon": "mew",
            "moves": ["aura-sphere", "earthquake", "surf", "dragon-pulse"]
        }
        is_legal, errors = validate_team(bad_team_myth, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("mythical" in err.lower() for err in errors), f"Errors: {errors}")

    def test_rejects_alternate_forms(self):
        """Validator must reject alternate forms (only base forms allowed)."""
        bad_team = [dict(p) for p in self.known_good_team]
        # Replace slot 6 with Rotom-Wash (alternate form)
        bad_team[5] = {
            "pokemon": "rotom-wash",
            "moves": ["thunderbolt", "shadow-ball", "hydro-pump", "thunder-wave"]
        }
        is_legal, errors = validate_team(bad_team, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("alternate form" in err.lower() for err in errors), f"Errors: {errors}")

    def test_rejects_illegal_move_not_in_learnset(self):
        """Validator must reject a move that the Pokémon cannot learn in Gen 4."""
        bad_team = [dict(p) for p in self.known_good_team]
        # Give Pikachu a move it cannot learn in Gen 4: hydro-pump
        bad_team[5] = {
            "pokemon": "pikachu",
            "moves": ["quick-attack", "shock-wave", "hydro-pump", "slam"]
        }
        is_legal, errors = validate_team(bad_team, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("cannot learn" in err.lower() for err in errors), f"Errors: {errors}")

    def test_rejects_team_over_budget(self):
        """Validator must reject a team exceeding the budget cap."""
        # Cynthia's team costs 55 points, which exceeds 40 points
        cynthia_team = [
            {"pokemon": "spiritomb", "moves": ["dark-pulse", "shadow-ball", "silver-wind", "psychic"]},
            {"pokemon": "roserade", "moves": ["energy-ball", "sludge-bomb", "shadow-ball", "extrasensory"]},
            {"pokemon": "gastrodon", "moves": ["surf", "earthquake", "ice-beam", "sludge-bomb"]},
            {"pokemon": "lucario", "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "shadow-ball"]},
            {"pokemon": "milotic", "moves": ["surf", "ice-beam", "recover", "dragon-pulse"]},
            {"pokemon": "garchomp", "moves": ["dragon-claw", "earthquake", "brick-break", "stone-edge"]},
        ]
        is_legal, errors = validate_team(cynthia_team, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("exceeds the budget cap" in err.lower() for err in errors), f"Errors: {errors}")

    def test_rejects_unsupported_move(self):
        """Validator must reject a team containing an unsupported move."""
        bad_team = [dict(p) for p in self.known_good_team]
        # Bibarel with Return (Return is unsupported)
        bad_team[3] = {
            "pokemon": "bibarel",
            "moves": ["surf", "strength", "return", "pluck"]
        }
        is_legal, errors = validate_team(bad_team, data=self.data)
        self.assertFalse(is_legal)
        self.assertTrue(any("unsupported" in err.lower() for err in errors), f"Errors: {errors}")

    def test_validator_rejects_each_banned_move(self):
        """Validator must reject each banned move from config/unsupported_moves.json."""
        banned_moves = get_unsupported_moves()
        self.assertEqual(len(banned_moves), 266)

        for banned_move in banned_moves:
            bad_team = [dict(p) for p in self.known_good_team]
            # Replace 4th move of slot 1 (lucario) with banned_move
            bad_team[0] = {
                "pokemon": "lucario",
                "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", banned_move]
            }
            is_legal, errors = validate_team(bad_team, data=self.data)
            self.assertFalse(
                is_legal,
                f"Validator should have rejected banned move '{banned_move}', but team was accepted."
            )
            self.assertTrue(
                any("unsupported" in err.lower() for err in errors),
                f"Expected 'unsupported' error for banned move '{banned_move}', got: {errors}"
            )


if __name__ == "__main__":
    unittest.main()
