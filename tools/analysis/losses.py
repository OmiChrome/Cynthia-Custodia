#!/usr/bin/env python3
"""Loss taxonomy for one team (Stage 7, analyst). Reads telemetry summary rows (tools/analysis/telem.py).

Breakdowns (Tier 1 by default; every table is split by outcome, wins vs losses):
  1. Win rate per variant (Wilson 95%), and the official-style mean of the three rates.
  2. Losses by Cynthia's lead (public: uniform over her six; aggressive/patient: fixed).
  3. Killers: which Cynthia mon + move KO'd our mons, per loss vs per win.
  4. Our first faint: turn and slot, wins vs losses (median, p10/p90, first-faint slot counts).
  5. Underperformance: each of our mons' damage dealt per turn active, in losses vs wins
     (per species), and which mon is the worst underperformer in each loss.
  6. Pilot tie events: battles with >= 1 tie, tie count, tie kinds, wins vs losses.
  7. Voluntary (phantom-KO) switches: count per battle, and win rate by count.
  8. PP exhaustion, our Struggle, and 200-turn timeouts.

Battle-level data only. Per-switch outcomes need the 2% sampled full logs (telemetry/logs), which
this first pass does not parse.

CLI:
  python tools/analysis/losses.py --team X.json --name NAME [--variants tier1] [--seeds 100000:101000] [--no-run]
Output: checkpoints/analysis/NAME/losses.json, losses.md, and notebooks/plots/analysis_NAME_*.png.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.analysis import telem  # noqa: E402
from tools.analysis.common import (TIER1, md_table, mean_of_rates_ci, mpl, out_dir, pct,  # noqa: E402
                                   plot_name, wilson, write_json)


def per_battle(df):
    """One row per battle with the derived fields used below."""
    import pandas as pd
    rows = []
    for _, r in df.iterrows():
        mons = r["mons_a"]
        fainted = [(m["faint_turn"], i, m) for i, m in enumerate(mons) if m.get("faint_turn") is not None]
        fainted.sort(key=lambda t: (t[0], t[1]))
        first = fainted[0] if fainted else None
        rows.append({
            "variant": r["variant"], "seed": int(r["seed"]), "win": int(r["win"]), "turns": int(r["turns"]),
            "cynthia_lead": r["cynthia_lead"], "our_lead": r["our_lead"],
            "first_faint_turn": int(first[0]) if first else None,
            "first_faint_slot": int(first[1]) if first else None,
            "first_faint_species": first[2]["species"] if first else None,
            "our_faints": len(fainted),
            "kos_a": int(r["kos_a"]), "kos_b": int(r["kos_b"]),
            "vol": int(r["vol_switches"]), "vol_phantom": int(r["vol_switches_phantom"]),
            "vol_b": int(r["vol_switches_b"]),
            "ties": int(r["tie_count"]), "tie_kinds": [t[2] for t in r["tie_list"]],
            "pp_exhausted": int(r["pp_exhausted"]), "struggle": int(r["struggle_uses"]),
            "timeout": int(r["timeout"]), "end_reason": r["end_reason"],
            "killers": [f'{m["killer_species"]} {m["killer_move"]}' for _, _, m in fainted],
            "mons": [{"species": m["species"], "slot": i, "dmg": m["dmg_dealt"], "turns": m["turns_active"]}
                     for i, m in enumerate(mons)],
        })
    return pd.DataFrame(rows)


def _split(pb):
    return pb[pb["win"] == 1], pb[pb["win"] == 0]


def analyze(df, variants: Sequence[str] = TIER1) -> Dict[str, Any]:
    pb = per_battle(df)
    W, L = _split(pb)
    T: Dict[str, Any] = {"N": int(len(pb))}

    # 1. win rates
    rows, ks, ns = [], [], []
    for v in variants:
        s = pb[pb["variant"] == v]
        k, n = int(s["win"].sum()), int(len(s))
        ks.append(k)
        ns.append(n)
        p, lo, hi = wilson(k, n)
        rows.append([v, n, k, pct(p), f"[{100*lo:.1f}, {100*hi:.1f}]"])
    m, lo, hi = mean_of_rates_ci(ks, ns)
    rows.append(["**mean (score)**", sum(ns), sum(ks), pct(m), f"[{100*lo:.1f}, {100*hi:.1f}]"])
    T["winrate"] = {"header": ["variant", "N", "wins", "win rate", "95% CI"], "rows": rows,
                    "mean": m, "mean_ci": [lo, hi], "per_variant": {v: [k, n] for v, k, n in zip(variants, ks, ns)}}

    # 2. Cynthia's lead
    rows = []
    for v in variants:
        s = pb[pb["variant"] == v]
        for lead, g in s.groupby("cynthia_lead"):
            n, k = len(g), int(g["win"].sum())
            p, lo, hi = wilson(k, n)
            rows.append([v, lead, n, k, n - k, pct(p), f"[{100*lo:.0f}, {100*hi:.0f}]"])
    rows.sort(key=lambda r: (r[0], r[5]))
    T["lead"] = {"header": ["variant", "Cynthia lead", "N", "wins", "losses", "win rate", "CI"], "rows": rows}
    loss_share = L.groupby("cynthia_lead").size().sort_values(ascending=False)
    T["lead_loss_share"] = {str(k): int(v) for k, v in loss_share.items()}

    # 3. killers
    def killer_counts(g):
        c = collections.Counter()
        for ks_ in g["killers"]:
            c.update(ks_)
        return c
    cl, cw = killer_counts(L), killer_counts(W)
    keys = sorted(set(cl) | set(cw), key=lambda k: -(cl[k] + cw[k]))[:12]
    nL, nW = max(1, len(L)), max(1, len(W))
    rows = [[k, cl[k], f"{cl[k] / nL:.2f}", cw[k], f"{cw[k] / nW:.2f}"] for k in keys]
    T["killers"] = {"header": ["killer (Cynthia mon + move)", "KOs in losses", "per loss", "KOs in wins", "per win"],
                    "rows": rows}

    # 4. first faint
    def fstats(g):
        x = g["first_faint_turn"].dropna()
        if not len(x):
            return ["-", "-", "-", "-"]
        return [f"{x.median():.1f}", f"{x.mean():.2f}", f"{x.quantile(.1):.0f}", f"{x.quantile(.9):.0f}"]
    slot_rows = []
    for lab, g in (("wins", W), ("losses", L)):
        c = collections.Counter(zip(g["first_faint_slot"].dropna().astype(int), g["first_faint_species"].dropna()))
        slot_rows.append([lab] + [f"slot {s} {sp}: {n}" for (s, sp), n in sorted(c.items())][:8])
    T["first_faint"] = {"header": ["outcome", "median turn", "mean", "p10", "p90"],
                        "rows": [["wins"] + fstats(W), ["losses"] + fstats(L)],
                        "slots": slot_rows}

    # 5. underperformance per species: damage per turn active (wins vs losses)
    def rate_table(g):
        d = collections.defaultdict(list)
        for mons in g["mons"]:
            for m in mons:
                if m["turns"] > 0:
                    d[m["species"]].append(m["dmg"] / m["turns"])
        return d
    rw, rl = rate_table(W), rate_table(L)
    rows = []
    for sp in sorted(set(rw) | set(rl), key=lambda s: -len(rw.get(s, []))):
        a = rw.get(sp, [])
        b = rl.get(sp, [])
        mw = sum(a) / len(a) if a else float("nan")
        ml = sum(b) / len(b) if b else float("nan")
        ratio = ml / mw if (a and b and mw > 0) else float("nan")
        rows.append([sp, len(a), f"{mw:.1f}", len(b), f"{ml:.1f}", f"{ratio:.2f}" if ratio == ratio else "-"])
    T["underperf_species"] = {"header": ["species", "active-battles (wins)", "dmg/turn wins", "active-battles (losses)",
                                         "dmg/turn losses", "losses/wins"], "rows": rows}
    win_mean = {sp: sum(v) / len(v) for sp, v in rw.items() if len(v) >= 5 and sum(v) > 0}
    worst = collections.Counter()
    for mons in L["mons"]:
        best = None
        for m in mons:
            if m["turns"] > 0 and m["species"] in win_mean:
                r = (m["dmg"] / m["turns"]) / win_mean[m["species"]]
                if best is None or r < best[0]:
                    best = (r, m["species"])
        if best is not None:
            worst[best[1]] += 1
    T["worst_underperformer_in_losses"] = dict(worst.most_common())

    # 6. ties
    def tie_stats(g):
        n = max(1, len(g))
        kinds = collections.Counter(k for ks_ in g["tie_kinds"] for k in ks_)
        return [len(g), f"{(g['ties'] > 0).mean():.3f}", f"{g['ties'].mean():.2f}", dict(kinds)]
    tw, tl = tie_stats(W), tie_stats(L)
    T["ties"] = {"header": ["outcome", "N", "share with >=1 tie", "mean ties per battle", "tie kinds (first 40 per battle)"],
                 "rows": [["wins"] + tw, ["losses"] + tl]}

    # 7. voluntary switches
    pb["vol_bucket"] = pb["vol_phantom"].clip(upper=3).map({0: "0", 1: "1", 2: "2", 3: "3+"})
    rows = []
    for bk in ("0", "1", "2", "3+"):
        g = pb[pb["vol_bucket"] == bk]
        if len(g):
            k = int(g["win"].sum())
            p, lo, hi = wilson(k, len(g))
            rows.append([bk, len(g), pct(p), f"[{100*lo:.1f}, {100*hi:.1f}]"])
    T["phantom_switches"] = {"header": ["phantom switches in battle", "N", "win rate", "95% CI"], "rows": rows,
                             "mean_vol_wins": round(float(W["vol"].mean()), 3) if len(W) else None,
                             "mean_vol_losses": round(float(L["vol"].mean()), 3) if len(L) else None,
                             "mean_phantom_wins": round(float(W["vol_phantom"].mean()), 3) if len(W) else None,
                             "mean_phantom_losses": round(float(L["vol_phantom"].mean()), 3) if len(L) else None}

    # 8. PP / struggle / timeouts
    rows = []
    for lab, g in (("wins", W), ("losses", L)):
        n = max(1, len(g))
        rows.append([lab, len(g), int((g["pp_exhausted"] > 0).sum()), int((g["struggle"] > 0).sum()),
                     int(g["timeout"].sum()), f"{(g['our_faints']).mean():.2f}"])
    T["pp_timeouts"] = {"header": ["outcome", "N", "battles with our PP exhausted", "battles with our Struggle",
                                   "200-turn timeouts", "mean our faints"], "rows": rows}
    T["end_reasons"] = {str(k): int(v) for k, v in pb["end_reason"].value_counts().items()}
    return T, pb


def to_markdown(name: str, T: Dict[str, Any]) -> str:
    out = [f"### Loss taxonomy: {name} (N = {T['N']} battles)", ""]
    out += ["**Win rates (Tier 1, Wilson 95%)**", "", md_table(T["winrate"]["header"], T["winrate"]["rows"]), ""]
    out += ["**Cynthia's lead**", "", md_table(T["lead"]["header"], T["lead"]["rows"]), ""]
    out += ["**Killers (our mons KO'd by Cynthia mon + move)**", "", md_table(T["killers"]["header"], T["killers"]["rows"]), ""]
    out += ["**Our first faint**", "", md_table(T["first_faint"]["header"], T["first_faint"]["rows"]), ""]
    for r in T["first_faint"]["slots"]:
        out.append(f"- first faint by slot, {r[0]}: " + "; ".join(r[1:]))
    out += ["", "**Underperformance (damage dealt per turn active, per species)**", "",
            md_table(T["underperf_species"]["header"], T["underperf_species"]["rows"]), ""]
    wu = T["worst_underperformer_in_losses"]
    out += ["Worst underperformer in each loss (lowest damage/turn vs its win average): "
            + ", ".join(f"{k} {v}" for k, v in wu.items()), ""]
    out += ["**Pilot tie events**", "", md_table(T["ties"]["header"], T["ties"]["rows"]), ""]
    out += ["**Voluntary (phantom-KO) switches**", "", md_table(T["phantom_switches"]["header"],
                                                              T["phantom_switches"]["rows"]), ""]
    pss = T["phantom_switches"]
    out += [f"Mean voluntary switches per battle: wins {pss['mean_vol_wins']}, losses {pss['mean_vol_losses']}; "
            f"phantom: wins {pss['mean_phantom_wins']}, losses {pss['mean_phantom_losses']}.", ""]
    out += ["**PP, Struggle, timeouts**", "", md_table(T["pp_timeouts"]["header"], T["pp_timeouts"]["rows"]), ""]
    out += [f"End reasons: {T['end_reasons']}", ""]
    return "\n".join(out)


def plots(name: str, T: Dict[str, Any], pb) -> List[str]:
    plt = mpl()
    made = []
    # lead win rates
    rows = [r for r in T["lead"]["rows"] if r[0] == "public"]
    if rows:
        fig, ax = plt.subplots(figsize=(7, 3.6))
        labs = [r[1] for r in rows]
        vals = [float(str(r[5]).rstrip("%")) for r in rows]
        ax.bar(labs, vals, color="#4C6A92")
        ax.set_ylabel("win rate, public (%)")
        ax.set_title(f"{name}: win rate by Cynthia lead (public)")
        ax.set_ylim(0, 100)
        plt.setp(ax.get_xticklabels(), rotation=30, ha="right")
        fig.tight_layout()
        p = plot_name(name, "lead"); fig.savefig(p, dpi=110); plt.close(fig); made.append(str(p))
    # first faint
    fig, ax = plt.subplots(figsize=(7, 3.6))
    bins = range(0, int(max(pb["turns"].max(), 10)) + 2)
    w = pb[pb["win"] == 1]["first_faint_turn"].dropna()
    l = pb[pb["win"] == 0]["first_faint_turn"].dropna()
    ax.hist(w, bins=bins, alpha=0.6, density=True, label=f"wins (n={len(w)})", color="#2E7D5B")
    ax.hist(l, bins=bins, alpha=0.6, density=True, label=f"losses (n={len(l)})", color="#B4483C")
    ax.set_xlabel("turn of our first faint"); ax.set_ylabel("density"); ax.legend()
    ax.set_title(f"{name}: our first faint")
    fig.tight_layout()
    p = plot_name(name, "first_faint"); fig.savefig(p, dpi=110); plt.close(fig); made.append(str(p))
    # killers in losses
    kr = T["killers"]["rows"][:8]
    if kr:
        fig, ax = plt.subplots(figsize=(7.5, 4))
        labs = [r[0] for r in kr][::-1]
        ax.barh(labs, [float(r[2]) for r in kr][::-1], color="#B4483C", label="per loss")
        ax.barh(labs, [float(r[4]) for r in kr][::-1], color="#2E7D5B", alpha=0.45, label="per win")
        ax.set_xlabel("KOs per battle"); ax.legend(loc="lower right")
        ax.set_title(f"{name}: killers of our mons")
        fig.tight_layout()
        p = plot_name(name, "killers"); fig.savefig(p, dpi=110); plt.close(fig); made.append(str(p))
    return made


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--team", required=True)
    ap.add_argument("--name", default=None)
    ap.add_argument("--variants", default="tier1")
    ap.add_argument("--seeds", default="100000:101000")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--no-run", action="store_true", help="read existing telemetry only")
    a = ap.parse_args()
    from tools.common import canonical_team
    name = a.name or Path(a.team).stem
    variants = list(TIER1) if a.variants == "tier1" else a.variants.split(",")
    team = canonical_team(a.team)
    lo, hi = (int(x) for x in a.seeds.split(":"))
    if not a.no_run:
        st = telem.ensure(team, name, variants, range(lo, hi), a.workers)
        print("[losses] ensure:", json.dumps(st, default=str)[:400], flush=True)
    df = telem.load(name, team, variants, range(lo, hi))
    T, pb = analyze(df, variants)
    od = out_dir(name)
    write_json(od / "losses.json", {k: v for k, v in T.items()})
    md = to_markdown(name, T)
    (od / "losses.md").write_text(md, encoding="utf-8")
    made = plots(name, T, pb)
    print(md)
    print("plots:", made)


if __name__ == "__main__":
    main()
