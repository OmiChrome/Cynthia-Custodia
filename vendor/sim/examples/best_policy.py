"""Optimal Battle Policy for Cynthia's Gauntlet.

Self-contained (no forbidden imports) so it passes the AST security scan and
runs seamlessly in both in-process and subprocess sandboxes.

Strategy:
1. Exact Gen 4 level-50 damage calculation against Cynthia's known species stats.
2. Speed and priority awareness: move first, guaranteed-KO priority, and priority finishing.
3. Matchup-aware replacement: selects the optimal counter on faint (e.g. Gengar vs Gastrodon,
   Weavile/Starmie vs Garchomp, Gyarados vs Lucario).
4. Selective tactical switching: avoids giving free hits, but switches out of lethal 4x/immune
   matchups (e.g. Weavile into Gyarados against Ground attacks).
"""

_TYPE_CHART = {
    "normal":   (set(), {"rock", "steel"}, {"ghost"}),
    "fire":     ({"grass", "ice", "bug", "steel"}, {"fire", "water", "rock", "dragon"}, set()),
    "water":    ({"fire", "ground", "rock"}, {"water", "grass", "dragon"}, set()),
    "grass":    ({"water", "ground", "rock"}, {"fire", "grass", "poison", "flying", "bug", "dragon", "steel"}, set()),
    "electric": ({"water", "flying"}, {"electric", "grass", "dragon"}, {"ground"}),
    "ice":      ({"grass", "ground", "flying", "dragon"}, {"fire", "water", "ice", "steel"}, set()),
    "fighting": ({"normal", "ice", "rock", "dark", "steel"}, {"poison", "flying", "psychic", "bug"}, {"ghost"}),
    "poison":   ({"grass"}, {"poison", "ground", "rock", "ghost"}, {"steel"}),
    "ground":   ({"fire", "electric", "poison", "rock", "steel"}, {"grass", "bug"}, {"flying"}),
    "flying":   ({"grass", "fighting", "bug"}, {"electric", "rock", "steel"}, set()),
    "psychic":  ({"fighting", "poison"}, {"psychic", "steel"}, {"dark"}),
    "bug":      ({"grass", "psychic", "dark"}, {"fire", "fighting", "poison", "flying", "ghost", "steel"}, set()),
    "rock":     ({"fire", "ice", "flying", "bug"}, {"fighting", "ground", "steel"}, set()),
    "ghost":    ({"psychic", "ghost"}, {"dark", "steel"}, {"normal"}),
    "dragon":   ({"dragon"}, {"steel"}, set()),
    "dark":     ({"psychic", "ghost"}, {"fighting", "dark", "steel"}, set()),
    "steel":    ({"ice", "rock"}, {"fire", "water", "electric", "steel"}, set()),
}

_PRIORITY = {
    "ice-shard": 1,
    "extreme-speed": 2,
    "quick-attack": 1,
    "bullet-punch": 1,
    "mach-punch": 1,
    "vacuum-wave": 1,
    "shadow-sneak": 1,
    "aqua-jet": 1,
}

_OPP_STATS = {
    "spiritomb":        {"hp": 125, "atk": 112, "def": 128, "spa": 112, "spd": 128, "spe": 55},
    "roserade":         {"hp": 135, "atk": 90,  "def": 75,  "spa": 145, "spd": 125, "spe": 110},
    "gastrodon":        {"hp": 186, "atk": 103, "def": 88,  "spa": 112, "spd": 102, "spe": 59},
    "lucario":          {"hp": 145, "atk": 130, "def": 90,  "spa": 135, "spd": 90,  "spe": 110},
    "milotic":          {"hp": 170, "atk": 80,  "def": 99,  "spa": 120, "spd": 145, "spe": 101},
    "garchomp":         {"hp": 183, "atk": 150, "def": 115, "spa": 100, "spd": 105, "spe": 122},
    "giratina-altered": {"hp": 225, "atk": 120, "def": 140, "spa": 120, "spd": 140, "spe": 110},
}

_OPP_MOVES = {
    "spiritomb":        [("dark-pulse", "dark", "special", 80), ("shadow-ball", "ghost", "special", 80)],
    "roserade":         [("sludge-bomb", "poison", "special", 90), ("energy-ball", "grass", "special", 80)],
    "gastrodon":        [("earthquake", "ground", "physical", 100), ("surf", "water", "special", 95)],
    "lucario":          [("aura-sphere", "fighting", "special", 80), ("flash-cannon", "steel", "special", 80), ("extreme-speed", "normal", "physical", 80)],
    "milotic":          [("hydro-pump", "water", "special", 120), ("ice-beam", "ice", "special", 95)],
    "garchomp":         [("earthquake", "ground", "physical", 100), ("dragon-claw", "dragon", "physical", 80), ("stone-edge", "rock", "physical", 100)],
    "giratina-altered": [("shadow-force", "ghost", "physical", 120), ("aura-sphere", "fighting", "special", 80), ("earth-power", "ground", "special", 90)],
}

