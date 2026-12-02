"""Build the README charts (assets/*.png + animated assets/*.gif). Rebuild: python tools/make_charts.py

Palette taken from the event posters (cream paper, sakura pink, ink black, Cynthia's blonde, Garchomp purple).
Sources: assets/final_scores.json (holdout scores, per-lead dashboard, luck split), baselines from CLAUDE.md
(300 battles/variant, seeds 50000-50299), progress from checkpoints/progress.jsonl.
"""
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "assets"
PAPER, INK, MUTED, RULE = "#F8EEE2", "#231A1F", "#7A6A70", "#D9C9BE"
SAKURA, SAKURA_D, BLONDE, PURPLE, STEEL = "#EE8FA8", "#D9607F", "#EBCB82", "#4E3A5C", "#6F7896"
plt.rcParams.update({"figure.facecolor": PAPER, "axes.facecolor": PAPER, "savefig.facecolor": PAPER, "text.color": INK,
                     "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK, "axes.edgecolor": INK,
                     "font.size": 21, "axes.titlesize": 27, "axes.titleweight": "bold",
                     "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 1.4})
FINAL = json.load(open(REPO / "assets" / "final_scores.json"))
TEAMS = [("Ours", FINAL["ours"], SAKURA_D), ("MEOMEOW", [34, 100, 76], PURPLE), ("DataSage", [52, 69, 73], STEEL),
         ("Starter example", [3, 0, 0], "#B9AAA3")]
VARIANTS = ["public", "aggressive", "patient", "MEAN"]


def frame(fig):  # poster-style ink border
    fig.patches.append(plt.Rectangle((0.008, 0.012), 0.984, 0.976, transform=fig.transFigure, fill=False, ec=INK, lw=2.2))


def _score_axes():
    fig, ax = plt.subplots(figsize=(9.5, 7.5)); frame(fig)
    ax.set_xticks(range(4), VARIANTS); ax.set_ylim(0, 112); ax.set_ylabel("win rate vs Cynthia (%)")
    ax.yaxis.grid(True, color=RULE); ax.set_axisbelow(True); ax.set_title("Win rate per Cynthia variant")
    w = 0.2
    bars = []
    for i, (name, v, c) in enumerate(TEAMS):
        xs = [j + (i - 1.5) * w for j in range(4)]
        bars.append(ax.bar(xs, [0] * 4, w * 0.9, color=c, label=name, ec=INK, lw=1.1))
    ax.legend(frameon=False, ncol=2, loc="upper center", bbox_to_anchor=(0.5, -0.08), fontsize=18)
    labels = [ax.text(b.get_x() + b.get_width() / 2, 0, "", ha="center", fontsize=18, color=SAKURA_D, fontweight="bold")
              for b in bars[0]]
    fig.tight_layout()
    return fig, bars, labels


def _set_scores(bars, labels, t):
    for (name, v, _), bs in zip(TEAMS, bars):
        vals = list(v) + [sum(v) / 3]
        for b, val in zip(bs, vals):
            b.set_height(val * t)
    ours = list(TEAMS[0][1]) + [sum(TEAMS[0][1]) / 3]
    for lab, b, val in zip(labels, bars[0], ours):
        lab.set_position((lab.get_position()[0], val * t + 1.5)); lab.set_text(f"{val * t:.1f}" if t > 0.05 else "")


def score():
    fig, bars, labels = _score_axes()
    _set_scores(bars, labels, 1.0); fig.savefig(OUT / "score.png", dpi=110)
    ease = lambda f: 1 - (1 - f) ** 3
    frames = [ease(i / 30) for i in range(31)] + [1.0] * 25
    anim = FuncAnimation(fig, lambda t: _set_scores(bars, labels, t), frames=frames)
    anim.save(OUT / "score.gif", writer=PillowWriter(fps=20), dpi=70); plt.close(fig)


MARKS = [(4.336, 69.2, "MEOMEOW 69.2", (14, -6)), (4.629, 90.6, "Slaking 90.6", (8, 14)),
         (9.454, 92.6, "racing 92.6", (-120, 12)), (12.04, 95.12, "surrogate 95.1", (-60, 16)),
         (65.5, 96.51, "fillers 96.5", (-95, 14))]


def glowup():
    pts = [json.loads(l) for l in open(REPO / "checkpoints" / "progress.jsonl")]
    best, xs, ys = 0, [], []
    for p in pts:
        best = max(best, p["best_L"]); xs.append(p["battles"] / 1e6); ys.append(best)
    if FINAL.get("battles", 0) / 1e6 > xs[-1]:
        xs.append(FINAL["battles"] / 1e6); ys.append(ys[-1])
    sx, sy = [xs[0]], [ys[0]]  # staircase points so a partial line can be drawn frame by frame
    for x, y in zip(xs[1:], ys[1:]):
        sx += [x, x]; sy += [sy[-1], y]
    fig, ax = plt.subplots(figsize=(9.5, 7.5)); frame(fig)
    ax.set_xscale("symlog", linthresh=10); ax.set_xlim(4, xs[-1] * 1.15)
    ax.set_xticks([5, 10, 20, 50, 100]); ax.set_xticklabels(["5M", "10M", "20M", "50M", "100M"])
    ax.set_ylim(65, 100); ax.set_ylabel("best team, mean win rate (%)"); ax.set_xlabel("battles simulated")
    ax.yaxis.grid(True, color=RULE); ax.set_axisbelow(True); ax.set_title("The glow-up: 69% → 96.5%")
    line, = ax.plot([], [], color=SAKURA_D, lw=4, solid_capstyle="round")
    dots = [ax.scatter([x], [y], s=220, color=BLONDE, ec=INK, lw=1.6, zorder=3, alpha=0) for x, y, _, _ in MARKS]
    texts = [ax.annotate(t, (x, y), xytext=o, textcoords="offset points", fontsize=18, alpha=0) for x, y, t, o in MARKS]
    fig.tight_layout()

    def draw(k):
        n = max(1, min(len(sx), k))
        line.set_data(sx[:n], sy[:n])
        cur = sx[n - 1]
        for d, t, m in zip(dots, texts, MARKS):
            a = 1.0 if cur >= m[0] - 1e-9 else 0.0
            d.set_alpha(a); t.set_alpha(a)

    draw(len(sx)); fig.savefig(OUT / "glowup.png", dpi=110)
    seq = [k for k in range(1, len(sx) + 1) for _ in range(4)] + [len(sx)] * 30
    FuncAnimation(fig, draw, frames=seq).save(OUT / "glowup.gif", writer=PillowWriter(fps=12), dpi=70)
    plt.close(fig)


def where_we_lose():
    leads = FINAL["leads"]
    cmap = LinearSegmentedColormap.from_list("sakura", ["#C94F6D", "#F3B6C6", "#FBEFF1", "#BFD8B8"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 7.5), gridspec_kw={"width_ratios": [1.15, 1]}); frame(fig)
    names = list(leads); vals = [leads[n] for n in names]
    a1.imshow([[v] for v in vals], cmap=cmap, vmin=80, vmax=100, aspect=0.55)
    a1.set_yticks(range(len(names)), [n.capitalize() for n in names]); a1.set_xticks([])
    for i, v in enumerate(vals):
        a1.text(0, i, f"{v:.1f}%", ha="center", va="center", fontsize=21, fontweight="bold", color=INK)
    a1.set_title("Public win rate\nby Cynthia's lead", fontsize=22)
    luck, struct, ceil = FINAL["luck_pp"], FINAL["struct_pp"], FINAL["ceiling_L"]
    a2.bar([0], [luck], color=SAKURA, width=0.55, ec=INK, lw=1.2, label=f"crits + misses ({luck:.1f} pp)")
    a2.bar([0], [struct], bottom=[luck], color=PURPLE, width=0.55, ec=INK, lw=1.2, label=f"structural ({struct:.1f} pp)")
    a2.text(0, luck / 2, f"{100*luck/(luck+struct):.0f}%\nluck", ha="center", va="center", fontsize=21, fontweight="bold")
    a2.text(0, luck + struct / 2, "skill\ngap", ha="center", va="center", fontsize=19, color=PAPER, fontweight="bold")
    a2.set_xticks([]); a2.set_xlim(-0.7, 0.7); a2.set_ylim(0, 11); a2.set_ylabel("public losses (pp)")
    a2.legend(frameon=False, fontsize=16, loc="upper center", bbox_to_anchor=(0.5, -0.02))
    a2.set_title(f"Luck vs skill\nmax reachable ≈ {ceil:.1f}%", fontsize=22)
    fig.tight_layout(); fig.savefig(OUT / "where_we_lose.png", dpi=110); plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    score(); glowup(); where_we_lose()
    print("charts ->", sorted(p.name for p in OUT.glob("*.*")))
