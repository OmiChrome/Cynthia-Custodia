"""Cynthia Custodia policy (backup submission; the team-only score is primary).

Base = the organizers' own baseline pilot (engine.baseline_policy; fastsim's bit-exact copy when it is importable,
only for speed). The policy plays the baseline's action unless an override below is CONFIDENT:

  a) HP-aware KOs: the baseline can't see HP; we can (opponent hp_percent + exact stats from species, Lv50 IV31 EV0).
     If a move KOs with high probability, take it: priority first when we are slower and in danger, else the most
     reliable KO (accuracy x roll/crit KO chance), ties -> more PP left.
  b) Damage-race switching: expected turns-to-KO both ways (speed, priority, accuracy, crit expectation). Switch only
     if the active mon loses the race AND a bench mon wins it after eating the switch-in hit, by SWITCH_MARGIN.
  c) Doomed mon: if we die before acting, prefer priority chip if it does real damage.
  d) Forced replacement: the bench mon with the best damage race (instead of type matchup only).

Opponent move model: revealed moves + the PUBLIC variant movesets (allowed by the rules) + STAB guesses.
Pure Python, no files, no forbidden imports; any exception -> baseline action.
"""
from __future__ import annotations

import math

# @@SHIM@@  (generated: provides _baseline(obs), _load() -> data with .pokemon/.moves/.type_chart, _calc(...))

# ---------------------------------------------------------------------------------------------- tunables
PARAMS = {  # tuned on GitHub Actions (tools/s6_tune.py, checkpoints/S6/tune.json)
    "KO_CONF": 0.787,         # min P(KO this turn) to override with a KO move
    "DANGER": 0.5,            # P(opponent KOs us before we act) that makes priority worth it
    "SWITCH_MARGIN": 1.0,     # turns: bench must win the race by this much (after the switch-in hit) to switch
    "CRIT_W": 1.0,            # weight on crit expectation in expected damage
    "ACC_W": 1.0,             # exponent on accuracy (risk aversion: >1 prefers sure moves)
    "PRIO_CHIP": 0.25,        # doomed mon: use priority if it deals >= this fraction of the opponent's HP
    "ENABLE": 15,             # bitmask: 1 KO, 2 race switch, 4 doomed, 8 forced replacement
    "MODE": 2,                # 0 = baseline + overrides; 1 = full HP-aware evaluator (baseline only as crash fallback)
    "RISK": 0.945,            # multiplier on the opponent's expected damage (risk aversion)
    "KILL": 2.914,            # value of KOing the opponent's active mon
    "DEATH": 2.983,           # cost of losing our active mon (times its weight)
    "W_MIN": 0.234,           # weight of a 1-point mon (weights rise linearly to 1 at cost >= 10)
    "SW_STAY": -0.941,        # consider a voluntary switch only if staying is worth less than this
    "SW_GAIN": 0.516,         # ... and the best switch-in beats staying by this much
    "HORIZON": 5,             # exchange simulation turns
    "SURV": 0.656,            # MODE 2: we still hit back if our HP > SURV x their (risk-weighted) damage
    "SLOW_HIT": 0.878,        # MODE 2: else count this fraction of our damage
    "SURE_KO": 0.771,         # MODE 2: bonus for a guaranteed KO
    "SWIN_DEATH": 1.65,       # value of a switch-in that dies to the entry hit = -SWIN_DEATH x its weight (fodder pivots)
    "GUESS": 0,               # 1 = always add STAB guesses for unrevealed opponent moves (any species, up to 4 moves)
    "GUARD": 0.0,             # keep the baseline pilot's move unless the evaluator's pick beats it by more than this
    "SW_COOL": 0,             # turns after a voluntary switch before another voluntary switch is allowed
    "PIVOT": 0,               # 1 = sacrifice pivot: a doomed valuable mon switches to cheap fodder, which absorbs the hit
    "PIVOT_PKO": 0.6,         # ... when the opponent KOs our active mon before it acts with at least this probability
    "PIVOT_CMAX": 2,          # ... fodder = bench mon with cost <= this; the active mon must cost >= 6
    "SCOPE": 1,               # 1 = evaluator only vs Cynthia's PUBLIC-variant species (public + Giratina team); others -> baseline
}

