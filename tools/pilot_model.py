#!/usr/bin/env python3
"""Exact replica of the default player policy (vendor/sim/engine/baseline_policy.choose_move).

`pilot_decide(obs) -> action dict` is a PURE function of the observation dict that
`Battle.observation("a")` produces. It does not import ai_search / ai_core / baseline_policy /
policy. It only uses engine.data (tables), engine.damage.calculate_damage (the damage formula),
engine.stats (stat formulas, stage tables) and engine.config (mechanics constants). Everything
the pilot does is re-written below, with the same arithmetic in the same order, so that
floating-point ties (the 100-HP cap, lowest-slot tie-breaks) come out bit-identical.

Pilot decision (baseline_policy.choose_move, BASELINE_CONFIG = level 3, search_depth 1,
node_budget 50, p_predict 0, aggression 1, closer garchomp, danger 0.6, weak_offense 0.4,
style "balanced"):

  1. No legal action -> struggle.
  2. No move action but switches (forced replacement after a faint) -> argmax of
     score_switch_action(is_forced=True); ties -> lowest bench index.
  3. Only struggle -> struggle.
  4. Otherwise SearchAgent(depth 1):
       candidates for us  = every legal move (ascending slot) + tactical switch (if any);
       candidates for them = the opponent's KNOWN moves (sorted), or [tackle] if none known;
       value(a_me)        = min over a_opp of position_value(simulate_turn_outcome(...));
       choice             = max value, ties -> moves before switches, then lowest index.
     The node budget (50) can never bind at depth 1 (at most 5 x 4 = 20 root nodes), so it is
     not modelled. predict_opponent_action only affects p_predict > 0 and is not modelled.

Key rule of the search: position_value reads the opponent's HP as `current_hp` from the
simulated copy, defaulting to 100 (simulate_turn_outcome) or 0 (position_value). Because the
observation has no opponent `current_hp`, a Cynthia mon that was NOT hit in the simulated turn
counts as fainted (the "phantom KO"), while a hit one is 100-HP-dummy HP. This is reproduced
exactly, not "fixed".

Functions are documented with the vendor line they mirror. Run
`python tools/pilot_model.py --selftest` for a smoke test.
"""
from __future__ import annotations

import copy
import functools
import math
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
if str(VENDOR) not in sys.path:  # only for the engine's tables and formulas
    sys.path.insert(0, str(VENDOR))

from engine.damage import (  # noqa: E402  (damage formula, fixed/OHKO move tables)
    FIXED_DAMAGE_MOVES,
    LEVEL_BASED_DAMAGE_MOVES,
    OHKO_MOVES,
    calculate_damage,
)
from engine.data import load_all  # noqa: E402
from engine.config import get_mechanics  # noqa: E402
from engine.stats import (  # noqa: E402
    STAT_TO_STAGE,
    accuracy_stage_multiplier,
    calc_stats,
    stage_multiplier,
)

_DATA = None
_CFG = None


def data():
    global _DATA
    if _DATA is None:
        _DATA = load_all(VENDOR / "cynthia_data")
    return _DATA


def mech():
    global _CFG
    if _CFG is None:
        _CFG = get_mechanics()
    return _CFG


# Pilot parameters (AIConfig defaults + BASELINE_CONFIG overrides).
PILOT = dict(
    level=3, search_depth=1, node_budget=50, p_predict=0.0,
    danger_threshold=0.6, weak_offense_threshold=0.4, style="balanced",
    closer_species="garchomp", aggression=1.0, priority_weight=1.0,
    endgame_closer_weight=1.0, stall_penalty=0.5, switch_cooldown=3,
)


# ---------------------------------------------------------------------------
# Resolution helpers (mirror ai_core.resolve_pokemon / resolve_move)
# ---------------------------------------------------------------------------

def _species_obj(species: str):
    """Pokemon object for a species id (vendor resolve_pokemon uses data.pokemon)."""
    p = data().pokemon.get(str(species).strip().lower())
    if p is None:
        raise KeyError(f"unknown species {species!r}")
    return p


def _stats_of(mon: Dict[str, Any], pkmn) -> Dict[str, int]:
    """resolve_pokemon: the observation's `stats` dict wins if it has 'hp', else calc_stats."""
    st = mon.get("stats")
    if st and isinstance(st, dict) and "hp" in st:
        return dict(st)
    return calc_stats(pkmn, level=50, iv=mech().iv, ev=mech().ev)


