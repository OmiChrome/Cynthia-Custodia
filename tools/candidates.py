"""Agent C: legal species list, pilot-friendly movesets, dominance pruning -> data/candidates.json.

Everything is computed from the ORIGINAL engine (vendor/sim): legality uses the validator's own rules
(is_default_form, not legendary/mythical, Gen 4 learnset membership, engine.data.is_move_supported),
expected damage uses engine.ai_core.expected_damage (the same function the pilot uses).

Facts this file relies on (checked in vendor/sim/engine, see reports/candidates.md):
  * Only 201 moves are supported and ALL of them are damaging (no status move is legal), so the 4
    slots are always 4 attacks. Secondary effects (ailments, flinch, stat changes, healing) are
    never applied by battle.py; only power/accuracy/priority/crit/multi-hit/drain/recoil/fixed/OHKO
    matter.
  * Pilot = SearchAgent depth 1: for each of our moves it simulates expected damage against an
    opponent it models with current_hp = max_hp = 100 (the observation hides opponent HP), so every
    move with expected damage >= ~99.5 "KOs" in its model and ties are broken by LOWEST MOVE INDEX.
    Move order inside a set therefore matters; `order_moves` picks the order with the best modelled
    outcome. When the pilot thinks it dies before moving, all moves tie and index 0 is used.
  * Cynthia (search_depth 0) scores non-KO moves by min(ED,hp)/hp * aggression * accuracy, where ED
    already includes accuracy (accuracy counted twice); guaranteed KOs score 2+acc(+0.5 if faster).

Usage: python tools/candidates.py            (writes data/candidates.json, ~2-4 min on 1 core)
"""
from __future__ import annotations

import itertools
import json
import math
import os
import pickle
import sys
import time
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from tools.onevone import load_engine  # noqa: E402  (chdirs to vendor/sim, puts it on sys.path)

NS = load_engine("vendor")
from engine.ai_core import expected_damage  # noqa: E402
from engine.damage import calculate_damage, FIXED_DAMAGE_MOVES, LEVEL_BASED_DAMAGE_MOVES, OHKO_MOVES  # noqa: E402
from engine.data import is_move_supported  # noqa: E402
from engine.stats import calc_stats  # noqa: E402
from engine.cynthia import CynthiaBot  # noqa: E402

DATA = NS["data"]
TC = DATA.type_chart
CACHE = REPO / "checkpoints" / "C_candidates" / "ed_cache.pkl"
OUT = REPO / "data" / "candidates.json"

# ---------------------------------------------------------------- opponent pool (official variants)
OPP_VARIANTS = ["public", "aggressive", "patient", "policy"]
# weights for set selection / pruning: Tier-1 teams equal, public team also stands for the 4 Tier-2
# variants that share it, Giratina (policy) small.
TEAM_W = {"public": 0.45, "aggressive": 0.25, "patient": 0.25, "policy": 0.05}


def opponent_pool() -> List[Dict]:
    """Unique (variant, species) opponents with their moves and AI params. Policy: only Giratina."""
    out = []
    for v in OPP_VARIANTS:
        bot = CynthiaBot(variant=v)
        for p in bot.team:
            if v == "policy" and p["species"] != "giratina-altered":
                continue
            out.append({"variant": v, "species": p["species"], "moves": list(p["moves"]),
                        "aggression": bot.ai_config.aggression})
    for o in out:
        n_team = sum(1 for q in out if q["variant"] == o["variant"])
        o["w"] = TEAM_W[o["variant"]] / n_team
    return out


# ---------------------------------------------------------------- legality (validator's rules)
def legal_species() -> List[str]:
    out = []
    for ident, p in DATA.pokemon.items():
        if p.is_default_form and not p.is_legendary and not p.is_mythical:
            out.append(ident)
    return sorted(out, key=lambda s: DATA.pokemon[s].pokemon_id)