# Public-variant movesets (from variants/public.json and variants/policy.json, which the rules let us model).
KNOWN_SETS = {
    "spiritomb": ["shadow-ball", "dark-pulse", "psychic", "silver-wind"],
    "roserade": ["sludge-bomb", "energy-ball", "shadow-ball", "extrasensory"],
    "gastrodon": ["earthquake", "surf", "ice-beam", "sludge-bomb"],
    "lucario": ["aura-sphere", "dragon-pulse", "flash-cannon", "extreme-speed"],
    "milotic": ["hydro-pump", "surf", "ice-beam", "dragon-pulse"],
    "garchomp": ["earthquake", "dragon-claw", "stone-edge", "brick-break"],
    "giratina-altered": ["shadow-force", "dragon-claw", "aura-sphere", "earth-power"],
}
STAB_GUESS = {"normal": "return", "fire": "flamethrower", "water": "surf", "electric": "thunderbolt",
              "grass": "energy-ball", "ice": "ice-beam", "fighting": "close-combat", "poison": "sludge-bomb",
              "ground": "earthquake", "flying": "air-slash", "psychic": "psychic", "bug": "x-scissor",
              "rock": "stone-edge", "ghost": "shadow-ball", "dragon": "dragon-pulse", "dark": "dark-pulse",
              "steel": "flash-cannon"}
STAB_GUESS_PHYS = {"fire": "flare-blitz", "water": "waterfall", "electric": "thunder-punch", "grass": "seed-bomb",
                   "ice": "ice-punch", "psychic": "zen-headbutt", "ghost": "shadow-claw", "dragon": "dragon-claw",
                   "dark": "crunch", "steel": "iron-head", "flying": "brave-bird", "normal": "double-edge"}
CRIT_P = [0.0625, 0.125, 0.25, 1 / 3, 0.5]

_D = None
_CACHE = {}


def _data():
    global _D
    if _D is None:
        _D = _load()
    return _D


def _stats(sp):
    p = _data().pokemon[sp]
    f = lambda b: ((2 * b + 31) * 50) // 100 + 5
    hp = 1 if sp == "shedinja" else ((2 * p.hp + 31) * 50) // 100 + 60
    return {"hp": hp, "atk": f(p.attack), "def": f(p.defense), "spa": f(p.sp_atk), "spd": f(p.sp_def), "spe": f(p.speed)}


def _dmg_profile(att, dfn, mid, a_st, d_st):
    """-> (list of non-crit damages over 16 rolls, list of crit damages, accuracy 0..1, priority, hits mean)."""
    key = (att, dfn, mid, tuple(sorted(a_st.items())), tuple(sorted(d_st.items())))
    r = _CACHE.get(key)
    if r is not None:
        return r
    d = _data()
    mv = d.moves.get(mid)
    if mv is None:
        r = ([0] * 16, [0] * 16, 0.0, 0, 1.0)
    else:
        A, B = d.pokemon[att], d.pokemon[dfn]
        nc = [_calc(A, B, mv, d.type_chart, a_st, d_st, False, False, roll) for roll in range(85, 101)]
        cr = [_calc(A, B, mv, d.type_chart, a_st, d_st, False, True, roll) for roll in range(85, 101)]
        acc = 1.0 if mv.accuracy is None else mv.accuracy / 100.0
        if mid in ("sheer-cold", "fissure", "horn-drill", "guillotine"):
            acc = 0.30
        hits = 1.0
        if mv.max_hits and mv.max_hits > 1:
            hits = float(mv.max_hits) if mv.min_hits == mv.max_hits else 3.0
        r = (nc, cr, acc, int(mv.priority or 0), hits, int(mv.crit_rate or 0))
    if len(r) == 5:
        r = r + (0,)
    if len(_CACHE) > 200000:
        _CACHE.clear()
    _CACHE[key] = r
    return r


def _ko_prob(prof, hp):
    nc, cr, acc, _, hits, cs = prof
    if hp <= 0:
        return 1.0
    pc = CRIT_P[min(cs, 4)]
    k_nc = sum(1 for x in nc if x * hits >= hp) / 16.0
    k_cr = sum(1 for x in cr if x * hits >= hp) / 16.0
    return acc * ((1 - pc) * k_nc + pc * k_cr)


def _exp_dmg(prof, hp_cap):
    nc, cr, acc, _, hits, cs = prof
    pc = CRIT_P[min(cs, 4)] * PARAMS["CRIT_W"]
    e = ((1 - pc) * sum(nc) + pc * sum(cr)) / 16.0 * hits
    return (acc ** PARAMS["ACC_W"]) * min(e, hp_cap)


