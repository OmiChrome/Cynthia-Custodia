"""Build the README charts and animated SVG banners in assets/. Rebuild: python tools/make_charts.py

Every number comes from assets/stats.json (built by tools/build_stats.py). The exceptions are listed here:
  * S2_HOLDOUT: the S2 holdout row is not in stats.json; copied from docs/reports/FINAL_v2.md (reference_old_best).
  * funnel(): the holdout-verified team count is parsed from docs/reports/FINAL_v2.md ("x N teams").
  * the S2/S3 session pairs and per-session battle split are derived from stats.json fields (see session_split).
Styling lives in assets/theme.mplstyle. Figures are 9.5 x 7 in at 110 dpi with a 3 px ink frame.
Sprites come only from vendor/sim/pokemon/main-sprites/platinum (ids from vendor/sim/cynthia_data/pokemon.csv).
"""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib import font_manager  # noqa: E402
from matplotlib.animation import FuncAnimation, PillowWriter  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402
from matplotlib.font_manager import FontProperties  # noqa: E402
from matplotlib.offsetbox import AnnotationBbox, OffsetImage  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402
from matplotlib.ticker import FuncFormatter, NullFormatter  # noqa: E402
from PIL import Image  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
ASSETS = REPO / "assets"
THEME = ASSETS / "theme.mplstyle"
FONT_BOLD = ASSETS / "fonts" / "DejaVuSans-Bold.ttf"
SPRITES = REPO / "vendor" / "sim" / "pokemon" / "main-sprites" / "platinum"
POKEMON_CSV = REPO / "vendor" / "sim" / "cynthia_data" / "pokemon.csv"
FINAL_V2 = REPO / "docs" / "reports" / "FINAL_v2.md"

DPI = 110
GIF_DPI = 70
FIG_SIZE = (9.5, 7.0)
CREAM, INK, GRID = "#F6EEE3", "#1A1416", "#E6D8CC"
SAKURA, PLUM, GOLD, LSAKURA, SLATE = "#F08FA8", "#3A2540", "#D8B46A", "#F6C1CE", "#6F7896"

# Not in stats.json: docs/reports/FINAL_v2.md, row reference_old_best (holdout seeds 20M+, 50k per Tier-1 variant).
S2_HOLDOUT = {"public": 85.23, "aggressive": 99.98, "patient": 99.70, "L": 94.97}


# ---------------------------------------------------------------- data helpers
def load_stats() -> dict:
    return json.loads((ASSETS / "stats.json").read_text(encoding="utf-8"))


def policy_P(st: dict) -> float | None:
    """P (%) for our team from the policy A/B block, or None when the block is absent."""
    pol = (st.get("policy") or {}).get("data", {}).get("policy_ab.json", {})
    ours = (pol.get("res") or {}).get("ours") or {}
    return ours["P"] * 100 if "P" in ours else None


def session_split(st: dict) -> list[tuple[str, int, int]]:
    """(session, local battles, GitHub Actions battles) that reconcile with battles.split and grand_total."""
    split = st["battles"]["split"]
    by_stage = st["sessions"]["by_stage"]
    act = st["actions"]["by_name_prefix"]
    s2_local = by_stage["S2"]["sqlite_battles"]  # S2 has no Actions runs, so all of it is local
    rows = [
        ("S1", split["S1_reconstructed"], 0),
        ("S2", s2_local, 0),
        ("S3", split["local_S2_S3"] - s2_local, act["S3"]["battles_new"]),
        ("S4", 0, act["S4"]["battles_new"]),
        ("S5", 0, act["S5"]["battles_new"]),
        ("S6", 0, act["S6"]["battles_new"]),
        ("S7", 0, act.get("S7", {}).get("battles_new", 0)),
        ("S8", 0, act.get("S8", {}).get("battles_new", 0)),
        ("official+smoke", 0, act["official"]["battles_new"] + act["smoke"]["battles_new"]),
    ]
    local = sum(r[1] for r in rows)
    actions = sum(r[2] for r in rows)
    if actions != split["actions"] or local + actions != st["battles"]["grand_total"]:
        raise ValueError("per-session split does not reconcile with stats.json battles totals")
    return rows


