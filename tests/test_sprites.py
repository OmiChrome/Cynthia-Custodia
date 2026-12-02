"""Checks for the GIFs written by tools/make_sprites.py.

Run `python tools/make_sprites.py` first: the GIF tests read the files it writes.
The team test builds a fresh strip from the six team entries in a temp dir.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path

import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
TOOL = ROOT / "tools" / "make_sprites.py"
MAX_BYTES = 8 * 1024 * 1024


def _load_tool():
    spec = importlib.util.spec_from_file_location("make_sprites", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tool = _load_tool()
OUTPUTS = tool.expected_outputs()
OUTPUT_IDS = [p.relative_to(ROOT).as_posix() for p in OUTPUTS]


def _require(path: Path) -> None:
    if not path.is_file():
        pytest.fail(f"missing {path.relative_to(ROOT)}; run python tools/make_sprites.py")


@pytest.mark.parametrize("path", OUTPUTS, ids=OUTPUT_IDS)
def test_gif_exists(path: Path):
    _require(path)


@pytest.mark.parametrize("path", OUTPUTS, ids=OUTPUT_IDS)
def test_gif_is_animated(path: Path):
    _require(path)
    with Image.open(path) as im:
        assert im.n_frames > 1


@pytest.mark.parametrize("path", OUTPUTS, ids=OUTPUT_IDS)
def test_gif_loops_forever(path: Path):
    _require(path)
    with Image.open(path) as im:
        assert im.info.get("loop") == 0


@pytest.mark.parametrize("path", OUTPUTS, ids=OUTPUT_IDS)
def test_gif_under_8mb(path: Path):
    _require(path)
    assert os.path.getsize(path) < MAX_BYTES


@pytest.mark.parametrize("path", OUTPUTS, ids=OUTPUT_IDS)
def test_gif_width_at_least_400(path: Path):
    _require(path)
    with Image.open(path) as im:
        assert im.size[0] >= 400


def test_team_strip_builds_six_cards(tmp_path: Path):
    team_name, team = tool.load_team()
    assert len(team) == 6
    out = tmp_path / "team.gif"
    cards = tool.render_team(team_name, team, out)
    assert cards == 6
    with Image.open(out) as im:
        assert im.n_frames > 1
        assert im.size[0] == 1000


def test_team_strip_rejects_wrong_card_count(tmp_path: Path):
    team_name, team = tool.load_team()
    with pytest.raises(ValueError):
        tool.render_team(team_name, team[:5], tmp_path / "bad.gif")