def _opp_moves(opp):
    sp = opp["species"]
    ms = list(opp.get("known_moves") or [])
    for m in KNOWN_SETS.get(sp, []):
        if m not in ms:
            ms.append(m)
    if len(ms) < 2 or (int(PARAMS.get("GUESS", 0)) and len(ms) < 4):
        st = _stats(sp)
        table = STAB_GUESS_PHYS if st["atk"] > st["spa"] else STAB_GUESS
        for t in opp.get("types", []):
            g = table.get(t) or STAB_GUESS.get(t)
            if g and g not in ms and g in _data().moves:
                ms.append(g)
    return ms


def _turns_to_ko(att, dfn, moves, hp, a_st, d_st):
    """Expected turns for att to KO dfn (hp left) with its best move; also returns that move's priority."""
    best, prio = 99.0, 0
    for m in moves:
        prof = _dmg_profile(att, dfn, m, a_st, d_st)
        e = _exp_dmg(prof, hp)
        if e <= 0:
            continue
        if _ko_prob(prof, hp) >= 0.9:
            t = 1.0 / max(prof[2], 0.01)
        else:
            t = hp / e
        if t < best:
            best, prio = t, prof[3]
    return best, prio


def _race(me_sp, me_hp, me_spe, me_moves, opp_sp, opp_hp, opp_spe, opp_moves, me_st, opp_st, free_hit=False):
    """Positive = we win the damage race by that many turns (we KO first)."""
    t_us, p_us = _turns_to_ko(me_sp, opp_sp, me_moves, opp_hp, me_st, opp_st)
    t_them, p_them = _turns_to_ko(opp_sp, me_sp, opp_moves, me_hp, opp_st, me_st)
    first = (p_us > p_them) or (p_us == p_them and me_spe > opp_spe)
    t_us_eff = math.ceil(t_us - 1e-9) - (0.5 if first else 0.0)
    t_them_eff = math.ceil(t_them - 1e-9) - (0.0 if first else 0.5) - (1.0 if free_hit else 0.0)
    return t_them_eff - t_us_eff


