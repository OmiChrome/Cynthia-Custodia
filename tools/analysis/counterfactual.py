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
    from fastsim.runner import run_battle
    with counterfactual(removed) as cnt:
        r = run_battle(team, seed=seed, variant=variant, debug=False)
        removed_events = dict(cnt)
    if "error" in r:
        raise ValueError(f"illegal team: {r.get('errors')}")
    return {"win": 1 if r["winner"] == "a" else 0, "turns": int(r["turns"]),
            "end_reason": r["end_reason"], "removed": removed_events}


# ---------------------------------------------------------------------------- batch runner
CONFIGS = {"all": ("crit", "miss", "roll"), "crit": ("crit",), "miss": ("miss",), "roll": ("roll",)}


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
    sub.add_parser("selftest")
    a = ap.parse_args()
    if a.cmd == "run":
        from tools.common import canonical_team
        run(a.name, canonical_team(a.team), a.variants.split(","), _parse_seeds(a.seeds), a.workers)
    elif a.cmd == "selftest":
        team = json.loads((REPO / "baselines" / "meomeow.json").read_text())["pokemon"]
        for v in ("public",):
            for s in (100000, 100001):
                print(v, s, replay(team, s, v, ()), replay(team, s, v, ("crit", "miss", "roll")))


if __name__ == "__main__":
    main()
