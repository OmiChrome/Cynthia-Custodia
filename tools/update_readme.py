#!/usr/bin/env python3
"""Regenerate README.md and notebooks/plots/progress.png from the state files. Idempotent.

Inputs (all optional; a missing input renders as "pending" or "none yet"):
  checkpoints/simcount/*.jsonl + S1_reconstructed.json   battle counts (local S2/S3 and Actions, kept apart)
  checkpoints/actions/minutes.jsonl                      Actions minutes (tools/actions_minutes.py)
  checkpoints/leaderboard.json   list of {name, hash, team, L, R, T2, T3core, stretch, adv, per_variant, status}
  checkpoints/lead_dashboard.json  per-lead public dashboard (tools/lead_dashboard.py)
  reports/findings.json          list of {title, evidence}           (KEY FINDINGS & EXPLOITS)
  reports/breakpoints.json       list of {date, title, before, after, evidence}  (MAJOR BREAKING POINTS)
  checkpoints/progress.jsonl     rows {ts, battles, best_L}          (progress chart)

Called by tools/checkpoint.sh before every commit. It never fails the checkpoint: any error is
printed and the script exits 0. No timestamps are written, so re-running gives identical output.
"""
from __future__ import annotations

import json
import sys
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
README = REPO / "README.md"
PLOT = REPO / "notebooks" / "plots" / "progress.png"
PROGRESS = REPO / "checkpoints" / "progress.jsonl"
LEADERBOARD = REPO / "checkpoints" / "leaderboard.json"
LEAD_DASHBOARD = REPO / "checkpoints" / "lead_dashboard.json"
FINDINGS = REPO / "reports" / "findings.json"
BREAKPOINTS = REPO / "reports" / "breakpoints.json"
PLOT_BLUE = "#257de0"   # reference palette, categorical slot 1 (light surface)
TEXT = "#191919"
TEXT2 = "#666666"
GRID = "#e6e6e6"
REPO_SLUG = "OmiChrome/Cynthia-Custodia"
BRANCH = "claude/lucid-pascal-1zhtkj"

sys.path.insert(0, str(REPO / "tools"))


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return default


def _counts() -> dict:
    """Battle counts: S1 reconstructed (lower bound), S2/S3 local, Actions. Each kept separate."""
    try:
        import simcount  # noqa: WPS433
        t = simcount.totals()
        s1 = sum(v["s1_reconstructed"] for v in t.values())
        actions = t.get("actions", {}).get("shards", 0)
        local = sum(v["shards"] for k, v in t.items() if k != "actions")
        return {"total": s1 + local + actions, "s1": s1, "local": local, "actions": actions, "ok": True}
    except Exception:
        return {"total": 0, "s1": 0, "local": 0, "actions": 0, "ok": False}


def _minutes() -> dict:
    try:
        import actions_minutes  # noqa: WPS433
        return actions_minutes.total_minutes()
    except Exception:
        return {"runs": 0, "minutes": 0.0}


def _fmt_pct(x) -> str:
    try:
        return f"{100 * float(x):.1f}%"
    except (TypeError, ValueError):
        return "-"


def _fmt_pp(x) -> str:
    try:
        return f"{100 * float(x):.2f}"
    except (TypeError, ValueError):
        return "-"


def _ci(v: dict) -> str:
    try:
        return f"{100 * v['win_rate']:.2f} [{100 * v['ci_lo']:.2f}, {100 * v['ci_hi']:.2f}]"
    except (KeyError, TypeError):
        return "-"