def _move(m: Any):
    """resolve_move: data move by identifier, else a DummyMove-like record built from the dict.

    Dummy records (e.g. "assumed-fire") use the fields the dict carries, with the
    DummyMove defaults: priority 0, drain 0, pp 15, crit_rate 0, min/max hits 1.
    """
    if isinstance(m, SimpleNamespace):
        return m
    if isinstance(m, dict):
        ident = m.get("identifier") or m.get("name") or ""
        obj = data().moves.get(ident.strip().lower()) if ident else None
        if obj is not None:
            return obj
        return SimpleNamespace(
            identifier=ident or "synthetic", name=ident or "synthetic",
            type=m.get("type", "normal"), category=m.get("category", "physical"),
            power=m.get("power"), accuracy=m.get("accuracy", 100),
            priority=m.get("priority", 0), drain=m.get("drain", 0),
            pp=m.get("pp", 15), crit_rate=m.get("crit_rate", 0), min_hits=1, max_hits=1,
        )
    if isinstance(m, str):
        obj = data().moves.get(m.strip().lower())
        if obj is not None:
            return obj
        return SimpleNamespace(
            identifier=m or "synthetic", name=m or "synthetic", type="normal",
            category="physical", power=50, accuracy=100, priority=0, drain=0, pp=15,
            crit_rate=0, min_hits=1, max_hits=1,
        )
    return m  # already a Move object


def _frozen(d: Optional[Dict[str, int]]) -> Tuple[Tuple[str, int], ...]:
    return tuple(sorted((d or {}).items()))


def _move_key(m) -> Tuple:
    return (m.identifier, m.type, m.category, m.power, m.accuracy, getattr(m, "crit_rate", 0) or 0,
            getattr(m, "min_hits", 1), getattr(m, "max_hits", 1))


# ---------------------------------------------------------------------------
# expected_damage (ai_core.expected_damage), memoized on immutable keys
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=400_000)
def _expected_damage_cached(atk_sp: str, def_sp: str, mkey: Tuple, atk_st: Tuple, def_st: Tuple, burned: bool) -> float:
    ident, mtype, mcat, mpower, macc, mcrit, mmin, mmax = mkey
    atk = _species_obj(atk_sp)
    dfn = _species_obj(def_sp)
    m = SimpleNamespace(identifier=ident, name=ident, type=mtype, category=mcat, power=mpower,
                        accuracy=macc, crit_rate=mcrit, min_hits=mmin, max_hits=mmax)
    # The vendor's Move objects carry more fields, but damage only reads these. Real Move
    # objects are passed through the same path (see _expected_damage below for the key).
    return _expected_damage_core(atk, m, dfn, dict(atk_st), dict(def_st), burned)


def expected_damage(attacker: Any, move: Any, defender: Any,
                    attacker_stages: Optional[Dict[str, int]] = None,
                    defender_stages: Optional[Dict[str, int]] = None,
                    attacker_burned: bool = False) -> float:
    """Public wrapper: species ids (or obs dicts) and move dicts/identifiers in, float out."""
    atk_sp = attacker["species"] if isinstance(attacker, dict) else attacker
    def_sp = defender["species"] if isinstance(defender, dict) else defender
    m = _move(move)
    return _expected_damage_cached(str(atk_sp).strip().lower(), str(def_sp).strip().lower(), _move_key(m),
                                   _frozen(attacker_stages), _frozen(defender_stages), bool(attacker_burned))


