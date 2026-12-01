"""Tests for CynthiaBot variant loading, attributes, and switch behavior."""

import json
from pathlib import Path
import pytest
from engine.cynthia import CynthiaBot


def test_unknown_variant_raises_file_not_found():
    """Unknown Cynthia variant must fail loudly with FileNotFoundError."""
    with pytest.raises(FileNotFoundError) as exc_info:
        CynthiaBot(variant="non_existent_variant_xyz")

    msg = str(exc_info.value)
    assert "Unknown Cynthia variant 'non_existent_variant_xyz'" in msg
    assert "Available:" in msg
    assert "public" in msg


def test_known_variant_public_loads():
    """Known variant 'public' loads without error."""
    bot = CynthiaBot(variant="public")
    assert bot.variant == "public"
    assert len(bot.team) == 6


def test_variants_load_attributes(tmp_path):
    """Each variant loads its team and stores attributes correctly."""
    repo_root = Path(__file__).resolve().parent.parent
    variants_private_dir = repo_root / "variants_private"

    variants_to_test = [("public", "balanced", True, None)]

    if (variants_private_dir / "aggressive.json").is_file():
        variants_to_test.append(("aggressive", "aggressive", False, None))
    else:
        f_agg = tmp_path / "aggressive.json"
        f_agg.write_text(json.dumps({
            "variant": "aggressive",
            "style": "aggressive",
            "shuffle_lead": False,
            "team": [{"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "crunch"]}] * 6,
        }))
        variants_to_test.append(("aggressive", "aggressive", False, f_agg))

    if (variants_private_dir / "patient.json").is_file():
        variants_to_test.append(("patient", "patient", False, None))
    else:
        f_pat = tmp_path / "patient.json"
        f_pat.write_text(json.dumps({
            "variant": "patient",
            "style": "patient",
            "shuffle_lead": False,
            "team": [{"species": "milotic", "moves": ["surf", "ice-beam", "recover", "toxic"]}] * 6,
        }))
        variants_to_test.append(("patient", "patient", False, f_pat))

    for var, style, shuffle, cfg_path in variants_to_test:
        bot = CynthiaBot(variant=var, config_path=cfg_path)
        assert bot.variant == var
        assert bot.style == style
        assert bot.shuffle_lead is shuffle
        assert len(bot.team) == 6
        assert bot.danger_threshold == 0.6
        assert bot.weak_offense_threshold == 0.4
        assert bot.switch_cooldown_max == 3


def test_tactical_switch_picks_correct_bench_pokemon_by_party_index():
    """CynthiaBot must match candidate bench Pokémon using party index, not bench position.
    
    In this hand-crafted observation:
    - Cynthia active is Grass type, vulnerable to opponent Fire type (2.0x eff, offense 1.0x).
    - Bench has 3 Pokémon:
        Slot 1 (index 1): Grass type (bad matchup)
        Slot 3 (index 3): Fainted
        Slot 5 (index 5): Water type (great matchup against Fire)
    - Legal switch actions are index 1 and index 5 (index 5 > len(bench)).
    The old bug would either IndexError on bench[5] or pick bench[0].
    With the fix, CynthiaBot correctly evaluates slot 5 as best and switches to index 5.
    """
    bot = CynthiaBot(variant="public")
    bot.cooldown = 0

    observation = {
        "turn": 2,
        "active_pokemon": {
            "species": "tangrowth",
            "types": ["grass"],
            "current_hp": 80,
            "max_hp": 100,
            "moves": [{"type": "normal", "power": 40, "accuracy": 100}],
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire"],
            "hp_percent": 100.0,
        },
        "bench": [
            {
                "index": 1,
                "species": "meganium",
                "types": ["grass"],
                "current_hp": 100,
                "max_hp": 100,
                "fainted": False,
                "moves": [{"type": "normal", "power": 40}],
            },
            {
                "index": 3,
                "species": "blastoise",
                "types": ["water"],
                "current_hp": 0,
                "max_hp": 100,
                "fainted": True,
                "moves": [{"type": "water", "power": 90}],
            },
            {
                "index": 5,
                "species": "feraligatr",
                "types": ["water"],
                "current_hp": 100,
                "max_hp": 100,
                "fainted": False,
                "moves": [{"type": "water", "power": 90}],
            },
        ],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "switch", "index": 1},
            {"action": "switch", "index": 5},
        ],
    }

    action = bot.choose_move(observation)
    assert action == {"action": "switch", "index": 5}
    assert bot.cooldown == bot.switch_cooldown_max


