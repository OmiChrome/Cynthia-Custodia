"""Build the README charts (assets/*.png). Rebuild: python tools/make_charts.py

Sources: submission scores and per-lead numbers from reports/FINAL_v2.md / checkpoints/lead_dashboard.json,
baselines from CLAUDE.md (300 battles/variant, seeds 50000-50299), progress from checkpoints/progress.jsonl,
luck split from reports/analysis.md (Stage E, crit+miss counterfactual).
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "assets"
BG, FG, GRID, MUTED = "#0d1117", "#e6edf3", "#30363d", "#8b949e"
OURS, OTHER = "#f2b134", "#4c6ef5"
plt.rcParams.update({"figure.facecolor": BG, "axes.facecolor": BG, "savefig.facecolor": BG, "text.color": FG,
                     "axes.labelcolor": FG, "xtick.color": FG, "ytick.color": FG, "axes.edgecolor": GRID,
                     "font.size": 15, "axes.titlesize": 20, "axes.titleweight": "bold", "axes.spines.top": False,
                     "axes.spines.right": False})

FINAL = json.load(open(REPO / "assets" / "final_scores.json"))


def score_bars():
    teams = [("Ours", FINAL["ours"]), ("MEOMEOW", [34, 100, 76]), ("DataSage", [52, 69, 73]), ("Starter example", [3, 0, 0])]
    variants = ["public", "aggressive", "patient", "MEAN"]
    fig, ax = plt.subplots(figsize=(11, 6.5))
    w = 0.2
    cols = [OURS, "#4c6ef5", "#7c8cf5", "#56606c"]
    for i, (name, v) in enumerate(teams):
        vals = list(v) + [sum(v) / 3]
        xs = [j + (i - 1.5) * w for j in range(4)]
        bars = ax.bar(xs, vals, w * 0.92, color=cols[i], label=name)
        if i == 0:
            for b, val in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, val + 1.5, f"{val:.1f}", ha="center", fontsize=13, color=OURS, fontweight="bold")
    ax.set_xticks(range(4), variants)
    ax.set_ylim(0, 110); ax.set_ylabel("win rate vs Cynthia (%)")
    ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    ax.set_title("Win rate per Cynthia variant")
    ax.legend(frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.08), fontsize=13)
    fig.tight_layout(); fig.savefig(OUT / "score.png", dpi=110); plt.close(fig)


def glow_up():
    pts = [json.loads(l) for l in open(REPO / "checkpoints" / "progress.jsonl")]
    best, xs, ys = 0, [], []
    for p in pts:
        best = max(best, p["best_L"]); xs.append(p["battles"] / 1e6); ys.append(best)
    if FINAL.get("battles"):
        xs.append(FINAL["battles"] / 1e6); ys.append(ys[-1])
    fig, ax = plt.subplots(figsize=(11, 6.5))
    ax.step(xs, ys, where="post", color=OURS, lw=3.5)
    marks = [(4.336, 69.2, "MEOMEOW (best public team) 69.2"), (4.629, 90.6, "Slaking + CP-SAT 90.6"), (9.454, 92.6, "racing 92.6"),
             (12.04, 95.12, "surrogate 95.1"), (65.5, 96.51, "filler repurposing 96.5")]
    for x, y, t in marks:
        ax.scatter([x], [y], s=110, color=OURS, zorder=3, edgecolor=BG, lw=2)
        off = (-150, 12) if x > 40 else (-95, 8) if 9 < x < 10 else ((14, -6) if y < 80 else (6, 14))
        ax.annotate(t, (x, y), xytext=off, textcoords="offset points", fontsize=13, color=FG)
    ax.set_xscale("symlog", linthresh=10); ax.set_xlim(4, xs[-1] * 1.15)
    ax.set_xticks([5, 10, 20, 40, 60]); ax.set_xticklabels(["5M", "10M", "20M", "40M", "60M"])
    ax.set_ylim(65, 100); ax.set_ylabel("best team, mean win rate (%)"); ax.set_xlabel("battles simulated")
    ax.yaxis.grid(True, color=GRID); ax.set_axisbelow(True)
    ax.set_title("The glow-up: 69% → 96.5%")
    fig.tight_layout(); fig.savefig(OUT / "glowup.png", dpi=110); plt.close(fig)


def where_we_lose():
    leads = FINAL["leads"]  # {mon: public win % when Cynthia leads with it}
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 6.2), gridspec_kw={"width_ratios": [1.15, 1]})
    names = list(leads); vals = [leads[n] for n in names]
    im = a1.imshow([[v] for v in vals], cmap="RdYlGn", vmin=75, vmax=100, aspect=0.55)
    a1.set_yticks(range(len(names)), [n.capitalize() for n in names]); a1.set_xticks([])
    for i, v in enumerate(vals):
        a1.text(0, i, f"{v:.1f}%", ha="center", va="center", fontsize=16, fontweight="bold", color="#111")
    a1.set_title("Public win rate\nby Cynthia's lead", fontsize=17)
    for s in a1.spines.values():
        s.set_visible(False)
    luck, struct, ceil = FINAL["luck_pp"], FINAL["struct_pp"], FINAL["ceiling_L"]
    a2.bar([0], [luck], color="#e5534b", width=0.55, label=f"crits + misses ({luck:.1f} pp)")
    a2.bar([0], [struct], bottom=[luck], color="#6e7681", width=0.55, label=f"structural ({struct:.1f} pp)")
    a2.text(0, luck / 2, f"{100*luck/(luck+struct):.0f}%\nluck", ha="center", va="center", fontsize=16, fontweight="bold")
    a2.text(0, luck + struct / 2, "skill gap", ha="center", va="center", fontsize=14)
    a2.set_xticks([]); a2.set_xlim(-0.6, 1.6); a2.set_ylabel("public losses (pp)")
    a2.legend(frameon=False, fontsize=12, loc="upper right")
    a2.set_title(f"Luck vs skill\nL ceiling ≈ {ceil:.1f}%", fontsize=17)
    fig.tight_layout(); fig.savefig(OUT / "where_we_lose.png", dpi=110); plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    score_bars(); glow_up(); where_we_lose()
    print("charts ->", OUT)
