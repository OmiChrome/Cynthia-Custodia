"""Tests for single-sourced budget_cap and validator mechanics constants."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from engine.config import (
    get_mechanics,
    load_mechanics_config,
    reset_mechanics,
    set_mechanics_path,
)
from engine.data import load_all
from engine.validator import calculate_team_cost, validate_team


class TestValidatorBudget(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_all()
        cls.mechanics_path = Path(__file__).resolve().parent.parent / "config" / "mechanics.json"
        with open(cls.mechanics_path, "r", encoding="utf-8") as f:
            cls.base_mechanics = json.load(f)

        # Fixed 40-point team:
        # Lucario (9) + Medicham (6) + Quagsire (7) + Bibarel (6) + Staraptor (8) + Pikachu (4) = 40 pts
        cls.fixed_40_team = [
            {"species": "lucario", "moves": ["aura-sphere", "dragon-pulse", "extreme-speed", "brick-break"]},
            {"species": "medicham", "moves": ["brick-break", "drain-punch", "strength", "swift"]},
            {"species": "quagsire", "moves": ["earthquake", "surf", "aqua-tail", "stone-edge"]},
            {"species": "bibarel", "moves": ["surf", "strength", "aqua-tail", "pluck"]},
            {"species": "staraptor", "moves": ["aerial-ace", "wing-attack", "pluck", "u-turn"]},
            {"species": "pikachu", "moves": ["quick-attack", "shock-wave", "brick-break", "slam"]},
        ]

    def tearDown(self):
        # Always restore default mechanics path and cache after each test
        reset_mechanics()

    def test_fixed_team_cost_is_exactly_40(self):
        """Verify that the test team cost calculates to exactly 40 points."""
        cost = calculate_team_cost(self.fixed_40_team, data=self.data)
        self.assertEqual(cost, 40)

    def test_dynamic_budget_cap_30_rejects_40_point_team(self):
        """When budget_cap is set to 30 in a temporary copy of mechanics.json,
        validate_team() must reject the 40-point team."""
        data_30 = dict(self.base_mechanics)
        data_30["budget_cap"] = 30

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump(data_30, tmp)
            tmp_path = tmp.name

        try:
            set_mechanics_path(tmp_path)
            self.assertEqual(get_mechanics().budget_cap, 30)

            # validate_team(budget_cap=None) defaults to config value (30)
            is_legal, errors = validate_team(self.fixed_40_team, data=self.data)
            self.assertFalse(is_legal)
            self.assertTrue(
                any("exceeds the budget cap of 30" in err for err in errors),
                f"Expected budget cap 30 error, got: {errors}",
            )
        finally:
            set_mechanics_path(None)
            Path(tmp_path).unlink(missing_ok=True)

    def test_dynamic_budget_cap_50_accepts_40_point_team(self):
        """When budget_cap is set to 50 in a temporary copy of mechanics.json,
        validate_team() must accept the 40-point team."""
        data_50 = dict(self.base_mechanics)
        data_50["budget_cap"] = 50

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump(data_50, tmp)
            tmp_path = tmp.name

        try:
            set_mechanics_path(tmp_path)
            self.assertEqual(get_mechanics().budget_cap, 50)

            is_legal, errors = validate_team(self.fixed_40_team, data=self.data)
            self.assertTrue(is_legal, f"Expected team to be legal under 50 cap, got errors: {errors}")
            self.assertEqual(errors, [])
        finally:
            set_mechanics_path(None)
            Path(tmp_path).unlink(missing_ok=True)

    def test_dynamic_team_size_and_moves_per_pokemon_single_sourced(self):
        """Team size and moves per pokemon must also be single-sourced from mechanics config."""
        # Test team_size = 5
        data_mod = dict(self.base_mechanics)
        data_mod["team_size"] = 5

        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as tmp:
            json.dump(data_mod, tmp)
            tmp_path = tmp.name

        try:
            set_mechanics_path(tmp_path)
            self.assertEqual(get_mechanics().team_size, 5)

            # A 6-member team should now fail because team_size is 5
            is_legal, errors = validate_team(self.fixed_40_team, data=self.data)
            self.assertFalse(is_legal)
            self.assertTrue(any("must have exactly 5 Pokémon" in err for err in errors))
        finally:
            set_mechanics_path(None)
            Path(tmp_path).unlink(missing_ok=True)

    def test_no_literal_40_cap_in_code(self):
        """Grep engine/ and ui/ code (py and js) for literal 40 used as a budget cap or cost limit.
        Fails if any hardcoded 40 cap is found."""
        root_dir = Path(__file__).resolve().parent.parent
        scan_dirs = [root_dir / "engine", root_dir / "ui"]

        # Disallowed patterns indicating 40 used as a budget cap, fallback, or cost ceiling
        cap_patterns = [
            re.compile(r'\bbudget.*40\b', re.IGNORECASE),
            re.compile(r'\bcap.*40\b', re.IGNORECASE),
            re.compile(r'\b40.*cap\b', re.IGNORECASE),
            re.compile(r'\b40.*budget\b', re.IGNORECASE),
            re.compile(r'["\']budget_cap["\']\s*:\s*40\b'),
            re.compile(r'\bDEFAULT_BUDGET_CAP\b'),
            re.compile(r'\bbudget_cap\s*=\s*40\b'),
            re.compile(r'\bcap\s*=\s*40\b'),
            re.compile(r'\?\?\s*40\b'),
            re.compile(r'\|\|\s*40\b'),
        ]

        violations = []

        for d in scan_dirs:
            for ext in ("*.py", "*.js"):
                for file_path in d.rglob(ext):
                    # Skip static data embed/cache files and vendor libraries (e.g. lenis.min.js)
                    if "data_embed" in file_path.name or "data_cache" in file_path.name or "lenis" in file_path.name:
                        continue

                    try:
                        content = file_path.read_text(encoding="utf-8", errors="ignore")
                    except Exception:
                        continue

                    for line_no, line in enumerate(content.splitlines(), start=1):
                        stripped = line.strip()
                        # Skip pure comment lines if they don't contain cap definitions
                        for pat in cap_patterns:
                            if pat.search(stripped):
                                violations.append(f"{file_path.relative_to(root_dir)}:{line_no}: {stripped}")
                                break

        self.assertEqual(
            violations,
            [],
            f"Found hardcoded 40 used as a cap in engine/ui code:\n" + "\n".join(violations),
        )


if __name__ == "__main__":
    unittest.main()