_STAGE_MULT = {
    0: 1.0, 1: 1.5, 2: 2.0, 3: 2.5, 4: 3.0, 5: 3.5, 6: 4.0,
    -1: 0.66, -2: 0.5, -3: 0.4, -4: 0.33, -5: 0.28, -6: 0.25
}


def _type_eff(move_type, def_types):
    mult = 1.0
    sup, res, imm = _TYPE_CHART.get(move_type, (set(), set(), set()))
    for d in def_types:
        if d in imm:
            return 0.0
        if d in sup:
            mult *= 2.0
        elif d in res:
            mult *= 0.5
    return mult


def _calc_damage(atk_stats, atk_stages, def_stats, def_stages, move, own_types, opp_types, roll=0.925):
    power = move.get("power") or 0
    if power <= 0:
        return 0.0
    m_type = move.get("type", "normal")
    eff = _type_eff(m_type, opp_types)
    if eff <= 0:
        return 0.0
    stab = 1.5 if m_type in own_types else 1.0
    cat = move.get("category", "physical")

    if cat == "physical":
        a = atk_stats.get("atk", 100) * _STAGE_MULT.get(atk_stages.get("attack", 0), 1.0)
        d = def_stats.get("def", 100) * _STAGE_MULT.get(def_stages.get("defense", 0), 1.0)
    else:
        a = atk_stats.get("spa", 100) * _STAGE_MULT.get(atk_stages.get("sp_atk", 0), 1.0)
        d = def_stats.get("spd", 100) * _STAGE_MULT.get(def_stages.get("sp_def", 0), 1.0)

    base = ((22.0) * power * (a / max(d, 1.0))) / 50.0 + 2.0
    return base * stab * eff * roll


def _incoming_threat(opp_sp, opp_stats, def_types, def_stats):
    moves = _OPP_MOVES.get(opp_sp, [])
    max_dmg = 0.0
    zero_stages = {}
    for m_id, m_type, m_cat, pwr in moves:
        fake_m = {"power": pwr, "type": m_type, "category": m_cat}
        dmg = _calc_damage(opp_stats, zero_stages, def_stats, zero_stages, fake_m, [m_type], def_types, roll=0.925)
        if dmg > max_dmg:
            max_dmg = dmg
    return max_dmg


def _pick_best_switch(state, switch_actions):
    bench_map = {b.get("index"): b for b in state.get("bench", []) or []}
    opp = state.get("opponent_active", {}) or {}
    opp_sp = str(opp.get("species", "")).lower()
    opp_types = opp.get("types", []) or []
    opp_stats = _OPP_STATS.get(opp_sp) or {"hp": 150, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}
    opp_stages = opp.get("stat_stages", {}) or {}
    opp_hp_pct = opp.get("hp_percent", 100.0) / 100.0
    opp_hp = max(1.0, opp_stats["hp"] * opp_hp_pct)

    best_action = switch_actions[0]
    best_score = -1e9

    for a in switch_actions:
        idx = a.get("index")
        mon = bench_map.get(idx)
        if not mon or mon.get("fainted"):
            continue
        hp_pct = mon.get("hp_percent", 0.0)
        if hp_pct <= 0:
            continue

        sp = str(mon.get("species", "")).lower()
        stats = mon.get("stats", {}) or {}
        stages = mon.get("stat_stages", {}) or {}
        types = mon.get("types", []) or []

        max_dmg = 0.0
        can_ko = False
        is_faster = (stats.get("spe", 0) * _STAGE_MULT.get(stages.get("speed", 0), 1.0)) > opp_stats["spe"]

        for m in mon.get("moves", []) or []:
            if (m.get("pp") or 0) <= 0:
                continue
            dmg = _calc_damage(stats, stages, opp_stats, opp_stages, m, types, opp_types, roll=0.925)
            if dmg > max_dmg:
                max_dmg = dmg
            min_dmg = dmg * (0.85 / 0.925)
            if min_dmg >= opp_hp:
                can_ko = True

        threat = _incoming_threat(opp_sp, opp_stats, types, stats)
        my_hp = mon.get("current_hp") or stats.get("hp", 100)

        score = max_dmg - (threat * 0.8)

        # Prioritize sweepers over fillers
        tier_weight = 1000.0
        if sp in ("weavile", "starmie", "gengar"):
            tier_weight = 3500.0
        elif sp == "gyarados":
            tier_weight = 3000.0
        elif sp in ("swinub", "pichu"):
            tier_weight = 100.0

        score += tier_weight
        if can_ko and is_faster:
            score += 5000.0
        elif can_ko:
            score += 2000.0
        elif is_faster:
            score += 800.0

        if my_hp > threat:
            score += 500.0

        score += hp_pct * 10.0

        if score > best_score:
            best_score = score
            best_action = a

    return best_action


