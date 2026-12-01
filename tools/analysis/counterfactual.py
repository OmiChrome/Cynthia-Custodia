#!/usr/bin/env python3
"""Luck ceiling: ANALYSIS-ONLY deterministic counterfactual replay (Stage 7, analyst).

Three random draws decide luck in fastsim's battle (see the draw-order notes at the top of
fastsim/battle.py):
  crit  -> the crit check `crit_roll = self.rng.random()`           removed: never crit
  miss  -> the accuracy check `accuracy_roll = self.rng.randint(1, 100)`  removed: always hit
  roll  -> the damage roll `roll = self.rng.randint(85, 100)`      removed: fixed roll FIXED_ROLL

How the patch works (analysis process only, never on disk, never in parity):
  * `counterfactual(removed)` swaps the name `BattleRNG` inside the module `fastsim.battle` for
    `CFRNG` for the duration of one `with` block, then restores it (also on exceptions).
  * `CFRNG` is a BattleRNG subclass. It ALWAYS calls the underlying `random.Random` method, so the
    stream is consumed exactly as in the real battle. Only the value returned to the battle changes,
    and only at the three draw sites above (found by source line, checked to be 2+2+2 sites).
    Speed ties (`rng.chance(50)`), multi-hit counts and everything else are untouched.
  * With `removed = ()` the replay is identical to the real battle (checked in tests/test_analysis.py).

Limits (say them in every report that uses this):
  * Single stream: once an intervention changes which draws are requested later (a forced hit draws
    a crit and a roll that the real miss never drew, or a faint happens earlier), the later draws
    are a different realization of the same distribution. A flip therefore means "the outcome
    changes under this intervention on this stream", not an exact per-event counterfactual.
  * The fixed roll is 92: the 85..100 mean is 92.5, and 92 and 93 are equally close.
  * `cf_all` (all three removed) is a deterministic per-seed outcome. Its win rate is the
    "structural" win rate of the team on those seeds.

CLI:
  python tools/analysis/counterfactual.py run --name NAME --team X.json [--seeds 100000:101000] [--workers 4]
  python tools/analysis/counterfactual.py selftest
Output: checkpoints/analysis/<NAME>/cf.jsonl (append-only, resumable: existing keys are skipped).
Replays are counted under simcount kind `analysis`.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from multiprocessing import Pool
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parents[2]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

import fastsim.battle as _fb  # noqa: E402
from fastsim.rng import BattleRNG  # noqa: E402

FACTORS = ("crit", "miss", "roll")
FIXED_ROLL = 92
ANALYSIS_DIR = REPO / "checkpoints" / "analysis"


# ---------------------------------------------------------------------------- draw sites
def _draw_site_kinds() -> Dict[int, str]:
    """Line numbers in fastsim/battle.py of the three intervened draws. Found by text, and the
    count is asserted, so an edit to battle.py cannot silently change what is removed."""
    lines = Path(_fb.__file__).read_text(encoding="utf-8").splitlines()
    pats = {
        "miss": "accuracy_roll = self.rng.randint(1, 100)",
        "crit": "crit_roll = self.rng.random()",
        "roll": "roll = self.rng.randint(self.config.damage_roll_min",
    }
    kinds: Dict[int, str] = {}
    counts = {k: 0 for k in pats}
    for i, line in enumerate(lines, 1):
        s = line.strip()
        for k, p in pats.items():
            if s.startswith(p):
                kinds[i] = k
                counts[k] += 1
    if counts != {"miss": 2, "crit": 2, "roll": 2}:  # OHKO + normal accuracy; hit loop + struggle
        raise RuntimeError(f"fastsim/battle.py draw sites changed: {counts}")
    return kinds


_KINDS = _draw_site_kinds()


def _site_kind() -> Optional[str]:
    """Kind of the draw requested by the battle code that called CFRNG.random/randint (or None)."""
    f = sys._getframe(2)  # 0 = _site_kind, 1 = CFRNG method, 2 = battle method
    if f.f_globals.get("__name__") != "fastsim.battle":
        return None
    return _KINDS.get(f.f_lineno)


# ---------------------------------------------------------------------------- the patched RNG
class CFRNG(BattleRNG):
    """BattleRNG with the three luck draws overridable. Class-level state: one battle at a time per
    process (the `counterfactual` context sets it)."""

    removed: frozenset = frozenset()
    count: Dict[str, int] = {"crit": 0, "miss": 0, "roll": 0}

    def clone(self) -> "CFRNG":
        new = CFRNG(self._seed)
        new._rng.setstate(self._rng.getstate())
        return new

    def random(self) -> float:
        kind = _site_kind()
        v = self._rng.random()  # always consumed: the stream stays aligned with the real battle
        if kind == "crit" and "crit" in CFRNG.removed:
            f = sys._getframe(1)
            if v < f.f_locals.get("crit_prob", 0.0):
                CFRNG.count["crit"] += 1  # a real crit was removed
            return 1.0  # 1.0 < crit_prob is False for every probability in (0, 1]
        return v

    def randint(self, a: int, b: int) -> int:
        kind = _site_kind()
        v = self._rng.randint(a, b)  # always consumed
        if kind == "miss" and "miss" in CFRNG.removed:
            f = sys._getframe(1)
            if v > f.f_locals.get("eff_acc", 100):  # the real draw was a miss
                CFRNG.count["miss"] += 1
                return 1  # always hits
            return v
        if kind == "roll" and "roll" in CFRNG.removed:
            CFRNG.count["roll"] += 1
            return FIXED_ROLL
        return v


@contextlib.contextmanager
def counterfactual(removed: Iterable[str] = ()):
    """Replace fastsim.battle.BattleRNG with CFRNG for one block. Yields the removal counter dict."""
    removed = frozenset(removed)
    bad = removed - set(FACTORS)
    if bad:
        raise ValueError(f"unknown factors {sorted(bad)}; allowed {FACTORS}")
    old_cls, old_removed, old_count = _fb.BattleRNG, CFRNG.removed, CFRNG.count
    CFRNG.removed = removed
    CFRNG.count = {"crit": 0, "miss": 0, "roll": 0}
    _fb.BattleRNG = CFRNG
    try:
        yield CFRNG.count
    finally:
        _fb.BattleRNG = old_cls
        CFRNG.removed = old_removed
        CFRNG.count = old_count


def replay(team: Any, seed: int, variant: str, removed: Iterable[str] = ()) -> Dict[str, Any]:
    """One battle with the given luck draws removed. Same API and return keys as run_battle."""
    # run_any handles every label (official, file:, public_lead:<mon>); for plain labels it is run_battle.
    if str(REPO / "tools") not in sys.path:
        sys.path.insert(0, str(REPO / "tools"))
    from variants_ext import run_any
    with counterfactual(removed) as cnt:
        r = run_any(team, variant, seed, "fast", debug=False)
        removed_events = dict(cnt)
    if "error" in r:
        raise ValueError(f"illegal team: {r.get('errors')}")
    return {"win": 1 if r["winner"] == "a" else 0, "turns": int(r["turns"]),
            "end_reason": r["end_reason"], "removed": removed_events}


# ---------------------------------------------------------------------------- batch runner
CONFIGS = {"all": ("crit", "miss", "roll"), "crit": ("crit",), "miss": ("miss",), "roll": ("roll",),
           "cm": ("crit", "miss")}  # cm = crit+miss removed, roll random (the luck ceiling used in reports)


def _winit() -> None:
    from fastsim.runner import _get_data
    _get_data()


def _job(args: Tuple) -> List[Dict[str, Any]]:
    team, th, name, variant, seeds = args
    out = []
    for s in seeds:
        row: Dict[str, Any] = {"team_hash": th, "name": name, "variant": variant, "seed": int(s)}
        for cfg, removed in CONFIGS.items():
            r = replay(team, s, variant, removed)
            row[f"cf_{cfg}"] = r["win"]
            row[f"cf_{cfg}_turns"] = r["turns"]
            row[f"cf_{cfg}_end"] = r["end_reason"]
            if cfg == "all":
                row["ev_crit"], row["ev_miss"], row["ev_roll"] = (r["removed"]["crit"], r["removed"]["miss"],
                                                                 r["removed"]["roll"])
        out.append(row)
    return out


def load_done(path: Path) -> Dict[Tuple[str, str, int], Dict[str, Any]]:
    done: Dict[Tuple[str, str, int], Dict[str, Any]] = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                done[(r["team_hash"], r["variant"], int(r["seed"]))] = r
    return done


def run(name: str, team: Any, variants: Sequence[str], seeds: Sequence[int], workers: int = 4) -> Path:
    """Replay every (variant, seed) under the four configs (all / crit / miss / roll). Resumable."""
    from tools.common import canonical_team, team_hash
    from tools import simcount
    canon = canonical_team(team)
    th = team_hash(canon)
    out_dir = ANALYSIS_DIR / name
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "cf.jsonl"
    done = load_done(path)
    todo = [(v, s) for v in variants for s in seeds if (th, v, int(s)) not in done]
    if not todo:
        print(f"[cf] {name}: all {len(done)} rows already present", flush=True)
        return path
    chunks: List[Tuple] = []
    by_v: Dict[str, List[int]] = {}
    for v, s in todo:
        by_v.setdefault(v, []).append(int(s))
    for v, ss in by_v.items():
        for i in range(0, len(ss), 100):
            chunks.append((canon, th, name, v, ss[i:i + 100]))
    n = 0
    with open(path, "a", encoding="utf-8") as f:
        if workers > 1:
            pool = Pool(workers, initializer=_winit)
            it = pool.imap(_job, chunks)
        else:
            _winit()
            pool = None
            it = map(_job, chunks)
        for rows in it:
            for r in rows:
                f.write(json.dumps(r, separators=(",", ":"), sort_keys=True) + "\n")
                n += 1
            f.flush()
        if pool is not None:
            pool.close()
            pool.join()
    simcount.add("analysis", n * len(CONFIGS))
    print(f"[cf] {name}: wrote {n} rows ({n * len(CONFIGS)} replays) -> {path}", flush=True)
    return path


# ---------------------------------------------------------------------------- summary
def summarize(name: str, team: Any, variants: Sequence[str] = ("public", "aggressive", "patient"),
              seeds: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """Luck ceiling and attribution from cf.jsonl joined to the real battles (telemetry summaries).

    Per battle: real = the real win; A = cf_all (all three removed). Classes:
      luck loss      real 0, cf_all 1   (the loss disappears when crit, miss and roll are removed)
      structural loss real 0, cf_all 0
      lucky win      real 1, cf_all 0   (converse: a win that depends on luck)
    Single-factor flips: loss and cf_<f> = 1 for f in crit, miss, roll (they can overlap).
    Luck ceiling = (wins + luck losses) / N, Wilson 95% on that count (approximate: a replay is one
    realization, see the module docstring)."""
    from tools.analysis import telem
    from tools.analysis.common import mcnemar_z, wilson, write_json, out_dir
    import pandas as pd
    path = ANALYSIS_DIR / name / "cf.jsonl"
    cf = pd.DataFrame([json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()])
    real = telem.load(name, team, variants, seeds)
    real = real[["variant", "seed", "win"]]
    m = cf.merge(real, on=["variant", "seed"], how="inner", suffixes=("_cf", "_real"))
    if seeds is not None:
        m = m[m["seed"].isin(list(seeds))]
    out: Dict[str, Any] = {"name": name, "fixed_roll": FIXED_ROLL, "per_variant": {}}

    def block(g) -> Dict[str, Any]:
        n = int(len(g))
        real_w = g["win"]
        all_w = g["cf_all"]
        loss = real_w == 0
        win = real_w == 1
        single = {f: (loss & (g[f"cf_{f}"] == 1)) for f in FACTORS}
        nflip = sum(single[f].astype(int) for f in FACTORS)
        luck_loss = loss & (all_w == 1)
        struct_loss = loss & (all_w == 0)
        lucky_win = win & (all_w == 0)
        k_real = int(real_w.sum())
        k_ceiling = k_real + int(luck_loss.sum())
        p_s, lo_s, hi_s = wilson(int(all_w.sum()), n)
        p_c, lo_c, hi_c = wilson(k_ceiling, n)
        p_r, lo_r, hi_r = wilson(k_real, n)
        b = int((win & (all_w == 0)).sum())   # real win, cf_all loss
        c = int((loss & (all_w == 1)).sum())  # real loss, cf_all win
        blk = {
            "N": n, "real_wins": k_real, "real_win_rate": p_r, "real_ci": [lo_r, hi_r],
            "structural_wins_cf_all": int(all_w.sum()), "structural_win_rate": p_s, "structural_ci": [lo_s, hi_s],
            "net_luck_pp": 100 * (p_r - p_s), "net_luck_z": mcnemar_z(b, c), "net_luck_b_c": [b, c],
            "luck_losses": int(luck_loss.sum()), "structural_losses": int(struct_loss.sum()),
            "lucky_wins": int(lucky_win.sum()),
            "luck_ceiling": p_c, "luck_ceiling_ci": [lo_c, hi_c], "luck_ceiling_k": k_ceiling,
            "single_flip_counts_on_losses": {f: int(single[f].sum()) for f in FACTORS},
            "losses_by_number_of_single_flips": {int(k): int((loss & (nflip == k)).sum()) for k in range(4)},
            "luck_losses_needing_combination": int((luck_loss & (nflip == 0)).sum()),
            "wins_lost_when_factor_removed_inverse": {f: int((win & (g[f"cf_{f}"] == 0)).sum()) for f in FACTORS},
            "replays_with_removed_misses": int((g["ev_miss"] > 0).sum()),
            "replays_with_removed_crits": int((g["ev_crit"] > 0).sum()),
        }
        return blk

    for v, g in m.groupby("variant"):
        out["per_variant"][v] = block(g)
    out["pooled"] = block(m)
    if len(m):
        # score-style ceiling: mean over variants of per-variant ceilings
        vals = [out["per_variant"][v]["luck_ceiling"] for v in out["per_variant"]]
        out["mean_luck_ceiling"] = sum(vals) / len(vals)
    write_json(out_dir(name) / "luck.json", out)
    return out


def luck_markdown(name: str, S: Dict[str, Any]) -> str:
    from tools.analysis.common import md_table, pct
    rows = []
    for v, b in list(S["per_variant"].items()) + [("pooled", S["pooled"])]:
        rows.append([v, b["N"], pct(b["real_win_rate"]), f'{100*b["real_ci"][0]:.1f}-{100*b["real_ci"][1]:.1f}',
                     pct(b["structural_win_rate"]), f'{b["net_luck_pp"]:+.1f}', f'{b["net_luck_z"]:+.2f}',
                     b["luck_losses"], b["structural_losses"], b["lucky_wins"],
                     pct(b["luck_ceiling"]), f'{100*b["luck_ceiling_ci"][0]:.1f}-{100*b["luck_ceiling_ci"][1]:.1f}'])
    head = ["variant", "N", "real win", "real CI", "structural win (all removed)", "net luck pp", "z",
            "luck losses", "structural losses", "lucky wins", "luck ceiling", "ceiling CI"]
    out = [f"### Luck ceiling: {name}", "", md_table(head, rows), ""]
    p = S["pooled"]
    out.append("Single-factor flips on losses (N losses = %d): crit %d, miss %d, roll %d; losses by number of single flips "
               "%s; luck losses that need a combination of factors: %d." % (
                   p["N"] - p["real_wins"], p["single_flip_counts_on_losses"]["crit"], p["single_flip_counts_on_losses"]["miss"],
                   p["single_flip_counts_on_losses"]["roll"], p["losses_by_number_of_single_flips"],
                   p["luck_losses_needing_combination"]))
    out.append("Converse (wins that a single removal turns into losses): " + str(p["wins_lost_when_factor_removed_inverse"]) +
               f"; lucky wins (win only with luck) = {p['lucky_wins']}.")
    out.append(f"Replays with a removed real miss: {p['replays_with_removed_misses']}; with a removed real crit: "
               f"{p['replays_with_removed_crits']}. A miss removal can shift the later draw stream (see docstring).")
    return "\n".join(out) + "\n"


def plot_luck(name: str, S: Dict[str, Any]) -> Path:
    from tools.analysis.common import mpl, plot_name
    plt = mpl()
    vs = list(S["per_variant"].keys())
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    xs = range(len(vs))
    width = 0.26
    for j, (key, lab, col) in enumerate([("real_win_rate", "real", "#4C6A92"),
                                         ("structural_win_rate", "structural (all removed)", "#B4483C"),
                                         ("luck_ceiling", "luck ceiling", "#2E7D5B")]):
        vals = [100 * S["per_variant"][v][key] for v in vs]
        ax.bar([x + (j - 1) * width for x in xs], vals, width, label=lab, color=col)
    ax.set_xticks(list(xs))
    ax.set_xticklabels(vs)
    ax.set_ylabel("win rate (%)")
    ax.set_ylim(0, 100)
    ax.set_title(f"{name}: real vs structural vs luck ceiling")
    ax.legend(fontsize=8, loc="lower right")
    fig.tight_layout()
    p = plot_name(name, "luck")
    fig.savefig(p, dpi=110)
    plt.close(fig)
    return p


def summarize_cm(name: str, team: Any, variants: Sequence[str] = ("public", "aggressive", "patient"),
                 seeds: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    """Crit+miss-removed luck ceiling (roll random; the ceiling used in reports, no constant involved).
    Needs the `cm` config in cf.jsonl (run the replay again: it resumes and adds cf_cm to new rows only,
    so use a fresh cf name for a new team). Per variant and pooled: real wins, cm wins, wins lost,
    losses gained (flips), ceiling = (real wins + losses gained) / N with Wilson 95%, and the
    share of losses that flip ("crit/miss luck") vs stay losses ("structural")."""
    from tools.analysis import telem
    from tools.analysis.common import wilson, write_json, out_dir
    import pandas as pd
    path = ANALYSIS_DIR / name / "cf.jsonl"
    cf = pd.DataFrame([json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()])
    if "cf_cm" not in cf.columns:
        raise RuntimeError("cf.jsonl has no cf_cm column: run `counterfactual.py run` for this name first")
    real = telem.load(name, team, variants, seeds)[["variant", "seed", "win"]]
    m = cf.merge(real, on=["variant", "seed"], how="inner")
    out: Dict[str, Any] = {"name": name, "fixed_roll": None, "removed": ["crit", "miss"], "roll": "random", "per_variant": {}}

    def block(g):
        n = int(len(g))
        r = g["win"]
        c = g["cf_cm"]
        loss = r == 0
        win = r == 1
        flip_l = loss & (c == 1)      # luck losses: flipped to a win when crit and miss are removed
        struct_l = loss & (c == 0)    # structural losses
        lost_w = win & (c == 0)       # wins that depend on crit/miss luck
        k_real = int(r.sum())
        k_ceil = k_real + int(flip_l.sum())
        pr = wilson(k_real, n)
        pc = wilson(int(c.sum()), n)
        pcl = wilson(k_ceil, n)
        nl = int(loss.sum())
        return {"N": n, "real_wins": k_real, "real_win_rate": pr[0], "real_ci": [pr[1], pr[2]],
                "cm_wins": int(c.sum()), "cm_win_rate": pc[0], "cm_ci": [pc[1], pc[2]],
                "wins_lost": int(lost_w.sum()), "losses_gained": int(flip_l.sum()),
                "ceiling": pcl[0], "ceiling_ci": [pcl[1], pcl[2]], "ceiling_k": k_ceil,
                "losses": nl, "luck_losses": int(flip_l.sum()), "structural_losses": int(struct_l.sum()),
                "luck_share_of_losses": (int(flip_l.sum()) / nl) if nl else float("nan")}

    for v, g in m.groupby("variant"):
        out["per_variant"][v] = block(g)
    out["pooled"] = block(m)
    write_json(out_dir(name) / "luck_cm.json", out)
    return out


def cm_markdown(name: str, S: Dict[str, Any]) -> str:
    from tools.analysis.common import md_table, pct
    rows = []
    for v, b in list(S["per_variant"].items()) + [("pooled", S["pooled"])]:
        rows.append([v, b["N"], pct(b["real_win_rate"]), pct(b["cm_win_rate"]), b["wins_lost"], b["losses_gained"],
                     pct(b["ceiling"]), f'{100*b["ceiling_ci"][0]:.1f}-{100*b["ceiling_ci"][1]:.1f}',
                     b["losses"], b["luck_losses"], b["structural_losses"], pct(b["luck_share_of_losses"])])
    head = ["variant", "N", "real win", "crit+miss removed", "wins lost", "losses gained", "ceiling", "ceiling CI",
            "losses", "luck losses", "structural losses", "luck share of losses"]
    return f"### Crit+miss luck ceiling: {name} (roll random)\n\n" + md_table(head, rows) + "\n"


def _parse_seeds(s: str) -> List[int]:
    a, b = s.split(":")
    return list(range(int(a), int(b)))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--name", required=True)
    r.add_argument("--team", required=True)
    r.add_argument("--variants", default="public,aggressive,patient")
    r.add_argument("--seeds", default="100000:101000")
    r.add_argument("--workers", type=int, default=4)
    sm = sub.add_parser("summarize")
    sm.add_argument("--name", required=True)
    sm.add_argument("--team", required=True)
    sm.add_argument("--seeds", default="100000:101000")
    scm = sub.add_parser("summarize-cm")
    scm.add_argument("--name", required=True)
    scm.add_argument("--team", required=True)
    scm.add_argument("--seeds", default="100000:101000")
    sub.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "run":
        from tools.common import canonical_team
        run(a.name, canonical_team(a.team), a.variants.split(","), _parse_seeds(a.seeds), a.workers)
    elif a.cmd == "summarize":
        from tools.common import canonical_team
        lo, hi = (int(x) for x in a.seeds.split(":"))
        S = summarize(a.name, canonical_team(a.team), seeds=range(lo, hi))
        md = luck_markdown(a.name, S)
        (ANALYSIS_DIR / a.name / "luck.md").write_text(md, encoding="utf-8")
        print(md)
        print("plot:", plot_luck(a.name, S))
    elif a.cmd == "summarize-cm":
        from tools.common import canonical_team
        lo, hi = (int(x) for x in a.seeds.split(":"))
        S = summarize_cm(a.name, canonical_team(a.team), seeds=range(lo, hi))
        md = cm_markdown(a.name, S)
        (ANALYSIS_DIR / a.name / "luck_cm.md").write_text(md, encoding="utf-8")
        print(md)
    elif a.cmd == "selftest":
        team = json.loads((REPO / "baselines" / "meomeow.json").read_text())["pokemon"]
        for v in ("public",):
            for s in (100000, 100001):
                print(v, s, replay(team, s, v, ()), replay(team, s, v, ("crit", "miss", "roll")))


if __name__ == "__main__":
    main()