def holdout_count() -> int:
    """Holdout-verified team count from FINAL_v2.md ("x N teams"), falling back to 8."""
    if FINAL_V2.exists():
        m = re.search(r"x (\d+) teams", FINAL_V2.read_text(encoding="utf-8"))
        if m:
            return int(m.group(1))
    return 8


def species_id(identifier: str) -> int:
    with POKEMON_CSV.open(newline="", encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            if row["identifier"] == identifier:
                return int(row["species_id"])
    raise KeyError(f"{identifier} not in pokemon.csv")


def sprite_box(identifier: str, zoom: float) -> OffsetImage:
    """Platinum main sprite, scaled 2x with nearest-neighbour sampling."""
    img = Image.open(SPRITES / f"{species_id(identifier)}.png").convert("RGBA")
    img = img.resize((img.width * 2, img.height * 2), Image.NEAREST)
    return OffsetImage(np.asarray(img), zoom=zoom, interpolation="nearest")


# ---------------------------------------------------------------- figure helpers
def new_fig(ncols: int = 1, width_ratios: list[float] | None = None):
    fig, axes = plt.subplots(1, ncols, figsize=FIG_SIZE,
                             gridspec_kw={"width_ratios": width_ratios or [1] * ncols})
    w, h = FIG_SIZE[0] * DPI, FIG_SIZE[1] * DPI
    ix, iy = 1.5 / w, 1.5 / h  # keep the 3 px stroke fully inside the canvas
    fig.add_artist(Rectangle((ix, iy), 1 - 2 * ix, 1 - 2 * iy, transform=fig.transFigure, fill=False,
                             edgecolor=INK, linewidth=3 * 72 / DPI, zorder=50))
    if ncols == 1:
        return fig, np.atleast_1d(axes)[0]
    return fig, list(axes)


def set_title(ax, text: str, size: int = 26) -> None:
    ax.set_title(text, fontproperties=FontProperties(fname=str(FONT_BOLD), size=size), pad=16)


def finish(fig, footnote: str | None = None) -> None:
    if footnote:
        fig.tight_layout(rect=(0, 0.05, 1, 1))
        fig.text(0.03, 0.015, footnote, fontsize=13, color=INK, ha="left", va="bottom")
    else:
        fig.tight_layout()


def save(fig, name: str) -> None:
    fig.savefig(ASSETS / name, dpi=DPI, facecolor=CREAM)
    plt.close(fig)


def save_gif(fig, anim, name: str, fps: int) -> None:
    anim.save(ASSETS / name, writer=PillowWriter(fps=fps), dpi=GIF_DPI)
    plt.close(fig)


def mathtext(text: str) -> str:
    """'1.26 x 10^47' -> '1.26 x 10$^{47}$' so the exponent renders as a superscript."""
    return re.sub(r"10\^(-?\d+)", r"10$^{\1}$", text)


def sci_text(v: int) -> str:
    mant, exp = f"{v:.2e}".split("e")
    return f"{mant} x 10^{int(exp)}"


def ease_out(f: float) -> float:
    return 1 - (1 - f) ** 3


# ---------------------------------------------------------------- PNG charts
def score() -> None:
    st = load_stats()
    fin, base = st["final"]["scores"], st["baselines"]["teams"]
    cats = ["public", "aggressive", "patient", "mean"]
    series = [
        ("Ours", [fin["public"], fin["aggressive"], fin["patient"], fin["L"]], SAKURA),
        ("MEOMEOW", [base[0]["public"], base[0]["aggressive"], base[0]["patient"], base[0]["mean"]], PLUM),
        ("DataSage", [base[1]["public"], base[1]["aggressive"], base[1]["patient"], base[1]["mean"]], GOLD),
        ("Starter example", [base[2]["public"], base[2]["aggressive"], base[2]["patient"], base[2]["mean"]], SLATE),
    ]
    P = policy_P(st)
    labels = ["public", "aggressive", "patient", "mean (L)"] + (["us + policy\n(P)"] if P is not None else [])
    foot = ("P = mean(policy-variant, aggressive, patient), 2000 seeds; not the official score."
            if P is not None else None)

    fig, ax = new_fig()
    width = 0.2
    items = []  # (bar, target height, value text)
    for i, (name, vals, colour) in enumerate(series):
        xs = [j + (i - 1.5) * width for j in range(len(cats))]
        bars = ax.bar(xs, [0] * len(cats), width * 0.92, color=colour, edgecolor=INK, linewidth=1.1, label=name)
        for bar, v in zip(bars, vals):
            items.append((bar, v, ax.text(0, 0, "", ha="center", fontsize=12, fontweight="bold", color=INK)))
    if P is not None:
        bar = ax.bar([len(cats)], [0], 0.5, color=LSAKURA, edgecolor=INK, linewidth=1.1, hatch="//",
                     label="us + policy (P)")[0]
        items.append((bar, P, ax.text(0, 0, "", ha="center", fontsize=12, fontweight="bold", color=INK)))
    ax.set_xticks(range(len(labels)), labels)
    ax.set_ylim(0, 135)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("win rate vs Cynthia (%)")
    set_title(ax, "Win rate per Cynthia variant")
    ax.legend(ncol=3, loc="upper center")
    finish(fig, foot)

    def draw(t: float) -> None:
        for bar, v, txt in items:
            h = v * t
            bar.set_height(h)
            txt.set_position((bar.get_x() + bar.get_width() / 2, h + 1.5))
            txt.set_text(f"{h:.0f}")

    draw(1.0)
    save_png_then_gif(fig, draw, "score.png", "score.gif", fps=20,
                      frames=[ease_out(i / 30) for i in range(31)] + [1.0] * 25)


def save_png_then_gif(fig, draw, png: str, gif: str, fps: int, frames) -> None:
    fig.savefig(ASSETS / png, dpi=DPI, facecolor=CREAM)
    anim = FuncAnimation(fig, draw, frames=frames)
    save_gif(fig, anim, gif, fps=fps)


def glowup() -> None:
    st = load_stats()
    prog = st["progress"]
    xs = [p["battles"] / 1e6 for p in prog]
    running, run_max, breaks = -1.0, [], []
    for p in prog:  # best-so-far, and the points where it improves
        if p["best_L"] > running:
            running = p["best_L"]
            breaks.append((p["battles"] / 1e6, running))
        run_max.append(running)
    sx, sy = [xs[0]], [run_max[0]]  # staircase: flat at the old best, then step up at each new point
    for k in range(1, len(xs)):
        sx += [xs[k], xs[k]]
        sy += [run_max[k - 1], run_max[k]]
    start, end = breaks[0][1], breaks[-1][1]
    P = policy_P(st)
    # label text and offset (points) for each breakpoint, keyed by the value rounded to 0.1
    callouts = {
        69.2: ("S1 end: MEOMEOW", (14, 12), "left"),
        90.6: ("CP-SAT warm start (Slaking core)", (34, -40), "left"),
        92.6: ("racing", (-10, 14), "right"),
        95.1: ("race gen 2", (-10, 16), "right"),
        96.5: ("S3 holdout, 50k/variant", (-12, 14), "right"),
    }

    fig, ax = new_fig()
    ax.set_xscale("log")
    ax.set_xlim(3.5, xs[-1] * 1.3)
    ticks = [4, 5, 10, 20, 50]
    ax.set_xticks(ticks, [f"{t}M" for t in ticks])
    ax.minorticks_off()
    ax.set_ylim(65, 100)
    ax.set_ylabel("best team, mean win rate (%)")
    ax.set_xlabel("battles simulated (log scale)")
    set_title(ax, f"The glow-up: {start:.1f}% → {end:.1f}%")
    (line,) = ax.plot([], [], color=SAKURA, lw=4.5, solid_capstyle="round", zorder=3)
    if P is not None:
        ax.plot([xs[0], xs[-1]], [P, P], ls="--", color=GOLD, lw=2.5, zorder=2)
        ax.scatter([xs[-1]], [P], marker="D", s=170, color=GOLD, edgecolor=INK, linewidths=1.4, zorder=4)
        ax.annotate(f"with policy: {P:.1f}%", (xs[-1], P), xytext=(-14, -28), textcoords="offset points",
                    ha="right", fontsize=17, color=INK)

    dots, texts, slaking = [], [], None
    for x, y in breaks:
        dots.append(ax.scatter([x], [y], s=200, color=PLUM, edgecolor=INK, linewidths=1.6, zorder=5, alpha=0))
        label, offset, ha = callouts.get(round(y, 1), (f"{y:.1f}", (10, 10), "left"))
        texts.append(ax.annotate(f"{y:.1f}%  {label}", (x, y), xytext=offset, textcoords="offset points",
                                 fontsize=17, ha=ha, color=INK, alpha=0, zorder=6))
        if round(y, 1) == 90.6:  # the Slaking sprite marks the 90.6 point
            slaking = AnnotationBbox(sprite_box("slaking", zoom=0.42), (x, y), frameon=False, zorder=7)
            ax.add_artist(slaking)
            slaking.set_visible(False)
    bx = [b[0] for b in breaks]
    slaking_x = [b[0] for b in breaks if round(b[1], 1) == 90.6]
    finish(fig, "Breakpoints: where best-so-far improves (stats.json progress). Dashed gold: P with policy (A/B).")

    def draw(k: int) -> None:
        k = max(1, min(len(sx), k))
        line.set_data(sx[:k], sy[:k])
        cur = sx[k - 1]
        for bxi, dot, txt in zip(bx, dots, texts):
            on = cur >= bxi - 1e-9
            dot.set_alpha(1.0 if on else 0.0)
            txt.set_alpha(1.0 if on else 0.0)
        if slaking is not None:
            slaking.set_visible(cur >= slaking_x[0] - 1e-9)

    draw(len(sx))
    seq = [k for k in range(1, len(sx) + 1) for _ in range(3)] + [len(sx)] * 25
    save_png_then_gif(fig, draw, "glowup.png", "glowup.gif", fps=12, frames=seq)


def battles_over_time() -> None:
    st = load_stats()
    rows = session_split(st)
    total = st["battles"]["grand_total"]
    x = np.arange(len(rows))
    local_cum = np.cumsum([r[1] for r in rows]) / 1e6
    act_cum = np.cumsum([r[2] for r in rows]) / 1e6
    fig, ax = new_fig()
    ax.fill_between(x, 0, local_cum, color=GOLD, linewidth=0, label="local machine")
    ax.fill_between(x, local_cum, local_cum + act_cum, color=SAKURA, linewidth=0, label="GitHub Actions")
    ax.plot(x, local_cum + act_cum, color=PLUM, lw=3, marker="o", ms=8, label="total (cumulative)")
    ax.set_xticks(x, [r[0] if r[0] != "official+smoke" else "other" for r in rows])
    ax.set_ylabel("battles simulated (millions, cumulative)")
    ax.set_ylim(0, total / 1e6 * 1.14)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f}M"))
    ax.text(x[-1], total / 1e6 + 2.5, f"{total / 1e6:.1f}M", ha="right", fontsize=20, fontweight="bold", color=INK)
    set_title(ax, "Battles per session, cumulative")
    ax.legend(loc="upper left")
    finish(fig, "Per-session split from stats.json: S1 and S2 local; S3 local plus Actions; S4 to S6 Actions.")
    save(fig, "battles_over_time.png")


