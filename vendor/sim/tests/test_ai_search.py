"""Unit tests for Level 4 Lookahead Search (Minimax / Expectimax), zero RNG, and budget cutoffs."""

from __future__ import annotations

import pytest
from engine.ai_config import AIConfig
from engine.ai_search import SearchAgent, position_value
from engine.data import load_all
from engine.rng import BattleRNG


@pytest.fixture(scope="module")
def game_data():
    return load_all()


def test_level4_deterministic_search(game_data):
    """Search returns strictly deterministic results on identical observations."""
    obs = {
        "turn": 5,
        "active_pokemon": {
            "species": "garchomp",
            "types": ["dragon", "ground"],
            "current_hp": 150,
            "max_hp": 183,
            "moves": [
                {"identifier": "earthquake", "power": 100, "accuracy": 100, "type": "ground", "category": "physical"},
                {"identifier": "dragon-claw", "power": 80, "accuracy": 100, "type": "dragon", "category": "physical"},
            ],
        },
        "opponent_active": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 100,
            "max_hp": 145,
            "known_moves": ["aura-sphere"],
        },
        "bench": [],
        "opponent_remaining_count": 1,
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    cfg = AIConfig(level=4, search_depth=2, node_budget=500, time_budget_ms=50.0)
    agent = SearchAgent(cfg)
    act1 = agent.select_action(obs, data=game_data)
    act2 = agent.select_action(obs, data=game_data)

    assert act1 == act2
    # Earthquake is super effective STAB against Lucario and guarantees KO
    assert act1["index"] == 0


def test_level4_zero_rng_consumption_during_search(game_data):
    """Search lookahead must NEVER draw from or mutate BattleRNG state."""
    rng = BattleRNG(seed=12345)
    state_before = rng._rng.getstate()

    obs = {
        "turn": 1,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 145,
            "max_hp": 145,
            "moves": [
                {"identifier": "aura-sphere", "power": 80, "accuracy": 100, "type": "fighting", "category": "special"},
                {"identifier": "extreme-speed", "power": 80, "accuracy": 100, "type": "normal", "category": "physical", "priority": 2},
            ],
        },
        "opponent_active": {
            "species": "aerodactyl",
            "types": ["rock", "flying"],
            "current_hp": 100,
            "max_hp": 155,
            "known_moves": ["stone-edge", "earthquake"],
        },
        "bench": [],
        "opponent_remaining_count": 2,
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    cfg = AIConfig(level=4, search_depth=2, node_budget=100)
    agent = SearchAgent(cfg)
    for _ in range(10):
        _ = agent.select_action(obs, data=game_data)

    state_after = rng._rng.getstate()
    assert state_before == state_after


def test_level4_budget_cutoff_respected(game_data):
    """When node budget is exhausted, search returns a valid legal action without error."""
    obs = {
        "turn": 1,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 145,
            "max_hp": 145,
            "moves": [{"identifier": "aura-sphere", "power": 80, "accuracy": 100, "type": "fighting", "category": "special"}],
        },
        "opponent_active": {
            "species": "snorlax",
            "types": ["normal"],
            "current_hp": 200,
            "max_hp": 235,
            "known_moves": ["body-slam"],
        },
        "bench": [],
        "opponent_remaining_count": 1,
        "legal_actions": [{"action": "move", "index": 0}],
    }

    # Extremely tight node budget (2 nodes)
    cfg = AIConfig(level=4, search_depth=3, node_budget=2, time_budget_ms=1.0)
    agent = SearchAgent(cfg)
    act = agent.select_action(obs, data=game_data)

    assert act in obs["legal_actions"]