def _policy(obs):
    legal = obs.get("legal_actions", [])
    base = _baseline(obs)
    if not legal:
        return base
    en = int(PARAMS["ENABLE"])
    me = obs["active_pokemon"]
    opp = obs["opponent_active"]
    opp_sp = opp["species"]
    ost = _stats(opp_sp)
    opp_hp = max(1, int(round(ost["hp"] * opp.get("hp_percent", 100.0) / 100.0)))
    opp_st = opp.get("stat_stages") or {}
    opp_moves = _opp_moves(opp)
    moves_legal = [a for a in legal if a.get("action") == "move"]
    switches = [a for a in legal if a.get("action") == "switch"]
    bench = {b["index"]: b for b in obs.get("bench", [])}

    # d) forced replacement: best damage race
    if not moves_legal and switches:
        if not (en & 8):
            return base
        best, best_sc = None, None
        for a in switches:
            b = bench.get(a["index"])
            if not b or b.get("fainted"):
                continue
            sc = _race(b["species"], b["current_hp"], b["stats"]["spe"], [m["identifier"] for m in b["moves"] if m["pp"] > 0],
                       opp_sp, opp_hp, ost["spe"], opp_moves, b.get("stat_stages") or {}, opp_st)
            if best_sc is None or sc > best_sc + 1e-9:
                best, best_sc = a, sc
        if best is None:
            return base
        bb = bench.get(base.get("index")) if base.get("action") == "switch" else None
        if bb is not None:
            base_sc = _race(bb["species"], bb["current_hp"], bb["stats"]["spe"], [m["identifier"] for m in bb["moves"] if m["pp"] > 0],
                            opp_sp, opp_hp, ost["spe"], opp_moves, bb.get("stat_stages") or {}, opp_st)
            if best_sc < base_sc + 1.0:  # only override a clearly worse pick
                return base
        return best
    if not moves_legal:
        return base

    me_sp = me["species"]
    me_hp = me["current_hp"]
    me_st = me.get("stat_stages") or {}
    my_spe = me["stats"]["spe"]
    mv_by_idx = {a["index"]: me["moves"][a["index"]]["identifier"] for a in moves_legal}
    pp_by_idx = {a["index"]: me["moves"][a["index"]]["pp"] for a in moves_legal}

    # danger: P(they KO us before we act) with their best move (non-priority vs priority)
    their = []
    for m in opp_moves:
        prof = _dmg_profile(opp_sp, me_sp, m, opp_st, me_st)
        their.append((m, prof, _ko_prob(prof, me_hp)))
    p_they_ko = max((k for _, _, k in their), default=0.0)

    def goes_first(prio):
        best_opp_prio = max((p[3] for _, p, k in their if k > 0.3), default=0)
        if prio != best_opp_prio:
            return prio > best_opp_prio
        return my_spe > ost["spe"]

    # a) HP-aware KO
    if en & 1:
        cands = []
        for i, mid in mv_by_idx.items():
            prof = _dmg_profile(me_sp, opp_sp, mid, me_st, opp_st)
            k = _ko_prob(prof, opp_hp)
            if k >= PARAMS["KO_CONF"]:
                cands.append((i, prof, k))
        if cands:
            in_danger = p_they_ko >= PARAMS["DANGER"]
            if in_danger:
                fast = [c for c in cands if goes_first(c[1][3])]
                if fast:
                    cands = fast
            i = max(cands, key=lambda c: (round(c[2], 3), c[1][3], pp_by_idx[c[0]], -c[0]))[0]
            if base.get("action") == "move" and base.get("index") == i:
                return base
            return {"action": "move", "index": i}

    # c) doomed: they KO us before we act -> priority chip if it is worth it
    if en & 4 and p_they_ko >= 0.9:
        slow_lose = not goes_first(0)
        if slow_lose:
            best = None
            for i, mid in mv_by_idx.items():
                prof = _dmg_profile(me_sp, opp_sp, mid, me_st, opp_st)
                if prof[3] > 0 and goes_first(prof[3]):
                    e = _exp_dmg(prof, opp_hp)
                    if e >= PARAMS["PRIO_CHIP"] * opp_hp and (best is None or e > best[1]):
                        best = (i, e)
            if best:
                return {"action": "move", "index": best[0]}
            return base

    # b) damage-race switching
    if en & 2 and switches:
        my_moves = [m["identifier"] for m in me["moves"] if m["pp"] > 0]
        cur = _race(me_sp, me_hp, my_spe, my_moves, opp_sp, opp_hp, ost["spe"], opp_moves, me_st, opp_st)
        if cur < 0:
            best, best_sc = None, None
            for a in switches:
                b = bench.get(a["index"])
                if not b or b.get("fainted"):
                    continue
                sc = _race(b["species"], b["current_hp"], b["stats"]["spe"], [m["identifier"] for m in b["moves"] if m["pp"] > 0],
                           opp_sp, opp_hp, ost["spe"], opp_moves, b.get("stat_stages") or {}, opp_st, free_hit=True)
                if best_sc is None or sc > best_sc:
                    best, best_sc = a, sc
            if best is not None and best_sc >= PARAMS["SWITCH_MARGIN"]:
                return best
    return base


def _cost(sp):
    p = _data().pokemon[sp]
    bst = p.hp + p.attack + p.defense + p.sp_atk + p.sp_def + p.speed
    return max(1, int(round((bst - 150) / 40.0)))


def _w(sp):
    cost = _cost(sp)
    return PARAMS["W_MIN"] + (1.0 - PARAMS["W_MIN"]) * min(1.0, (cost - 1) / 9.0)


def _ed(att, dfn, mid, a_st, d_st, cap):
    prof = _dmg_profile(att, dfn, mid, a_st, d_st)
    nc, cr, acc, pr, hits, cs = prof
    pc = CRIT_P[min(cs, 4)]
    e = ((1 - pc) * sum(min(x * hits, cap) for x in nc) + pc * sum(min(x * hits, cap) for x in cr)) / 16.0
    return acc * e, prof


def _opp_threat(opp_sp, me_sp, opp_moves, o_st, m_st, my_hp):
    """-> (risk-weighted best expected damage, P(KO us) of the most dangerous move, priority of a damaging prio move)."""
    best, pko, prio = 0.0, 0.0, 0
    for m in opp_moves:
        e, prof = _ed(opp_sp, me_sp, m, o_st, m_st, my_hp)
        best = max(best, e)
        pko = max(pko, _ko_prob(prof, my_hp))
        if prof[3] > 0 and e > 0.15 * my_hp:
            prio = max(prio, prof[3])
    return best * PARAMS["RISK"], pko, prio