def winrate_sessions() -> None:
    st = load_stats()
    b = st["baselines"]["teams"][0]
    f = st["final"]["scores"]
    sess = ["S1", "S2", "S3", "S4", "S5"]
    keys = ["public", "aggressive", "patient", "L"]
    s1 = {"public": b["public"], "aggressive": b["aggressive"], "patient": b["patient"], "L": b["mean"]}
    s3 = {k: f[k] for k in keys}  # S3 verified team, stats.json final
    nan = float("nan")
    data = {k: [s1[k], S2_HOLDOUT[k], s3[k], nan, nan] for k in keys}
    fig, ax = new_fig()
    colours = {"public": SAKURA, "aggressive": PLUM, "patient": GOLD, "L": SLATE}
    names = {"public": "public", "aggressive": "aggressive", "patient": "patient", "L": "L (Tier-1 mean)"}
    x = np.arange(len(sess))
    for k in keys:
        lw = 5 if k == "L" else 2.8
        ax.plot(x, data[k], color=colours[k], lw=lw, marker="o", ms=10 if k == "L" else 7,
                markeredgecolor=INK, label=names[k], zorder=3 if k == "L" else 2)
    for xi, v in zip(x, data["L"]):  # direct label on the L line only
        if not math.isnan(v):
            ax.annotate(f"{v:.2f}", (xi, v), xytext=(16, -20), textcoords="offset points", ha="left",
                        fontsize=18, fontweight="bold", color=INK)
    g = st["fresh_pool_G"]["G"] * 100  # S5 fresh-pool robustness G, a different metric: separate marker
    ax.scatter([4], [g], marker="D", s=170, facecolor=CREAM, edgecolor=INK, linewidths=2.2, zorder=4,
               label=f"S5 fresh-pool G (robustness, {g:.1f}%)")
    ax.set_xticks(x, ["S1\nMEOMEOW", "S2\nholdout", "S3\nverified", "S4\nno verified\nteam", "S5\nfresh pool"])
    ax.set_ylim(0, 108)
    ax.set_ylabel("win rate (%)")
    set_title(ax, "Win rate by session (holdout seeds)")
    ax.legend(loc="lower right", ncol=2, fontsize=15)
    finish(fig, "S4 has no per-variant verified result in stats.json and is left blank. S2 values: FINAL_v2 reference_old_best.")
    save(fig, "winrate_sessions.png")


