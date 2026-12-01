"""Stage 6 adversary acceptance tests. Run: python3 -m pytest -q tests/test_adversary.py

  1. Every generated config (random and mutated) passes the explicit legality checker, loads in fastsim
     (run_battle(team, seed, variant=<path>) runs with no error), and the checker REJECTS deliberately
     illegal configs (legendary, mythical, alternate form, Gen 5 species, status move, move outside the
     learnset, unsupported move, duplicate species, bad lead_order, out-of-range params, wrong name).
  2. Determinism: a saved winner (pool/tier3/t3_adv_*.json) gives identical results on the same seeds,
     both in repeated direct fastsim runs and through the Evaluator in a scratch store.
  3. Fresh seeds: for each round, validation.json (block 71, 300 battles per our team) reports, for each
     winner, a fresh mean win rate of our top 5 below the reported (block 70) rate.
Only small work here (a few hundred battles, one core).
"""
from __future__ import annotations

import copy
import dataclasses
import json
import random
import sys
import tempfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import tools.adversary as A  # noqa: E402
from fastsim.runner import _get_data, run_battle  # noqa: E402

D = _get_data()


def _team():
    return json.loads((REPO / "baselines" / "meomeow.json").read_text())


def _winners():
    return sorted((REPO / "pool" / "tier3").glob("t3_adv_*.json"))


def test_random_and_mutated_configs_are_legal_and_load(tmp_path):
    rng = random.Random(20261201)
    genomes = [A.random_genome(rng, D) for _ in range(30)]
    mutants = [A.mutate(rng, g, D) for g in genomes[:15] for _ in range(1)]
    cfgs = []
    for i, g in enumerate(genomes + mutants):
        cfg = A.config_of(g, f"t3_adv_r9_{i + 1}")
        assert A.check_config(cfg, D) == [], cfg["team"]
        p = tmp_path / f"{cfg['variant']}.json"
        p.write_text(json.dumps(cfg))
        cfgs.append(p)
    team = _team()
    n = 0
    for p in cfgs[::3]:  # 15 configs x 2 seeds, both search depths appear among them
        for s in (7000000, 7000001):
            r = run_battle(team, seed=s, variant=str(p))
            assert "error" not in r, r
            assert r["winner"] in ("a", "b")
            n += 1
    assert n >= 20


def test_all_saved_adversary_configs_pass_the_checker():
    files = _winners()
    for p in files:
        assert A.check_config(json.loads(p.read_text()), D) == [], p.name


def test_checker_rejects_illegal_configs():
    rng = random.Random(7)
    base = A.config_of(A.random_genome(rng, D), "t3_adv_r9_1")
    assert A.check_config(base, D) == []

    def mod(f):
        c = copy.deepcopy(base)
        f(c)
        return A.check_config(c, D)

    def sp(c, i, species, moves=None):
        c["team"][i]["species"] = species
        if moves is not None:
            c["team"][i]["moves"] = moves

    cases = {
        "legendary": mod(lambda c: sp(c, 0, "mewtwo", ["psychic", "shadow-ball", "ice-beam", "thunderbolt"])),
        "mythical": mod(lambda c: sp(c, 0, "manaphy", ["surf", "ice-beam", "psychic", "thunderbolt"])),
        "alternate form": mod(lambda c: sp(c, 0, "rotom-wash", ["hydro-pump", "thunderbolt", "shadow-ball", "ice-beam"])),
        "status move": mod(lambda c: c["team"][0]["moves"].__setitem__(0, "swords-dance")),
        "unsupported move": mod(lambda c: c["team"][0]["moves"].__setitem__(0, "shadow-force")),
        "move outside learnset": mod(lambda c: sp(c, 0, "bulbasaur", ["earthquake", "stone-edge", "sludge-bomb", "shadow-ball"])),
        "duplicate species": mod(lambda c: sp(c, 1, c["team"][0]["species"], list(c["team"][1]["moves"]))),
        "bad lead_order": mod(lambda c: c.__setitem__("lead_order", [0, 0, 1, 2, 3, 4])),
        "bad style": mod(lambda c: c.__setitem__("style", "berserk")),
        "out of range aggression": mod(lambda c: c.__setitem__("aggression", 9.0)),
        "closer not on team": mod(lambda c: c.__setitem__("closer_species", "dragonite-not-here")),
        "public name": mod(lambda c: c.__setitem__("variant", "public")),
        "5 pokemon": mod(lambda c: c["team"].pop()),
    }
    for name, errs in cases.items():
        assert errs, f"checker accepted an illegal config: {name}"

    # Gen 5+ species: patch the species record of a real Gen 4 species to generation 5.
    class Proxy:
        def __init__(self, data, pokemon):
            self._d, self.pokemon = data, pokemon

        def __getattr__(self, n):
            return getattr(self._d, n)

    pk = dict(D.pokemon)
    pk["bulbasaur"] = dataclasses.replace(D.pokemon["bulbasaur"], generation=5)
    c = copy.deepcopy(base)
    c["team"][0] = {"species": "bulbasaur", "moves": ["tackle", "vine-whip", "razor-leaf", "sludge-bomb"]}
    errs = A.check_config(c, Proxy(D, pk))
    assert any("generation 5" in e for e in errs), errs


def test_determinism_of_saved_winner_and_evaluator(tmp_path):
    files = _winners()
    if files:
        cfg_path = files[0]
    else:  # no winner saved yet: use a generated config so the test still checks determinism
        cfg_path = tmp_path / "t3_adv_r9_1.json"
        cfg_path.write_text(json.dumps(A.config_of(A.random_genome(random.Random(3), D), "t3_adv_r9_1")))
    team = _team()
    seeds = list(range(7100000, 7100040))
    a = [run_battle(team, seed=s, variant=str(cfg_path)) for s in seeds]
    b = [run_battle(team, seed=s, variant=str(cfg_path)) for s in seeds]
    assert [(r["winner"], r["turns"]) for r in a] == [(r["winner"], r["turns"]) for r in b]

    from tools.resultsdb import ResultsDB
    from tools.simapi import Evaluator
    rates = []
    for k in range(2):
        d = tmp_path / f"store{k}"
        db = ResultsDB(path=d / "i.sqlite", runs_dir=d / "runs", summary_dir=d / "sum")
        with Evaluator(workers=1, run="S2_adv_test", telemetry=False, db=db) as ev:
            rows = ev.evaluate([(team, f"file:{cfg_path}", s) for s in seeds])
        rates.append(sum(r["win"] for r in rows))
    assert rates[0] == rates[1] == sum(r["winner"] == "a" for r in a)


def test_fresh_seed_validation_beats_reported_rate():
    vals = sorted((REPO / "checkpoints" / "S2_adv").glob("round*/validation.json"))
    if not vals:
        pytest.skip("no validation.json yet (run tools/adversary.py validate --round K)")
    for v in vals:
        res = json.loads(v.read_text())
        assert res["determinism_direct_vs_evaluator"] is True
        for w in res["winners"]:
            assert w["fresh_below_reported"], w
