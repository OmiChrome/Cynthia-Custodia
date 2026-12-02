"""The Pages site must be complete without JavaScript: every number baked in, no placeholders."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import site_render  # noqa: E402


def test_render_has_no_placeholders():
    S = json.loads((ROOT / "site" / "data" / "stats.json").read_text(encoding="utf-8"))
    D = json.loads((ROOT / "site" / "data" / "site.json").read_text(encoding="utf-8"))
    html = site_render.render(S, D)
    assert "<!--@" not in html and "–" not in html
    assert not re.search(r">0<", html) and "0battles" not in html and ">0 battles" not in html
    assert f"{S['battles']['grand_total']:,}" in html and f"{S['final']['scores']['L']:.1f}%" in html