def _expected_damage_core(atk, m, dfn, atk_stages, def_stages, burned) -> float:
    """Line-by-line port of ai_core.expected_damage (level 50, no crit stage)."""
    cfg = mech()
    dt = data().type_chart
    # Status moves deal 0 direct damage
    if m.category == "status":
        return 0.0
    # Type immunity check
    eff = dt.type_effectiveness(m.type, dfn.types)
    if eff <= 0.0:
        return 0.0
    move_id = m.identifier.strip().lower()
    if move_id in FIXED_DAMAGE_MOVES:
        base_dmg = FIXED_DAMAGE_MOVES[move_id]
        acc = 1.0 if m.accuracy is None else (m.accuracy / 100.0)
        return float(base_dmg * acc)
    if move_id in LEVEL_BASED_DAMAGE_MOVES:
        acc = 1.0 if m.accuracy is None else (m.accuracy / 100.0)
        return float(50 * acc)
    if move_id in OHKO_MOVES:
        def_stats = calc_stats(dfn, level=50, iv=cfg.iv, ev=cfg.ev)
        acc = cfg.ohko_accuracy / 100.0
        return float(def_stats["hp"] * acc)
    power = m.power or 0
    if power <= 0:
        return 0.0
    total_crit_stage = max(0, getattr(m, "crit_rate", 0) + 0)
    idx = min(len(cfg.crit_stage_probabilities) - 1, total_crit_stage)
    crit_prob = cfg.crit_stage_probabilities[idx]
    sum_dmg = 0.0
    roll_min, roll_max = cfg.damage_roll_min, cfg.damage_roll_max
    roll_count = roll_max - roll_min + 1
    for r in range(roll_min, roll_max + 1):
        dmg_normal = calculate_damage(attacker=atk, defender=dfn, move=m, type_chart=dt,
                                      attacker_stages=atk_stages, defender_stages=def_stages,
                                      attacker_burned=burned, is_crit=False, roll=r, level=50, config=cfg)
        dmg_crit = calculate_damage(attacker=atk, defender=dfn, move=m, type_chart=dt,
                                    attacker_stages=atk_stages, defender_stages=def_stages,
                                    attacker_burned=burned, is_crit=True, roll=r, level=50, config=cfg)
        sum_dmg += (1.0 - crit_prob) * dmg_normal + crit_prob * dmg_crit
    avg_single_hit = sum_dmg / roll_count
    min_hits = getattr(m, "min_hits", 1) or 1
    max_hits = getattr(m, "max_hits", 1) or 1
    if max_hits > 1:
        expected_hits = float(min_hits) if min_hits == max_hits else 3.0
    else:
        expected_hits = 1.0
    raw_acc = m.accuracy
    if raw_acc is None:
        eff_acc = 1.0
    else:
        acc_stage = (atk_stages or {}).get("acc", 0) - (def_stages or {}).get("eva", 0)
        eff_acc = math.floor(raw_acc * accuracy_stage_multiplier(acc_stage)) / 100.0
        eff_acc = max(0.0, min(1.0, eff_acc))
    return eff_acc * expected_hits * avg_single_hit


def can_ko_85(atk, m, dfn, defender_current_hp: int) -> bool:
    """ai_core.can_ko(min_roll=85) with no stages: guaranteed-KO test on the 85 roll (no crit)."""
    cfg = mech()
    min_dmg = calculate_damage(attacker=atk, defender=dfn, move=m, type_chart=data().type_chart,
                               attacker_stages=None, defender_stages=None, attacker_burned=False,
                               is_crit=False, roll=85, level=50, config=cfg)
    min_hits = getattr(m, "min_hits", 1) or 1
    return (min_dmg * min_hits) >= defender_current_hp


def get_effective_speed(mon: Dict[str, Any], stages: Optional[Dict[str, int]], status: Optional[str]) -> int:
    """ai_core.get_effective_speed on an observation dict (or a Pokemon-object path, same numbers)."""
    cfg = mech()
    pk = _species_obj(mon["species"])
    stats = _stats_of(mon, pk)
    base_spe = stats.get("spe", 100)
    spe_stage = (stages or {}).get(STAT_TO_STAGE.get("spe", "spe"), (stages or {}).get("spe", 0))
    eff = math.floor(base_spe * stage_multiplier(spe_stage))
    if status == "paralysis":
        eff = math.floor(eff * cfg.paralysis_speed_multiplier)
    return max(1, eff)


def moves_first(att: Dict[str, Any], m_a, dfn: Dict[str, Any], m_b, att_status, def_status) -> int:
    """ai_core.moves_first: +1 attacker first, -1 defender first, 0 speed tie."""
    prio_a = getattr(m_a, "priority", 0) or 0
    prio_b = getattr(m_b, "priority", 0) or 0
    if prio_a > prio_b:
        return 1
    if prio_b > prio_a:
        return -1
    spe_a = get_effective_speed(att, att.get("stat_stages"), att_status)
    spe_b = get_effective_speed(dfn, dfn.get("stat_stages"), def_status)
    if spe_a > spe_b:
        return 1
    if spe_b > spe_a:
        return -1
    return 0