def legal_moves(species: str) -> List[str]:
    return sorted(m for m in DATA.learnsets.get(species, set())
                  if m in DATA.moves and is_move_supported(DATA.moves[m]))


def lv50(species: str) -> Dict[str, int]:
    return calc_stats(DATA.pokemon[species], level=50, iv=31, ev=0)


# ---------------------------------------------------------------- move features
def recoil(m) -> float:
    return -m.drain / 100.0 if m.drain < 0 else 0.0


def is_special_move(ident: str) -> bool:
    return ident in FIXED_DAMAGE_MOVES or ident in LEVEL_BASED_DAMAGE_MOVES or ident in OHKO_MOVES


def move_base_value(m, atk: int, spa: int, types) -> float:
    """Stat-weighted, type-agnostic strength used only to prefilter dominated moves per type."""
    if m.identifier in OHKO_MOVES:
        return 0.3 * 160 * 1.0
    if m.identifier in FIXED_DAMAGE_MOVES or m.identifier in LEVEL_BASED_DAMAGE_MOVES:
        return 50.0
    pw = m.power or 0
    hits = 1.0
    if (m.max_hits or 1) > 1:
        hits = float(m.min_hits) if m.min_hits == m.max_hits else 3.0
    crit = 1.0 + (0.0625 if m.crit_rate == 0 else 0.125 if m.crit_rate == 1 else 0.25)
    stat = atk if m.category == "physical" else spa
    stab = 1.5 if m.type in types else 1.0
    acc = (m.accuracy or 100) / 100.0
    return (pw * stat / 100.0 * hits + 2 * hits) * stab * acc * crit * (1 - 0.5 * recoil(m))


def prefilter_moves(species: str, moves: List[str]) -> List[str]:
    """Keep per (type, category): top-2 by value, top-1 accurate (>=95, no recoil) and highest-PP
    variants, plus every priority / fixed-damage / OHKO / drain move. Removes strictly worse duplicates."""
    p = DATA.pokemon[species]
    st = lv50(species)
    groups: Dict[Tuple[str, str], List] = {}
    keep = set()
    for mid in moves:
        m = DATA.moves[mid]
        if m.priority > 0 or is_special_move(mid):
            keep.add(mid)
            continue
        groups.setdefault((m.type, m.category), []).append(m)
    for (_t, _c), ms in groups.items():
        ms.sort(key=lambda m: -move_base_value(m, st["atk"], st["spa"], p.types))
        keep.update(m.identifier for m in ms[:2])
        safe = [m for m in ms if (m.accuracy or 100) >= 95 and recoil(m) == 0]
        if safe:
            keep.add(safe[0].identifier)
        dr = [m for m in ms if m.drain > 0]
        if dr:
            keep.add(dr[0].identifier)
        hipp = [m for m in ms if m.pp >= 15]
        if hipp:
            keep.add(hipp[0].identifier)
    return sorted(keep)


# ---------------------------------------------------------------- damage tables (cached)
_ED: Dict[Tuple[str, str, str], Tuple[float, int]] = {}


def ed_min(att: str, move: str, dfn: str) -> Tuple[float, int]:
    """(expected damage as the AIs compute it, guaranteed-min damage at roll 85 no crit x min_hits)."""
    k = (att, move, dfn)
    v = _ED.get(k)
    if v is None:
        a = DATA.pokemon[att]
        d = DATA.pokemon[dfn]
        m = DATA.moves[move]
        e = expected_damage(attacker=a, move=m, defender=d, data=DATA)
        mn = calculate_damage(attacker=a, defender=d, move=m, type_chart=TC, is_crit=False, roll=85, level=50)
        mn *= (m.min_hits or 1)
        v = (e, mn)
        _ED[k] = v
    return v


def load_cache():
    if CACHE.is_file():
        with open(CACHE, "rb") as f:
            _ED.update(pickle.load(f))


def save_cache():
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(_ED, f)
    os.replace(tmp, CACHE)


