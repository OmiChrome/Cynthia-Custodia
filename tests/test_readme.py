"""Tests for tools/check_readme.py and tools/readme_counter.py.

The repo-level tests run the checker on the real README.md, docs/README.md and assets/stats.json.
The negative tests point the checker at a temporary README.md (every other repo path is symlinked
in), so the real README.md is never rewritten here.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import check_readme as cr  # noqa: E402
import readme_counter as rc  # noqa: E402

STATS = REPO / "assets" / "stats.json"


@pytest.fixture(scope="module")
def stats():
    if not STATS.exists():
        pytest.skip("assets/stats.json not built; run tools/build_stats.py")
    return json.loads(STATS.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def leaves(stats):
    out = []
    cr.stat_values(stats, out)
    return out


# ---------------------------------------------------------------------------
# The real repo
# ---------------------------------------------------------------------------
def test_checker_passes_on_repo_and_prints_at_most_ten_lines(stats):
    proc = subprocess.run([sys.executable, str(TOOLS / "check_readme.py")], capture_output=True, text=True, cwd=str(REPO))
    assert proc.returncode == 0, proc.stdout + proc.stderr
    lines = proc.stdout.strip().splitlines()
    assert len(lines) <= 10
    assert lines[-1] == "result: PASS"


def test_readme_counter_renders_the_stats_numbers(stats):
    n = rc.numbers(stats)
    table = rc.render(n)
    assert f"**{stats['battles']['grand_total']:,}**" in table
    assert f"**{100 * stats['fresh_pool_G']['G']:.1f}%**" in table
    assert f"**{stats['combinatorics']['checked']['unique_teams_total']:,}**" in table
    assert table.count("\n") == 6  # header, separator and five counter rows


# ---------------------------------------------------------------------------
# Number matching (format-aware)
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("value,decimals,suffix", [
    (96.5, 1, "%"),                                  # L as a percent (96.51 rounded)
    (89.86, 2, "%"),                                 # public, two decimals
    (72.3, 1, "%"),                                  # G as a percent (0.72286 x 100)
    (4.6, 1, ""),                                    # babies gain, a computed fact
    (-28.5, 1, ""),                                  # the sign is not written in prose
])
def test_format_aware_matches_accept_correct_renderings(leaves, value, decimals, suffix):
    assert cr.value_matches(value, decimals, suffix, leaves)


def test_grand_total_matches_live_stats(leaves):
    import json
    total = json.load(open(REPO / "assets" / "stats.json"))["battles"]["grand_total"]
    assert cr.value_matches(round(total / 1e6, 1), 1, "M", leaves)        # grand total in millions
    assert not cr.value_matches(round(total / 1e6, 1) - 0.1, 1, "M", leaves)
    assert not cr.value_matches(total + 1, 0, "", leaves)                 # off by one


@pytest.mark.parametrize("value,decimals,suffix", [
    (96.7, 1, "%"),          # wrong L
    (73.5, 1, "%"),          # wrong G (72.4 would match G_nopolicy 0.72386 in cotune.json)
])
def test_format_aware_matches_reject_wrong_numbers(leaves, value, decimals, suffix):
    assert not cr.value_matches(value, decimals, suffix, leaves)


def test_clean_prose_drops_code_fences_links_and_inline_code():
    text = "See [SESSION3](docs/reports/SESSION3.md) and `arXiv:2112.03534`.\n```\n99.9%\n```\nReal 12.5% here."
    prose = cr.clean_prose(text)
    assert "99.9" not in prose and "2112" not in prose and "docs/reports" not in prose
    assert "12.5%" in prose


def test_link_targets_collects_markdown_and_html():
    text = '![a](assets/x.gif) [b](docs/y.md "title") <img src="assets/z.png" width="96"> <!-- [c](gone.md) -->'
    assert cr.link_targets(text) == ["assets/x.gif", "docs/y.md", "assets/z.png"]


# ---------------------------------------------------------------------------
# Negative runs on a temporary README.md
# ---------------------------------------------------------------------------
def _run_on(monkeypatch, tmp_path, readme_text):
    """Check a temporary README.md; every other repo path is a symlink so relative links still resolve."""
    for p in REPO.iterdir():
        if p.name != "README.md" and not (tmp_path / p.name).exists():
            (tmp_path / p.name).symlink_to(p)
    readme = tmp_path / "README.md"
    readme.write_text(readme_text, encoding="utf-8")
    monkeypatch.setattr(cr, "README", readme)
    return cr.main()


def test_wrong_number_fails(monkeypatch, tmp_path, capsys):
    text = (REPO / "README.md").read_text(encoding="utf-8").replace("**96.51%**", "**96.61%**", 1)
    assert _run_on(monkeypatch, tmp_path, text) == 1
    out = capsys.readouterr().out.strip().splitlines()
    assert any("96.61%" in line for line in out)
    assert out[-1] == "result: FAIL"


def test_missing_link_target_fails(monkeypatch, tmp_path, capsys):
    assert _run_on(monkeypatch, tmp_path, "Hello [gone](assets/not_here.md)\n") == 1
    assert "missing target assets/not_here.md" in capsys.readouterr().out


def test_output_is_capped_at_ten_lines(monkeypatch, tmp_path, capsys):
    _run_on(monkeypatch, tmp_path, "\n".join(f"[x{i}](nope{i}.md)" for i in range(30)) + "\n")
    assert len(capsys.readouterr().out.strip().splitlines()) <= 10