# ---------------------------------------------------------------------------
# Matchups and switches (ai_core.compute_matchup / score_switch_action / should_tactical_switch)
# ---------------------------------------------------------------------------

def compute_matchup(mon: Dict[str, Any], opp: Dict[str, Any]) -> Tuple[float, float, bool]:
    """(threat_fraction, offense_fraction, is_faster) of `mon` against the opponent's active."""
    cfg = mech()
    pk = _species_obj(mon["species"])
    pst = _stats_of(mon, pk)
    opk = _species_obj(opp["species"])
    ost = calc_stats(opk, level=50, iv=cfg.iv, ev=cfg.ev)  # opponent: no stats dict in obs
    pstages = mon.get("stat_stages", {})
    ostages = opp.get("stat_stages", {})
    pstatus = mon.get("status")
    ostatus = opp.get("status")
    pcur = max(1, mon.get("current_hp", pst["hp"]))
    opp_hp_pct = opp.get("hp_percent", 100.0)
    ocur = max(1, round(ost["hp"] * opp_hp_pct / 100.0))

    # 1. Threat: highest expected damage the opponent deals, from KNOWN attacking moves,
    #    else assumed 90-BP STAB-type moves (one per opponent type).
    known = opp.get("known_moves", [])
    to_check: List[Any] = []
    if known:
        for mid in known:
            mo = _move(mid)
            if getattr(mo, "category", "") != "status" and (getattr(mo, "power", None) or 0) > 0:
                to_check.append(mo)
    if not to_check:
        opp_types = opp.get("types", opk.types)
        for t in (opp_types or ["normal"]):
            cat = "special" if t.lower() in ("fire", "water", "grass", "electric", "ice", "psychic", "dragon", "dark") else "physical"
            to_check.append({"identifier": f"assumed-{t.lower()}", "type": t.lower(), "category": cat,
                             "power": 90, "accuracy": 100})
    highest = 0.0
    for m in to_check:
        dmg = expected_damage(opp, m, mon, attacker_stages=ostages, defender_stages=pstages,
                              attacker_burned=(ostatus == "burn"))
        if dmg > highest:
            highest = dmg
    threat = highest / pcur

    # 2. Offense: best expected damage from the mon's damaging moves (slot order irrelevant to max).
    best_out = 0.0
    for m in mon.get("moves", []):
        mo = _move(m)
        if getattr(mo, "category", "") != "status" and (getattr(mo, "power", None) or 0) > 0:
            dmg = expected_damage(mon, mo, opp, attacker_stages=pstages, defender_stages=ostages,
                                  attacker_burned=(pstatus == "burn"))
            if dmg > best_out:
                best_out = dmg
    offense = min(best_out, ocur) / ocur

    spe_self = get_effective_speed(mon, pstages, pstatus)
    spe_opp = get_effective_speed(opp, ostages, ostatus)
    return threat, offense, spe_self > spe_opp


def _bench_mon(obs: Dict[str, Any], idx: Any) -> Optional[Dict[str, Any]]:
    for mon in obs.get("bench", []):
        if mon.get("index") == idx and not mon.get("fainted", False):
            return mon
    return None


def score_switch_action(sa: Dict[str, Any], obs: Dict[str, Any], closer: str = "garchomp") -> float:
    """ai_core.score_switch_action (is_forced has no effect in the vendor code)."""
    cand = _bench_mon(obs, sa.get("index"))
    if cand is None:
        return -99999.0
    threat, offense, faster = compute_matchup(cand, obs.get("opponent_active", {}))
    score = offense - threat
    if faster:
        score += 0.20
    opp_remaining = obs.get("opponent_remaining_count", 6)
    cand_species = cand.get("species", "").strip().lower()
    if cand_species == closer.strip().lower() and opp_remaining >= 3:
        if threat > 0.25:
            score -= 0.40
    if threat >= 0.85:
        score -= 2.0
    return score