# ---------------------------------------------------------------- deterministic expected duel
def cynthia_pick(opp: Dict, species: str, our_hp: int, opp_faster: bool) -> Tuple[float, int]:
    """Emulate score_legal_move for Cynthia vs our mon at our_hp. Returns (ED of picked move, priority)."""
    best = None
    for i, mid in enumerate(opp["moves"]):
        m = DATA.moves[mid]
        e, mn = ed_min(opp["species"], mid, species)
        acc = (m.accuracy or 100) / 100.0
        if mn >= our_hp and mn > 0:
            sc = 2.0 + acc + (0.5 if (m.priority > 0 or opp_faster) else 0.0) - (0.3 if m.drain < 0 else 0)
        elif e >= our_hp:
            sc = 1.2 + 0.6 * acc
        else:
            sc = min(e, our_hp) / our_hp * opp["aggression"] * acc + (0.05 if m.priority > 0 else 0)
        if m.drain < 0 and not (mn >= our_hp):
            sc -= 0.10 * (e * recoil(m)) / max(1, our_hp)
        key = (-sc, i)
        if best is None or key < best[0]:
            best = (key, e, m.priority)
    return best[1], best[2]


def pilot_pick(eds: List[float], prios: List[int], doomed: bool) -> int:
    """Emulate the depth-1 search: opponent modelled as 100 HP; ties -> lowest index."""
    if doomed:
        # only a priority move that 'KOs' in the 100-HP model escapes; otherwise all tie -> index 0
        for i, (e, p) in enumerate(zip(eds, prios)):
            if p > 0 and e >= 99.5:
                return i
        return 0
    keys = [max(0, int(100 - e)) for e in eds]
    best = min(keys)
    return keys.index(best)


def duel(species: str, moves: List[str], opp: Dict, order_aware: bool = True) -> Tuple[float, int]:
    """Deterministic expected-value 1v1 (turn loop on expected damages). Returns (score, win) with
    score in [-1, 2]: win -> 1 + our HP fraction left, loss -> -(their HP fraction left)."""
    st = lv50(species)
    ost = lv50(opp["species"])
    hp_a, hp_b = float(st["hp"]), float(ost["hp"])
    max_a, max_b = hp_a, hp_b
    mobjs = [DATA.moves[m] for m in moves]
    eds = [ed_min(species, m, opp["species"])[0] for m in moves]
    prios = [m.priority for m in mobjs]
    pp = [m.pp for m in mobjs]
    opp_faster = ost["spe"] > st["spe"]
    tie = ost["spe"] == st["spe"]
    for _turn in range(60):
        e_in, p_in = cynthia_pick(opp, species, max(1, int(hp_a)), opp_faster)
        avail = [i for i in range(4) if pp[i] > 0]
        if not avail:
            i = None
            e_out, p_out, rec, dr = 0.0, 0, 0.0, 0.0
        else:
            doomed = (opp_faster or tie) and e_in >= hp_a
            sub_eds = [eds[i] if pp[i] > 0 else -1.0 for i in range(4)]
            if order_aware:
                i = pilot_pick(sub_eds, prios, doomed)
                if pp[i] <= 0:
                    i = max(avail, key=lambda j: eds[j])
            else:
                i = max(avail, key=lambda j: eds[j])
            pp[i] -= 1
            e_out, p_out = eds[i], prios[i]
            rec = recoil(mobjs[i])
            dr = mobjs[i].drain / 100.0 if mobjs[i].drain > 0 else 0.0
        we_first = p_out > p_in or (p_out == p_in and (not opp_faster) and not tie)
        if p_out == p_in and tie:
            we_first = False  # conservative on speed ties
        order = ("a", "b") if we_first else ("b", "a")
        for side in order:
            if side == "a":
                dealt = min(hp_b, e_out)
                hp_b -= dealt
                hp_a = min(max_a, hp_a - dealt * rec + dealt * dr)
                if hp_b <= 0.5:
                    return 1.0 + max(0.0, hp_a) / max_a, 1
                if hp_a <= 0.5:
                    return -(hp_b / max_b), 0
            else:
                hp_a -= e_in
                if hp_a <= 0.5:
                    return -(hp_b / max_b), 0
    return -(hp_b / max_b), 0


