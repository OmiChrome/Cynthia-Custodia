#!/usr/bin/env python3
"""Per-forced-lead analysis (Phase 4, Stage E): one team, six forced Cynthia leads, search seeds.

For each forced lead label `public_lead:<mon>` (tools/variants_ext.py; public AI, <mon> moved to the front
of public's per-seed order):
  * win rate (Wilson 95%) and losses;
  * killers (Cynthia mon + move) per loss and per win for the top killers;
  * our first faint: turn (median, mean) and which of our mons fainted first in losses;
  * which of our mons fainted in losses (share of losses in which each mon fainted);
  * pilot ties per battle (losses vs wins); voluntary and phantom switches per battle;
  * PP exhaustion, Struggle and 200-turn timeouts (counts);
  * crit+miss luck ceiling (roll random): wins lost, losses gained, ceiling with Wilson CI, and the
    luck share of losses (flipped / losses) vs structural losses.
Overall: uniform average of the six lead win rates (the public estimate), and pooled counts.

Steps (heavy ones go through the queue):
  python tools/analysis/per_lead.py run --team X.json --name NAME [--seeds 100000:102000] [--workers 4]
  python tools/analysis/per_lead.py compare --a NAME1 --b NAME2
Outputs: checkpoints/analysis/NAME/per_lead.{json,md}; notebooks/plots/analysis_NAME_per_lead.png.
Battles: results/runs/S2_analysis_NAME (summaries: telemetry/summary/S2_analysis_NAME); CF replays: checkpoints/analysis/NAME/cf.jsonl.
"""
from __future__ import annotations

import argparse
import collections
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Sequence

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from tools.analysis import counterfactual as CF  # noqa: E402
from tools.analysis import losses as LO  # noqa: E402
from tools.analysis import telem  # noqa: E402
from tools.analysis.common import (ANALYSIS_DIR, md_table, mean_of_rates_ci, mpl, out_dir, plot_name,  # noqa: E402
                                   wilson, write_json)

LEADS = ("spiritomb", "roserade", "gastrodon", "lucario", "milotic", "garchomp")
LABELS = tuple(f"public_lead:{m}" for m in LEADS)


def _pct(x: float) -> str:
    return "nan" if x != x else f"{100 * x:.1f}%"


def lead_block(df_lab, cf_lab, lab: str) -> Dict[str, Any]:
    """df_lab: summary rows of one forced lead; cf_lab: cf rows of the same lead (keyed by seed)."""
    import pandas as pd
    T, pb = LO.analyze(df_lab, [lab])
    n = int(len(pb))
    W = pb[pb["win"] == 1]
    L = pb[pb["win"] == 0]
    k = int(len(W))
    p, lo, hi = wilson(k, n)
    killers_l = collections.Counter(x for ks in L["killers"] for x in ks)
    killers_w = collections.Counter(x for ks in W["killers"] for x in ks)
    top = [{"killer": kk, "per_loss": round(v / max(1, len(L)), 3), "per_win": round(killers_w[kk] / max(1, len(W)), 3)}
           for kk, v in killers_l.most_common(6)]
    # which of our mons fainted (losses): share of losses in which each species fainted
    faint_share = collections.Counter()
    for mons in df_lab[df_lab["win"] == 0]["mons_a"]:
        for m in mons:
            if m.get("faint_turn") is not None:
                faint_share[m["species"]] += 1
    faint_share = {sp: round(v / max(1, len(L)), 3) for sp, v in faint_share.most_common()}
    ff = L["first_faint_turn"].dropna()
    first_sp = L["first_faint_species"].value_counts().to_dict() if len(L) else {}
    # luck: crit+miss removed (roll random)
    m = pb[["variant", "seed", "win"]].merge(cf_lab[["variant", "seed", "cf_cm"]], on=["variant", "seed"], how="inner")
    flip_l = int(((m["win"] == 0) & (m["cf_cm"] == 1)).sum())
    lost_w = int(((m["win"] == 1) & (m["cf_cm"] == 0)).sum())
    struct_l = int(((m["win"] == 0) & (m["cf_cm"] == 0)).sum())
    cm_wins = int(m["cf_cm"].sum())
    ceil_k = k + flip_l
    pc = wilson(ceil_k, n)
    pcm = wilson(cm_wins, n)
    return {
        "label": lab, "N": n, "wins": k, "win_rate": p, "ci": [lo, hi], "losses": int(len(L)),
        "top_killers": top,
        "first_faint_turn_losses": {"median": float(ff.median()) if len(ff) else None,
                                    "mean": round(float(ff.mean()), 2) if len(ff) else None},
        "first_faint_species_losses": first_sp,
        "mon_fainted_share_in_losses": faint_share,
        "ties_per_battle": {"wins": round(float(W["ties"].mean()), 3) if len(W) else None,
                            "losses": round(float(L["ties"].mean()), 3) if len(L) else None},
        "voluntary_switches_per_battle": {"wins": round(float(W["vol"].mean()), 3) if len(W) else None,
                                          "losses": round(float(L["vol"].mean()), 3) if len(L) else None},
        "phantom_switches_per_battle": {"wins": round(float(W["vol_phantom"].mean()), 3) if len(W) else None,
                                        "losses": round(float(L["vol_phantom"].mean()), 3) if len(L) else None},
        "pp_exhausted_battles": int((pb["pp_exhausted"] > 0).sum()),
        "struggle_battles": int((pb["struggle"] > 0).sum()),
        "timeouts": int(pb["timeout"].sum()),
        "luck": {"cm_wins": cm_wins, "cm_win_rate": pcm[0], "wins_lost": lost_w, "losses_gained": flip_l,
                 "ceiling": pc[0], "ceiling_ci": [pc[1], pc[2]],
                 "luck_losses": flip_l, "structural_losses": struct_l,
                 "luck_share_of_losses": (flip_l / len(L)) if len(L) else None},
    }