def tactical_switch(obs: Dict[str, Any], danger_threshold: float = 0.6, weak_offense_threshold: float = 0.4,
                    style: str = "balanced", closer: str = "garchomp") -> Optional[Dict[str, Any]]:
    """ai_core.should_tactical_switch. Returns the switch action dict (from legal_actions) or None.

    Switch only if: style is not aggressive; the active's threat >= danger (patient: -0.15;
    +min(0.35, 0.01*(turn-50)) after turn 50); its offense < weak_offense; no active move is a
    guaranteed (85-roll) KO; and some bench mon with threat < 0.40 exists. Best = max score, ties
    lowest index.
    """
    legal = obs.get("legal_actions", [])
    switch_actions = [a for a in legal if a.get("action") == "switch"]
    if not switch_actions:
        return None
    if style == "aggressive":
        return None
    own = obs.get("active_pokemon", {})
    opp = obs.get("opponent_active", {})
    threat_active, offense_active, _ = compute_matchup(own, opp)
    eff = danger_threshold
    if style == "patient":
        eff -= 0.15
    turn = obs.get("turn", 1)
    if turn > 50:
        eff += min(0.35, (turn - 50) * 0.01)
    if threat_active < eff or offense_active >= weak_offense_threshold:
        return None
    # Never switch if the active has a guaranteed KO
    cfg = mech()
    atk = _species_obj(own["species"])
    dfn = _species_obj(opp["species"])
    dst = calc_stats(dfn, level=50, iv=cfg.iv, ev=cfg.ev)
    ocur = max(1, round(dst["hp"] * opp.get("hp_percent", 100.0) / 100.0))
    for m in own.get("moves", []):
        if can_ko_85(atk, _move(m), dfn, ocur):
            return None
    scored: List[Tuple[float, int, Dict[str, Any]]] = []
    for sa in switch_actions:
        sa_idx = sa.get("index", 0)
        sc = score_switch_action(sa, obs, closer)
        cand = _bench_mon(obs, sa_idx)
        if cand:
            c_threat = compute_matchup(cand, opp)[0]
            if c_threat < 0.40:
                scored.append((sc, sa_idx, sa))
    if not scored:
        return None
    scored.sort(key=lambda it: (-it[0], it[1]))
    return scored[0][2]


# ---------------------------------------------------------------------------
# Turn simulation and evaluation (ai_search.simulate_turn_outcome / position_value)
# ---------------------------------------------------------------------------

def simulate_turn_outcome(state: Dict[str, Any], a_me: Dict[str, Any], a_opp: Dict[str, Any]) -> Dict[str, Any]:
    new = {
        "turn": state.get("turn", 1) + 1,
        "active_pokemon": copy.deepcopy(state.get("active_pokemon", {})),
        "opponent_active": copy.deepcopy(state.get("opponent_active", {})),
        "bench": copy.deepcopy(state.get("bench", [])),
        "opponent_remaining_count": state.get("opponent_remaining_count", 6),
    }
    me = new["active_pokemon"]
    opp = new["opponent_active"]
    if a_me.get("action") == "switch":
        idx = a_me.get("index")
        bench = new["bench"]
        for i, mon in enumerate(bench):
            if mon.get("index") == idx and not mon.get("fainted", False):
                old = me
                new["active_pokemon"] = mon
                bench[i] = old
                me = new["active_pokemon"]
                break
    if a_me.get("action") == "switch" and a_opp.get("action") == "switch":
        return new  # unreachable for the pilot (Cynthia side is always a move here)
    m_me = None
    if a_me.get("action") == "move":
        idx = a_me.get("index", 0)
        moves = me.get("moves", [])
        if idx < len(moves):
            m_me = _move(moves[idx])
            cur_pp = moves[idx].get("pp", 10)
            moves[idx]["pp"] = max(0, cur_pp - 1)
    m_opp = None
    if a_opp.get("action") == "move":
        mid = a_opp.get("identifier") or (a_opp.get("move") if isinstance(a_opp.get("move"), str) else None)
        if mid:
            m_opp = _move(mid)
        else:
            known = opp.get("known_moves", [])
            i = a_opp.get("index", 0)
            m_opp = _move(known[i] if i < len(known) else "tackle")
    if m_me is not None and m_opp is not None:
        order = moves_first(me, m_me, opp, m_opp, me.get("status"), opp.get("status"))
    elif m_me is not None:
        order = 1
    elif m_opp is not None:
        order = -1
    else:
        order = 1
    first = "me" if order >= 0 else "opp"
    second = "opp" if first == "me" else "me"
    for side in (first, second):
        if side == "me" and m_me is not None and not me.get("fainted", False):
            dmg = _expected_damage_obj(me, m_me, opp, me.get("stat_stages"), opp.get("stat_stages"), me.get("status") == "burn")
            opp_curr = opp.get("current_hp", 100)
            opp_curr = max(0, int(opp_curr - dmg))
            opp["current_hp"] = opp_curr
            if opp_curr <= 0:
                opp["fainted"] = True
                new["opponent_remaining_count"] = max(0, new["opponent_remaining_count"] - 1)
                break
        elif side == "opp" and m_opp is not None and not opp.get("fainted", False):
            dmg = _expected_damage_obj(opp, m_opp, me, opp.get("stat_stages"), me.get("stat_stages"), opp.get("status") == "burn")
            me_curr = me.get("current_hp", 100)
            me_curr = max(0, int(me_curr - dmg))
            me["current_hp"] = me_curr
            if me_curr <= 0:
                me["fainted"] = True
                break
    return new