# ---------------------------------------------------------------- moveset search
def fast_scores(species: str, cand: List[str], pool: List[Dict]) -> np.ndarray:
    """Vectorized closed-form duel score for every 4-subset (ideal pilot: always best ED move).
    Returns (subsets, scores[n_subsets, n_opp])."""
    st = lv50(species)
    hp_a = st["hp"]
    n = len(cand)
    ED = np.array([[ed_min(species, m, o["species"])[0] for o in pool] for m in cand])  # [n, O]
    REC = np.array([recoil(DATA.moves[m]) for m in cand])
    PR = np.array([DATA.moves[m].priority for m in cand])
    d_in = np.array([cynthia_pick(o, species, hp_a, lv50(o["species"])["spe"] > st["spe"])[0] for o in pool])
    o_prio = np.array([cynthia_pick(o, species, hp_a, lv50(o["species"])["spe"] > st["spe"])[1] for o in pool])
    hp_b = np.array([lv50(o["species"])["hp"] for o in pool], dtype=float)
    faster = np.array([st["spe"] > lv50(o["species"])["spe"] for o in pool])
    subs = list(itertools.combinations(range(n), min(4, n)))
    S = np.array(subs)  # [K, 4]
    E = ED[S]  # [K, 4, O]
    best_i = E.argmax(axis=1)  # [K, O]
    d_out = np.take_along_axis(E, best_i[:, None, :], axis=1)[:, 0, :]
    idx = np.take_along_axis(np.broadcast_to(S[:, :, None], E.shape), best_i[:, None, :], axis=1)[:, 0, :]
    rec = REC[idx]
    pr = PR[idx]
    first = (pr > o_prio[None, :]) | ((pr == o_prio[None, :]) & faster[None, :])
    with np.errstate(divide="ignore", invalid="ignore"):
        k = np.ceil(hp_b[None, :] / np.maximum(d_out, 1e-9))
        j = np.ceil(hp_a / np.maximum(d_in, 1e-9))[None, :]
        win = np.where(first, k <= j, k < j)
        taken = np.where(first, (k - 1) * d_in[None, :], k * d_in[None, :]) + np.minimum(hp_b[None, :], k * d_out) * rec
        s_win = 1.0 + np.clip(hp_a - taken, 0, None) / hp_a
        hits = np.where(first, j, j - 1)
        s_loss = -np.clip(1.0 - hits * d_out / hp_b[None, :], 0, 1)
    sc = np.where(win, s_win, s_loss)
    sc = np.where(d_out <= 0, -1.0, sc)
    return S, sc


def order_moves(species: str, moves: List[str], pool: List[Dict], w: np.ndarray) -> Tuple[List[str], np.ndarray]:
    """Best of the 24 orders under the order-aware duel (pilot's 100-HP saturation + doom rule).
    Ties -> keep higher accuracy / no-recoil / higher PP moves first."""
    def pref(m):
        mo = DATA.moves[m]
        return (-(mo.accuracy or 100), recoil(mo), -mo.pp)
    base = sorted(moves, key=pref)
    best = None
    for perm in itertools.permutations(base):
        v = np.array([duel(species, list(perm), o)[0] for o in pool])
        tot = float(v @ w)
        if best is None or tot > best[0] + 1e-9:
            best = (tot, list(perm), v)
    return best[1], best[2]


