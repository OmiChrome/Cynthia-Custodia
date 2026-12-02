"""Checks for assets/replay.gif and assets/mosaic.gif (tools/make_replay.py, tools/make_mosaic.py).

The seed test re-runs the replay battle on the ORIGINAL simulator (vendor/sim, engine.runner),
not on fastsim, so it checks the recorded win against ground truth.
Run the two tools first: these tests read the files they write.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
REPLAY = ROOT / "assets" / "replay.gif"
MOSAIC = ROOT / "assets" / "mosaic.gif"
REPLAY_JSON = ROOT / "assets" / "replay.json"
TEAM = ROOT / "submission" / "team.json"
VENDOR = ROOT / "vendor" / "sim"
MAX_BYTES = 8 * 1024 * 1024


@pytest.mark.parametrize("path", [REPLAY, MOSAIC], ids=["replay", "mosaic"])
def test_gif_exists_and_is_small(path: Path):
    assert path.is_file(), f"{path} missing: run the make_ tool first"
    assert path.stat().st_size < MAX_BYTES


@pytest.mark.parametrize("path", [REPLAY, MOSAIC], ids=["replay", "mosaic"])
def test_gif_animates_and_loops(path: Path):
    with Image.open(path) as im:
        assert im.format == "GIF"
        assert getattr(im, "n_frames", 1) > 1, "not animated"
        assert im.info.get("loop", 0) == 0, "must loop forever"
        assert im.size[0] >= 600


def test_replay_duration_is_about_15_seconds():
    with Image.open(REPLAY) as im:
        total = 0
        for i in range(im.n_frames):
            im.seek(i)
            total += im.info.get("duration", 0)
    assert 13_000 <= total <= 17_000, total


def test_replay_seed_reproduces_win_on_original_sim():
    info = json.loads(REPLAY_JSON.read_text(encoding="utf-8"))
    seed, turns = int(info["seed"]), int(info["turns"])
    code = (
        "import json, sys\n"
        "from engine.runner import run_battle\n"
        f"team = json.load(open({str(TEAM)!r}))\n"
        f"r = run_battle(team, seed={seed}, variant='public')\n"
        "print(json.dumps({'winner': r['winner'], 'turns': r['turns']}))\n"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(VENDOR),  # engine data is read relative to the working directory
        capture_output=True,
        text=True,
        check=True,
    )
    got = json.loads(out.stdout.strip().splitlines()[-1])
    assert got["winner"] == "a", got
    assert got["turns"] == turns, got