def throughput() -> None:
    st = load_stats()
    tp = st["throughput"]
    stock = tp["stock_battles_per_s_per_core_approx"]
    fast = tp["fastsim_battles_per_s_per_core"]
    lo, hi = tp["actions_shard_battles_per_s"]
    cats = ["stock Python\n1 core", "fastsim\n1 core", "fastsim\n4 cores", "one Actions\nshard", "20 Actions\nshards"]
    solid = [stock, fast, 4 * fast, lo, 20 * lo]
    top = [stock, fast, 4 * fast, hi, 20 * hi]
    fig, ax = new_fig()
    x = np.arange(len(cats))
    ax.bar(x, solid, 0.6, color=SAKURA, edgecolor=INK, linewidth=1.2, label="low end (measured)")
    ax.bar(x, [t - s for s, t in zip(solid, top)], 0.6, bottom=solid, color=LSAKURA, edgecolor=INK,
           linewidth=1.2, hatch="////", label="range to high end")
    for xi, s, t in zip(x, solid, top):
        text = f"{s:,.0f}" if s == t else f"{s:,.0f}–{t:,.0f}"
        ax.text(xi, t * 1.15, text, ha="center", fontsize=18, fontweight="bold", color=INK)
    ax.set_yscale("log")
    ax.set_ylim(5, 60000)
    ax.set_yticks([10, 100, 1000, 10000], ["10", "100", "1,000", "10,000"])
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.minorticks_off()
    ax.set_xticks(x, cats)
    ax.set_ylabel("battles per second (log scale)")
    set_title(ax, "Simulation throughput")
    ax.legend(loc="upper left", fontsize=15)
    finish(fig, "Per-core and per-shard rates from stats.json throughput. Multiples are 4x and 20x of the measured rates.")
    save(fig, "throughput.png")