def build_sets(species: str, pool: List[Dict], w: np.ndarray) -> List[Dict]:
    allm = legal_moves(species)
    cand = prefilter_moves(species, allm)
    if len(cand) < 4:
        # pad with whatever legal damaging moves exist (all supported moves are damaging)
        extra = [m for m in allm if m not in cand]
        cand = cand + extra[: 4 - len(cand)]
    if len(cand) < 4:
        return []  # cannot field 4 distinct legal moves
    S, sc = fast_scores(species, cand, pool)
    tot = sc @ w
    pub_mask = np.array([1.0 if o["variant"] == "public" else 0.0 for o in pool])
    agg_mask = np.array([1.0 if o["variant"] == "aggressive" else 0.0 for o in pool])
    pat_mask = np.array([1.0 if o["variant"] == "patient" else 0.0 for o in pool])

    def mv(row):
        return [cand[i] for i in S[row]]

    def has(row, pred):
        return any(pred(DATA.moves[cand[i]]) for i in S[row])

    picks: List[Tuple[str, int, str]] = []
    r = int(np.argmax(tot))
    picks.append(("pool", r, "best weighted expected-duel score over the official pool"))
    picks.append(("public", int(np.argmax(sc @ pub_mask)), "best vs the public team (Spiritomb..Garchomp)"))
    picks.append(("aggr_patient", int(np.argmax(sc @ (agg_mask + pat_mask))), "best vs aggressive+patient teams"))
    safe_rows = [i for i in range(len(S)) if not has(i, lambda m: (m.accuracy or 100) < 90 or m.drain < 0 or m.pp <= 5)]
    if safe_rows:
        rr = max(safe_rows, key=lambda i: tot[i])
        picks.append(("safe", rr, "no move <90% accuracy, no recoil, no 5-PP move"))
    pr_rows = [i for i in range(len(S)) if has(i, lambda m: m.priority > 0)]
    if pr_rows:
        rr = max(pr_rows, key=lambda i: tot[i])
        picks.append(("priority", rr, "best set containing a priority move"))
    sp_rows = [i for i in range(len(S)) if has(i, lambda m: is_special_move(m.identifier))]
    if sp_rows:
        rr = max(sp_rows, key=lambda i: tot[i])
        kinds = sorted({cand[j] for j in S[rr] if is_special_move(cand[j])})
        picks.append(("special", rr, "best set with fixed-damage/OHKO move(s): " + ",".join(kinds)))
    out, seen = [], set()
    for name, row, why in picks:
        key = tuple(sorted(mv(row)))
        if key in seen:
            for o in out:
                if tuple(sorted(o["moves"])) == key:
                    o["tags"].append(name)
            continue
        seen.add(key)
        ordered, vec = order_moves(species, mv(row), pool, w)
        out.append({"name": f"{species}:{name}", "tags": [name], "moves": ordered, "rationale": why,
                    "duel_vec": [round(float(x), 3) for x in vec], "duel_score": round(float(vec @ w), 4)})
    return out[:5]


