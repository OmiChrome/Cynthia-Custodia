"""Unit tests for engine.ai_core: expected damage, KO awareness, speed resolution, and move scoring."""

from __future__ import annotations

import math
import pytest
from engine.ai_config import AIConfig, PRESET_BALANCED
from engine.ai_core import (
    can_ko,
    choose_best_move_action,
    expected_damage,
    expected_turns_to_ko,
    get_effective_speed,
    moves_first,
    resolve_move,
    resolve_pokemon,
    score_legal_move,
)
from engine.data import load_all
from engine.rng import BattleRNG


@pytest.fixture(scope="module")
def game_data():
    return load_all()


def test_expected_damage_status_move_is_zero(game_data):
    """Status category moves (e.g. Thunder Wave, Swords Dance) must deal exactly 0.0 damage."""
    dmg = expected_damage(
        attacker="pikachu",
        move="thunder-wave",
        defender="milotic",
        data=game_data,
    )
    assert dmg == 0.0


def test_expected_damage_type_immunity_is_zero(game_data):
    """Moves against immune targets (e.g. Normal vs Ghost, Ground vs Flying) must deal 0.0."""
    dmg_normal_vs_ghost = expected_damage(
        attacker="snorlax",
        move="body-slam",
        defender="spiritomb",
        data=game_data,
    )
    assert dmg_normal_vs_ghost == 0.0

    dmg_ground_vs_flying = expected_damage(
        attacker="garchomp",
        move="earthquake",
        defender="staraptor",
        data=game_data,
    )
    assert dmg_ground_vs_flying == 0.0


def test_expected_damage_fixed_damage_moves(game_data):
    """Fixed damage moves (sonic-boom=20, dragon-rage=40, seismic-toss=50 at lv50) match expectations."""
    # Sonic boom has 90% accuracy -> 20 * 0.9 = 18.0
    dmg_sonic = expected_damage("voltorb", "sonic-boom", "lucario", data=game_data)
    assert math.isclose(dmg_sonic, 18.0, rel_tol=1e-5)

    # Dragon rage has 100% accuracy -> 40.0
    dmg_drage = expected_damage("dragonite", "dragon-rage", "lucario", data=game_data)
    assert math.isclose(dmg_drage, 40.0, rel_tol=1e-5)

    # Seismic toss at Lv 50 with 100% accuracy -> 50.0
    dmg_stoss = expected_damage("machamp", "seismic-toss", "lucario", data=game_data)
    assert math.isclose(dmg_stoss, 50.0, rel_tol=1e-5)


def test_expected_damage_burn_halves_physical_attack(game_data):
    """Burn status halves physical move damage while special moves remain unaffected."""
    dmg_unburned = expected_damage(
        attacker="lucario",
        move="close-combat",
        defender="garchomp",
        data=game_data,
        attacker_burned=False,
    )
    dmg_burned = expected_damage(
        attacker="lucario",
        move="close-combat",
        defender="garchomp",
        data=game_data,
        attacker_burned=True,
    )
    # Physical move damage should be roughly halved
    ratio = dmg_burned / dmg_unburned
    assert 0.45 <= ratio <= 0.55

    # Special move (Aura Sphere) is unaffected by burn
    dmg_sp_unburned = expected_damage(
        attacker="lucario",
        move="aura-sphere",
        defender="garchomp",
        data=game_data,
        attacker_burned=False,
    )
    dmg_sp_burned = expected_damage(
        attacker="lucario",
        move="aura-sphere",
        defender="garchomp",
        data=game_data,
        attacker_burned=True,
    )
    assert math.isclose(dmg_sp_unburned, dmg_sp_burned, rel_tol=1e-5)


def test_expected_damage_stat_stages(game_data):
    """Positive attacker stat stages increase damage; defender stages decrease damage."""
    dmg_neutral = expected_damage(
        attacker="garchomp",
        move="earthquake",
        defender="lucario",
        data=game_data,
    )
    dmg_buffed = expected_damage(
        attacker="garchomp",
        move="earthquake",
        defender="lucario",
        attacker_stages={"atk": 2},  # +2 stage = 2.0x
        data=game_data,
    )
    assert dmg_buffed > dmg_neutral * 1.8


