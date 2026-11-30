"""Fast parity smoke tests: fastsim vs vendor/sim on a few seeds (full gate: tools/parity.py)."""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(VENDOR))
os.chdir(VENDOR)  # vendor load_all() uses a relative data path

from engine.runner import run_battle as vrun  # noqa: E402
from fastsim.runner import run_battle as frun, run_battle_teams  # noqa: E402
from tools.parity import vendor_run_cfg  # noqa: E402

TEAMS = [REPO / "baselines" / "meomeow.json", REPO / "baselines" / "datasage.json",
         REPO / "tests" / "fixtures" / "rand_edge.json"]
VARIANTS = ["public", "offensive", "defensive", "speed", "status", "policy", "aggressive", "patient"]


def h(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


@pytest.mark.parametrize("variant", VARIANTS)
@pytest.mark.parametrize("team", TEAMS, ids=lambda p: p.stem)
def test_parity_official(team, variant):
    t = json.loads(team.read_text())
    for s in (0, 1, 7, 12345):
        a = vrun(t, seed=s, variant=variant, debug=True)
        b = frun(t, seed=s, variant=variant, debug=True)
        assert h(a) == h(b), (team.stem, variant, s)


@pytest.mark.parametrize("name", ["synth_dict", "synth_search", "synth_aggro"])
def test_parity_custom(name):
    cfg_path = REPO / "tests" / "fixtures" / f"{name}.json"
    cfg = json.loads(cfg_path.read_text())
    t = json.loads(TEAMS[0].read_text())
    for s in (3, 4):
        a = vendor_run_cfg(t, s, cfg_path, debug=True)
        assert h(a) == h(frun(t, seed=s, variant=str(cfg_path), debug=True))
        assert h(a) == h(frun(t, seed=s, variant=cfg, debug=True))


def test_illegal_team_same():
    bad = [{"species": "mewtwo", "moves": ["psychic", "ice-beam", "thunderbolt", "flamethrower"]}] * 6
    assert vrun(bad, seed=0) == frun(bad, seed=0)


def test_run_battle_teams_1v1():
    a = [{"species": "garchomp", "moves": ["earthquake", "dragon-claw", "stone-edge", "flamethrower"]}]
    b = [{"species": "lucario", "moves": ["aura-sphere", "dragon-pulse", "flash-cannon", "extreme-speed"]}]
    r = run_battle_teams(a, b, seed=5, variant_cfg="public")
    assert r["winner"] in ("a", "b") and r["turns"] >= 1
    # Full official team via run_battle_teams(team_b=None) == run_battle
    t = json.loads(TEAMS[0].read_text())
    assert h(run_battle_teams(t, None, 9, "public", debug=True)) == h(frun(t, seed=9, variant="public", debug=True))
