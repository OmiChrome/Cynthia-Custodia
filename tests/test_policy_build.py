"""Acceptance tests for tools/build_policy.py and the generated submission/policy.py.

a) organizer static check + sandbox run (python -m engine.policy --check)
b) baseline replica parity: generated _baseline(obs) == fastsim.baseline_policy.choose_move(obs) on >= 5,000 recorded obs
c) core parity: generated choose_move == policies/dev/policy_engine_import.py choose_move on the same obs
d) battle parity: 50 battles (seeds 900000+, public Cynthia, team e96a49) identical with both policies
e) speed: mean choose_move < 30 ms and max < 1 s on the recorded obs (cold module, first call included)
extra: the file is reproducible from the generator, the shim's calculate_damage matches the engine on random
inputs, and --params only changes the PARAMS line.

Read-only with respect to the repo: writes nothing except pytest's own caches.
"""
import copy
import difflib
import importlib.util
import json
import re
import random
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
TOOLS = REPO / "tools"
GEN_PATH = REPO / "submission" / "policy.py"
# Parity reference: the released v1 policy (submission/policy.py at v1.2, commit 2d533dc). The generated file must
# decide exactly like it while every v2 option (GUESS, GUARD, SW_COOL, PIVOT) is at its default (off).
DEV_PATH = REPO / "policies" / "dev" / "v1_released.py"
TEAM_PATH = REPO / "submission" / "team.json"
BASELINE_TEAMS = [REPO / "baselines" / "meomeow.json", REPO / "baselines" / "datasage.json"]
# The engine's public Cynthia by file path: identical to the name 'public', but run_battle()
# does not swap it for the Giratina 'policy' variant when a policy= is passed (CLAUDE.md, section 2).
PUBLIC_VARIANT = str(VENDOR / "variants" / "public.json")