def _expected_damage_obj(att: Dict[str, Any], m, dfn: Dict[str, Any], att_st, def_st, burned: bool) -> float:
    """expected_damage with an observation dict attacker/defender (species only is used by the damage formula)."""
    return _expected_damage_cached(att["species"].strip().lower(), dfn["species"].strip().lower(), _move_key(m),
                                   _frozen(att_st), _frozen(def_st), bool(burned))


def position_value(state: Dict[str, Any], closer: str = "garchomp") -> float:
    """ai_search.position_value with the pilot's config (aggression 1, closer weight 1, stall 0.5)."""
    own = state.get("active_pokemon", {})
    opp = state.get("opponent_active", {})
    bench = state.get("bench", [])

    own_max = max(1, own.get("max_hp", 100))
    own_cur = max(0, own.get("current_hp", 0))
    own_frac = own_cur / own_max if not own.get("fainted", False) else 0.0

    opp_max = max(1, opp.get("max_hp", 100))          # observation has no max_hp -> 100
    opp_cur = max(0, opp.get("current_hp", 0))        # ...and no current_hp unless simulated (phantom KO)
    opp_frac = opp_cur / opp_max if not opp.get("fainted", False) else 0.0

    own_alive = 1 if own_frac > 0 else 0
    own_bench_sum = 0.0
    for mon in bench:
        if not mon.get("fainted", False) and mon.get("current_hp", 0) > 0:
            own_alive += 1
            m_max = max(1, mon.get("max_hp", 100))
            own_bench_sum += mon.get("current_hp", 0) / m_max

    opp_alive = state.get("opponent_remaining_count", 6)
    if opp_frac == 0.0 and opp_alive > 0:
        opp_alive = max(0, opp_alive - 1)

    if opp_alive == 0 and opp_frac == 0:
        return 100.0
    if own_alive == 0 and own_frac == 0:
        return -100.0

    hp_diff = (own_frac * 1.5 + own_bench_sum) - (opp_frac * 1.5 + (opp_alive - 1) * 0.8)
    alive_diff = (own_alive - opp_alive) * 1.5

    spe_self = get_effective_speed(own, own.get("stat_stages"), own.get("status"))
    spe_opp = get_effective_speed(opp, opp.get("stat_stages"), opp.get("status"))
    tempo = 0.25 if spe_self > spe_opp else (-0.25 if spe_opp > spe_self else 0.0)

    status_bonus = 0.0  # no status conditions exist in this engine (both sides always None)
    if opp.get("status") in ("paralysis", "burn", "sleep", "toxic"):
        status_bonus += 0.35 * 1.0
    if own.get("status") in ("paralysis", "burn", "sleep", "toxic"):
        status_bonus -= 0.35

    closer_bonus = 0.0
    cl = closer.lower()
    for mon in bench:
        if mon.get("species", "").lower() == cl and not mon.get("fainted", False):
            frac = mon.get("current_hp", mon.get("max_hp", 1)) / max(1, mon.get("max_hp", 1))
            closer_bonus += 0.50 * frac * 1.0

    pp_penalty = 0.0
    active_moves = own.get("moves", [])
    if active_moves and own_frac > 0:
        total_pp = sum(m.get("pp", 10) for m in active_moves if m)
        if total_pp == 0:
            pp_penalty -= 15.0
        elif total_pp <= 2:
            pp_penalty -= 3.0

    stall = 0.0
    turn_num = state.get("turn", 1)
    if turn_num > 60:
        stall = -((turn_num - 60) * 0.05) * 0.5

    endgame = 0.0
    if own_alive == 1 and own.get("species", "").lower() == cl:
        endgame = 0.50 * own_frac * 1.0

    score = (hp_diff * 1.0 + alive_diff + tempo + status_bonus + closer_bonus + pp_penalty + stall + endgame)
    return float(score)


