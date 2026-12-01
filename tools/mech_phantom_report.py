#!/usr/bin/env python3
"""Summarize results/S2_mech_phantom.jsonl (voluntary pilot switches) into outcome rates by feature."""
import sys
from pathlib import Path
import pandas as pd

REPO = Path(__file__).resolve().parent.parent
df = pd.read_json(REPO / "results" / "S2_mech_phantom.jsonl", lines=True)
df["got_ko"] = df.outcome.isin(["KO_SURVIVE", "KO_FAINT", "KO_SURVIVE_END"])
df["free_ko"] = df.outcome.eq("FREE_KO")
print(f"voluntary switches N={len(df)}  battles-with-switch={df.groupby(['team','variant','seed']).ngroups}")
print(df.outcome.value_counts().to_string(), "\n")
print("overall: P(got KO)=%.3f  P(free KO)=%.3f" % (df.got_ko.mean(), df.free_ko.mean()))
print(df.groupby("variant").agg(n=("outcome", "size"), got_ko=("got_ko", "mean"), free_ko=("free_ko", "mean")).round(3).to_string(), "\n")
feats = {
    "threat_active": [0, 0.8, 1.2, 1.6, 99],
    "cand_threat": [0, 0.2, 0.3, 0.4, 99],
    "cand_offense": [0, 0.5, 0.8, 1.0, 99],
    "offense_active": [0, 0.2, 0.4, 99],
}
for f, bins in feats.items():
    cut = pd.cut(df[f], bins=bins, right=False)
    g = df.groupby(cut, observed=True).agg(n=("outcome", "size"), got_ko=("got_ko", "mean"), free_ko=("free_ko", "mean"))
    print(f"-- {f}\n" + g.round(3).to_string(), "\n")
for f in ["cand_faster", "active_faster", "cand_closer", "opp_known_n"]:
    g = df.groupby(f).agg(n=("outcome", "size"), got_ko=("got_ko", "mean"), free_ko=("free_ko", "mean"))
    print(f"-- {f}\n" + g.round(3).to_string(), "\n")
print("-- by target species (N>=30)")
g = df.groupby("to").agg(n=("outcome", "size"), got_ko=("got_ko", "mean"), free_ko=("free_ko", "mean"))
print(g[g.n >= 30].sort_values("got_ko", ascending=False).round(3).to_string())