def build(name: str, team: Any, seeds: Sequence[int]) -> Dict[str, Any]:
    df = telem.load(name, team, LABELS, seeds)
    import pandas as pd
    path = ANALYSIS_DIR / name / "cf.jsonl"
    cfdf = pd.DataFrame([json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()])
    cfdf = cfdf[cfdf["variant"].isin(LABELS)]
    per = {}
    for lab in LABELS:
        dl = df[df["variant"] == lab]
        cl = cfdf[cfdf["variant"] == lab]
        per[lab] = lead_block(dl, cl, lab)
    rates = [per[l]["wins"] for l in LABELS]
    ns = [per[l]["N"] for l in LABELS]
    m, lo, hi = mean_of_rates_ci(rates, ns)
    tot_l = sum(per[l]["losses"] for l in LABELS)
    flips = sum(per[l]["luck"]["luck_losses"] for l in LABELS)
    struct = sum(per[l]["luck"]["structural_losses"] for l in LABELS)
    cm_k = sum(per[l]["luck"]["cm_wins"] for l in LABELS)
    # overall ceiling: uniform mean over leads (matches the public definition)
    ceil_rates = [(per[l]["wins"] + per[l]["luck"]["luck_losses"]) / per[l]["N"] for l in LABELS]
    overall = {"uniform_public_win_rate": m, "ci": [lo, hi],
               "uniform_ceiling": sum(ceil_rates) / len(ceil_rates),
               "pooled_losses": tot_l, "pooled_luck_losses": flips, "pooled_structural_losses": struct,
               "pooled_luck_share_of_losses": (flips / tot_l) if tot_l else None,
               "pooled_cm_win_rate": cm_k / sum(ns)}
    return {"name": name, "seeds": [min(seeds), max(seeds)], "per_lead": per, "overall": overall}


def to_md(name: str, R: Dict[str, Any]) -> str:
    out = [f"### Per-forced-lead analysis: {name} (seeds {R['seeds'][0]}-{R['seeds'][1]}, N=2,000 per lead)", ""]
    rows = []
    for lab in LABELS:
        b = R["per_lead"][lab]
        rows.append([b["label"].split(":")[1], b["N"], _pct(b["win_rate"]), f"[{100*b['ci'][0]:.1f}, {100*b['ci'][1]:.1f}]",
                     b["losses"], _pct(b["luck"]["cm_win_rate"]), _pct(b["luck"]["ceiling"]),
                     f"[{100*b['luck']['ceiling_ci'][0]:.1f}, {100*b['luck']['ceiling_ci'][1]:.1f}]",
                     b["luck"]["luck_losses"], b["luck"]["structural_losses"],
                     _pct(b["luck"]["luck_share_of_losses"]) if b["luck"]["luck_share_of_losses"] is not None else "-"])
    out += ["**Win rate, crit+miss ceiling and luck split per forced lead**", "",
            md_table(["lead", "N", "win rate", "CI", "losses", "crit+miss removed", "ceiling", "ceiling CI",
                      "luck losses", "structural losses", "luck share"], rows), ""]
    o = R["overall"]
    out += [f"Uniform mean over the six leads (public estimate): **{100*o['uniform_public_win_rate']:.2f}%** "
            f"[{100*o['ci'][0]:.2f}, {100*o['ci'][1]:.2f}]; uniform ceiling {100*o['uniform_ceiling']:.2f}%; "
            f"pooled luck share of losses {_pct(o['pooled_luck_share_of_losses'])} "
            f"({o['pooled_luck_losses']} of {o['pooled_losses']}).", ""]
    for lab in LABELS:
        b = R["per_lead"][lab]
        out += [f"**{b['label'].split(':')[1]}** (win {_pct(b['win_rate'])}, {b['losses']} losses)", ""]
        out += [f"- Killers per loss: " + "; ".join(f"{t['killer']} {t['per_loss']} (win {t['per_win']})" for t in b["top_killers"][:5])]
        out += [f"- First faint in losses: median turn {b['first_faint_turn_losses']['median']}, mean {b['first_faint_turn_losses']['mean']}; "
                f"who fainted first: {b['first_faint_species_losses']}"]
        out += [f"- Our mons that fainted in losses (share of losses): {b['mon_fainted_share_in_losses']}"]
        out += [f"- Ties per battle: wins {b['ties_per_battle']['wins']}, losses {b['ties_per_battle']['losses']}; "
                f"voluntary switches per battle: wins {b['voluntary_switches_per_battle']['wins']}, losses {b['voluntary_switches_per_battle']['losses']}; "
                f"phantom: wins {b['phantom_switches_per_battle']['wins']}, losses {b['phantom_switches_per_battle']['losses']}"]
        out += [f"- PP exhausted battles {b['pp_exhausted_battles']}, Struggle battles {b['struggle_battles']}, 200-turn timeouts {b['timeouts']}", ""]
    return "\n".join(out) + "\n"


