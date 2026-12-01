"""Team features for the surrogate (Stage 4).

- species bag (one column per pool species) + lead species one-hot
- move-type bag (counts over the 24 moves), physical/special split, priority-move count, fixed/OHKO count
- cost profile (total, max, n<=2, n>=9), speed profile (lead speed, max, mean, n mons faster than 100 at lv50)
- 1v1-table features per Tier-1 variant: for each opponent mon the best P(win) in our team -> mean, min, count >= .75;
  lead P vs the fixed leads (Salamence / Gliscor) and mean vs the public six; team mean P
- order features: cost/speed of slots 0-2 (replacement-order proxies)
"""
from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.genome import Pool  # noqa: E402

T1 = ("public", "aggressive", "patient")
TYPES = ("normal", "fire", "water", "electric", "grass", "ice", "fighting", "poison", "ground", "flying", "psychic",
         "bug", "rock", "ghost", "dragon", "dark", "steel")


class Featurizer:
    def __init__(self, pool: Pool):
        self.pool = pool
        self.species = sorted(pool.cost)
        self.sp_idx = {s: i for i, s in enumerate(self.species)}
        d = pd.read_parquet(REPO / "data" / "matchups_1v1.parquet")
        d = d[d.engine == "fast"]
        d = d[d.opp_variant.isin(T1)]
        self.opps = {v: sorted(d[d.opp_variant == v].opp_species.unique()) for v in T1}
        # P lookup by (species, frozenset(moves)) and species-level fallback (max over its sets)
        self.p_set, self.p_sp = {}, {}
        for (sp, mv), g in d.groupby(["species", "moves"]):
            key = (sp, frozenset(mv.split("/")))
            self.p_set[key] = {(r.opp_variant, r.opp_species): r.p_win for r in g.itertuples()}
        for sp, g in d.groupby("species"):
            self.p_sp[sp] = g.groupby(["opp_variant", "opp_species"]).p_win.max().to_dict()
        self.names = self._names()
        assert len(set(self.names)) == len(self.names), "duplicate feature names"

    def _pv(self, sp, moves):
        return self.p_set.get((sp, frozenset(moves))) or self.p_sp.get(sp) or {}

    def _names(self):
        n = [f"sp_{s}" for s in self.species] + [f"ld1_{s}" for s in self.species]
        n += [f"mt_{t}" for t in TYPES] + ["n_phys", "n_spec", "n_prio", "n_fixed"]
        n += ["cost", "cost_max", "n_cheap", "n_exp", "spe_lead", "spe_max", "spe_mean", "n_fast"]
        for v in T1:
            n += [f"{v}_best_mean", f"{v}_best_min", f"{v}_n_ans", f"{v}_team_mean"]
        n += ["lead_salamence", "lead_gliscor", "lead_public_mean", "lead_public_min"]
        n += ["s1_cost", "s2_cost", "s1_spe", "s2_spe"]
        return n

    @lru_cache(maxsize=None)
    def _move(self, m):
        mv = self.pool.data.moves.get(m)
        return (getattr(mv, "type", "?"), getattr(mv, "category", "?"), getattr(mv, "priority", 0) or 0,
                getattr(mv, "power", None))

    def _spe(self, sp):
        lv = self.pool.info[sp].get("lv50")
        if lv:
            return lv["spe"]
        pk = self.pool.data.pokemon.get(sp)
        return (2 * pk.speed + 31) * 50 // 100 + 5  # lv50, IV31, EV0, neutral

    def row(self, team) -> np.ndarray:
        x = np.zeros(len(self.names), dtype=np.float32)
        S = len(self.species)
        for sp, _ in team:
            x[self.sp_idx[sp]] = 1
        x[S + self.sp_idx[team[0][0]]] = 1
        o = 2 * S
        nphys = nspec = nprio = nfixed = 0
        for _, mv in team:
            for m in mv:
                t, c, pr, pw = self._move(m)
                if t in TYPES:
                    x[o + TYPES.index(t)] += 1
                nphys += c == "physical"
                nspec += c == "special"
                nprio += pr > 0
                nfixed += pw is None
        o += len(TYPES)
        x[o:o + 4] = (nphys, nspec, nprio, nfixed)
        o += 4
        costs = [self.pool.cost[s] for s, _ in team]
        spes = [self._spe(s) for s, _ in team]
        x[o:o + 8] = (sum(costs), max(costs), sum(c <= 2 for c in costs), sum(c >= 9 for c in costs),
                      spes[0], max(spes), float(np.mean(spes)), sum(s > 120 for s in spes))
        o += 8
        pv = [self._pv(sp, mv) for sp, mv in team]
        for v in T1:
            bests = [max(p.get((v, m), 0.0) for p in pv) for m in self.opps[v]]
            allp = [p.get((v, m), 0.0) for p in pv for m in self.opps[v]]
            x[o:o + 4] = (np.mean(bests), min(bests), sum(b >= 0.75 for b in bests), np.mean(allp))
            o += 4
        lp = pv[0]
        pub = [lp.get(("public", m), 0.0) for m in self.opps["public"]]
        x[o:o + 4] = (lp.get(("aggressive", "salamence"), 0.0), lp.get(("patient", "gliscor"), 0.0), np.mean(pub), min(pub))
        o += 4
        x[o:o + 4] = (costs[1], costs[2], spes[1], spes[2])
        return x

    def matrix(self, teams) -> np.ndarray:
        return np.stack([self.row(t) for t in teams]) if teams else np.zeros((0, len(self.names)), np.float32)
