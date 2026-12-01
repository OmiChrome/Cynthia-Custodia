"""Unit tests for Level 3 Smart Switching, Closer protection, and Hysteresis."""

from __future__ import annotations

import pytest
from engine.ai_config import AIConfig, PRESET_BALANCED
from engine.ai_core import (
    compute_matchup,
    score_switch_action,
    should_tactical_switch,
)
from engine.cynthia import CynthiaBot
from engine.data import load_all


@pytest.fixture(scope="module")
def game_data():
    return load_all()


def test_level3_closer_preservation_early_game(game_data):
    """Early in the battle (opp_remaining >= 3), closer sweeper (Garchomp) is not pivoted into heavy threat."""
    # Active Tangrowth (Grass) is threatened by Charizard (Fire).
    # Bench has:
    # - Milotic (Water, bulky, resists Fire)
    # - Garchomp (Closer, Dragon/Ground, takes neutral damage from Fire/Flying)
    obs = {
        "turn": 2,
        "opponent_remaining_count": 5,
        "active_pokemon": {
            "species": "tangrowth",
            "types": ["grass"],
            "current_hp": 60,
            "max_hp": 100,
            "moves": [{"type": "normal", "power": 40, "accuracy": 100}],
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire", "flying"],
            "hp_percent": 100.0,
            "known_moves": ["flamethrower", "air-slash"],
        },
        "bench": [
            {
                "index": 1,
                "species": "milotic",
                "types": ["water"],
                "current_hp": 195,
                "max_hp": 195,
                "fainted": False,
                "moves": [{"identifier": "surf", "type": "water", "power": 90, "accuracy": 100}],
            },
            {
                "index": 5,
                "species": "garchomp",
                "types": ["dragon", "ground"],
                "current_hp": 183,
                "max_hp": 183,
                "fainted": False,
                "moves": [{"identifier": "stone-edge", "type": "rock", "power": 100, "accuracy": 80}],
            },
        ],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "switch", "index": 1},
            {"action": "switch", "index": 5},
        ],
    }

    ai_cfg = AIConfig(level=3, style="balanced", closer_species="garchomp")
    best_switch = should_tactical_switch(obs, ai_cfg, data=game_data)
    assert best_switch is not None
    # Milotic is chosen as the defensive pivot, preserving Garchomp
    assert best_switch["index"] == 1


def test_level3_never_switch_when_active_guarantees_ko(game_data):
    """Never switch out if the current active Pokémon has a guaranteed KO on the opponent."""
    # Lucario is at 20 HP facing Charizard at 15 HP.
    # Charizard threatens Lucario, but Lucario has ExtremeSpeed / Aura Sphere which guarantees a KO!
    obs = {
        "turn": 3,
        "opponent_remaining_count": 4,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 20,
            "max_hp": 145,
            "moves": [
                {"identifier": "extreme-speed", "type": "normal", "power": 80, "accuracy": 100, "priority": 2},
            ],
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire", "flying"],
            "hp_percent": 10.0,  # ~15 HP, guaranteed KO
            "known_moves": ["flamethrower"],
        },
        "bench": [
            {
                "index": 1,
                "species": "milotic",
                "types": ["water"],
                "current_hp": 195,
                "max_hp": 195,
                "fainted": False,
                "moves": [{"identifier": "surf", "type": "water", "power": 90, "accuracy": 100}],
            },
        ],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "switch", "index": 1},
        ],
    }

    ai_cfg = AIConfig(level=3, style="balanced")
    switch_choice = should_tactical_switch(obs, ai_cfg, data=game_data)
    # Tactical switch must be rejected because Lucario has an instant KO
    assert switch_choice is None


def test_level3_hysteresis_switch_cooldown():
    """CynthiaBot enforces switch cooldown to eliminate ping-pong switching."""
    bot = CynthiaBot(variant="public")
    bot.cooldown = 2  # Active cooldown

    obs = {
        "turn": 3,
        "active_pokemon": {
            "species": "tangrowth",
            "types": ["grass"],
            "current_hp": 50,
            "max_hp": 100,
            "moves": [{"identifier": "vine-whip", "power": 35, "accuracy": 100, "type": "grass", "category": "physical"}],
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire"],
            "hp_percent": 100.0,
            "known_moves": ["flamethrower"],
        },
        "bench": [
            {
                "index": 1,
                "species": "milotic",
                "types": ["water"],
                "current_hp": 195,
                "max_hp": 195,
                "fainted": False,
                "moves": [{"identifier": "surf", "power": 90, "accuracy": 100, "type": "water", "category": "special"}],
            },
        ],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "switch", "index": 1},
        ],
    }

    action = bot.choose_move(obs)
    # Because cooldown > 0, tactical switch is blocked, cooldown decrements to 1
    assert action["action"] == "move"
    assert bot.cooldown == 1