def where_we_lose() -> None:
    st = load_stats()
    leads = st["per_lead_public"]
    luck = st["luck_split"]
    fin = st["final"]["scores"]
    names = list(leads)
    vals = [leads[n] for n in names]
    fig, (a1, a2) = new_fig(2, [1.15, 1])
    cmap = LinearSegmentedColormap.from_list("sakura_seq", [CREAM, LSAKURA, SAKURA])
    a1.imshow([[v] for v in vals], cmap=cmap, vmin=80, vmax=100, aspect=0.5)
    a1.set_xlim(-0.5, 1.2)
    a1.set_yticks(range(len(names)), [n.capitalize() for n in names])
    a1.set_xticks([])
    for i, v in enumerate(vals):
        a1.text(0, i, f"{v:.1f}%", ha="center", va="center", fontsize=20, fontweight="bold", color=INK)
    gi = names.index("garchomp")
    a1.add_artist(AnnotationBbox(sprite_box("garchomp", zoom=0.5), (0.85, gi), frameon=False,
                                 xycoords="data", box_alignment=(0.5, 0.5)))
    set_title(a1, "Public win rate\nby Cynthia's lead", size=22)

    luck_pp, struct_pp, ceil_L = luck["luck_pp"], luck["struct_pp"], luck["ceiling_L"]
    a2.bar([0], [luck_pp], color=SAKURA, width=0.55, edgecolor=INK, lw=1.2, label=f"luck ({luck_pp:.1f} pp)")
    a2.bar([0], [struct_pp], bottom=[luck_pp], color=PLUM, width=0.55, edgecolor=INK, lw=1.2,
           label=f"structural ({struct_pp:.1f} pp)")
    share = 100 * luck_pp / (luck_pp + struct_pp)
    a2.text(0, luck_pp - 1.6, f"{share:.0f}%\nluck", ha="center", va="center", fontsize=20, fontweight="bold")
    a2.text(0, luck_pp + struct_pp / 2, "skill\ngap", ha="center", va="center", fontsize=18,
            color=CREAM, fontweight="bold")
    # Luck-free public ceiling: only the structural slice (plum) would remain once crits and misses are removed
    a2.axhline(struct_pp, ls="--", color=GOLD, lw=3, label=f"luck-free public ceiling {100 - struct_pp:.1f}%")
    a2.set_xticks([])
    a2.set_xlim(-0.7, 0.7)
    a2.set_ylim(0, 12)
    a2.set_ylabel("public losses (pp)")
    a2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.02), fontsize=15)
    set_title(a2, f"Luck vs skill\nL ceiling {ceil_L:.1f}%", size=22)
    finish(fig)
    save(fig, "where_we_lose.png")