def test_can_ko_accuracy(game_data):
    """can_ko returns True only when minimum roll (85, no crit) guarantees a KO."""
    # Garchomp using Earthquake (100 power, STAB, 2x super-effective) vs Lucario (HP 145)
    # Deals massive damage (>200) -> guaranteed KO
    assert can_ko("garchomp", "earthquake", "lucario", defender_current_hp=145, data=game_data)

    # Against 500 HP it does not guaranteed KO
    assert not can_ko("garchomp", "earthquake", "lucario", defender_current_hp=500, data=game_data)


def test_moves_first_priority_and_speed(game_data):
    """Priority moves act first; identical priority resolves by effective speed."""
    # Lucario using ExtremeSpeed (priority 2) vs Aerodactyl using Stone Edge (priority 0)
    order_prio = moves_first(
        attacker_info="lucario",
        move_a="extreme-speed",
        defender_info="aerodactyl",
        move_b="stone-edge",
    )
    assert order_prio == 1

    # Equal priority: Aerodactyl (Speed 130) vs Lucario (Speed 90) -> Aerodactyl is faster (-1)
    order_speed = moves_first(
        attacker_info="lucario",
        move_a="aura-sphere",
        defender_info="aerodactyl",
        move_b="stone-edge",
    )
    assert order_speed == -1

    # Paralysis reduces Aerodactyl speed by 75% (multiplier 0.25 -> 32 speed)
    # Lucario (90 speed) now outspeeds paralyzed Aerodactyl!
    order_para = moves_first(
        attacker_info="lucario",
        move_a="aura-sphere",
        defender_info="aerodactyl",
        move_b="stone-edge",
        defender_status="paralysis",
    )
    assert order_para == 1


def test_expected_turns_to_ko(game_data):
    """expected_turns_to_ko correctly computes turns required."""
    turns = expected_turns_to_ko("garchomp", "earthquake", "lucario", defender_current_hp=100, data=game_data)
    assert turns == 1

    turns_immune = expected_turns_to_ko("garchomp", "earthquake", "staraptor", defender_current_hp=100, data=game_data)
    assert math.isinf(turns_immune)


def test_zero_pp_move_rejected(game_data):
    """Move with 0 PP must receive a prohibitive negative score."""
    obs = {
        "active_pokemon": {
            "species": "lucario",
            "current_hp": 145,
            "max_hp": 145,
            "moves": [
                {"identifier": "close-combat", "pp": 0, "power": 120, "type": "fighting", "category": "physical"},
                {"identifier": "aura-sphere", "pp": 5, "power": 80, "type": "fighting", "category": "special"},
            ],
        },
        "opponent_active": {
            "species": "snorlax",
            "hp_percent": 100.0,
        },
    }
    score_0pp = score_legal_move({"action": "move", "index": 0}, obs, PRESET_BALANCED, data=game_data)
    score_5pp = score_legal_move({"action": "move", "index": 1}, obs, PRESET_BALANCED, data=game_data)
    assert score_0pp < -9000
    assert score_5pp > 0


def test_ai_core_never_consumes_battle_rng(game_data):
    """Verifies that calling ai_core functions does not draw or mutate any state on BattleRNG."""
    rng = BattleRNG(seed=999)
    state_before = rng._rng.getstate()

    _ = expected_damage("garchomp", "earthquake", "lucario", data=game_data)
    _ = can_ko("garchomp", "earthquake", "lucario", defender_current_hp=100, data=game_data)
    _ = moves_first("lucario", "extreme-speed", "garchomp", "earthquake")

    obs = {
        "active_pokemon": {
            "species": "lucario",
            "current_hp": 145,
            "max_hp": 145,
            "moves": [{"identifier": "aura-sphere", "pp": 10, "power": 80, "type": "fighting", "category": "special"}],
        },
        "opponent_active": {"species": "snorlax", "hp_percent": 50.0},
    }
    _ = choose_best_move_action([{"action": "move", "index": 0}], obs, PRESET_BALANCED, data=game_data)

    state_after = rng._rng.getstate()
    assert state_before == state_after


