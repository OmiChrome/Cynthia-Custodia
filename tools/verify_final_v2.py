#!/usr/bin/env python3
"""Phase 4 Stage F: fresh independent verifier (session 3). NEW holdout 20,000,000+ on the ORIGINAL vendor/sim.

Every battle runs on GitHub Actions shards (engine "vendor": engine.runner.run_battle for official names,
tools/custom_variant.run_battle_cfg for file configs; never policy=, never fastsim). Nothing is run locally.

Seeds (identical for every team = CRN):
  Tier 1 (public, aggressive, patient): 20,000,000 .. 20,049,999 (50,000 per variant)
  T2, T3core, stretch, adv:             20,000,000 .. 20,001,999 (2,000 per config)

Buckets come from search/objectives.py (pool_variants(); T2 / T3core / stretch / adv exactly as defined there).
R = 0.60 L + 0.25 T2 + 0.15 T3core.

Subcommands
  plan                    print the two Actions specs (names, number of labels, N, seeds, battle counts)
  run --part {t1,rest}   dispatch one part through tools/actions_prefetch.prefetch (20 shards, engine vendor).
                          Resumable: skipped when the store already holds every (team, label, seed) of the part.
                          No fallback: if the Actions run fails, the command fails and the job must be re-queued.
  stats [--json]          read the store (read-only), per-team tables, Wilson CIs, paired comparisons.
                          Writes checkpoints/S3_verify/stats.json.
  select                  fixed selection rule -> submission/team.json (best L), team_allrounder.json (best R),
                          team_no_slaking.json (best of the no_slaking group). Writes checkpoints/S3_verify/select.json.
  validate                official validator (vendor/sim engine/validator.py) on the 7 candidates and on the 3 written
                          submission files; also checks slot order and move order against the candidate.

Selection rule (fixed before looking; applied by `select`):
  1. Eligible = passes the Tier-1 gate (each of public, aggressive, patient >= 75%) and complete data.
  2. Leader = highest metric (L for best L, R for best R) among eligible candidates of the group.
  3. Tied = every eligible team whose metric gap to the leader is <= 1 paired SE of that gap (paired SE from the
     per-seed differences on shared seeds; L averages the three Tier-1 variants per seed; R combines the L, T2 and
     T3core paired SEs as independent components).
  4. Winner = the tied team with the LOWER average turns in wins (mean over the 3 Tier-1 variants); ties in turns go
     to the higher metric, then to the team hash.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import sqlite3
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
CAND = REPO / "checkpoints" / "S3_final" / "verifier_candidates.json"
OUTDIR = REPO / "checkpoints" / "S3_verify"
SUBMISSION = REPO / "submission"
H0 = 20_000_000
N_T1 = 50_000
N_OTHER = 2_000
GATE = 0.75
SHARDS = 20
FILES = {"best_L": "team.json", "best_R": "team_allrounder.json", "no_slaking": "team_no_slaking.json"}
REFERENCE = "0dc6e70ef1bf0935"

for _p in (str(REPO), str(REPO / "tools")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from tools.common import canonical_team, team_hash  # noqa: E402


# ------------------------------------------------------------------ inputs
def _objectives():
    spec = importlib.util.spec_from_file_location("objectives", REPO / "search" / "objectives.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def configs():
    """-> dict bucket -> list of {bucket, label (job-spec label), key (stored variant), name}."""
    obj = _objectives()
    pv = obj.pool_variants()
    out = {"t1": [], "t2": [], "t3core": [], "stretch": [], "adv": []}
    for v in obj.T1:
        out["t1"].append({"bucket": "t1", "label": v, "key": v, "name": v})
    for v in obj.T2:
        out["t2"].append({"bucket": "t2", "label": v, "key": v, "name": v})
    for b in ("t3core", "stretch", "adv"):
        for name, label in pv[b]:
            path = label[len("file:"):]
            assert Path(path).stem == name and (REPO / path).is_file(), (name, path)
            out[b].append({"bucket": b, "label": label, "key": "file:" + name, "name": name})
    expect = {"t1": 3, "t2": 5, "t3core": 27, "stretch": 3, "adv": 6}
    got = {k: len(v) for k, v in out.items()}
    assert got == expect, f"bucket sizes {got} != {expect} (objectives.py / pool changed?)"
    return out


def part_configs(part):
    c = configs()
    if part == "t1":
        return c["t1"], N_T1, "official_S3_verify_t1"
    if part == "rest":
        return c["t2"] + c["t3core"] + c["stretch"] + c["adv"], N_OTHER, "official_S3_verify_rest"
    raise SystemExit(f"unknown part {part}")


def load_teams():
    cand = json.loads(CAND.read_text())
    teams = {}
    for th, team in cand["teams"].items():
        canon = canonical_team(team)
        assert team_hash(canon) == th, f"hash mismatch {th}"
        teams[th] = canon
    order = list(dict.fromkeys(cand["groups"]["top5_L"] + cand["groups"]["top3_R"]
                               + cand["groups"]["no_slaking"] + cand["groups"]["reference_old_best"]))
    assert sorted(order) == sorted(teams), "groups and teams disagree"
    return cand, teams, order


# ------------------------------------------------------------------ store (read-only)
def _index_path():
    import resultsdb
    return resultsdb.INDEX_PATH


def load_arrays(th_list, cfgs, n, lo=H0):
    """-> {(team, key): {"win": int8[n] (-1 = missing), "turns": int32[n], "engines", "runs", "missing"}}."""
    con = sqlite3.connect(str(_index_path()), timeout=120)
    out = {}
    try:
        for th in th_list:
            for c in cfgs:
                win = np.full(n, -1, dtype=np.int8)
                turns = np.zeros(n, dtype=np.int32)
                engines, runs = set(), set()
                q = ("SELECT seed, win, turns, engine, run FROM battles WHERE run_class='official' "
                     "AND team_hash=? AND variant=? AND seed>=? AND seed<?")
                for seed, w, t, eng, run in con.execute(q, (th, c["key"], lo, lo + n)):
                    i = int(seed) - lo
                    win[i] = int(w)
                    turns[i] = int(t)
                    engines.add(eng)
                    runs.add(run)
                out[(th, c["key"])] = {"win": win, "turns": turns, "engines": sorted(engines),
                                       "runs": sorted(runs), "missing": int((win < 0).sum()), "n": n}
    finally:
        con.close()
    return out


def coverage_complete(th_list, cfgs, n, lo=H0):
    A = load_arrays(th_list, cfgs, n, lo)
    return all(a["missing"] == 0 for a in A.values())


# ------------------------------------------------------------------ statistics
def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def cfg_stats(a):
    w, t = a["win"], a["turns"]
    m = w >= 0
    k, nn = int(w[m].sum()), int(m.sum())
    p, lo, hi = wilson(k, nn)
    tw = t[(w == 1)]
    return {"k": k, "n": nn, "p": p, "lo": lo, "hi": hi,
            "turns_win": float(tw.mean()) if tw.size else None, "engines": a["engines"], "runs": a["runs"],
            "missing": a["missing"], "seeds_ok": nn == a["n"] and a["missing"] == 0}


def bucket_vec(A, th, keys):
    """Per-seed average of the win indicator over the configs of one bucket (length = N of the bucket)."""
    arrs = [A[(th, k)]["win"] for k in keys]
    if any((x < 0).any() for x in arrs):
        raise ValueError(f"incomplete data for {th} {keys}")
    return np.mean(np.stack(arrs).astype(float), axis=0)


def _mean_se(vec):
    return float(vec.mean()), float(vec.std(ddof=1) / math.sqrt(vec.size))


def paired_bucket(A, th_a, th_b, keys):
    """Paired difference (a - b) of a bucket mean on the shared seeds: (mean, SE from per-seed differences)."""
    return _mean_se(bucket_vec(A, th_a, keys) - bucket_vec(A, th_b, keys))


def team_summary(th, A, C):
    keys = {b: [c["key"] for c in C[b]] for b in C}
    V = {}
    for b in C:
        for c in C[b]:
            V[c["key"]] = {"bucket": b, **cfg_stats(A[(th, c["key"])])}
    T1 = keys["t1"]
    L, seL = _mean_se(bucket_vec(A, th, T1))
    T2, seT2 = _mean_se(bucket_vec(A, th, keys["t2"]))
    T3, seT3 = _mean_se(bucket_vec(A, th, keys["t3core"]))
    ST, _ = _mean_se(bucket_vec(A, th, keys["stretch"]))
    AD, _ = _mean_se(bucket_vec(A, th, keys["adv"]))
    R = 0.60 * L + 0.25 * T2 + 0.15 * T3
    seR = math.sqrt((0.60 * seL) ** 2 + (0.25 * seT2) ** 2 + (0.15 * seT3) ** 2)
    turns = [V[k]["turns_win"] for k in T1]
    return {
        "team_hash": th, "variants": V,
        "L": L, "L_se": seL, "T2": T2, "T2_se": seT2, "T3core": T3, "T3core_se": seT3,
        "stretch": ST, "adv": AD, "R": R, "R_se": seR,
        "policy": V["policy"]["p"],
        "gate": all(V[k]["p"] >= GATE for k in T1),
        "complete": all(V[k]["seeds_ok"] for k in V),
        "turns_T1": float(np.mean(turns)) if all(t is not None for t in turns) else None,
        "n_t3core": len(keys["t3core"]), "n_stretch": len(keys["stretch"]), "n_adv": len(keys["adv"]),
    }


def paired_metric(A, C, a, b, metric):
    """(diff, se) of metric(a) - metric(b) on shared seeds."""
    keys = {bk: [c["key"] for c in C[bk]] for bk in C}
    dL, seL = paired_bucket(A, a, b, keys["t1"])
    if metric == "L":
        return dL, seL
    dT2, seT2 = paired_bucket(A, a, b, keys["t2"])
    dT3, seT3 = paired_bucket(A, a, b, keys["t3core"])
    d = 0.60 * dL + 0.25 * dT2 + 0.15 * dT3
    return d, math.sqrt((0.60 * seL) ** 2 + (0.25 * seT2) ** 2 + (0.15 * seT3) ** 2)


def per_variant_paired(A, C, a, b):
    out = {}
    for c in C["t1"]:
        k = c["key"]
        d = A[(a, k)]["win"].astype(float) - A[(b, k)]["win"].astype(float)
        out[k] = (float(d.mean()), float(d.std(ddof=1) / math.sqrt(d.size)))
    return out


# ------------------------------------------------------------------ selection
def select_pick(pool, S, A, C, metric):
    val = lambda th: S[th][metric]  # noqa: E731
    lead = max(pool, key=val)
    rows = []
    for t in pool:
        if t == lead:
            d, se = 0.0, 0.0
        else:
            d, se = paired_metric(A, C, lead, t, metric)
        rows.append({"team": t, metric: val(t), "gap_to_lead": val(lead) - val(t), "paired_diff": d,
                     "paired_se": se, "tied": (val(lead) - val(t)) <= se + 1e-15,
                     "turns_T1": S[t]["turns_T1"]})
    tied = [r for r in rows if r["tied"]]
    win = min(tied, key=lambda r: (r["turns_T1"], -r[metric], r["team"]))
    return {"metric": metric, "pool": pool, "leader": lead, "leader_value": val(lead), "rows": rows,
            "winner": win["team"], "winner_value": win[metric], "winner_turns": win["turns_T1"],
            "tied": [r["team"] for r in tied]}


def _eligible(group, S):
    return [t for t in group if S[t]["gate"] and S[t]["complete"]]


# ------------------------------------------------------------------ subcommands
def cmd_plan(a):
    cand, teams, order = load_teams()
    c = configs()
    n_lab_t1, n_lab_rest = len(c["t1"]), len(c["t2"]) + len(c["t3core"]) + len(c["stretch"]) + len(c["adv"])
    print(f"teams: {len(order)} ({', '.join(order)})")
    print(f"part t1:   name official_S3_verify_t1   labels {n_lab_t1} (public, aggressive, patient)  "
          f"seeds {H0}..{H0 + N_T1 - 1} (N={N_T1})  battles={len(order) * n_lab_t1 * N_T1:,}  shards={SHARDS}")
    print(f"part rest: name official_S3_verify_rest labels {n_lab_rest} (T2 5, T3core 27, stretch 3, adv 6)  "
          f"seeds {H0}..{H0 + N_OTHER - 1} (N={N_OTHER})  battles={len(order) * n_lab_rest * N_OTHER:,}  shards={SHARDS}")
    print(f"total battles: {len(order) * (n_lab_t1 * N_T1 + n_lab_rest * N_OTHER):,}  (vendor/sim, Actions)")
    return 0


def cmd_run(a):
    from actions_prefetch import prefetch
    cand, teams, order = load_teams()
    cfgs, n, name = part_configs(a.part)
    if coverage_complete(order, cfgs, n):
        print(f"[run] {name}: store already holds every (team, label, seed) of the part; nothing to dispatch")
        return 0
    labels = [c["label"] for c in cfgs]
    print(f"[run] {name}: dispatching {len(order)} teams x {len(labels)} labels x {n} seeds (engine vendor, "
          f"{SHARDS} shards)", flush=True)
    run_id = prefetch(name, [teams[t] for t in order], labels, H0, n, shards=SHARDS, engine="vendor")
    print(f"[run] {name}: collected Actions run {run_id}", flush=True)
    if not coverage_complete(order, cfgs, n):
        print(f"[run] {name}: store still incomplete after collect (run {run_id}); re-dispatch", flush=True)
        return 2
    return 0


def _all_arrays():
    cand, teams, order = load_teams()
    C = configs()
    A = {}
    A.update(load_arrays(order, C["t1"], N_T1))
    A.update(load_arrays(order, C["t2"] + C["t3core"] + C["stretch"] + C["adv"], N_OTHER))
    return cand, order, C, A


def _md_tables(S, order, A, C, cand):
    def pc(x):
        return "n/a" if x is None else f"{100 * x:.2f}"
    L = ["### Headline per team (L = mean of Tier 1; CIs from per-seed SE)", "",
         "| Team | L [95% CI] | public | aggressive | patient | gate | T2 | policy (Giratina) | T3core (n) | stretch (n) | adv (n) | R | turns in wins (T1 mean) | complete |",
         "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for th in order:
        s = S[th]
        V = s["variants"]
        grp = [g for g, ts in cand["groups"].items() if th in ts]
        L.append(f"| `{th}` ({', '.join(grp)}) | **{pc(s['L'])}** [{pc(s['L'] - 1.96 * s['L_se'])}, {pc(s['L'] + 1.96 * s['L_se'])}] "
                 f"| {pc(V['public']['p'])} | {pc(V['aggressive']['p'])} | {pc(V['patient']['p'])} "
                 f"| {'PASS' if s['gate'] else 'FAIL'} | {pc(s['T2'])} | {pc(s['policy'])} "
                 f"| {pc(s['T3core'])} ({s['n_t3core']}) | {pc(s['stretch'])} ({s['n_stretch']}) "
                 f"| {pc(s['adv'])} ({s['n_adv']}) | {pc(s['R'])} | {s['turns_T1']:.2f} | {'yes' if s['complete'] else 'NO'} |")
    L += ["", "### Per variant (N, Wilson 95% CI, mean turns in wins, engine, run)", "",
          "| Team | Bucket | Config | wins/N | win % [Wilson 95%] | turns in wins | engine | run(s) |",
          "|---|---|---|---|---|---|---|---|"]
    for th in order:
        for key, v in S[th]["variants"].items():
            tw = "-" if v["turns_win"] is None else f"{v['turns_win']:.2f}"
            L.append(f"| `{th}` | {v['bucket']} | {key} | {v['k']}/{v['n']} | {pc(v['p'])} "
                     f"[{pc(v['lo'])}, {pc(v['hi'])}] | {tw} | {','.join(v['engines'])} | {','.join(v['runs'])} |")
    return "\n".join(L)


def cmd_stats(a):
    cand, order, C, A = _all_arrays()
    S = {th: team_summary(th, A, C) for th in order}
    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / "stats.json").write_text(json.dumps(S, indent=1, default=str))
    if a.json:
        print(json.dumps(S, indent=1, default=str))
        return 0
    print(_md_tables(S, order, A, C, cand))
    ref = REFERENCE
    best = max(cand["groups"]["top5_L"], key=lambda t: S[t]["L"])
    d, se = paired_metric(A, C, best, ref, "L")
    print(f"\nTop-L {best} minus reference {ref}: paired L diff {100 * d:+.3f} pp, paired SE {100 * se:.3f}, "
          f"z={d / se:+.2f}")
    return 0


def cmd_select(a):
    cand, teams, order = load_teams()
    C = configs()
    A = {}
    A.update(load_arrays(order, C["t1"], N_T1))
    A.update(load_arrays(order, C["t2"] + C["t3core"] + C["stretch"] + C["adv"], N_OTHER))
    S = {th: team_summary(th, A, C) for th in order}
    g = cand["groups"]
    picks = {}
    picks["best_L"] = select_pick(_eligible(g["top5_L"], S), S, A, C, "L")
    picks["best_R"] = select_pick(_eligible(g["top3_R"], S), S, A, C, "R")
    ns_pool = _eligible(g["no_slaking"], S)
    picks["no_slaking"] = select_pick(ns_pool, S, A, C, "L") if ns_pool else None
    if picks["no_slaking"] is None:
        print("[select] no_slaking: NO eligible team (group fails the Tier-1 gate); team_no_slaking.json not written")
    for k, p in picks.items():
        if p is None:
            continue
        print(f"[select] {k}: leader {p['leader']} ({p['metric']} {100 * p['leader_value']:.3f}); "
              f"tied {p['tied']}; winner {p['winner']} ({p['metric']} {100 * p['winner_value']:.3f}, "
              f"turns in wins {p['winner_turns']:.3f})")
        for r in p["rows"]:
            print(f"    {r['team']} {p['metric']}={100 * r[p['metric']]:.3f} gap={100 * r['gap_to_lead']:+.3f} pp "
                  f"paired SE={100 * r['paired_se']:.3f} tied={r['tied']} turns={r['turns_T1']:.3f}")
    ref = REFERENCE
    best = picks["best_L"]["winner"]
    Ld, Lse = paired_metric(A, C, best, ref, "L")
    ref_cmp = {"best_L": best, "reference": ref, "L_diff": Ld, "L_se": Lse,
               "per_variant": per_variant_paired(A, C, best, ref)}
    for k, (d, se) in ref_cmp["per_variant"].items():
        z = f"{d / se:+.2f}" if se > 0 else "n/a (no discordant seeds)"
        print(f"[select] best L {best} vs reference {ref}: {k} diff {100 * d:+.3f} pp SE {100 * se:.3f} z={z}")
    print(f"[select] best L vs reference: L diff {100 * ref_cmp['L_diff']:+.3f} pp SE {100 * ref_cmp['L_se']:.3f} "
          f"z={ref_cmp['L_diff'] / ref_cmp['L_se']:+.2f}")
    SUBMISSION.mkdir(exist_ok=True)
    names = {"best_L": "Cynthia S3 verified (best L)", "best_R": "Cynthia S3 verified (best R)",
             "no_slaking": "Cynthia S3 verified (best without Slaking)"}
    for k, fname in FILES.items():
        if picks[k] is None:
            continue
        th = picks[k]["winner"]
        obj = {"team_name": names[k], "pokemon": [{"species": p["species"], "moves": list(p["moves"])}
                                                 for p in teams[th]]}
        (SUBMISSION / fname).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
        print(f"[select] wrote submission/{fname} from {th} ({k})")
    same = picks["best_R"]["winner"] == picks["best_L"]["winner"]
    print(f"[select] best R == best L: {same} (team_allrounder.json written regardless)")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    (OUTDIR / "select.json").write_text(json.dumps({"picks": picks, "reference": ref_cmp}, indent=1, default=str))
    return 0


def cmd_validate(a):
    os.chdir(VENDOR)
    if str(VENDOR) in sys.path:
        sys.path.remove(str(VENDOR))
    sys.path.insert(0, str(VENDOR))
    import engine.runner as er
    assert str(VENDOR) in er.__file__, er.__file__
    from engine.runner import parse_team, _get_data
    from engine.validator import validate_team, calculate_team_cost
    data = _get_data()
    cand, teams, order = load_teams()
    items = [(f"candidate {th}", {"pokemon": teams[th]}, teams[th]) for th in order]
    for fname in FILES.values():
        p = SUBMISSION / fname
        if p.exists():
            obj = json.loads(p.read_text())
            items.append((f"submission/{fname}", obj, canonical_team(obj)))
    bad = 0
    for name, obj, canon in items:
        team = parse_team(obj)
        ok, errs = validate_team(team, data=data)
        cost = calculate_team_cost(team, data=data)
        bad += 0 if ok else 1
        same_order = ""
        if name.startswith("submission/"):
            # team_hash is order-sensitive (slot and move order): a match means the file is a candidate, unchanged
            th = team_hash(canon)
            same_order = f" matches candidate hash {th}: {th in teams}"
        print(f"[validate] {name}: {'LEGAL' if ok else 'ILLEGAL'} cost={cost}/40 errors={errs}{same_order}", flush=True)
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan").set_defaults(fn=cmd_plan)
    r = sub.add_parser("run")
    r.add_argument("--part", required=True, choices=["t1", "rest"])
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("stats")
    s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_stats)
    sub.add_parser("select").set_defaults(fn=cmd_select)
    sub.add_parser("validate").set_defaults(fn=cmd_validate)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