def funnel() -> None:
    st = load_stats()
    comb = st["combinatorics"]
    full = comb["full_team_space"]["team_space"]
    pruned = comb["pruned"]
    unique = comb["checked"]["unique_teams_total"]
    n_hold = holdout_count()
    fun = comb["fun"]["fraction_simulated"]["text"]
    # Surrogate-screened count is not in stats.json, so that stage is omitted.
    rows = [
        ("full team space", full["sci"], int(full["exact"])),
        (f"pruned: {pruned['species']} species, {pruned['sets']} move sets", pruned["team_space"]["sci"],
         int(pruned["team_space"]["exact"])),
        ("teams simulated (unique)", f"{unique:,}  ({sci_text(unique)})", unique),
        ("holdout-verified", f"{n_hold}", n_hold),
        ("winner", "1", 1),
    ]
    fig, ax = new_fig()
    ws = [math.log10(v) + 1 for _, _, v in rows]  # width = log10(10 x count)
    wmax = max(ws)
    for i, ((name, label, _), w) in enumerate(zip(rows, ws)):
        y = len(rows) - 1 - i
        ax.barh(y, w, left=-w / 2, height=0.5, color=GOLD if i == len(rows) - 1 else SAKURA,
                edgecolor=INK, linewidth=1.3)
        ax.text(0, y + 0.3, name, ha="center", va="bottom", fontsize=17, color=INK)
        ax.text(w / 2 + 0.6, y, mathtext(label), ha="left", va="center", fontsize=19, fontweight="bold", color=INK)
    ax.set_xlim(-wmax / 2 - 1, wmax / 2 + 26)
    ax.set_ylim(-0.6, len(rows) - 0.2)
    ax.axis("off")
    set_title(ax, "Team-space funnel")
    finish(fig, f"Width = log10(10 x count). Simulated: {fun}. Surrogate stage omitted (not in stats.json).")
    save(fig, "funnel.png")


