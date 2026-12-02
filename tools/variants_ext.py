"""One dispatcher for every variant label used in Phase 4, on either engine (fastsim or the ORIGINAL vendor/sim).

Labels:
  "public", "aggressive", ...            official variants (vendor: engine.runner.run_battle; fast: fastsim.runner.run_battle)
  "file:<path>"                          custom/synthetic Cynthia config (vendor: tools/custom_variant.run_battle_cfg)
  "public_lead:<mon>"                    FORCED-LEAD public (Phase 4 Stage A). Semantics: public AI params; Cynthia's order is
                                         exactly public's per-seed team_for_seed(seed) shuffle with <mon> moved to the front
                                         (the other five keep their shuffled order); battle RNG seed unchanged; variant name
                                         stays "public". So when public's natural lead for a seed is <mon>, the result is
                                         IDENTICAL to plain public (checked by tests/test_variants_ext.py).
run_any(team, label, seed, engine="fast", debug=False) -> run_battle-style result dict.
"""
from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
CYNTHIA_PUBLIC = ("spiritomb", "roserade", "gastrodon", "lucario", "milotic", "garchomp")


def forced_order(order, mon):
    order = [dict(p) for p in order]
    i = next(k for k, p in enumerate(order) if p["species"] == mon)
    return [order[i]] + order[:i] + order[i + 1:]


@lru_cache(maxsize=None)
def _fast_public():
    from fastsim.runner import make_cynthia
    return make_cynthia("public")[0]


def _vendor_public():
    if str(VENDOR) not in sys.path:
        sys.path.insert(0, str(VENDOR))
    from engine.cynthia import CynthiaBot
    return CynthiaBot(variant="public")


_POL = {}


def load_policy(path: str, engine: str = "fast"):
    """Load a policy file's choose_move (cached). In vendor mode the policy's optional fastsim imports are swapped for
    the organizers' engine, so vendor runs use only vendor/sim code."""
    key = (path, engine)
    if key not in _POL:
        import importlib.util
        import types
        if str(VENDOR) not in sys.path:  # the policy imports engine.* (organizers' modules)
            sys.path.append(str(VENDOR))
        src = (REPO / path).read_text()
        if engine != "fast":
            src = src.replace("from fastsim.baseline_policy import", "from engine.baseline_policy import")
            src = src.replace("from fastsim.runner import _get_data as _load", "from engine.data import load_all as _load")
        mod = types.ModuleType("pol_" + Path(path).stem)
        mod.__file__ = str(REPO / path)
        code = compile(src, str(REPO / path), "exec")
        exec(code, mod.__dict__)  # noqa: S102 - our own policy files (submission/, policies/)
        _POL[key] = mod.choose_move
    return _POL[key]


def run_any(team, label: str, seed: int, engine: str = "fast", debug: bool = False):
    if label.startswith("pol:"):  # "pol:<policy.py>|<inner label>" (inner "public" -> engine swaps to "policy")
        path, inner = label[4:].split("|", 1)
        return _run_pol(team, inner, seed, engine, debug, load_policy(path, engine))
    if engine == "fast":
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from fastsim.runner import run_battle, run_battle_teams
        if label.startswith("public_lead:"):
            mon = label.split(":", 1)[1]
            tb = forced_order(_fast_public().team_for_seed(seed), mon)
            return run_battle_teams(team, tb, seed, "public", debug=debug, validate=True)
        if label.startswith("file:"):
            return run_battle(team, seed=seed, variant=str(REPO / label[5:]), debug=debug)
        return run_battle(team, seed=seed, variant=label, debug=debug)
    # ---- ORIGINAL vendor/sim ----
    sys.path.insert(0, str(REPO / "tools"))
    from custom_variant import run_battle_cfg, official_config_path
    if label.startswith("public_lead:"):
        mon = label.split(":", 1)[1]
        tb = forced_order(_vendor_public().team_for_seed(seed), mon)
        return run_battle_cfg(team, seed, official_config_path("public"), debug=debug, allow_reserved=True, team_b=tb)
    if label.startswith("file:"):
        return run_battle_cfg(team, seed, REPO / label[5:], debug=debug)
    cwd = os.getcwd()
    try:
        os.chdir(VENDOR)
        if str(VENDOR) not in sys.path:
            sys.path.insert(0, str(VENDOR))
        from engine.runner import run_battle
        return run_battle(team, seed=seed, variant=label, debug=debug)
    finally:
        os.chdir(cwd)


def _run_pol(team, label, seed, engine, debug, policy):
    if engine == "fast":
        if str(REPO) not in sys.path:
            sys.path.insert(0, str(REPO))
        from fastsim.runner import run_battle
        if label.startswith("file:"):
            return run_battle(team, seed=seed, variant=str(REPO / label[5:]), debug=debug, policy=policy)
        return run_battle(team, seed=seed, variant=label, debug=debug, policy=policy)
    if label.startswith("file:") or label.startswith("public_lead:"):
        raise ValueError("vendor policy runs support official variants only")
    cwd = os.getcwd()
    try:
        os.chdir(VENDOR)
        if str(VENDOR) not in sys.path:
            sys.path.insert(0, str(VENDOR))
        from engine.runner import run_battle
        return run_battle(team, seed=seed, variant=label, debug=debug, policy=policy)
    finally:
        os.chdir(cwd)