def choose_move(state: dict) -> dict:
    try:
        legal = state.get("legal_actions", []) or []
        if not legal:
            return {"action": "struggle"}

        move_actions = [a for a in legal if a.get("action") == "move"]
        switch_actions = [a for a in legal if a.get("action") == "switch"]

        # Forced switch (on faint)
        if not move_actions:
            if switch_actions:
                return _pick_best_switch(state, switch_actions)
            return {"action": "struggle"}

        if any(a.get("action") == "struggle" for a in legal):
            return {"action": "struggle"}

        active = state.get("active_pokemon", {}) or {}
        opp = state.get("opponent_active", {}) or {}
        opp_sp = str(opp.get("species", "")).lower()
        active_sp = str(active.get("species", "")).lower()
        opp_types = opp.get("types", []) or []
        own_types = active.get("types", []) or []

        my_stats = active.get("stats", {}) or {}
        my_stages = active.get("stat_stages", {}) or {}
        opp_stats = _OPP_STATS.get(opp_sp) or {"hp": 150, "atk": 100, "def": 100, "spa": 100, "spd": 100, "spe": 100}
        opp_stages = opp.get("stat_stages", {}) or {}

        opp_hp_pct = opp.get("hp_percent", 100.0) / 100.0
        opp_hp = max(1.0, opp_stats["hp"] * opp_hp_pct)
        my_cur_hp = active.get("current_hp") or my_stats.get("hp", 100)

        my_spe = my_stats.get("spe", 100) * _STAGE_MULT.get(my_stages.get("speed", 0), 1.0)
        if active.get("status") == "paralysis":
            my_spe *= 0.25
        opp_spe = opp_stats.get("spe", 100) * _STAGE_MULT.get(opp_stages.get("speed", 0), 1.0)
        if opp.get("status") == "paralysis":
            opp_spe *= 0.25

        i_am_faster = my_spe > opp_spe
        moves = active.get("moves", []) or []

        best_move_action = move_actions[0]
        best_score = -1e9
        best_move_dmg = 0.0
        can_ko_opp = False

        for a in move_actions:
            idx = a.get("index", 0)
            if idx >= len(moves):
                continue
            m = moves[idx]
            m_id = str(m.get("identifier", "")).lower()
            pp = m.get("pp", 0)
            if pp <= 0:
                continue

            acc = (m.get("accuracy") or 100) / 100.0
            prio = _PRIORITY.get(m_id, 0)
            dmg_avg = _calc_damage(my_stats, my_stages, opp_stats, opp_stages, m, own_types, opp_types, roll=0.925)
            dmg_min = dmg_avg * (0.85 / 0.925)

            if dmg_avg > best_move_dmg:
                best_move_dmg = dmg_avg

            exp_dmg = dmg_avg * acc
            guaranteed_ko = (dmg_min >= opp_hp) and (acc >= 0.99)
            likely_ko = (dmg_avg >= opp_hp)
            moves_first = (prio > 0) or (i_am_faster and prio >= 0)

            score = exp_dmg
            if guaranteed_ko:
                can_ko_opp = True
                score += 10000.0
                if moves_first:
                    score += 5000.0
                score += pp * 0.1
            elif likely_ko:
                can_ko_opp = True
                score += 4000.0 * acc
                if moves_first:
                    score += 2000.0
            else:
                score = exp_dmg / opp_stats["hp"] * 1000.0
                if acc < 0.85:
                    score *= 0.85

            if not i_am_faster and prio > 0 and dmg_avg >= opp_hp:
                can_ko_opp = True
                score += 8000.0

            if score > best_score:
                best_score = score
                best_move_action = a

        # Tactical switches: ONLY when active cannot KO opponent
        if not can_ko_opp and switch_actions:
            threat = _incoming_threat(opp_sp, opp_stats, own_types, my_stats)
            is_critical_danger = (threat >= my_cur_hp * 0.6) and (best_move_dmg < opp_hp * 0.75)

            if is_critical_danger or (active_sp == "weavile" and opp_sp in ("lucario", "gastrodon")):
                bench_by_idx = {b.get("index"): b for b in state.get("bench", []) or []}
                for sa in switch_actions:
                    mon = bench_by_idx.get(sa.get("index"))
                    if not mon or mon.get("fainted"):
                        continue
                    msp = str(mon.get("species", "")).lower()

                    # Gastrodon -> Gyarados (immune to Earthquake)
                    if opp_sp == "gastrodon" and msp == "gyarados":
                        return sa
                    # Lucario -> Gengar (immune to Aura Sphere & Extreme Speed)
                    if opp_sp == "lucario" and msp == "gengar":
                        return sa
                    # Lucario -> Gyarados (immune to Earthquake, resists Fighting)
                    if opp_sp == "lucario" and msp == "gyarados":
                        return sa

        return best_move_action

    except Exception:
        legal = state.get("legal_actions", []) or []
        return legal[0] if legal else {"action": "struggle"}
