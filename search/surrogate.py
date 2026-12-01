"""Stage 4 surrogate: LightGBM per Tier-1 variant, bootstrap ensemble for uncertainty. CPU only.

Training data: (team, variant) -> wins / n (sample weight n). Prediction: mean and std (over the ensemble) of
L = mean_v p_v. `acquisition = mean + kappa * std` (optimistic) is used to pick which mutations get simulated.
Held-out error (MAE, Spearman of L) is computed on a 15% team split and logged on every fit.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import lightgbm as lgb
import numpy as np

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from search.features import Featurizer, T1  # noqa: E402

PARAMS = dict(objective="regression", learning_rate=0.05, num_leaves=31, min_data_in_leaf=20, feature_fraction=0.7,
              bagging_fraction=0.8, bagging_freq=1, lambda_l2=1.0, verbose=-1, num_threads=1)


def _spearman(a, b):
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1]) if len(a) > 2 else float("nan")


class Surrogate:
    def __init__(self, feat: Featurizer, n_models: int = 5, rounds: int = 400, seed: int = 0):
        self.feat, self.n_models, self.rounds, self.seed = feat, n_models, rounds, seed
        self.models = {v: [] for v in T1}
        self.log = {}

    def fit(self, teams, wins, ns, holdout: float = 0.15):
        """teams: list of Team; wins/ns: list of {variant: int}."""
        t0 = time.time()
        X = self.feat.matrix(teams)
        rng = np.random.default_rng(self.seed)
        idx = rng.permutation(len(teams))
        n_ho = int(len(teams) * holdout)
        ho, tr = idx[:n_ho], idx[n_ho:]
        Y = {v: np.array([w[v] / max(1, n[v]) for w, n in zip(wins, ns)], dtype=np.float32) for v in T1}
        W = {v: np.array([n[v] for n in ns], dtype=np.float32) for v in T1}
        pred_ho = np.zeros(n_ho)
        for v in T1:
            self.models[v] = []
            for k in range(self.n_models):
                b = rng.choice(tr, size=len(tr), replace=True)
                ds = lgb.Dataset(X[b], Y[v][b], weight=W[v][b], free_raw_data=False)
                p = dict(PARAMS, seed=int(self.seed * 100 + k))
                self.models[v].append(lgb.train(p, ds, num_boost_round=self.rounds))
            if n_ho:
                pred_ho += np.mean([m.predict(X[ho]) for m in self.models[v]], axis=0) / len(T1)
        if n_ho:
            true_ho = np.mean([Y[v][ho] for v in T1], axis=0)
            self.log = {"n_train": len(tr), "n_holdout": n_ho, "mae_L": float(np.mean(np.abs(pred_ho - true_ho))),
                        "spearman_L": _spearman(pred_ho, true_ho), "sec": round(time.time() - t0, 1)}
        return self.log

    def predict(self, teams):
        X = self.feat.matrix(teams)
        per = np.stack([np.stack([m.predict(X) for m in self.models[v]]) for v in T1])  # (3, k, n)
        L = per.mean(axis=0)  # (k, n): ensemble members' L
        return L.mean(axis=0), L.std(axis=0), per.mean(axis=1)  # mean L, std L, per-variant means (3, n)


def load_training(paths):
    """Read evaluated.jsonl files (MAP-Elites / race). Rungs are nested within a seed block, so per (team, block)
    only the entry with the largest n is kept; different blocks are summed."""
    from search.genome import from_json
    best = {}
    for p in paths:
        if not Path(p).exists():
            continue
        for line in open(p):
            try:
                e = json.loads(line)
            except json.JSONDecodeError:
                continue
            k = (e["hash"], e.get("block", 1))
            nn = e.get("n_by_variant") or {v: e["n"] for v in T1}
            if k not in best or sum(nn.values()) > sum(best[k][1].values()):
                best[k] = (e, nn)
    agg = {}
    for (h, _), (e, nn) in best.items():
        a = agg.setdefault(h, {"team": from_json(e["team"]), "wins": {v: 0 for v in T1}, "n": {v: 0 for v in T1}})
        for v in T1:
            a["wins"][v] += e["wins"][v]
            a["n"][v] += nn[v]
    vals = list(agg.values())
    return [a["team"] for a in vals], [a["wins"] for a in vals], [a["n"] for a in vals]