# ---------------------------------------------------------------- animated SVGs
def _counter_css(n: int, dur: float) -> str:
    """Each counter step is visible for one slice of the duration, then holds the last value."""
    css = []
    for k in range(n):
        a, b = 100 * k / n, 100 * (k + 1) / n
        frames = [f"0%{{opacity:{1 if k == 0 else 0}}}"]
        if k:
            frames.append(f"{a:.3f}%{{opacity:1}}")
        if k < n - 1:
            frames.append(f"{b:.3f}%{{opacity:0}}")
        frames.append(f"100%{{opacity:{1 if k == n - 1 else 0}}}")
        css.append(f"@keyframes ctr{k}{{{''.join(frames)}}}")
        css.append(f"#c{k}{{animation:ctr{k} {dur}s step-end forwards}}")
    return "".join(css)


def hero_svg() -> str:
    st = load_stats()
    total = st["battles"]["grand_total"]
    fin = st["final"]["scores"]
    counts = [p["battles"] for p in st["progress"]] + [total]
    texts = [f"{c:,} BATTLES" for c in counts[:-1]] + [f"{total:,}+ BATTLES"]
    n, dur = len(texts), 4.5
    petals = []
    for i in range(9):
        px, py = 470 + i * 46, -24 - (i * 37) % 120
        anim = "fallA" if i % 2 == 0 else "fallB"
        delay = -(i * 0.9)
        dur_p = 6 + (i * 1.3) % 4
        petals.append(
            f'<g transform="translate({px},{py})"><path class="pt" d="M0,-7 C6,-7 8,2 0,8 C-8,2 -6,-7 0,-7Z" '
            f'style="animation:{anim} {dur_p:.1f}s linear {delay:.1f}s infinite"/></g>')
    counter = "".join(
        f'<text id="c{k}" x="40" y="180" font-family="Impact, Anton, \'Arial Narrow Bold\', sans-serif" '
        f'font-size="44" fill="{PLUM}" opacity="{1 if k == n - 1 else 0}">{t}</text>'
        for k, t in enumerate(texts))
    css = (
        ".pt{transform-box:fill-box;transform-origin:center}"
        "@keyframes fallA{0%{transform:translate(0px,0px) rotate(0deg)}100%{transform:translate(-40px,320px) rotate(360deg)}}"
        "@keyframes fallB{0%{transform:translate(0px,0px) rotate(0deg)}100%{transform:translate(44px,320px) rotate(-360deg)}}"
        + _counter_css(n, dur))
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="260" viewBox="0 0 900 260">'
        f"<style>{css}</style>"
        f'<rect width="900" height="260" fill="{CREAM}"/>'
        f'<circle cx="790" cy="118" r="92" fill="{SAKURA}"/>'
        f'<g fill="{LSAKURA}" stroke="{SAKURA}" stroke-width="1.2">{"".join(petals)}</g>'
        f'<text x="40" y="112" font-family="Impact, Anton, \'Arial Narrow Bold\', sans-serif" font-size="66" '
        f'fill="{INK}" textLength="640" lengthAdjust="spacingAndGlyphs">CYNTHIA\'S GAUNTLET: SOLVED</text>'
        f"{counter}"
        f'<text x="40" y="216" font-family="Arial, sans-serif" font-size="18" fill="{INK}">'
        f'battles simulated, all sessions  |  best team Tier-1 mean {fin["L"]:.2f}%</text>'
        f'<rect x="1.5" y="1.5" width="897" height="257" fill="none" stroke="{INK}" stroke-width="3"/>'
        "</svg>")