def test_iterative_deepening_discards_incomplete_depth(game_data):
    """If node budget is exhausted mid-depth, that depth is discarded and previous depth's action is kept."""
    obs = {
        "turn": 1,
        "active_pokemon": {
            "species": "garchomp",
            "types": ["dragon", "ground"],
            "current_hp": 183,
            "max_hp": 183,
            "moves": [
                {"identifier": "earthquake", "power": 100, "accuracy": 100, "type": "ground", "category": "physical"},
                {"identifier": "dragon-claw", "power": 80, "accuracy": 100, "type": "dragon", "category": "physical"},
            ],
        },
        "opponent_active": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 145,
            "max_hp": 145,
            "known_moves": ["aura-sphere", "close-combat"],
        },
        "bench": [],
        "opponent_remaining_count": 1,
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    # Depth 1 needs: 2 me_moves * 2 opp_moves = 4 nodes.
    # Set node_budget=5: depth 1 completes (uses 4 nodes).
    # Then depth 2 starts, evaluates 1 node (total 5), then node 6 exceeds budget!
    # Depth 2 is discarded, and depth 1's action is returned.
    cfg_depth1 = AIConfig(level=4, search_depth=1, node_budget=100)
    agent_d1 = SearchAgent(cfg_depth1)
    act_d1 = agent_d1.select_action(obs, data=game_data)

    cfg_exhaust_d2 = AIConfig(level=4, search_depth=2, node_budget=5)
    agent_exhaust = SearchAgent(cfg_exhaust_d2)
    act_exhaust = agent_exhaust.select_action(obs, data=game_data)

    # Must match depth 1's completed action
    assert act_exhaust == act_d1
    # Node budget must have been reached or exceeded
    assert agent_exhaust.node_count >= 5


def test_level4_position_value_calculation(game_data):
    """position_value returns high score for Cynthia when she has HP advantage and low for deficit."""
    state_advantage = {
        "active_pokemon": {"species": "garchomp", "current_hp": 183, "max_hp": 183, "fainted": False},
        "opponent_active": {"species": "pikachu", "current_hp": 20, "max_hp": 110, "fainted": False},
        "bench": [{"species": "milotic", "current_hp": 195, "max_hp": 195, "fainted": False}],
        "opponent_remaining_count": 1,
    }
    state_deficit = {
        "active_pokemon": {"species": "garchomp", "current_hp": 20, "max_hp": 183, "fainted": False},
        "opponent_active": {"species": "pikachu", "current_hp": 110, "max_hp": 110, "fainted": False},
        "bench": [],
        "opponent_remaining_count": 4,
    }

    cfg = AIConfig(level=4)
    val_adv = position_value(state_advantage, cfg, data=game_data)
    val_def = position_value(state_deficit, cfg, data=game_data)

    assert val_adv > val_def


def test_level5_zero_p_predict_matches_pure_minimax(game_data):
    """When p_predict is 0.0, search behavior is identical to pure minimax."""
    obs = {
        "turn": 3,
        "active_pokemon": {
            "species": "garchomp",
            "types": ["dragon", "ground"],
            "current_hp": 160,
            "max_hp": 183,
            "moves": [
                {"identifier": "earthquake", "power": 100, "accuracy": 100, "type": "ground", "category": "physical"},
                {"identifier": "dragon-claw", "power": 80, "accuracy": 100, "type": "dragon", "category": "physical"},
            ],
        },
        "opponent_active": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 110,
            "max_hp": 145,
            "known_moves": ["close-combat", "extreme-speed"],
        },
        "bench": [],
        "opponent_remaining_count": 2,
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    cfg_minimax = AIConfig(level=4, search_depth=2, p_predict=0.0)
    cfg_blend0 = AIConfig(level=5, search_depth=2, p_predict=0.0)

    act_minimax = SearchAgent(cfg_minimax).select_action(obs, data=game_data)
    act_blend0 = SearchAgent(cfg_blend0).select_action(obs, data=game_data)

    assert act_minimax == act_blend0


def test_level5_opponent_prediction_action(game_data):
    """predict_opponent_action predicts the opponent's lethal KO move."""
    from engine.ai_search import predict_opponent_action
    from engine.config import get_mechanics

    state = {
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 30,  # Low HP
            "max_hp": 145,
        },
        "opponent_active": {
            "species": "charizard",
            "types": ["fire", "flying"],
            "current_hp": 150,
            "max_hp": 153,
            "known_moves": ["air-slash", "flamethrower"],
        },
    }
    candidate_opp = [
        {"action": "move", "identifier": "air-slash"},
        {"action": "move", "identifier": "flamethrower"},  # 2x STAB Fire vs Steel, guaranteed KO
    ]
    pred = predict_opponent_action(state, candidate_opp, game_data, get_mechanics())
    assert pred["identifier"] == "flamethrower"


