"""Acceptance tests for submission/policy.py (the participant policy).

Covers: the organizers' static check, the subprocess sandbox loader, legality and
latency over ~1,000 recorded fastsim observations, and fastsim-vs-vendor parity.
Only reads the repo; writes nothing except pytest's own caches.
"""
import copy
import json
import os
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
POLICY = REPO / "submission" / "policy.py"
POLICY_REL = "submission/policy.py"
TEAM_PATH = REPO / "submission" / "team.json"

for _p in (VENDOR, REPO / "tools", REPO):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

TEAM = json.loads(TEAM_PATH.read_text(encoding="utf-8"))["pokemon"]

N_OBS = 1000
OBS_VARIANTS = ("public", "aggressive", "patient")
OBS_SEED0 = 700000
MAX_OBS_BATTLES = 2000  # safety cap for the observation-collection loop


@contextmanager
def _cwd(path):
    """Temporarily chdir (vendor/sim loads its data relative to cwd); always restore."""
    old = os.getcwd()
    os.chdir(path)
    try:
        yield
    finally:
        os.chdir(old)


# ---------------------------------------------------------------------------
# 1. Static check (organizers' CLI)
# ---------------------------------------------------------------------------

def test_static_check():
    proc = subprocess.run(
        [sys.executable, "-m", "engine.policy", "--check", str(POLICY.resolve())],
        cwd=str(VENDOR),
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert proc.returncode == 0, f"check exited {proc.returncode}\nstdout:\n{proc.stdout}\nstderr:\n{proc.stderr}"
    out = json.loads(proc.stdout)
    assert out["valid"] is True, out
    assert out["errors"] == [], out["errors"]


# ---------------------------------------------------------------------------
# 2. Sandboxed loader, full battles (vendor engine, original simulator)
# ---------------------------------------------------------------------------

def test_sandbox_mode():
    from engine.policy import load_policy_callable
    from engine.runner import run_battle as vendor_run_battle

    policy = load_policy_callable(POLICY, sandbox=True)
    try:
        with _cwd(VENDOR):
            for seed in (1, 2, 3):
                res = vendor_run_battle(TEAM, seed=seed, variant="aggressive", policy=policy)
                assert "error" not in res, res.get("errors")
                assert res["winner"] in ("a", "b"), (seed, res["winner"], res["end_reason"])
                assert not res.get("policy_fallbacks"), (seed, res["policy_fallbacks"][:5])
    finally:
        if hasattr(policy, "close"):
            policy.close()


# ---------------------------------------------------------------------------
# Shared: ~1,000 real observations recorded from fastsim battles
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def observations():
    from fastsim.runner import run_battle as fast_run_battle
    from variants_ext import load_policy

    choose = load_policy(POLICY_REL)
    obs_list = []

    def recorder(obs):
        obs_list.append(copy.deepcopy(obs))
        return choose(obs)

    seed = OBS_SEED0
    battles = 0
    with _cwd(REPO):
        while len(obs_list) < N_OBS and battles < MAX_OBS_BATTLES:
            for variant in OBS_VARIANTS:
                if len(obs_list) >= N_OBS:
                    break
                fast_run_battle(TEAM, seed=seed, variant=variant, policy=recorder)
                battles += 1
                seed += 1
    assert len(obs_list) >= N_OBS, f"only {len(obs_list)} observations from {battles} battles"
    return obs_list[:N_OBS]


def _is_legal(action, legal_actions):
    if not isinstance(action, dict):
        return False
    return any(
        la.get("action") == action.get("action") and la.get("index") == action.get("index")
        for la in legal_actions
    )


# ---------------------------------------------------------------------------
# 3. No crash and 100% legal actions on realistic states
# ---------------------------------------------------------------------------

def test_random_states_no_crash_and_legal(observations):
    from variants_ext import load_policy

    choose = load_policy(POLICY_REL)
    illegal = []
    for i, obs in enumerate(observations):
        act = choose(obs)  # any exception fails the test
        if not _is_legal(act, obs["legal_actions"]):
            illegal.append((i, act, obs["legal_actions"]))
    assert not illegal, f"{len(illegal)}/{len(observations)} illegal; first: {illegal[:3]}"


# ---------------------------------------------------------------------------
# 4. Per-call latency over the same observations
# ---------------------------------------------------------------------------

def test_turn_time(observations):
    from variants_ext import load_policy

    choose = load_policy(POLICY_REL)
    choose(copy.deepcopy(observations[0]))  # warm-up

    times = []
    for obs in observations:
        t0 = time.perf_counter()
        choose(obs)
        times.append(time.perf_counter() - t0)

    max_t, mean_t = max(times), sum(times) / len(times)
    print(f"\nturn time over {len(times)} calls: max={max_t * 1000:.2f} ms mean={mean_t * 1000:.2f} ms")
    assert max_t < 1.0, f"max turn time {max_t:.3f} s"
    assert mean_t < 0.03, f"mean turn time {mean_t:.4f} s"


# ---------------------------------------------------------------------------
# 5. Engine parity: fastsim vs original vendor/sim, with the policy in the loop
# ---------------------------------------------------------------------------

def test_engine_parity_policy():
    from variants_ext import run_any

    for seed in range(900000, 900020):
        a = run_any(TEAM, f"pol:{POLICY_REL}|public", seed, "fast")
        b = run_any(TEAM, f"pol:{POLICY_REL}|public", seed, "vendor")
        assert (a["winner"], a["turns"]) == (b["winner"], b["turns"]), (
            seed, (a["winner"], a["turns"]), (b["winner"], b["turns"]))