def plot(name: str, R: Dict[str, Any]) -> Path:
    plt = mpl()
    fig, ax = plt.subplots(figsize=(8, 3.8))
    labs = [l.split(":")[1] for l in LABELS]
    x = range(len(labs))
    wr = [100 * R["per_lead"][l]["win_rate"] for l in LABELS]
    ce = [100 * R["per_lead"][l]["luck"]["ceiling"] for l in LABELS]
    ax.bar([i - 0.2 for i in x], wr, 0.4, label="real", color="#4C6A92")
    ax.bar([i + 0.2 for i in x], ce, 0.4, label="crit+miss ceiling", color="#2E7D5B")
    ax.set_xticks(list(x)); ax.set_xticklabels(labs)
    ax.set_ylim(0, 100); ax.set_ylabel("win rate (%)")
    ax.set_title(f"{name}: forced-lead win rate and luck ceiling")
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    p = plot_name(name, "per_lead")
    fig.savefig(p, dpi=110)
    plt.close(fig)
    return p


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--team", required=True)
    r.add_argument("--name", required=True)
    r.add_argument("--seeds", default="100000:102000")
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--no-run", action="store_true")
    c = sub.add_parser("compare")
    c.add_argument("--a", required=True)
    c.add_argument("--b", required=True)
    a = ap.parse_args()
    if a.cmd == "run":
        from tools.common import canonical_team
        lo, hi = (int(x) for x in a.seeds.split(":"))
        seeds = list(range(lo, hi))
        team = canonical_team(a.team)
        if not a.no_run:
            st = telem.ensure(team, a.name, LABELS, seeds, a.workers)
            print("[per_lead] ensure:", json.dumps(st, default=str)[:300], flush=True)
            CF.run(a.name, team, LABELS, seeds, a.workers)
        R = build(a.name, team, seeds)
        write_json(out_dir(a.name) / "per_lead.json", R)
        md = to_md(a.name, R)
        (out_dir(a.name) / "per_lead.md").write_text(md, encoding="utf-8")
        print(md)
        print("plot:", plot(a.name, R))
    else:
        A = json.loads((ANALYSIS_DIR / a.a / "per_lead.json").read_text())
        B = json.loads((ANALYSIS_DIR / a.b / "per_lead.json").read_text())
        rows = []
        for lab in LABELS:
            x, y = A["per_lead"][lab], B["per_lead"][lab]
            rows.append([lab.split(":")[1],
                         f"{100*x['win_rate']:.1f} -> {100*y['win_rate']:.1f}",
                         f"{100*x['luck']['luck_share_of_losses']:.1f} -> {100*y['luck']['luck_share_of_losses']:.1f}" if x['losses'] and y['losses'] else "-",
                         f"{100*x['luck']['ceiling']:.1f} -> {100*y['luck']['ceiling']:.1f}"])
        md = (f"### Luck share change: {a.a} -> {a.b}\n\n" +
              md_table(["lead", "win rate % (a -> b)", "luck share of losses % (a -> b)", "ceiling % (a -> b)"], rows) + "\n")
        print(md)


if __name__ == "__main__":
    main()