# ---------------------------------------------------------------------------
# The pilot (baseline_policy.choose_move)
# ---------------------------------------------------------------------------

def pilot_decide(obs: Dict[str, Any]) -> Dict[str, Any]:
    legal = obs.get("legal_actions", [])
    if not legal:
        return {"action": "struggle"}
    move_actions = [a for a in legal if a.get("action") in ("move", "struggle")]
    switch_actions = [a for a in legal if a.get("action") == "switch"]

    # 1. Forced replacement
    if not move_actions and switch_actions:
        scored = []
        for sa in switch_actions:
            scored.append((score_switch_action(sa, obs), sa.get("index", 0), sa))
        scored.sort(key=lambda it: (-it[0], it[1]))
        return scored[0][2]

    # 2. Struggle
    if any(a.get("action") == "struggle" for a in move_actions):
        if all(a.get("action") == "struggle" for a in move_actions):
            return {"action": "struggle"}

    # 3. Depth-1 search
    actual_moves = [a for a in move_actions if a.get("action") == "move"]
    if not actual_moves:
        return move_actions[0]
    return _search_depth1(obs, actual_moves, switch_actions, legal)


def _search_depth1(obs, actual_moves, switch_actions, legal):
    tac = tactical_switch(obs, PILOT["danger_threshold"], PILOT["weak_offense_threshold"],
                          PILOT["style"], PILOT["closer_species"])
    candidate_me = list(actual_moves)
    if tac:
        candidate_me.append(tac)
    known = obs.get("opponent_active", {}).get("known_moves", [])
    if known:
        candidate_opp = [{"action": "move", "identifier": km, "index": i} for i, km in enumerate(sorted(list(known)))]
    else:
        candidate_opp = [{"action": "move", "identifier": "tackle", "index": 0}]

    scored: List[Tuple[float, int, int, Dict[str, Any]]] = []
    for a_me in candidate_me:
        worst = float("inf")
        for a_opp in candidate_opp:
            nxt = simulate_turn_outcome(obs, a_me, a_opp)
            val = position_value(nxt)
            if val < worst:
                worst = val
        act_type = 0 if a_me.get("action") == "move" else (1 if a_me.get("action") == "switch" else 2)
        scored.append((worst, act_type, a_me.get("index", 0), a_me))
    scored.sort(key=lambda it: (-it[0], it[1], it[2]))
    return scored[0][3]


def canon(action: Dict[str, Any]) -> Tuple:
    """Comparable form of an action dict."""
    return (action.get("action"), action.get("index"))


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        # Slaking vs Garchomp, lead, no switches available: must be a move
        obs = {
            "turn": 1,
            "active_pokemon": {"species": "slaking", "stats": calc_stats(_species_obj("slaking"), 50, 31, 0),
                               "current_hp": 1, "max_hp": 1, "hp_percent": 100.0, "status": None,
                               "stat_stages": {}, "moves": [
                                   {"identifier": "double-edge", "pp": 15, "max_pp": 15, "power": 120, "accuracy": 100, "type": "normal", "category": "physical"},
                                   {"identifier": "earthquake", "pp": 10, "max_pp": 10, "power": 100, "accuracy": 100, "type": "ground", "category": "physical"}]},
            "bench": [],
            "opponent_active": {"species": "garchomp", "types": ["dragon", "ground"], "hp_percent": 100.0,
                                "status": None, "stat_stages": {}, "known_moves": []},
            "opponent_remaining_count": 6,
            "legal_actions": [{"action": "move", "index": 0}, {"action": "move", "index": 1}],
        }
        print("selftest decision:", pilot_decide(obs))