# ---------------------------------------------------------------- pruning
def prune(entries: Dict[str, Dict], pool: List[Dict], d_opp: float = 0.15, d_agg: float = 0.05) -> Dict[str, Tuple[str, str]]:
    """epsilon-frontier pruning on the expected-duel scores.

    Criteria: each of the 19 pool opponents (value = A's best set vs that opponent), each Tier-1 team
    (mean over its 6 mons), and the weighted total. Species A survives a criterion if NO other species
    B with (cost_B < cost_A, or same cost and higher total) reaches value_B >= value_A - delta
    (delta = d_opp per opponent, d_agg for aggregates). A is kept if it survives at least one
    criterion or is protected. The pruned species' dominator is the cheapest B that beats it on the
    weighted total within its cost. Returns {pruned_species: (dominator, note)}."""
    sp = list(entries)
    cost = {s: entries[s]["cost"] for s in sp}
    tot = {s: entries[s]["best_score"] for s in sp}
    env = {s: np.max(np.array([st["duel_vec"] for st in entries[s]["sets"]]), axis=0) for s in sp}
    crits = [({s: env[s][o] for s in sp}, d_opp, f"vs {pool[o]['variant']}/{pool[o]['species']}") for o in range(len(pool))]
    for t in ("public", "aggressive", "patient"):
        m = np.array([1.0 if o["variant"] == t else 0.0 for o in pool]) / 6.0
        crits.append(({s: max(float(np.array(x["duel_vec"]) @ m) for x in entries[s]["sets"]) for s in sp}, d_agg, f"{t} team mean"))
    crits.append((tot, d_agg, "weighted total"))

    def beats(b, a):
        return cost[b] < cost[a] or (cost[b] == cost[a] and tot[b] > tot[a])

    for s in sp:
        entries[s]["frontier"] = []
    for vals, delta, label in crits:
        for a in sp:
            if not any(beats(b, a) and vals[b] >= vals[a] - delta for b in sp if b != a):
                entries[a]["frontier"].append(label)
    pruned = {}
    for a in sp:
        if entries[a]["frontier"] or entries[a].get("protected"):
            continue
        # report the single species that epsilon-covers A on the most criteria (ties: cheaper, higher total)
        cov = []
        for b in sp:
            if b == a or not beats(b, a):
                continue
            n = sum(1 for vals, delta, _ in crits if vals[b] >= vals[a] - delta)
            cov.append((n, -cost[b], tot[b], b))
        n, _, _, b = max(cov)
        pruned[a] = (b, f"epsilon-covered on all {len(crits)} criteria by cheaper/equal species; "
                        f"{b} alone covers {n}/{len(crits)}")
    return pruned


# Rescued after the real 1v1 validation of EVERY pruned species' best set (fastsim, N=200 per cell,
# seeds 300000-300199; reports/candidates.md section 6). Rule: restore a pruned species if its 1v1 mean
# P(win) (Tier-1 overall, or vs one Tier-1 team by > 0.02) beats every kept species at <= its cost, or
# it is the cheapest P(win) >= 0.75 answer to a Tier-1 opponent mon.
RESCUED = {
    "hippowdon": "1v1 rescue: Tier-1 mean 0.758 > best kept at cost<=9 (0.709); aggressive 0.970",
    "gliscor": "1v1 rescue: Tier-1 mean 0.743 > best kept at cost<=9 (0.709); aggressive 0.954",
    "spheal": "1v1 rescue: Tier-1 mean 0.188 > best kept at cost<=4 (0.170)",
    "hippopotas": "1v1 rescue: Tier-1 mean 0.174 > best kept at cost<=4; aggressive 0.285 vs 0.179",
    "snorlax": "1v1 rescue: public-team mean 0.853 > best kept at cost<=10 (0.714)",
    "gyarados": "1v1 rescue: public-team mean 0.826 > best kept at cost<=10 (0.714)",
    "vaporeon": "1v1 rescue: patient-team mean 0.890 > best kept at cost<=9 (0.835)",
    "politoed": "1v1 rescue: patient-team mean 0.882 > best kept at cost<=9 (0.835)",
    "grovyle": "1v1 rescue: cheapest answer to public Milotic (cost 6, P(win) 0.95; cheapest kept is cost 7)",
}