def test_forced_switch_picks_correct_bench_pokemon_by_party_index():
    """Forced switch (no move actions) evaluates the right candidate using party index."""
    bot = CynthiaBot(variant="public")

    observation = {
        "turn": 3,
        "active_pokemon": {
            "species": "tangrowth",
            "types": ["grass"],
            "current_hp": 0,
            "max_hp": 100,
            "moves": [],
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire"],
            "hp_percent": 100.0,
        },
        "bench": [
            {
                "index": 1,
                "species": "meganium",
                "types": ["grass"],
                "current_hp": 100,
                "max_hp": 100,
                "fainted": False,
                "moves": [{"type": "normal", "power": 40}],
            },
            {
                "index": 4,
                "species": "feraligatr",
                "types": ["water"],
                "current_hp": 100,
                "max_hp": 100,
                "fainted": False,
                "moves": [{"type": "water", "power": 90}],
            },
        ],
        "legal_actions": [
            {"action": "switch", "index": 1},
            {"action": "switch", "index": 4},
        ],
    }

    action = bot.choose_move(observation)
    assert action == {"action": "switch", "index": 4}


def test_opponent_at_10_percent_hp_picks_ko_move():
    """With an opponent at 10% HP, Cynthia picks the move that achieves a sure KO."""
    bot = CynthiaBot(variant="public")

    # Snorlax max HP is 235, 10% HP is ~24 HP
    observation = {
        "turn": 4,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 145,
            "max_hp": 145,
            "moves": [
                {"identifier": "quick-attack", "type": "normal", "power": 40, "accuracy": 100, "category": "physical", "pp": 30},
                {"identifier": "aura-sphere", "type": "fighting", "power": 80, "accuracy": None, "category": "special", "pp": 20},
            ],
        },
        "opponent_active": {
            "species": "snorlax",
            "types": ["normal"],
            "hp_percent": 10.0,
        },
        "bench": [],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    action = bot.choose_move(observation)
    assert action == {"action": "move", "index": 1}


def test_prefers_priority_ko_move_when_slower():
    """She prefers a priority KO move when it secures a sure KO (+0.3 bonus)."""
    bot = CynthiaBot(variant="public")

    # Opponent Aerodactyl (faster) at low HP (15 HP)
    # Move 0: Flash Cannon (power 80, priority 0, sure KO: score ~1.5)
    # Move 1: Extreme Speed (power 80, priority 2, sure KO: score ~1.8)
    observation = {
        "turn": 5,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 145,
            "max_hp": 145,
            "moves": [
                {"identifier": "flash-cannon", "type": "steel", "power": 80, "accuracy": 100, "category": "special", "priority": 0, "pp": 10},
                {"identifier": "extreme-speed", "type": "normal", "power": 80, "accuracy": 100, "category": "physical", "priority": 2, "pp": 5},
            ],
        },
        "opponent_active": {
            "species": "aerodactyl",
            "types": ["rock", "flying"],
            "hp_percent": 10.0,
        },
        "bench": [],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    action = bot.choose_move(observation)
    assert action == {"action": "move", "index": 1}