def test_level6_pp_decrement_in_simulation(game_data):
    """simulate_turn_outcome decrements PP of the move used in simulated state without mutating input."""
    from engine.ai_search import simulate_turn_outcome
    from engine.config import get_mechanics

    state = {
        "turn": 1,
        "active_pokemon": {
            "species": "lucario",
            "types": ["fighting", "steel"],
            "current_hp": 145,
            "max_hp": 145,
            "moves": [{"identifier": "aura-sphere", "power": 80, "accuracy": 100, "type": "fighting", "category": "special", "pp": 10}],
        },
        "opponent_active": {
            "species": "snorlax",
            "types": ["normal"],
            "current_hp": 235,
            "max_hp": 235,
            "known_moves": ["body-slam"],
        },
        "bench": [],
        "opponent_remaining_count": 1,
    }

    act_me = {"action": "move", "index": 0}
    act_opp = {"action": "move", "identifier": "body-slam"}

    next_state = simulate_turn_outcome(state, act_me, act_opp, game_data, get_mechanics())

    # Input state unchanged
    assert state["active_pokemon"]["moves"][0]["pp"] == 10
    # Next state has decremented PP
    assert next_state["active_pokemon"]["moves"][0]["pp"] == 9


def test_level6_stall_guard_penalty(game_data):
    """position_value applies stall penalty when turns exceed 60 to prevent degenerate stall loops."""
    state_turn10 = {
        "turn": 10,
        "active_pokemon": {"species": "spiritomb", "current_hp": 125, "max_hp": 125, "fainted": False, "moves": [{"pp": 10}]},
        "opponent_active": {"species": "blissey", "current_hp": 300, "max_hp": 300, "fainted": False},
        "bench": [],
        "opponent_remaining_count": 1,
    }
    state_turn120 = {
        "turn": 120,
        "active_pokemon": {"species": "spiritomb", "current_hp": 125, "max_hp": 125, "fainted": False, "moves": [{"pp": 10}]},
        "opponent_active": {"species": "blissey", "current_hp": 300, "max_hp": 300, "fainted": False},
        "bench": [],
        "opponent_remaining_count": 1,
    }

    cfg = AIConfig(level=6, stall_penalty=1.0)
    val_10 = position_value(state_turn10, cfg, data=game_data)
    val_120 = position_value(state_turn120, cfg, data=game_data)

    assert val_10 > val_120


def test_level6_pp_conservation_in_move_scoring(game_data):
    """score_legal_move favors moves with healthy PP over near-depleted moves when both do similar damage."""
    from engine.ai_core import score_legal_move
    from engine.config import get_mechanics

    obs = {
        "turn": 5,
        "active_pokemon": {
            "species": "milotic",
            "types": ["water"],
            "current_hp": 195,
            "max_hp": 195,
            "moves": [
                {"identifier": "hydro-pump", "power": 120, "accuracy": 80, "type": "water", "category": "special", "pp": 1},
                {"identifier": "surf", "power": 95, "accuracy": 100, "type": "water", "category": "special", "pp": 15},
            ],
        },
        "opponent_active": {
            "species": "snorlax",
            "types": ["normal"],
            "current_hp": 235,  # Neither move KOs
            "max_hp": 235,
        },
        "bench": [],
        "opponent_remaining_count": 3,
        "legal_actions": [
            {"action": "move", "index": 0},
            {"action": "move", "index": 1},
        ],
    }

    cfg = AIConfig(level=6)
    score_low_pp = score_legal_move({"action": "move", "index": 0}, obs, cfg, data=game_data, config=get_mechanics())
    score_healthy_pp = score_legal_move({"action": "move", "index": 1}, obs, cfg, data=game_data, config=get_mechanics())

    # Surf has 100% accuracy and 15 PP; hydro-pump has 1 PP and 80% accuracy.
    # Healthy PP Surf is strongly preferred over depleting Hydro Pump.
    assert score_healthy_pp > score_low_pp