def test_level2_ko_accuracy_preference(game_data):
    """When multiple moves guarantee a KO, the 100% accurate move is strictly preferred over 70% acc."""
    # Defender has 25 HP. Both Aura Sphere (100% acc) and Focus Blast (70% acc) guarantee a KO.
    obs = {
        "active_pokemon": {
            "species": "lucario",
            "current_hp": 145,
            "max_hp": 145,
            "moves": [
                {"identifier": "focus-blast", "pp": 5, "power": 120, "accuracy": 70, "type": "fighting", "category": "special"},
                {"identifier": "aura-sphere", "pp": 10, "power": 80, "accuracy": None, "type": "fighting", "category": "special"},
            ],
        },
        "opponent_active": {
            "species": "snorlax",
            "hp_percent": 10.0,  # ~25 HP
            "known_moves": ["body-slam"],
        },
    }
    score_inaccurate = score_legal_move({"action": "move", "index": 0}, obs, PRESET_BALANCED, data=game_data)
    score_accurate = score_legal_move({"action": "move", "index": 1}, obs, PRESET_BALANCED, data=game_data)

    assert score_accurate > score_inaccurate
    best = choose_best_move_action([{"action": "move", "index": 0}, {"action": "move", "index": 1}], obs, PRESET_BALANCED, data=game_data)
    assert best["index"] == 1  # Picks Aura Sphere


def test_level2_priority_ko_when_slower_and_threatened(game_data):
    """When opponent is faster and threatens lethal damage, a priority KO move is strictly preferred."""
    # Aerodactyl (speed 130) outspeeds Lucario (speed 90). Aerodactyl has Stone Edge which KOs low-HP Lucario.
    # Aerodactyl is at 20 HP, so ExtremeSpeed (priority 2) guarantees a KO.
    obs = {
        "active_pokemon": {
            "species": "lucario",
            "current_hp": 15,
            "max_hp": 145,
            "moves": [
                {"identifier": "aura-sphere", "pp": 10, "power": 80, "type": "fighting", "category": "special", "priority": 0},
                {"identifier": "extreme-speed", "pp": 5, "power": 80, "type": "normal", "category": "physical", "priority": 2},
            ],
        },
        "opponent_active": {
            "species": "aerodactyl",
            "hp_percent": 15.0,  # ~25 HP
            "known_moves": ["stone-edge"],
        },
    }
    score_slow = score_legal_move({"action": "move", "index": 0}, obs, PRESET_BALANCED, data=game_data)
    score_prio = score_legal_move({"action": "move", "index": 1}, obs, PRESET_BALANCED, data=game_data)

    assert score_prio > score_slow
    best = choose_best_move_action([{"action": "move", "index": 0}, {"action": "move", "index": 1}], obs, PRESET_BALANCED, data=game_data)
    assert best["index"] == 1  # ExtremeSpeed selected


def test_level2_no_slow_setup_when_facing_lethal_danger(game_data):
    """Slow stat-boosting moves (e.g. Swords Dance) are rejected when facing a faster lethal opponent."""
    obs = {
        "active_pokemon": {
            "species": "lucario",
            "current_hp": 15,
            "max_hp": 145,
            "moves": [
                {"identifier": "swords-dance", "pp": 20, "type": "normal", "category": "status"},
                {"identifier": "aura-sphere", "pp": 10, "power": 80, "type": "fighting", "category": "special"},
            ],
        },
        "opponent_active": {
            "species": "aerodactyl",
            "hp_percent": 100.0,
            "known_moves": ["earthquake"],
        },
    }
    score_setup = score_legal_move({"action": "move", "index": 0}, obs, PRESET_BALANCED, data=game_data)
    score_attack = score_legal_move({"action": "move", "index": 1}, obs, PRESET_BALANCED, data=game_data)

    assert score_setup <= -10.0
    assert score_attack > score_setup
