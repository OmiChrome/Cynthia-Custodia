#!/usr/bin/env python3
"""Stage 8 verifier (session 2): holdout evaluation on the ORIGINAL vendor/sim.

Never uses fastsim. Official variants go through engine.runner.run_battle(team, seed, variant=name)
(never policy=). Synthetic and adversarial configs (pool/tier3) go through tools/custom_variant.run_battle_cfg,
a verified copy of the same battle loop with CynthiaBot(config_path=...). vendor/sim is not modified.

Holdout seeds: Tier 1 = 10,000,000..10,009,999 (10,000 per variant). T2, T3core, stretch and adv use
10,000,000..10,001,999 (2,000 per config). Every team gets the same seeds (CRN).

Subcommands
  run --team HASH --bucket {t1,t2,t3core,stretch,adv} [--workers 4] [--chunk 200]
        Resumable. Seeds already in results/official_S2_verify_<HASH>_<bucket>.jsonl are skipped.
  selfcheck --workers 1 [--n 10]
        Engine-equality probe: 5 teams x (8 official variants + 3 file configs) x n seeds at seeds
        20,000,000+ (outside the holdout and the search blocks), debug=True, with the full-log hash.
        Writes results/official_S2_verify_enginecheck_<interp>.jsonl. Run it under each interpreter, then:
  compare FILE_A FILE_B
  stats [--json] [--update-final]   per-team tables, Wilson 95% CIs, seed and completeness checks.
        --update-final rewrites the block between the TABLES markers in reports/FINAL.md.
  validate         official validator (vendor data) on the 5 candidates and on submission/*.json
  submit           selection rule -> submission/team.json (+ team_allrounder.json if it differs)
  plan --py PATH   prints the job-queue commands for every (team, bucket)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import platform
import sys
import time
from collections import Counter
from multiprocessing import Pool
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
CAND = REPO / "checkpoints" / "S2_final" / "verifier_candidates.json"
MANIFEST = REPO / "pool" / "manifest.json"
RESULTS = REPO / "results"
SUBMISSION = REPO / "submission"
FINAL = REPO / "reports" / "FINAL.md"
RUN = "official_S2_verify"
H0 = 10_000_000
N_T1 = 10_000
N_OTHER = 2_000
CHECK_SEED0 = 20_000_000
T1 = ("public", "aggressive", "patient")
T2 = ("offensive", "defensive", "speed", "status", "policy")
STRETCH = ("t3_ubers", "t3_ubers_d1", "t3_dpp_ou_bulky")
BUCKETS = ("t1", "t2", "t3core", "stretch", "adv")
CHECK_FILE_CONFIGS = ("t3_cyn_public_a", "t3_mono_dragon", "t3_adv_r1_881")
INTERP = f"{platform.python_implementation()}{sys.version_info.major}.{sys.version_info.minor}"
GATE = 0.75

if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
from tools.common import canonical_team, team_hash  # noqa: E402
from tools import simcount  # noqa: E402

_W: dict = {}


# ------------------------------------------------------------------ worker side (vendor/sim only)
def _winit() -> None:
    os.chdir(VENDOR)  # engine.data.load_all reads cynthia_data relative to the CWD
    for p in (str(VENDOR), str(REPO)):
        if p not in sys.path:
            sys.path.insert(0, p)
    import engine.runner as er  # the original simulator
    assert str(VENDOR) in er.__file__, er.__file__
    er._get_data()
    import tools.custom_variant as cv
    _W["run_battle"] = er.run_battle
    _W["cv"] = cv


def _job(job):
    kind, spec, label, seeds, team, debug = job
    out = []
    for s in seeds:
        if kind == "official":
            r = _W["run_battle"](team, seed=s, variant=spec, debug=debug)  # never policy=
        else:
            r = _W["cv"].run_battle_cfg(team, s, spec, debug=debug)
        if "error" in r:
            raise RuntimeError(f"{label} seed {s}: {r.get('errors')}")
        out.append({"seed": s, "win": int(r["winner"] == "a"), "winner": r["winner"], "turns": r["turns"],
                    "end_reason": r["end_reason"], "fallbacks": len(r.get("policy_fallbacks", [])),
                    "log_hash": _W["cv"].log_hash(r["log"]) if debug else None})
    return label, out


# ------------------------------------------------------------------ inputs
def load_candidates():
    cand = json.loads(CAND.read_text())
    teams = {}
    for th, team in cand["teams"].items():
        assert team_hash(team) == th, f"hash mismatch for {th}"
        teams[th] = canonical_team(team)
    return cand, teams


def bucket_specs(bucket):
    """-> list of (kind, spec, label). Same bucket rules as search/objectives.py pool_variants()."""
    if bucket == "t1":
        return [("official", v, v) for v in T1]
    if bucket == "t2":
        return [("official", v, v) for v in T2]
    man = json.loads(MANIFEST.read_text())
    out = {"t3core": [], "stretch": [], "adv": []}
    for e in man["entries"]:
        if e["tier"] != 3:
            continue
        name = e["name"]
        assert e["result_variant"] == "file:" + Path(e["file"]).stem, name
        b = "stretch" if name in STRETCH else ("adv" if name.startswith("t3_adv") else "t3core")
        out[b].append(("file", str(REPO / e["file"]), e["result_variant"]))
    seen = {x[2] for x in out["adv"]}
    for p in sorted((REPO / "pool" / "tier3").glob("t3_adv_*.json")):
        lab = "file:" + p.stem
        if lab not in seen:
            out["adv"].append(("file", str(p), lab))
            seen.add(lab)
    return out[bucket]


def expected_seeds(bucket):
    return list(range(H0, H0 + (N_T1 if bucket == "t1" else N_OTHER)))


def out_path(th, bucket):
    return RESULTS / f"official_S2_verify_{th}_{bucket}.jsonl"


def load_rows(th, bucket):
    """-> {label: {seed: row}} from the bucket file (empty if missing)."""
    data = {}
    p = out_path(th, bucket)
    if not p.exists():
        return data
    with open(p, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            r = json.loads(line)
            data.setdefault(r["variant"], {})[r["seed"]] = r
    return data


# ------------------------------------------------------------------ run (resumable)
def cmd_run(a):
    _, teams = load_candidates()
    if a.team not in teams:
        raise SystemExit(f"unknown team {a.team}")
    team = teams[a.team]
    done = load_rows(a.team, a.bucket)
    seeds = expected_seeds(a.bucket)
    jobs = []
    for kind, spec, label in bucket_specs(a.bucket):
        have = done.get(label, {})
        todo = [s for s in seeds if s not in have]
        for i in range(0, len(todo), a.chunk):
            jobs.append((kind, spec, label, todo[i:i + a.chunk], team, False))
    n_todo = sum(len(j[3]) for j in jobs)
    print(f"[verify] team={a.team} bucket={a.bucket} interp={INTERP} todo={n_todo} "
          f"jobs={len(jobs)} workers={a.workers}", flush=True)
    if not jobs:
        print("[verify] nothing to run (resume: all rows present)", flush=True)
        return 0
    t0 = time.time()
    done_n = 0
    if a.workers > 1:
        pool = Pool(a.workers, initializer=_winit)
        it = pool.imap(_job, jobs)
    else:
        _winit()
        pool = None
        it = map(_job, jobs)
    out = out_path(a.team, a.bucket)
    with open(out, "a", encoding="utf-8") as f:
        for job, (label, rows) in zip(jobs, it):
            for r in rows:
                rec = {"run": RUN, "hv": 2, "team_hash": a.team, "bucket": a.bucket, "variant": label,
                       "seed": r["seed"], "win": r["win"], "winner": r["winner"], "turns": r["turns"],
                       "end_reason": r["end_reason"], "fallbacks": r["fallbacks"], "engine": "vendor",
                       "interp": INTERP}
                f.write(json.dumps(rec, separators=(",", ":")) + "\n")
            f.flush()
            simcount.add("official", len(rows))
            done_n += len(rows)
            rate = done_n / max(1e-9, time.time() - t0)
            print(f"[verify] {label:24s} +{len(rows)} done {done_n}/{n_todo} {rate:.1f} battles/s", flush=True)
    if pool is not None:
        pool.close()
        pool.join()
    print(f"[verify] finished {done_n} battles in {time.time() - t0:.0f}s", flush=True)
    return 0


# ------------------------------------------------------------------ engine equality probe
def _probe_rows(interp_tag):
    _, teams = load_candidates()
    cfgs = [("official", v, v) for v in T1 + T2]
    for name in CHECK_FILE_CONFIGS:
        cfgs.append(("file", str(REPO / "pool" / "tier3" / f"{name}.json"), "file:" + name))
    return teams, cfgs


def cmd_selfcheck(a):
    teams, cfgs = _probe_rows(INTERP)
    _winit()
    out = RESULTS / f"official_S2_verify_enginecheck_{INTERP.lower()}.jsonl"
    seeds = list(range(CHECK_SEED0, CHECK_SEED0 + a.n))
    n = 0
    t0 = time.time()
    with open(out, "w", encoding="utf-8") as f:
        for th, team in teams.items():
            for kind, spec, label in cfgs:
                _, rows = _job((kind, spec, label, seeds, team, True))
                for r in rows:
                    rec = {"run": RUN + "_enginecheck", "interp": INTERP, "team_hash": th, "variant": label, **r}
                    f.write(json.dumps(rec, separators=(",", ":")) + "\n")
                    n += 1
    print(f"[selfcheck] {INTERP}: {n} battles (debug=True, full-log hash) in {time.time() - t0:.0f}s -> {out}",
          flush=True)
    return 0


def _read_probe(p):
    d = {}
    for line in Path(p).read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            d[(r["team_hash"], r["variant"], r["seed"])] = (r["winner"], r["turns"], r["end_reason"], r["log_hash"])
    return d


def cmd_compare(a):
    A, B = _read_probe(a.a), _read_probe(a.b)
    keys = sorted(set(A) | set(B))
    bad = [k for k in keys if A.get(k) != B.get(k)]
    print(f"[compare] {a.a} vs {a.b}: {len(keys)} battles compared, "
          f"winner/turns/end_reason/full-log-hash mismatches: {len(bad)}")
    for k in bad[:20]:
        print("  MISMATCH", k, A.get(k), B.get(k))
    return 0 if not bad and keys and set(A) == set(B) else 1


# ------------------------------------------------------------------ statistics
def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def _se(p, n):
    return math.sqrt(p * (1 - p) / n) if n else float("nan")


def summarize(th):
    res = {"team_hash": th, "variants": {}, "complete": True}
    for bucket in BUCKETS:
        data = load_rows(th, bucket)
        exp = set(expected_seeds(bucket))
        for kind, spec, label in bucket_specs(bucket):
            rows = data.get(label, {})
            n = len(rows)
            k = sum(r["win"] for r in rows.values())
            p, lo, hi = wilson(k, n)
            wins = [r["turns"] for r in rows.values() if r["win"]]
            ok = set(rows) == exp
            res["complete"] &= ok
            res["variants"][label] = {
                "bucket": bucket, "k": k, "n": n, "p": p, "lo": lo, "hi": hi, "se": _se(p, n) if n else None,
                "turns_win": (sum(wins) / len(wins)) if wins else None,
                "ends": dict(Counter(r["end_reason"] for r in rows.values())),
                "fallbacks": sum(r["fallbacks"] for r in rows.values()),
                "seeds_ok": ok, "seed_range": [min(rows), max(rows)] if rows else None,
            }
    V = res["variants"]

    def mean_of(names):
        ps = [V[x]["p"] for x in names if x in V and V[x]["n"]]
        ses = [V[x]["se"] for x in names if x in V and V[x]["n"]]
        if len(ps) != len(list(names)):
            return None, None
        m = sum(ps) / len(ps)
        return m, math.sqrt(sum(s * s for s in ses)) / len(ps)

    t1 = [x for x in T1]
    L, seL = mean_of(t1)
    T2m, seT2 = mean_of(T2)
    t3names = [x for x, v in V.items() if v["bucket"] == "t3core"]
    stn = [x for x, v in V.items() if v["bucket"] == "stretch"]
    adn = [x for x, v in V.items() if v["bucket"] == "adv"]
    T3m, seT3 = mean_of(t3names)
    STm, _ = mean_of(stn)
    ADm, _ = mean_of(adn)
    R = 0.60 * L + 0.25 * T2m + 0.15 * T3m if None not in (L, T2m, T3m) else None
    seR = math.sqrt((0.6 * seL) ** 2 + (0.25 * seT2) ** 2 + (0.15 * seT3) ** 2) if R is not None else None
    res.update({
        "L": L, "L_se": seL, "L_ci": (L - 1.96 * seL, L + 1.96 * seL) if L is not None else None,
        "T2": T2m, "T2_se": seT2, "T3core": T3m, "T3core_se": seT3, "n_t3core": len(t3names),
        "stretch": STm, "n_stretch": len(stn), "adv": ADm, "n_adv": len(adn),
        "policy": V.get("policy", {}).get("p"), "R": R, "R_se": seR,
        "gate": all(V[x]["p"] is not None and V[x]["p"] >= GATE for x in t1 if x in V) and len(t1) == 3,
        "battles": sum(v["n"] for v in V.values()),
    })
    return res


def _pct(x, d=2):
    return "n/a" if x is None else f"{100 * x:.{d}f}"


def markdown_tables(summaries):
    lines = ["### Per team (headline)", "",
             "| Team | L = mean T1 [95% CI] | public | aggressive | patient | T1 gate (all >= 75%) | T2 mean | policy (Giratina) | T3core mean (n) | stretch mean | adv mean | R |",
             "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for s in summaries:
        V = s["variants"]
        ci = s["L_ci"]
        lines.append(
            f"| `{s['team_hash']}` | **{_pct(s['L'])}** [{_pct(ci[0]) if ci else 'n/a'}, {_pct(ci[1]) if ci else 'n/a'}] "
            f"| {_pct(V['public']['p'])} | {_pct(V['aggressive']['p'])} | {_pct(V['patient']['p'])} "
            f"| {'PASS' if s['gate'] else 'FAIL'} | {_pct(s['T2'])} | {_pct(s['policy'])} "
            f"| {_pct(s['T3core'])} ({s['n_t3core']}) | {_pct(s['stretch'])} ({s['n_stretch']}) "
            f"| {_pct(s['adv'])} ({s['n_adv']}) | {_pct(s['R'])} |")
    lines += ["", "### Per variant (N, Wilson 95% CI, avg turns in wins, seeds, complete)", "",
              "| Team | Bucket | Variant | N | wins | win % [95% Wilson] | avg turns (wins) | seeds | complete |",
              "|---|---|---|---|---|---|---|---|---|"]
    for s in summaries:
        for label, v in s["variants"].items():
            if v["bucket"] == "t3core" or v["bucket"] == "adv" or v["bucket"] == "stretch":
                continue
            rng = f"{v['seed_range'][0]}-{v['seed_range'][1]}" if v["seed_range"] else "-"
            tw = "-" if v["turns_win"] is None else f"{v['turns_win']:.1f}"
            lines.append(f"| `{s['team_hash']}` | {v['bucket']} | {label} | {v['n']} | {v['k']} | "
                         f"{_pct(v['p'])} [{_pct(v['lo'])}, {_pct(v['hi'])}] | {tw} | {rng} | "
                         f"{'yes' if v['seeds_ok'] else 'NO'} |")
    lines += ["", "<details><summary>Per Tier 3 / stretch / adv config (N = 2,000 each, seeds 10,000,000-10,001,999)</summary>", "",
              "| Team | Bucket | Config | wins/N | win % [95% Wilson] | avg turns (wins) | complete |",
              "|---|---|---|---|---|---|---|"]
    for s in summaries:
        for label, v in s["variants"].items():
            if v["bucket"] not in ("t3core", "adv", "stretch"):
                continue
            tw = "-" if v["turns_win"] is None else f"{v['turns_win']:.1f}"
            lines.append(f"| `{s['team_hash']}` | {v['bucket']} | {label} | {v['k']}/{v['n']} | "
                         f"{_pct(v['p'])} [{_pct(v['lo'])}, {_pct(v['hi'])}] | {tw} | {'yes' if v['seeds_ok'] else 'NO'} |")
    lines += ["", "</details>"]
    return "\n".join(lines)


def cmd_stats(a):
    _, teams = load_candidates()
    cand, _ = load_candidates()
    order = list(dict.fromkeys(cand["top5_L"] + cand["top3_R"]))
    summaries = [summarize(th) for th in order]
    if a.json:
        print(json.dumps(summaries, indent=1, default=str))
        return 0
    md = markdown_tables(summaries)
    print(md)
    if a.update_final:
        begin, end = "<!-- TABLES:BEGIN -->", "<!-- TABLES:END -->"
        txt = FINAL.read_text(encoding="utf-8")
        if begin not in txt or end not in txt:
            raise SystemExit("markers missing in reports/FINAL.md")
        head, rest = txt.split(begin, 1)
        _, tail = rest.split(end, 1)
        FINAL.write_text(head + begin + "\n\n" + md + "\n\n" + end + tail, encoding="utf-8")
        print(f"[stats] updated {FINAL}")
    return 0


# ------------------------------------------------------------------ official validator
def _validate_list():
    cand, teams = load_candidates()
    items = [(f"candidate {th}", {"pokemon": team}) for th, team in teams.items()]
    for name in ("team.json", "team_allrounder.json"):
        p = SUBMISSION / name
        if p.exists():
            items.append((f"submission/{name}", json.loads(p.read_text())))
    return items


def cmd_validate(a):
    _winit()
    from engine.runner import parse_team, _get_data
    from engine.validator import validate_team, calculate_team_cost
    data = _get_data()
    bad = 0
    for name, obj in _validate_list():
        team = parse_team(obj)
        ok, errs = validate_team(team, data=data)
        cost = calculate_team_cost(team, data=data)
        bad += 0 if ok else 1
        print(f"[validate] {name}: {'LEGAL' if ok else 'ILLEGAL'} cost={cost}/40 errors={errs}", flush=True)
    return 1 if bad else 0


# ------------------------------------------------------------------ selection rule
def cmd_submit(a):
    cand, teams = load_candidates()
    S = {th: summarize(th) for th in cand["top5_L"]}
    eligible = [th for th in cand["top5_L"] if S[th]["gate"] and S[th]["complete"]]
    if not eligible:
        raise SystemExit("no candidate passes the T1 gate with complete holdout data")
    top = max(eligible, key=lambda th: S[th]["L"])
    # within 1 SE of the top (SE of the difference of two independent binomial means) -> higher R wins
    near = [th for th in eligible
            if S[top]["L"] - S[th]["L"] <= math.sqrt(S[top]["L_se"] ** 2 + S[th]["L_se"] ** 2)]
    best_L = max(near, key=lambda th: S[th]["R"])
    r_pool = [th for th in cand["top3_R"] if S[th]["gate"] and S[th]["complete"]]
    best_R = max(r_pool, key=lambda th: S[th]["R"])
    print(f"[submit] eligible (gate, complete): {eligible}")
    print(f"[submit] top L: {top} L={S[top]['L']:.4f}; within-1-SE set: {near}")
    print(f"[submit] best L (ties -> higher R): {best_L} L={S[best_L]['L']:.4f} R={S[best_L]['R']:.4f}")
    print(f"[submit] best R among top3_R: {best_R} R={S[best_R]['R']:.4f} L={S[best_R]['L']:.4f}")

    def write(path, name, th):
        obj = {"team_name": name, "pokemon": [{"species": p["species"], "moves": list(p["moves"])}
                                             for p in cand["teams"][th]]}
        path.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
        print(f"[submit] wrote {path} from {th}")

    write(SUBMISSION / "team.json", "Cynthia S2 verified (best L)", best_L)
    alt = SUBMISSION / "team_allrounder.json"
    if best_R != best_L:
        write(alt, "Cynthia S2 verified (best R)", best_R)
    else:
        if alt.exists():
            alt.unlink()
        print("[submit] best R == best L: no team_allrounder.json")
    return 0


def cmd_plan(a):
    _, teams = load_candidates()
    for th in teams:
        for b in BUCKETS:
            print(f"{a.py} -I {REPO}/tools/verify_final.py run --team {th} --bucket {b} --workers 4")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--team", required=True)
    r.add_argument("--bucket", required=True, choices=BUCKETS)
    r.add_argument("--workers", type=int, default=4)
    r.add_argument("--chunk", type=int, default=200)
    r.set_defaults(fn=cmd_run)
    s = sub.add_parser("selfcheck")
    s.add_argument("--n", type=int, default=10)
    s.add_argument("--workers", type=int, default=1)
    s.set_defaults(fn=cmd_selfcheck)
    c = sub.add_parser("compare")
    c.add_argument("a")
    c.add_argument("b")
    c.set_defaults(fn=cmd_compare)
    st = sub.add_parser("stats")
    st.add_argument("--json", action="store_true")
    st.add_argument("--update-final", action="store_true")
    st.set_defaults(fn=cmd_stats)
    v = sub.add_parser("validate")
    v.set_defaults(fn=cmd_validate)
    sb = sub.add_parser("submit")
    sb.set_defaults(fn=cmd_submit)
    pl = sub.add_parser("plan")
    pl.add_argument("--py", required=True)
    pl.set_defaults(fn=cmd_plan)
    a = ap.parse_args()
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