def main():
    t0 = time.time()
    load_cache()
    n_cache = len(_ED)
    pool = opponent_pool()
    w = np.array([o["w"] for o in pool])
    species = legal_species()
    print(f"legal species: {len(species)}; pool opponents: {len(pool)}", flush=True)
    entries: Dict[str, Dict] = {}
    no_sets = []
    for n, s in enumerate(species):
        p = DATA.pokemon[s]
        sets = build_sets(s, pool, w)
        if not sets:
            no_sets.append(s)
            continue
        st = lv50(s)
        allm = legal_moves(s)
        e = {
            "species": s, "cost": DATA.costs[s], "bst": p.bst, "types": list(p.types), "generation": p.generation,
            "base": {"hp": p.hp, "atk": p.attack, "def": p.defense, "spa": p.sp_atk, "spd": p.sp_def, "spe": p.speed},
            "lv50": st, "n_legal_moves": len(allm),
            "has_priority": sorted(m for m in allm if DATA.moves[m].priority > 0),
            "has_special": sorted(m for m in allm if is_special_move(m)),
            "sets": sets, "best_score": max(x["duel_score"] for x in sets),
        }
        entries[s] = e
        if n % 50 == 0:
            print(f"  {n}/{len(species)} {s} {time.time()-t0:.0f}s", flush=True)
    if len(_ED) != n_cache:
        save_cache()
    # protection: best fixed-damage/OHKO/priority specialist per cost (<=4) and the top-3 1-2 point fillers
    for c in range(1, 5):
        for tag in ("special", "priority"):
            cands = [s for s, e in entries.items() if e["cost"] == c and any(tag in x["tags"] for x in e["sets"])]
            if cands:
                bs = max(cands, key=lambda s: max(x["duel_score"] for x in entries[s]["sets"] if tag in x["tags"]))
                entries[bs]["protected"] = entries[bs].get("protected", []) + [f"best {tag} specialist at cost {c}"]
    for c in (1, 2):
        for s in sorted([s for s, e in entries.items() if e["cost"] == c], key=lambda s: -entries[s]["best_score"])[:3]:
            entries[s]["protected"] = entries[s].get("protected", []) + [f"top-3 filler at cost {c}"]
    for bf in ("meomeow", "datasage"):
        with open(REPO / "baselines" / f"{bf}.json") as f:
            bt = json.load(f)
        for mon in bt["pokemon"]:
            s, mvs = mon["species"], [m.lower() for m in mon["moves"]]
            e = entries.get(s)
            if e is None:
                continue
            e["protected"] = e.get("protected", []) + [f"member of baseline {bf}"]
            if not any(sorted(x["moves"]) == sorted(mvs) for x in e["sets"]):
                vec = np.array([duel(s, mvs, o)[0] for o in pool])
                e["sets"].append({"name": f"{s}:baseline_{bf}", "tags": [f"baseline_{bf}"], "moves": mvs,
                                  "rationale": f"exact set used by baseline team {bf} (its order)",
                                  "duel_vec": [round(float(x), 3) for x in vec], "duel_score": round(float(vec @ w), 4)})
    for s, why in RESCUED.items():
        if s in entries:
            entries[s]["protected"] = entries[s].get("protected", []) + [why]
    pruned = prune(entries, pool)
    kept = {s: e for s, e in entries.items() if s not in pruned}
    print(f"kept after epsilon-frontier pruning: {len(kept)}", flush=True)
    out = {
        "meta": {
            "generated_by": "tools/candidates.py", "engine": "vendor/sim",
            "n_legal_species": len(species), "n_with_sets": len(entries), "n_kept": len(kept),
            "pool": [{k: o[k] for k in ("variant", "species", "moves", "w")} for o in pool],
            "duel_score": "deterministic expected-damage 1v1: win -> 1+HP frac left, loss -> -(opp HP frac left); "
                          "duel_vec is per pool opponent in meta.pool order, duel_score is the weighted mean",
            "secs": round(time.time() - t0, 1),
        },
        "candidates": sorted(kept.values(), key=lambda e: (e["cost"], -e["best_score"])),
        "pruned": [{"species": a, "cost": entries[a]["cost"], "dominated_by": b, "dominator_cost": entries[b]["cost"],
                    "best_score": entries[a]["best_score"], "dominator_score": entries[b]["best_score"], "note": note,
                    "best_set": max(entries[a]["sets"], key=lambda x: x["duel_score"])["moves"]}
                   for a, (b, note) in sorted(pruned.items(), key=lambda kv: (entries[kv[0]]["cost"], kv[0]))],
        "no_legal_set": no_sets,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print(f"wrote {OUT} in {time.time()-t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
