"""Tests for tools/combinatorics.py and tools/build_stats.py and their assets.

Reads assets/stats.json and assets/combinatorics.json (run the tools first), recomputes the
team-space numbers from vendor/sim data and data/candidates.json (no sqlite needed), and
cross-checks the knapsack DP against brute force on a tiny synthetic table.
"""
import json
import random
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import combinatorics as comb  # noqa: E402

STATS = REPO / "assets" / "stats.json"
COMB = REPO / "assets" / "combinatorics.json"

REQUIRED_TOP_KEYS = [
    "generated_at", "battles", "actions", "sessions", "throughput", "final", "fresh_pool_G",
    "per_lead_public", "luck_split", "baselines", "progress", "policy", "facts", "combinatorics",
]


@pytest.fixture(scope="module")
def stats():
    if not STATS.exists():
        pytest.skip("assets/stats.json not built; run tools/build_stats.py")
    with open(STATS, encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture(scope="module")
def comb_json(stats):
    return stats["combinatorics"]


# ---------------------------------------------------------------------------
# stats.json structure and internal consistency
# ---------------------------------------------------------------------------
def test_stats_has_all_top_keys(stats):
    missing = [k for k in REQUIRED_TOP_KEYS if k not in stats]
    assert not missing, f"missing keys: {missing}"


def test_battle_split_sums_to_grand_total(stats):
    b = stats["battles"]
    assert sum(b["split"].values()) == b["grand_total"]
    # Actions ingest is live (new runs land during a session), so only require a floor.
    assert b["grand_total"] >= 101_854_177


def test_by_kind_shards_match_local_plus_actions(stats):
    b = stats["battles"]
    shards = sum(v["shards"] for v in b["by_kind"].values())
    assert shards == b["split"]["local_S2_S3"] + b["split"]["actions"]


def test_by_kind_s1_column_matches_s1_reconstruction(stats):
    b = stats["battles"]
    s1 = sum(v["s1_reconstructed"] for v in b["by_kind"].values())
    assert s1 == b["split"]["S1_reconstructed"] == 4_335_980


def test_actions_new_matches_split(stats):
    assert stats["actions"]["battles_counted"] == stats["battles"]["split"]["actions"]
    by_prefix = stats["actions"]["by_name_prefix"]
    assert sum(v["battles_new"] for v in by_prefix.values()) == stats["battles"]["split"]["actions"]


def test_actions_minutes_and_jobs(stats):
    a = stats["actions"]
    # Live counter: at least the 37 runs / 761 jobs / 5372.3 min recorded when this test was written.
    assert a["runs"] >= 37
    assert a["jobs"] >= 761
    assert a["minutes"] >= 5372.3 - 0.1


def test_sessions_s1_matches_split(stats):
    s = stats["sessions"]
    assert s["S1_reconstructed_battles"] == stats["battles"]["split"]["S1_reconstructed"]
    assert s["sqlite_battles_total"] >= sum(v["sqlite_battles"] for v in s["by_stage"].values()) - 1


def test_final_team_is_legal_and_scores_match_report(stats):
    f = stats["final"]
    assert f["team_hash"] == "e96a4919c79cee4d"
    assert f["validator"]["legal"] is True, f["validator"]["errors"]
    sc = f["scores"]
    assert sc["L"] == 96.51
    assert sc["public"] == 89.86
    assert sc["aggressive"] == 99.98
    assert sc["patient"] == 99.67
    assert sc["R"] == 86.12
    assert f["holdout"]["seed_start"] == 20_000_000
    assert f["holdout"]["n_per_variant_tier1"] == 50_000


def test_fresh_pool_and_leads(stats):
    g = stats["fresh_pool_G"]
    assert g["team_hash"] == "e96a4919c79cee4d"
    assert abs(g["G"] - 0.72286) < 1e-5
    assert set(stats["per_lead_public"]) == {"spiritomb", "roserade", "gastrodon", "lucario", "milotic", "garchomp"}


def test_baselines_and_policy_placeholder(stats):
    base = stats["baselines"]
    assert base["N"] == 300
    names = [t["name"] for t in base["teams"]]
    assert "shiroanon/MEOMEOW" in names
    policy = stats["policy"]
    assert set(policy) >= {"holdout", "policy_ab", "luck", "cotune", "tune_best"}
    # holdout.json is written by the Actions S6 holdout job; until it lands the key is null, not missing
    assert policy["holdout"] is None or {"results", "paired_pick_vs_e96a49", "seeds"} <= set(policy["holdout"])
    assert policy["luck"] is None or "P" in policy["luck"]


def test_embedded_combinatorics_matches_asset(comb_json):
    with open(COMB, encoding="utf-8") as f:
        assert json.load(f)["legal_species"] == comb_json["legal_species"]


# ---------------------------------------------------------------------------
# Combinatorics: exact numbers
# ---------------------------------------------------------------------------
def test_legal_species_counts(comb_json):
    assert comb_json["legal_species"]["count"] == 458
    assert comb_json["legal_species"]["with_4_legal_supported_moves"] == 443


def test_pruned_counts(comb_json):
    assert comb_json["pruned"]["species"] == 83
    assert comb_json["pruned"]["sets"] == 292
    assert comb_json["pruned"]["cost_mismatch_vs_costs_csv"] == 0


def test_full_space_is_large_and_consistent(comb_json):
    space = int(comb_json["full_team_space"]["team_space"]["exact"])
    assert space > 10**20
    assert comb_json["full_team_space"]["team_space"]["sci"].startswith("1.27 x 10^47")
    assert space == 720 * int(comb_json["full_team_space"]["sum_of_products_of_ordered_movesets"]["exact"])


def test_pruned_space_consistent(comb_json):
    p = comb_json["pruned"]
    assert int(p["team_space"]["exact"]) == 720 * int(p["sum_of_products_of_set_counts"]["exact"])


def test_recomputed_numbers_match_asset(comb_json):
    """Recompute the team-space numbers from the organizers' data (no sqlite)."""
    data = comb.load_sim_data()
    cands = comb.load_candidates()
    fresh = comb.team_space_numbers(data, cands)
    assert fresh["legal_species"]["count"] == comb_json["legal_species"]["count"]
    assert fresh["legal_species"]["with_4_legal_supported_moves"] == 443
    assert fresh["six_species_sets_cost_le_40"]["count"]["exact"] == comb_json["six_species_sets_cost_le_40"]["count"]["exact"]
    assert fresh["full_team_space"]["team_space"]["exact"] == comb_json["full_team_space"]["team_space"]["exact"]
    assert fresh["pruned"]["team_space"]["exact"] == comb_json["pruned"]["team_space"]["exact"]


def test_fun_lines(comb_json):
    fun = comb_json["fun"]
    assert fun["brute_force"]["battles_per_team"] == 3000
    assert fun["brute_force"]["battles_per_second"] == 716
    years = float(fun["brute_force"]["years"])
    assert 1e40 < years < 2e40
    assert fun["fraction_simulated"]["unique_teams"] == comb_json["checked"]["unique_teams_total"]


def test_moveset_formulas():
    assert comb.unordered_moveset_count(4) == 1
    assert comb.ordered_moveset_count(4) == 24
    assert comb.unordered_moveset_count(6) == 15
    assert comb.ordered_moveset_count(6) == 360
    assert comb.unordered_moveset_count(3) == 0
    assert comb.ordered_moveset_count(3) == 0


def test_sci_format():
    assert comb.sci(0) == "0"
    assert comb.sci(7) == "7.00 x 10^0"
    assert comb.sci(126789120299444475402803703031436808939393515520) == "1.27 x 10^47"


def test_stage_mapping_rules():
    assert comb.stage_of("S1_B_cyn_noswitch_ds") == "S1"
    assert comb.stage_of("A_eval_smoke") == "S1"
    assert comb.stage_of("D_pool") == "S1"
    assert comb.stage_of("S2_race1") == "S2"
    assert comb.stage_of("S3_C_fillers_gen0_r1") == "S3"
    assert comb.stage_of("S4_moveorder") == "S4"
    assert comb.stage_of("S5_G") == "S5"
    assert comb.stage_of("S6_tune") == "S6"
    assert comb.stage_of("smoke") == "other"
    assert comb.stage_of("official_x") == "other"


# ---------------------------------------------------------------------------
# DP vs brute force on a tiny synthetic table
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("seed", [0, 1, 2, 3, 4])
def test_dp_matches_bruteforce_small(seed):
    rng = random.Random(seed)
    items = [(rng.randint(1, 6), rng.randint(0, 5)) for _ in range(9)]
    for team_size, budget in [(3, 10), (2, 7), (4, 14)]:
        dp = comb.count_teams_dp(items, team_size=team_size, budget=budget)
        bf = comb.count_teams_bruteforce(items, team_size=team_size, budget=budget)
        assert dp == bf, (seed, team_size, budget, dp, bf)


def test_dp_known_tiny_case():
    # 4 species, costs 1,2,3,4, weights 2,3,5,7, team of 2 with budget 5:
    # pairs with cost <= 5: (1,2),(1,3),(1,4),(2,3) -> counts 4, weighted 6+10+14+15=45
    items = [(1, 2), (2, 3), (3, 5), (4, 7)]
    assert comb.count_teams_dp(items, team_size=2, budget=5) == (4, 45)


# ---------------------------------------------------------------------------
# README facts block (tools/build_stats.py facts_section)
# ---------------------------------------------------------------------------
def test_facts_team_costs_and_bst(stats):
    team = stats["facts"]["team"]
    cost = {m["species"]: m["cost"] for m in team["members"]}
    assert cost == {"slaking": 13, "marill": 2, "garchomp": 11, "delibird": 4, "gliscor": 9, "azurill": 1}
    assert team["total_cost"] == 40
    slaking = next(m for m in team["members"] if m["species"] == "slaking")
    assert slaking["bst"] == 670


def test_facts_exploits_and_where_we_lose(stats):
    f = stats["facts"]
    assert f["exploits"]["fire_punch_first_public_pp"] == -28.5
    assert f["exploits"]["pillar_loss_pp"] == [25, 42]
    assert f["exploits"]["scout_loss_pp"] == [23, 42]
    assert f["babies_public_gain_pp"] == round(stats["final"]["scores"]["public"] - 85.23, 1) == 4.6
    w = f["where_we_lose"]
    assert w["garchomp_lead_pct"] == stats["per_lead_public"]["garchomp"] == 83.9
    assert w["crit_miss_share_pct"] == 63
    assert w["ceiling_L"] == 98.7


def test_facts_glowup_rows_are_increasing(stats):
    rows = stats["facts"]["glowup"]
    assert [r["best_L"] for r in rows][:2] == [69.2, 90.6]
    assert all(a["best_L"] < b["best_L"] for a, b in zip(rows, rows[1:]))
    assert rows[-1]["best_L"] == stats["final"]["scores"]["L"]
    assert stats["facts"]["replay"]["seed"] == 1000


def test_curated_facts_appear_in_their_sources():
    """A quoted figure whose source text has changed must fail here, not drift silently."""
    import importlib
    bs = importlib.import_module("build_stats")
    for key, spec in bs.CURATED_FACTS.items():
        assert spec["needle"] in (REPO / spec["source"]).read_text(encoding="utf-8"), key