def _best_team_md(lb) -> str:
    if not lb:
        return "_No team has passed the holdout gates yet._\n"
    names = [e.get("name", "?") for e in lb]
    out = ["| | " + " | ".join(f"`{e.get('hash', '?')}`" for e in lb) + " |",
           "|---|" + "---|" * len(lb),
           "| **Role** | " + " | ".join(n.replace("submission/", "") for n in names) + " |",
           "| **L** (mean of public, aggressive, patient) | " + " | ".join(f"**{_fmt_pp(e.get('L'))}%**" for e in lb) + " |",
           "| **R** (all-rounder) | " + " | ".join(_fmt_pp(e.get("R")) + "%" for e in lb) + " |",
           "| T2 (offensive, defensive, speed, status, policy) | " + " | ".join(_fmt_pp(e.get("T2")) + "%" for e in lb) + " |",
           "| T3 core (27 synthetic Cynthias) | " + " | ".join(_fmt_pp(e.get("T3core")) + "%" for e in lb) + " |",
           "| stretch (ubers, dpp_ou_bulky) | " + " | ".join(_fmt_pp(e.get("stretch")) + "%" for e in lb) + " |"]
    pv_keys = ["public", "aggressive", "patient", "policy"]
    for k in pv_keys:
        out.append(f"| {k} (95% CI, N) | " + " | ".join(
            (_ci(e.get("per_variant", {}).get(k, {})) + f" (N {e.get('per_variant', {}).get(k, {}).get('n', '-')})")
            for e in lb) + " |")
    out.append("")
    for e in lb:
        out.append(f"- **{e.get('name', '?')}** ({e.get('status', '')}): "
                   f"`{json.dumps(e.get('team', []), separators=(',', ':'))}`")
    out.append("")
    out.append("Holdout = seeds 20,000,000+ on the ORIGINAL `vendor/sim` (Phase 4 holdout, never used in the search; "
               "the Session 2 holdout at 10,000,000+ is retired). Tier 1 is 50,000 battles per variant; "
               "T2 and T3 are 2,000 per config.")
    return "\n".join(out) + "\n"


def _dashboard_md(dash) -> str:
    if not dash or not dash.get("teams"):
        return ("_Pending: the forced-lead runs (`tools/lead_dashboard.py`, 10,000 battles per forced lead) "
                "have not been written yet._\n")
    leads = dash.get("leads", [])
    head = ["team", "public"] + [f"vs {m}" for m in leads] + ["avg of 6 leads", "avg - public"]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for t in dash["teams"]:
        rates = t.get("rates", {})
        cells = [f"`{t.get('name', t.get('hash', '?'))}`", _fmt_pp(rates.get("public", {}).get("p")) + "%"]
        cells += [_fmt_pp(rates.get(f"public_lead:{m}", {}).get("p")) + "%" for m in leads]
        uv = t.get("uniform_vs_public", {})
        cells += [_fmt_pp(t.get("uniform_avg")) + "%",
                  f"{100 * uv.get('diff', 0):+.2f} pp (SE {100 * uv.get('se', 0):.2f})" if uv else "-"]
        out.append("| " + " | ".join(cells) + " |")
    n = dash.get("n", "?")
    seeds = dash.get("seeds", ["?", "?"])
    out.append("")
    out.append(f"Each cell is a win rate over N = {n:,} seeds {seeds[0]}-{seeds[-1]} (common random numbers, fastsim). "
               "Columns vs X = Cynthia's team is forced to lead with X (the rest keep their shuffled order). "
               "The uniform average of the six forced leads should match plain public within the SE.")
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


def _reproduce_md() -> str:
    return "\n".join([
        "Requires Python 3.13 (stdlib only for the engines; `pip install -r requirements-ci.txt` for the tests).",
        "",
        "```bash",
        "# 1. Validate the submitted teams with the organizers' validator (vendor/sim, read-only)",
        "python3 tools/shard_run.py validate",
        "",
        "# 2. Check that vendor/sim is unchanged",
        "tools/verify_vendor.sh",
        "",
        "# 3. Fast local evaluation of a team (fastsim, bit-exact with vendor/sim; seeds are yours to choose)",
        "python3 tools/eval.py --team submission/team.json --variants tier1 --n 1000 --seed-start 1000000 \\",
        "    --workers 4 --out checkpoints/readme_check.jsonl",
        "",
        "# 4. Holdout check on the ORIGINAL engine (40 battles here; the full holdout runs are Actions shard jobs)",
        "python3 tools/shard_run.py run --spec jobs/example_vendor_holdout.json --shard 0 --of 1 --out shard_out/local",
        "",
        "# 5. Dispatch a 4-shard Actions job (spec committed on the ref; see jobs/README.md), then collect it",
        f"gh api -X POST repos/{REPO_SLUG}/actions/workflows/shard.yml/dispatches --input - <<< "
        "'{\"ref\": \"main\", \"inputs\": {\"spec\": \"jobs/smoke.json\"}}'",
        "python3 tools/shard_collect.py --latest smoke",
        "```",
        "",
        "Results: every battle row is in `results/runs/<run>/` (zstd parquet, git-tracked). `results/index.sqlite` is a "
        "rebuildable cache (`python3 tools/resultsdb.py rebuild`). Counts: `python3 tools/simcount.py total`.",
        "",
    ])


