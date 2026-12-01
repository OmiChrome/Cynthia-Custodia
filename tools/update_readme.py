#!/usr/bin/env python3
"""Regenerate README.md and notebooks/plots/progress.png from the state files. Idempotent.

Inputs (all optional except the seeded ones):
  checkpoints/simcount/S1_reconstructed.json + checkpoints/simcount/*.jsonl   battle counts
  checkpoints/leaderboard.json   list of {name, team, L, per_variant, R, T2, T3core, stretch}
  reports/findings.json          list of {title, evidence}           (KEY FINDINGS & EXPLOITS)
  reports/breakpoints.json       list of {date, title, before, after, evidence}  (MAJOR BREAKING POINTS)
  checkpoints/progress.jsonl     rows {ts, battles, best_L}          (progress chart)

Called by tools/checkpoint.sh before every commit. It never fails the checkpoint: any error is
printed and the script exits 0. No timestamps are written, so re-running gives identical output.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
README = REPO / "README.md"
PLOT = REPO / "notebooks" / "plots" / "progress.png"
PROGRESS = REPO / "checkpoints" / "progress.jsonl"
LEADERBOARD = REPO / "checkpoints" / "leaderboard.json"
FINDINGS = REPO / "reports" / "findings.json"
BREAKPOINTS = REPO / "reports" / "breakpoints.json"
INDEX = REPO / "results" / "index.sqlite"
SIMCOUNT_DIR = REPO / "checkpoints" / "simcount"
PLOT_BLUE = "#257de0"   # reference palette, categorical slot 1 (light surface)
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"

sys.path.insert(0, str(REPO / "tools"))


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _battles() -> tuple[int, int, int]:
    """(total, s1_lower_bound, s2_counted)."""
    try:
        import simcount  # noqa: WPS433
        t = simcount.totals()
        s2 = sum(v["shards"] for v in t.values())
        s1 = sum(v["s1_reconstructed"] for v in t.values())
        return s1 + s2, s1, s2
    except Exception:
        return 0, 0, 0


def _fmt_pct(x) -> str:
    try:
        return f"{100 * float(x):.1f}%"
    except (TypeError, ValueError):
        return "-"


def _leaderboard_md(lb) -> str:
    if not lb:
        return "_No team has passed the Stage 6/7 gates yet. The leaderboard is written by the search orchestrator to `checkpoints/leaderboard.json`._\n"
    out = ["| name | L (Tier-1 mean) | R (all-rounder) | T2 | T3 core | stretch |", "|---|---|---|---|---|---|"]
    for e in lb:
        out.append(f"| {e.get('name', '?')} | {_fmt_pct(e.get('L'))} | {_fmt_pct(e.get('R'))} | "
                   f"{_fmt_pct(e.get('T2'))} | {_fmt_pct(e.get('T3core'))} | {_fmt_pct(e.get('stretch'))} |")
    out.append("")
    for e in lb:
        pv = e.get("per_variant", {})
        out.append(f"**{e.get('name', '?')}**: `{json.dumps(e.get('team', []), separators=(',', ':'))}`")
        out.append("")
        if pv:
            out.append("| variant | win rate | 95% CI | N | seeds |")
            out.append("|---|---|---|---|---|")
            for v, s in pv.items():
                ci = f"[{_fmt_pct(s.get('ci_lo'))}, {_fmt_pct(s.get('ci_hi'))}]"
                out.append(f"| {v} | {_fmt_pct(s.get('win_rate'))} | {ci} | {s.get('n', '-')} | {s.get('seeds', '-')} |")
            out.append("")
    return "\n".join(out) + "\n"


def _findings_md(items) -> str:
    if not items:
        return "_None yet._\n"
    return "\n".join(f"{i}. **{x.get('title', '?')}.** {x.get('evidence', '')}" for i, x in enumerate(items, 1)) + "\n"


def _breakpoints_md(items) -> str:
    if not items:
        return "_None yet._\n"
    out = ["| date | breaking point | before | after | evidence |", "|---|---|---|---|---|"]
    for x in items:
        out.append(f"| {x.get('date', '')} | {x.get('title', '')} | {x.get('before', '')} | {x.get('after', '')} | {x.get('evidence', '')} |")
    return "\n".join(out) + "\n"


def _index_md() -> str:
    if not INDEX.is_file():
        return "_The results index has not been built yet (`python tools/resultsdb.py rebuild`)._\n"
    try:
        con = sqlite3.connect(f"file:{INDEX}?mode=ro", uri=True, timeout=30)
        rows = con.execute("SELECT run_class, run, COUNT(*) FROM battles GROUP BY run_class, run ORDER BY run_class, run").fetchall()
        con.close()
    except sqlite3.Error:
        return "_Results index unreadable._\n"
    out = ["| run class | run | battles |", "|---|---|---|"]
    out += [f"| {rc} | {run} | {n:,} |" for rc, run, n in rows]
    return "\n".join(out) + "\n"


def _progress_plot() -> bool:
    """Plot best L vs battles simulated. Returns True if a PNG was written."""
    rows = [r for r in (_load_lines(PROGRESS)) if "battles" in r and "best_L" in r]
    if not rows:
        return False
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    xs = [float(r["battles"]) for r in rows]
    ys = [float(r["best_L"]) for r in rows]
    fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=110)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#ffffff")
    ax.plot(xs, ys, color=PLOT_BLUE, linewidth=1.8, marker="o", markersize=4)
    ax.annotate(f"{ys[-1]:.1f}", (xs[-1], ys[-1]), textcoords="offset points", xytext=(6, 4),
                color=TEXT, fontsize=9)
    from matplotlib.ticker import FuncFormatter
    ax.set_xlim(0, max(max(xs) * 1.08, 1.0))
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v / 1e6:.1f}M"))
    ax.set_xlabel("Battles simulated (S1 lower bound + S2 counted)", color=TEXT2)
    ax.set_ylabel("Best L (Tier-1 mean win rate, %)", color=TEXT2)
    ax.set_title("Best L vs battles simulated", color=TEXT, loc="left", fontsize=12)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        ax.spines[sp].set_color(TEXT2)
    ax.tick_params(colors=TEXT2)
    ax.axhline(85, color=TEXT2, linestyle="--", linewidth=0.8)
    ax.text(xs[0], 85.6, "milestone L = 85%", color=TEXT2, fontsize=8)
    fig.tight_layout()
    PLOT.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(PLOT, metadata={"Software": None})
    plt.close(fig)
    return True


def _load_lines(path: Path):
    out = []
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return out


def render() -> str:
    total, s1, s2 = _battles()
    best = _load_lines(PROGRESS)
    best_L = best[-1].get("best_L") if best else None
    lb = _load(LEADERBOARD, [])
    findings = _load(FINDINGS, [])
    breaks = _load(BREAKPOINTS, [])
    lines = [
        "# Cynthia's Gauntlet: team optimization",
        "",
        "Find the `team.json` (6 Pokemon x 4 moves, cost <= 40) with the highest win rate against Cynthia "
        "when played by the organizers' default policy. Simulator: the organizers' Gen 4 engine in `vendor/sim/` "
        "(read-only ground truth); our fast copy `fastsim/` is bit-exact with it. Score = mean of the three "
        "official win rates (public, aggressive, patient). The brief is `CLAUDE.md`; the plan is "
        "`reports/PHASE3_PLAN.md`; the live status is `STATE.md`.",
        "",
        f"**Battles simulated: {total:,}** (S1: {s1:,} reconstructed, a lower bound + S2: {s2:,} counted by `tools/simcount.py`).",
        "",
        f"**Best L so far:** {best_L:.1f}%" if best_L is not None else "**Best L so far:** not yet measured.",
        "",
        "## Current best team(s)",
        "",
        _leaderboard_md(lb),
        "## Key findings and exploits",
        "",
        _findings_md(findings),
        "## Major breaking points",
        "",
        _breakpoints_md(breaks),
        "## Progress",
        "",
        "![Best L vs battles simulated](notebooks/plots/progress.png)",
        "",
        "## Results store",
        "",
        _index_md(),
        "## Commands",
        "",
        "- `python tools/resultsdb.py rebuild` rebuilds the results index from the parquet shards and the session-1 JSONL files.",
        "- `python tools/simcount.py total` prints the battle counts by kind.",
        "- `tools/jobqueue.py add --name NAME -- \"<command>\"` queues a heavy simulation job (one at a time).",
        "- `python tools/parity.py summary --tag telem` shows the telemetry-on parity gate.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    try:
        text = render()
        if not README.exists() or README.read_text(encoding="utf-8") != text:
            README.write_text(text, encoding="utf-8")
        try:
            _progress_plot()
        except Exception:
            print("[update_readme] progress plot skipped:\n" + traceback.format_exc(limit=2))
        print("[update_readme] README.md up to date")
    except Exception:  # never fail a checkpoint
        print("[update_readme] skipped:\n" + traceback.format_exc(limit=3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
