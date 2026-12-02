"""Checks for the chart outputs built by tools/make_charts.py (run that script first)."""
import importlib.util
import json
import re
import struct
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
ASSETS = REPO / "assets"

PNGS = ["score.png", "glowup.png", "battles_over_time.png", "winrate_sessions.png", "throughput.png",
        "where_we_lose.png", "funnel.png"]
GIFS = ["score.gif", "glowup.gif"]
SVGS = ["hero.svg", "sessions.svg"]
LISTED = PNGS + GIFS + SVGS + ["theme.mplstyle"]


def _stats():
    return json.loads((ASSETS / "stats.json").read_text(encoding="utf-8"))


def _load_make_charts():
    spec = importlib.util.spec_from_file_location("make_charts", REPO / "tools" / "make_charts.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_listed_files_exist():
    missing = [f for f in LISTED if not (ASSETS / f).is_file()]
    assert not missing, f"missing chart outputs: {missing}"


def test_png_width_at_least_900():
    for name in PNGS:
        with (ASSETS / name).open("rb") as fh:
            head = fh.read(24)
        assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{name} is not a PNG"
        width, _height = struct.unpack(">II", head[16:24])
        assert width >= 900, f"{name} width {width} < 900"


def test_gif_under_8mb():
    for name in GIFS:
        size = (ASSETS / name).stat().st_size
        assert size < 8 * 1024 * 1024, f"{name} is {size} bytes"
        assert (ASSETS / name).read_bytes()[:6] in (b"GIF87a", b"GIF89a"), f"{name} is not a GIF"


def test_svgs_parse_and_contain_grand_total():
    total = _stats()["battles"]["grand_total"]
    for name in SVGS:
        root = ET.parse(ASSETS / name).getroot()
        assert root.tag.endswith("svg"), f"{name} root is {root.tag}"
    hero = (ASSETS / "hero.svg").read_text(encoding="utf-8")
    assert f"{total:,}" in hero, "hero.svg does not show the stats.json grand total"


def test_theme_tokens_match_brief():
    theme = (ASSETS / "theme.mplstyle").read_text(encoding="utf-8")
    for token in ["F6EEE3", "1A1416", "E6D8CC", "F08FA8", "3A2540", "D8B46A", "F6C1CE", "6F7896"]:
        assert token in theme, f"theme.mplstyle lacks {token}"
    assert "axes.titlesize: 26" in theme and "font.size: 20" in theme


def test_sprites_come_from_vendor_sim():
    make = _load_make_charts()
    for ident in ["slaking", "garchomp"]:
        sid = make.species_id(ident)
        path = REPO / "vendor" / "sim" / "pokemon" / "main-sprites" / "platinum" / f"{sid}.png"
        assert path.is_file(), f"missing sprite {path}"
    assert make.species_id("slaking") == 289


def test_session_split_reconciles_with_grand_total():
    make = _load_make_charts()
    st = _stats()
    rows = make.session_split(st)  # raises if the split does not reconcile
    assert sum(r[1] + r[2] for r in rows) == st["battles"]["grand_total"]


def test_svg_sources_have_no_scripts():
    for name in SVGS:
        text = (ASSETS / name).read_text(encoding="utf-8")
        assert "<script" not in text.lower(), f"{name} contains a script element"
        assert not re.search(r"\bon[a-z]+=", text), f"{name} has inline event handlers"