def _credits_md() -> str:
    return "\n".join([
        "- The organizers' **Cynthia's Gauntlet** simulator (`vendor/sim/`, Gen 4 data), treated as read-only ground truth.",
        "- Reis et al. 2023, *An adversarial approach for automated Pokemon team building and metagame balance* "
        "(adversarial Cynthias, one-sided double oracle).",
        "- VGC-Bench (Pokemon battle benchmark and team-building baselines).",
        "- Zhang, Fontaine et al. 2021, *Deep Surrogate Assisted MAP-Elites for Automated Hearthstone Deckbuilding* "
        "(arXiv:2112.03534); Fontaine et al. 2019, MAP-Elites with sliding boundaries.",
        "- Hyperband / successive halving; irace and F-Race (Birattari et al.) for racing under noise.",
        "- LightGBM (surrogate models); OR-Tools CP-SAT (warm-start team construction); pyribs-style MAP-Elites archives.",
        "- Wilson score intervals for every win rate.",
        "",
    ])


def _progress_block() -> str:
    return ("![Best L vs battles simulated](notebooks/plots/progress.png)\n")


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
    c = _counts()
    m = _minutes()
    lb = _load(LEADERBOARD, [])
    dash = _load(LEAD_DASHBOARD, None)
    findings = _load(FINDINGS, [])
    breaks = _load(BREAKPOINTS, [])
    progress = [r for r in _load_lines(PROGRESS) if "battles" in r and "best_L" in r]
    best_L = progress[-1].get("best_L") if progress else None
    lines = [
        "# Cynthia's Gauntlet: team optimization",
        "",
        "Find the 6-Pokemon team (4 moves each, total cost at most 40) with the highest win rate against Cynthia "
        "when played by the organizers' default policy. Score = mean of the three official win rates "
        "(public, aggressive, patient). The engine is the organizers' Gen 4 simulator (`vendor/sim/`, read-only); "
        "our bit-exact fast copy (`fastsim/`) runs the search. Live status: `STATE.md`. Plans: `reports/`.",
        "",
        "## Best team and holdout scores",
        "",
        _best_team_md(lb),
        f"**Best L so far:** {best_L:.2f}%" if best_L is not None else "**Best L so far:** not yet measured.",
        "",
        "## Battles and compute",
        "",
        f"- **Battles simulated: {c['total']:,}** = S1 {c['s1']:,} (reconstructed, a lower bound) + "
        f"S2/S3 local {c['local']:,} + GitHub Actions {c['actions']:,} (`tools/simcount.py total`).",
        f"- **Actions minutes used: {m['minutes']:,.1f}** over {m['runs']} run(s). The repo is public, so standard "
        "runners are free; minutes are logged for the record.",
        "",
        "## Per-lead public dashboard",
        "",
        "Public Cynthia leads with one of her six Pokemon, uniformly at random. Each column forces that lead.",
        "",
        _dashboard_md(dash),
        "## Key findings and exploits",
        "",
        _findings_md(findings),
        "## Major breaking points",
        "",
        _breakpoints_md(breaks),
        "## Progress",
        "",
        _progress_block(),
        "## How to reproduce",
        "",
        _reproduce_md(),
        "## Credits",
        "",
        _credits_md(),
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