def _exchange(me_sp, me_hp, me_max, me_spe, me_moves, m_st, opp_sp, opp_hp, opp_max, opp_spe, opp_moves, o_st, switch_in):
    best_d, best_pr_d = 0.0, 0.0
    for m in me_moves:
        e, prof = _ed(me_sp, opp_sp, m, m_st, o_st, opp_hp)
        best_d = max(best_d, e)
        if prof[3] > 0:
            best_pr_d = max(best_pr_d, e)
    opp_d, _, oprio = _opp_threat(opp_sp, me_sp, opp_moves, o_st, m_st, me_hp)
    w = _w(me_sp)
    ca, cb = float(me_hp), float(opp_hp)
    if switch_in:
        ca -= opp_d
        if ca <= 0:
            return -PARAMS["SWIN_DEATH"] * w
    faster = me_spe > opp_spe and oprio == 0
    for _ in range(int(PARAMS["HORIZON"])):
        if ca <= 0 or cb <= 0:
            break
        if best_pr_d >= cb > 0 and oprio == 0:
            cb = 0.0
            break
        if faster:
            cb -= best_d
            if cb <= 0:
                break
            ca -= opp_d
        else:
            ca -= opp_d
            if ca <= 0:
                break
            cb -= best_d
    val = max(0.0, ca) / max(1, me_max) * w - max(0.0, cb) / max(1, opp_max)
    if cb <= 0:
        val += PARAMS["KILL"]
    if ca <= 0:
        val -= PARAMS["DEATH"] * w
    return val


_LAST_SW = [-99]


def _bench_exchange(b, opp_sp, opp_hp, ost, opp_moves, o_st, switch_in):
    return _exchange(b["species"], b["current_hp"], b["max_hp"], b["stats"]["spe"],
                     [m["identifier"] for m in b["moves"] if m["pp"] > 0], b.get("stat_stages") or {},
                     opp_sp, opp_hp, ost["hp"], ost["spe"], opp_moves, o_st, switch_in)