for _p in (VENDOR, REPO, TOOLS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

N_OBS = 5000
OBS_SEED0 = 300000
OBS_VARIANTS = ("public", "aggressive", "patient")
MAX_OBS_BATTLES = 3000
N_BATTLES = 50
BATTLE_SEED0 = 900000


def _load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    assert spec is not None and spec.loader is not None, path
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _key(action):
    return (action.get("action"), action.get("index"))


def _is_legal(action, legal_actions):
    return any(_key(la) == _key(action) for la in legal_actions)


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def gen():
    return _load_module("gen_policy_under_test", GEN_PATH)


@pytest.fixture(scope="module")
def dev():
    return _load_module("dev_policy_under_test", DEV_PATH)


@pytest.fixture(scope="module")
def observations():
    """N_OBS observations from fastsim battles (our side's obs), played with fastsim's baseline.

    Teams: submission/team.json (e96a49) and the two baseline teams. Cynthia variants: public (by path),
    aggressive, patient. The recorder deep-copies each obs and returns fastsim's baseline action.
    """
    from fastsim.baseline_policy import choose_move as fast_baseline
    from fastsim.runner import run_battle

    teams = [json.loads(p.read_text(encoding="utf-8"))["pokemon"] for p in [TEAM_PATH] + BASELINE_TEAMS]
    obs_list = []

    def recorder(obs):
        obs_list.append(copy.deepcopy(obs))
        return fast_baseline(obs)

    seed = OBS_SEED0
    battles = 0
    while len(obs_list) < N_OBS and battles < MAX_OBS_BATTLES:
        for team in teams:
            for variant in OBS_VARIANTS:
                if len(obs_list) >= N_OBS:
                    break
                variant_arg = PUBLIC_VARIANT if variant == "public" else variant
                res = run_battle(team, seed=seed, variant=variant_arg, policy=recorder)
                assert "error" not in res, res
                battles += 1
            seed += 1
    assert len(obs_list) >= N_OBS, f"only {len(obs_list)} observations from {battles} battles"
    return obs_list[:N_OBS]


# ---------------------------------------------------------------------------
# a) static check and sandbox
# ---------------------------------------------------------------------------

def test_a_static_and_sandbox_check():
    proc = subprocess.run(
        [sys.executable, "-m", "engine.policy", "--check", str(GEN_PATH.resolve())],
        cwd=str(VENDOR),
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert proc.returncode == 0, f"exit {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    out = json.loads(proc.stdout)
    assert out["valid"] is True, out
    assert out["errors"] == [], out["errors"]
    print(f"\n[a] valid=True, file={GEN_PATH.stat().st_size} bytes, "
          f"sandbox latencies ms={out['latencies_ms']}")


# ---------------------------------------------------------------------------
# b) baseline replica parity
# ---------------------------------------------------------------------------

def test_b_baseline_replica_parity(gen, observations):
    from fastsim.baseline_policy import choose_move as fast_baseline

    mismatches = []
    for i, obs in enumerate(observations):
        ref = fast_baseline(copy.deepcopy(obs))
        mine = gen._baseline(copy.deepcopy(obs))
        raw = gen.pilot_decide(copy.deepcopy(obs))  # no exception may hide behind the fallback
        if _key(ref) != _key(mine) or _key(ref) != _key(raw):
            mismatches.append((i, ref, mine, raw))
    print(f"\n[b] {len(observations)} observations, mismatches={len(mismatches)}")
    assert not mismatches, f"{len(mismatches)}/{len(observations)} differ; first: {mismatches[:3]}"


# ---------------------------------------------------------------------------
# c) override core parity with the engine-importing dev file
# ---------------------------------------------------------------------------

def test_c_core_parity_with_dev_file(gen, dev, observations):
    mismatches = []
    for i, obs in enumerate(observations):
        a = gen.choose_move(copy.deepcopy(obs))
        b = dev.choose_move(copy.deepcopy(obs))
        if a != b:
            mismatches.append((i, a, b))
    print(f"\n[c] {len(observations)} observations, mismatches={len(mismatches)}")
    assert not mismatches, f"{len(mismatches)}/{len(observations)} differ; first: {mismatches[:3]}"


# ---------------------------------------------------------------------------
# d) battle parity
# ---------------------------------------------------------------------------

def test_d_battle_parity(gen, dev):
    from fastsim.runner import run_battle

    team = json.loads(TEAM_PATH.read_text(encoding="utf-8"))["pokemon"]
    rows = []
    for seed in range(BATTLE_SEED0, BATTLE_SEED0 + N_BATTLES):
        a = run_battle(team, seed=seed, variant=PUBLIC_VARIANT, policy=gen.choose_move)
        b = run_battle(team, seed=seed, variant=PUBLIC_VARIANT, policy=dev.choose_move)
        assert "error" not in a and "error" not in b, (a.get("errors"), b.get("errors"))
        assert a["variant"] == b["variant"] == "public", (a["variant"], b["variant"])
        assert not a.get("policy_fallbacks"), (seed, a["policy_fallbacks"][:3])
        assert not b.get("policy_fallbacks"), (seed, b["policy_fallbacks"][:3])
        rows.append((seed, (a["winner"], a["turns"]), (b["winner"], b["turns"])))
    diff = [r for r in rows if r[1] != r[2]]
    wins = sum(1 for r in rows if r[1][0] == "a")
    print(f"\n[d] {N_BATTLES} battles, mismatches={len(diff)}, generated policy wins={wins}")
    assert not diff, diff[:5]


# ---------------------------------------------------------------------------
# e) speed (cold module: the first call includes building the data objects)
# ---------------------------------------------------------------------------

def test_e_speed(observations):
    cold = _load_module("gen_policy_cold", GEN_PATH)
    times = []
    for obs in observations:
        t0 = time.perf_counter()
        act = cold.choose_move(obs)
        times.append(time.perf_counter() - t0)
        assert _is_legal(act, obs["legal_actions"]), act
    mean_ms = 1000.0 * sum(times) / len(times)
    max_ms = 1000.0 * max(times)
    print(f"\n[e] {len(times)} calls: mean={mean_ms:.2f} ms max={max_ms:.2f} ms (first call {times[0] * 1000:.1f} ms)")
    assert mean_ms < 30.0, f"mean {mean_ms:.2f} ms"
    assert max_ms < 1000.0, f"max {max_ms:.1f} ms"


# ---------------------------------------------------------------------------
# extra checks
# ---------------------------------------------------------------------------

def test_generator_reproduces_submission():
    import build_policy

    assert build_policy.build_text() == GEN_PATH.read_text(encoding="utf-8"), \
        "submission/policy.py is stale: run python tools/build_policy.py"


def test_shim_damage_matches_engine():
    """Random (attacker, defender, move, stages, burn, crit, roll) tuples: shim calculate_damage == engine."""
    from engine.data import load_all
    from engine.damage import calculate_damage as engine_calc
    from engine.stats import STAT_TO_STAGE  # noqa: F401  (import check only)

    gen_mod = _load_module("gen_policy_damage_check", GEN_PATH)
    eng = load_all(VENDOR / "cynthia_data")
    shim = gen_mod._load()
    rng = random.Random(12345)
    species = sorted(eng.pokemon)
    moves = sorted(eng.moves)
    stage_keys = ["attack", "defense", "sp_atk", "sp_def", "speed", "accuracy", "evasion"]
    checked = 0
    for _ in range(3000):
        an, dn, mn = rng.choice(species), rng.choice(species), rng.choice(moves)
        st_a = {k: rng.randint(-6, 6) for k in stage_keys} if rng.random() < 0.5 else None
        st_d = {k: rng.randint(-6, 6) for k in stage_keys} if rng.random() < 0.5 else None
        burned = rng.random() < 0.2
        crit = rng.random() < 0.3
        roll = rng.randint(85, 100)
        want = engine_calc(eng.pokemon[an], eng.pokemon[dn], eng.moves[mn], eng.type_chart,
                           st_a, st_d, burned, crit, roll, 50)
        got = gen_mod.calculate_damage(shim.pokemon[an], shim.pokemon[dn], shim.moves[mn], shim.type_chart,
                                       st_a, st_d, burned, crit, roll, 50)
        assert got == want, (an, dn, mn, st_a, st_d, burned, crit, roll, got, want)
        checked += 1
    assert checked == 3000


def test_params_only_change_params_line():
    import build_policy

    base = build_policy.build_text()
    tuned = build_policy.build_text({"KO_CONF": 0.9})
    changed = [ln for ln in difflib.unified_diff(base.split("\n"), tuned.split("\n"), lineterm="", n=0)
               if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
    old = next(ln for ln in base.split("\n") if ln.lstrip().startswith('"KO_CONF":'))
    assert changed == ["-" + old, "+" + re.sub(r'("KO_CONF": )[0-9.]+', r"\g<1>0.9", old)], changed
    with pytest.raises(ValueError):
        build_policy.build_text({"NOT_A_KEY": 1})


def test_v2_submission_is_the_benchmarked_policy():
    """submission/policy_v2.py = policies/dev/v2_c2.py (the file the holdout bench ran) up to formatting."""
    import ast
    a = ast.dump(ast.parse((REPO / "submission" / "policy_v2.py").read_text(encoding="utf-8")))
    b = ast.dump(ast.parse((REPO / "policies" / "dev" / "v2_c2.py").read_text(encoding="utf-8")))
    assert a == b


def test_policies_fit_the_sandbox_argv_limit():
    """The sandbox passes harness + source as one argv string; Linux caps one argument at 128 KiB."""
    for p in (REPO / "submission").glob("policy*.py"):
        assert len(p.read_bytes()) < 120_000, p