def test_aggressive_style_never_returns_voluntary_switch_while_damaging_move_exists(tmp_path):
    """Aggressive style Cynthia skips voluntary switching even under severe danger."""
    repo_root = Path(__file__).resolve().parent.parent
    agg_file = repo_root / "variants_private" / "aggressive.json"
    if agg_file.is_file():
        bot = CynthiaBot(variant="aggressive")
    else:
        tmp_agg = tmp_path / "aggressive.json"
        tmp_agg.write_text(json.dumps({
            "variant": "aggressive",
            "style": "aggressive",
            "shuffle_lead": False,
            "team": [{"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "crunch"]}] * 6,
        }))
        bot = CynthiaBot(variant="aggressive", config_path=tmp_agg)
    bot.cooldown = 0

    observation = {
        "turn": 2,
        "active_pokemon": {
            "species": "tangrowth",
            "types": ["grass"],
            "current_hp": 30,
            "max_hp": 100,
            "moves": [
                {"identifier": "earthquake", "type": "ground", "power": 100, "accuracy": 100, "category": "physical", "pp": 10}
            ],
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire", "flying"],
            "hp_percent": 100.0,
        },
        "bench": [
            {
                "index": 1,
                "species": "vaporeon",
                "types": ["water"],
                "current_hp": 200,
                "max_hp": 200,
                "fainted": False,
                "moves": [{"identifier": "surf", "type": "water", "power": 95}],
            }
        ],
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "switch", "index": 1},
        ],
    }

    action = bot.choose_move(observation)
    assert action == {"action": "move", "index": 0}


def test_team_for_seed_deterministic(tmp_path):
    """Same seed gives the exact same team order twice."""
    var_file = tmp_path / "shuffled.json"
    bot_base = CynthiaBot(variant="public")
    var_file.write_text(json.dumps({
        "variant": "shuffled",
        "shuffle_lead": True,
        "team": [dict(p) for p in bot_base.team],
    }))
    bot = CynthiaBot(config_path=var_file)
    order1 = [p["species"] for p in bot.team_for_seed(42)]
    order2 = [p["species"] for p in bot.team_for_seed(42)]
    assert order1 == order2


def test_team_for_seed_diversity(tmp_path):
    """Across seeds 0..19 at least 3 different first Pokemon appear."""
    var_file = tmp_path / "shuffled.json"
    bot_base = CynthiaBot(variant="public")
    var_file.write_text(json.dumps({
        "variant": "shuffled",
        "shuffle_lead": True,
        "team": [dict(p) for p in bot_base.team],
    }))
    bot = CynthiaBot(config_path=var_file)
    first_mons = {bot.team_for_seed(s)[0]["species"] for s in range(20)}
    assert len(first_mons) >= 3


def test_team_for_seed_shuffle_lead_false(tmp_path):
    """A variant with shuffle_lead false never changes order."""
    var_file = tmp_path / "unshuffled.json"
    bot_base = CynthiaBot(variant="public")
    var_file.write_text(json.dumps({
        "variant": "unshuffled",
        "shuffle_lead": False,
        "team": [dict(p) for p in bot_base.team],
    }))
    bot = CynthiaBot(config_path=var_file)
    canonical = [p["species"] for p in bot.team]
    for s in range(20):
        assert [p["species"] for p in bot.team_for_seed(s)] == canonical


def test_all_personality_variants_load_and_have_distinct_configs():
    """All 5 personality variants (public, offensive, defensive, status, speed) load legally and differ in configuration."""
    variants = ["public", "offensive", "defensive", "status", "speed"]
    bots = {}
    for var in variants:
        bot = CynthiaBot(variant=var)
        assert bot.variant == var
        assert len(bot.team) == 6
        assert bot.ai_config.level >= 1
        bots[var] = bot

    # Offensive has higher aggression than defensive
    assert bots["offensive"].ai_config.aggression > bots["defensive"].ai_config.aggression

    # Defensive has lower switch threshold (switches more readily) than offensive
    assert bots["defensive"].ai_config.switch_threshold < bots["offensive"].ai_config.switch_threshold

    # Status variant has highest status_weight
    assert bots["status"].ai_config.status_weight > bots["offensive"].ai_config.status_weight

    # Speed variant has highest priority_weight
    assert bots["speed"].ai_config.priority_weight > bots["defensive"].ai_config.priority_weight