def _evaluator(obs):
    legal = obs.get("legal_actions", [])
    moves_legal = [a for a in legal if a.get("action") == "move"]
    switches = [a for a in legal if a.get("action") == "switch"]
    if not moves_legal and not switches:
        return _baseline(obs)
    turn = obs.get("turn", 0)
    if turn <= 1:
        _LAST_SW[0] = -99
    opp = obs["opponent_active"]
    opp_sp = opp["species"]
    ost = _stats(opp_sp)
    opp_hp = max(1, int(round(ost["hp"] * opp.get("hp_percent", 100.0) / 100.0)))
    o_st = opp.get("stat_stages") or {}
    opp_moves = _opp_moves(opp)
    bench = {b["index"]: b for b in obs.get("bench", [])}
    if not moves_legal:  # forced replacement
        best, bv = None, None
        for a in switches:
            b = bench.get(a["index"])
            if not b or b.get("fainted"):
                continue
            v = _bench_exchange(b, opp_sp, opp_hp, ost, opp_moves, o_st, False)
            if bv is None or v > bv + 1e-12:
                best, bv = a, v
        return best or _baseline(obs)
    if any(a.get("action") == "struggle" for a in legal) and not moves_legal:
        return {"action": "struggle"}
    me = obs["active_pokemon"]
    me_sp, me_hp, me_max = me["species"], me["current_hp"], me["max_hp"]
    m_st = me.get("stat_stages") or {}
    my_spe = me["stats"]["spe"]
    opp_d, p_they_ko, oprio = _opp_threat(opp_sp, me_sp, opp_moves, o_st, m_st, me_hp)
    w = _w(me_sp)
    best, bv, can_ko_first, vals = None, None, False, {}
    for a in moves_legal:
        mv = me["moves"][a["index"]]
        if mv["pp"] <= 0:
            continue
        e, prof = _ed(me_sp, opp_sp, mv["identifier"], m_st, o_st, opp_hp)
        pk = _ko_prob(prof, opp_hp)
        first = prof[3] > oprio or (prof[3] == oprio and my_spe > ost["spe"])
        if first and pk >= PARAMS["KO_CONF"]:
            can_ko_first = True
        if int(PARAMS["MODE"]) == 2:  # threshold scoring (structure after MEOMEOW's evaluator; exact damage here)
            recoil = 0.0
            mvo = _data().moves.get(mv["identifier"])
            if mvo is not None and (mvo.drain or 0) < 0:
                recoil = min(opp_hp, e) * (-mvo.drain) / 100.0
            opp_hit = opp_d * (1.0 - pk) if first else opp_d
            my_after = max(0.0, me_hp - opp_hit - recoil)
            dealt = e if (first or me_hp > opp_d * PARAMS["SURV"]) else e * PARAMS["SLOW_HIT"]
            opp_after = max(0.0, opp_hp - dealt)
            v = my_after / max(1, me_max) - opp_after / max(1, ost["hp"])
            if opp_after <= 0:
                v += PARAMS["KILL"]
            if my_after <= 0:
                v -= PARAMS["DEATH"]
            if pk >= 0.99:
                v += PARAMS["SURE_KO"] + 1e-3 * mv["pp"]
        else:
            p_kill = pk if first else pk * (1.0 - p_they_ko)
            p_die = p_they_ko if not first else p_they_ko * (1.0 - pk)
            opp_hit = opp_d * (1.0 - pk) if first else opp_d
            dealt = e if first else e * (1.0 - p_they_ko)
            v = (max(0.0, me_hp - opp_hit) / max(1, me_max)) * w - max(0.0, opp_hp - dealt) / max(1, ost["hp"])
            v += PARAMS["KILL"] * p_kill - PARAMS["DEATH"] * w * p_die + 1e-4 * mv["pp"] * (pk >= 0.99)
        vals[a["index"]] = v
        if bv is None or v > bv + 1e-12:
            best, bv = a, v
    if best is None:
        return _baseline(obs)
    if PARAMS.get("GUARD", 0.0) > 0:
        base = _baseline(obs)
        if isinstance(base, dict) and base.get("action") == "move" and base.get("index") in vals \
                and bv - vals[base["index"]] <= PARAMS["GUARD"]:
            best = base
    cool = turn - _LAST_SW[0] < int(PARAMS.get("SW_COOL", 0))
    if int(PARAMS.get("PIVOT", 0)) and not can_ko_first and switches and turn - _LAST_SW[0] > 1:
        they_first = oprio > 0 or ost["spe"] >= my_spe
        if they_first and p_they_ko >= PARAMS["PIVOT_PKO"] and _cost(me_sp) >= 6:
            fod, fw = None, None
            for a in switches:
                b = bench.get(a["index"])
                if not b or b.get("fainted"):
                    continue
                bw = _cost(b["species"])
                if bw <= PARAMS["PIVOT_CMAX"] and (fw is None or bw < fw):
                    fod, fw = a, bw
            if fod is not None:
                _LAST_SW[0] = turn
                return fod
    if not can_ko_first and not cool and switches and (int(PARAMS["ENABLE"]) & 2):
        stay = _exchange(me_sp, me_hp, me_max, my_spe, [m["identifier"] for m in me["moves"] if m["pp"] > 0], m_st,
                         opp_sp, opp_hp, ost["hp"], ost["spe"], opp_moves, o_st, False)
        if stay < PARAMS["SW_STAY"]:
            sw, sv = None, stay + PARAMS["SW_GAIN"]
            for a in switches:
                b = bench.get(a["index"])
                if not b or b.get("fainted"):
                    continue
                v = _bench_exchange(b, opp_sp, opp_hp, ost, opp_moves, o_st, True)
                if v > sv:
                    sw, sv = a, v
            if sw is not None:
                _LAST_SW[0] = turn
                return sw
    return best


def choose_move(state):
    if int(PARAMS.get("SCOPE", 0)) == 1:
        opp_sp = ((state or {}).get("opponent_active") or {}).get("species")
        if opp_sp not in KNOWN_SETS:
            return _baseline(state)
    if int(PARAMS.get("MODE", 0)) >= 1:
        try:
            act = _evaluator(state)
            if isinstance(act, dict) and act.get("action") in ("move", "switch", "struggle"):
                return act
        except Exception:
            pass
        return _baseline(state)
    return _choose_mode0(state)


def _choose_mode0(state):
    try:
        act = _policy(state)
        if isinstance(act, dict) and act.get("action") in ("move", "switch", "struggle"):
            return act
    except Exception:
        pass
    return _baseline(state)