def sessions_svg() -> str:
    st = load_stats()
    rows = session_split(st)[:6]  # S1..S6; official and smoke runs are footnoted
    off = st["actions"]["by_name_prefix"]
    off_n = off["official"]["battles_new"] + off["smoke"]["battles_new"]
    totals = [(name, loc / 1e6, act / 1e6) for name, loc, act in rows]
    scale = 560 / max(l + a for _, l, a in totals)
    parts = []
    for i, (name, loc, act) in enumerate(totals):
        y = 88 + i * 30
        local_w, act_w = loc * scale, act * scale
        total_w = local_w + act_w
        delay = i * 0.12
        parts.append(f'<text x="40" y="{y + 17}" font-family="Arial, sans-serif" font-size="20" font-weight="bold" '
                     f'fill="{INK}">{name}</text>')
        if local_w > 0:
            parts.append(f'<rect class="seg" x="100" y="{y}" width="{local_w:.2f}" height="22" fill="{GOLD}" '
                         f'stroke="{INK}" stroke-width="1.2" style="animation-delay:{delay:.2f}s"/>')
        if act_w > 0:
            parts.append(f'<rect class="seg" x="{100 + local_w:.2f}" y="{y}" width="{max(act_w, 2):.2f}" height="22" '
                         f'fill="{SAKURA}" stroke="{INK}" stroke-width="1.2" style="animation-delay:{delay:.2f}s"/>')
        parts.append(f'<text x="{100 + max(total_w, 2) + 10:.1f}" y="{y + 17}" font-family="Arial, sans-serif" '
                     f'font-size="18" fill="{INK}">{loc + act:.2f}M</text>')
    css = (".seg{transform-box:fill-box;transform-origin:left center;animation:grow 1.1s ease-out both}"
           "@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}")
    legend = (f'<rect x="560" y="26" width="16" height="16" fill="{GOLD}" stroke="{INK}"/>'
              f'<text x="582" y="40" font-family="Arial, sans-serif" font-size="16" fill="{INK}">local machine</text>'
              f'<rect x="710" y="26" width="16" height="16" fill="{SAKURA}" stroke="{INK}"/>'
              f'<text x="732" y="40" font-family="Arial, sans-serif" font-size="16" fill="{INK}">GitHub Actions</text>')
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="900" height="300" viewBox="0 0 900 300">'
        f"<style>{css}</style>"
        f'<rect width="900" height="300" fill="{CREAM}"/>'
        f'<text x="40" y="50" font-family="Impact, Anton, \'Arial Narrow Bold\', sans-serif" font-size="34" '
        f'fill="{INK}">Battles per session (millions)</text>'
        f"{legend}{''.join(parts)}"
        f'<text x="40" y="282" font-family="Arial, sans-serif" font-size="15" fill="{INK}">'
        f'Excludes {off_n:,} official and smoke Actions runs. Source: assets/stats.json.</text>'
        f'<rect x="1.5" y="1.5" width="897" height="297" fill="none" stroke="{INK}" stroke-width="3"/>'
        "</svg>")


# ---------------------------------------------------------------- main
def main() -> None:
    ASSETS.mkdir(exist_ok=True)
    font_manager.fontManager.addfont(str(FONT_BOLD))
    plt.style.use(THEME)
    score()
    glowup()
    where_we_lose()
    battles_over_time()
    winrate_sessions()
    throughput()
    funnel()
    (ASSETS / "hero.svg").write_text(hero_svg(), encoding="utf-8")
    (ASSETS / "sessions.svg").write_text(sessions_svg(), encoding="utf-8")
    print("charts ->", sorted(p.name for p in ASSETS.glob("*.*")))


if __name__ == "__main__":
    main()
