#!/usr/bin/env python3
"""Shard runner (Phase 4 infra): one contiguous seed slice of a job spec, for GitHub Actions or locally.

  python tools/shard_run.py plan --spec jobs/x.json [--shards K] [--github-output FILE]
  python tools/shard_run.py run --spec jobs/x.json --shard I --of K [--workers N] [--out DIR] [--runner NAME]
  python tools/shard_run.py parity [--n 200] [--seed-base 900000]     # fast vs vendor, full debug log (fails on mismatch)
  python tools/shard_run.py validate                                  # official validator on submission/*.json

Spec format and artifact layout: jobs/README.md.
Shard I of K handles seeds [seed_start + n*I//K, seed_start + n*(I+1)//K) for ALL teams x variants (common random
numbers). Every row is one battle: team_hash (tools/common.team_hash, order-sensitive v2), variant, seed, win,
turns, end_reason, engine, run. Rows are written in a fixed order (seed-major, then team, then variant), so a rerun
of the same shard gives the same rows.

`run` is resumable: if DIR already holds a meta.json for the same shard and spec, it returns without running.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import platform
import re
import socket
import sys
import time
from multiprocessing import Pool
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
VENDOR = REPO / "vendor" / "sim"
for _p in (str(REPO), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

OFFICIAL = ["public", "aggressive", "patient", "offensive", "defensive", "speed", "status", "policy"]
CYNTHIA_PUBLIC = ("spiritomb", "roserade", "gastrodon", "lucario", "milotic", "garchomp")
ENGINES = ("fast", "vendor")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,79}$")
SPEC_PATH_RE = re.compile(r"^jobs/[A-Za-z0-9_.-]+(/[A-Za-z0-9_.-]+)*\.json$")
MAX_SHARDS = 20
PARITY_TEAMS = ["submission/team.json", "submission/team_allrounder.json",
                "baselines/meomeow.json", "baselines/datasage.json"]
PARITY_FILE_CONFIG = "pool/tier3/t3_cyn_public_a.json"
PARITY_LEAD = "public_lead:garchomp"


class SpecError(ValueError):
    pass


# ---------------------------------------------------------------------------- spec
def label_ok(label: str) -> bool:
    if label.startswith("pol:"):
        if "|" not in label:
            return False
        path, inner = label[4:].split("|", 1)
        pp = Path(path)
        return (path.endswith(".py") and not pp.is_absolute() and ".." not in pp.parts
                and pp.parts[0] in ("submission", "policies") and label_ok(inner))
    if label in OFFICIAL:
        return True
    if label.startswith("public_lead:"):
        return label.split(":", 1)[1] in CYNTHIA_PUBLIC
    if label.startswith("file:"):
        p = Path(label[5:])
        return bool(label[5:]) and not p.is_absolute() and ".." not in p.parts and label[5:].endswith(".json")
    return False


def _pol_sha(path):
    import hashlib
    p = Path(path)
    if not p.is_absolute():
        p = Path(__file__).resolve().parent.parent / p
    return hashlib.sha256(p.read_bytes()).hexdigest()[:8]


def norm_label(label: str) -> str:
    """Label as stored in the index (same rule as tools/simapi._norm_variant)."""
    if label.startswith("pol:"):
        path, inner = label[4:].split("|", 1)
        return "pol:" + Path(path).stem + "@" + _pol_sha(path) + "|" + norm_label(inner)
    if label.startswith("file:"):
        return "file:" + Path(label[5:]).stem
    return label


def _team_ok(team: Any) -> bool:
    if not isinstance(team, list) or len(team) != 6:
        return False
    for mon in team:
        if not isinstance(mon, dict) or not isinstance(mon.get("species"), str):
            return False
        mv = mon.get("moves")
        if not isinstance(mv, list) or len(mv) != 4 or not all(isinstance(m, str) for m in mv):
            return False
    return True


def canonical(team: Any) -> List[Dict[str, Any]]:
    from common import canonical_team
    return canonical_team(team)


def _as_team_list(obj: Any) -> List[List[Any]]:
    """A teams file holds one team ({pokemon: [...]} or a bare list of 6 mons) or a list of teams.
    Returns a list of mon lists."""
    if isinstance(obj, dict):
        if "pokemon" not in obj:
            raise SpecError("a team object needs a 'pokemon' key")
        return [obj["pokemon"]]
    if isinstance(obj, list) and obj and isinstance(obj[0], dict) and "species" in obj[0]:
        return [obj]
    if isinstance(obj, list):
        out = []
        for t in obj:
            if isinstance(t, dict) and "pokemon" in t:
                out.append(t["pokemon"])
            elif isinstance(t, list):
                out.append(t)
            else:
                raise SpecError("each team must be a list of mons or {pokemon: [...]}")
        return out
    raise SpecError("teams must be a team or a list of teams")


def load_spec(path: str | Path, resolve_teams: bool = True, strict: bool = False) -> Dict[str, Any]:
    """Read and validate a job spec. With resolve_teams, teams are canonicalised into spec['_teams'].
    strict (used by `plan`, i.e. for dispatch input): the spec must be jobs/<name>.json inside the repo and
    teams_file must be a repo file. Stdlib-only when resolve_teams is False."""
    p = Path(path)
    fp = p if p.is_absolute() else REPO / p
    try:
        rel = fp.resolve().relative_to(REPO.resolve()).as_posix()
        inside = True
    except ValueError:
        rel, inside = str(fp), False
    if strict and (not inside or not SPEC_PATH_RE.match(rel)):
        raise SpecError(f"spec path must look like jobs/<name>.json inside the repo, got {path!r}")
    try:
        spec = json.loads(fp.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise SpecError(f"cannot read spec {rel}: {exc}") from exc
    errs: List[str] = []
    name = spec.get("name")
    if not isinstance(name, str) or not NAME_RE.match(name):
        errs.append("name must match [A-Za-z0-9][A-Za-z0-9_.-]{0,79}")
    if spec.get("engine") not in ENGINES:
        errs.append(f"engine must be one of {ENGINES}")
    if ("teams" in spec) == ("teams_file" in spec):
        errs.append("give exactly one of teams / teams_file")
    variants = spec.get("variants")
    if not isinstance(variants, list) or not variants or not all(isinstance(v, str) for v in variants):
        errs.append("variants must be a non-empty list of labels")
    else:
        bad = [v for v in variants if not label_ok(v)]
        if bad:
            errs.append(f"unknown variant labels: {bad}")
        if len(set(map(norm_label, variants))) != len(variants):
            errs.append("duplicate variant labels")
    seed_start, n = spec.get("seed_start"), spec.get("n")
    if not isinstance(seed_start, int) or isinstance(seed_start, bool) or seed_start < 0:
        errs.append("seed_start must be an int >= 0")
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        errs.append("n must be an int >= 1")
    shards = spec.get("shards", 1)
    if not isinstance(shards, int) or isinstance(shards, bool) or not 1 <= shards <= MAX_SHARDS:
        errs.append(f"shards must be an int in 1..{MAX_SHARDS}")
    elif isinstance(n, int) and not isinstance(n, bool) and shards > n:
        errs.append("shards must not exceed n")
    raw: Any = None
    if "teams" in spec:
        raw = spec["teams"]
    elif "teams_file" in spec:
        tf = str(spec["teams_file"])
        tp = Path(tf) if Path(tf).is_absolute() else REPO / tf
        if strict and (Path(tf).is_absolute() or ".." in Path(tf).parts or REPO.resolve() not in tp.resolve().parents):
            errs.append(f"teams_file must be a repo-relative path: {tf}")
        elif not tp.is_file():
            errs.append(f"teams_file not found: {tf}")
        else:
            raw = json.loads(tp.read_text(encoding="utf-8"))
    if raw is not None:
        try:
            teams = _as_team_list(raw)
        except SpecError as exc:
            errs.append(str(exc))
            teams = []
        if not teams:
            errs.append("no teams")
        for i, t in enumerate(teams):
            if not _team_ok(t):
                errs.append(f"team {i} must be 6 mons with a species and 4 moves each")
        if resolve_teams and not errs:
            spec["_teams"] = [canonical(t) for t in teams]
    if errs:
        raise SpecError(f"{rel}: " + "; ".join(errs))
    spec["_rel"] = rel
    spec["shards"] = shards
    return spec


def shard_range(spec: Dict[str, Any], shard: int, of: int) -> range:
    n, s0 = int(spec["n"]), int(spec["seed_start"])
    if not 0 <= shard < of:
        raise SpecError(f"shard {shard} outside 0..{of - 1}")
    lo, hi = n * shard // of, n * (shard + 1) // of
    return range(s0 + lo, s0 + hi)


# ---------------------------------------------------------------------------- worker side
_W: Dict[str, Any] = {}


def _init_worker(engine: str, teams: List[List[Dict[str, Any]]]) -> None:
    if engine == "fast":
        from fastsim.runner import _get_data
        _get_data()  # load GameData once per worker
    from variants_ext import run_any
    _W.update(engine=engine, teams=teams, run_any=run_any)


def _battle(task: Tuple[int, str, int]) -> Tuple[int, str, int, int, int, str]:
    ti, label, seed = task
    r = _W["run_any"](_W["teams"][ti], label, seed, _W["engine"], debug=False)
    if "error" in r:
        raise RuntimeError(f"illegal team {ti}: {r.get('errors')}")
    return ti, label, seed, int(r["winner"] == "a"), int(r["turns"]), str(r["end_reason"])


def _nproc() -> int:
    try:
        return len(os.sched_getaffinity(0))
    except AttributeError:
        return os.cpu_count() or 1


def run_shard(spec: Dict[str, Any], shard: int, of: int, workers: int, out_dir: Path,
              runner: str = "local") -> Dict[str, Any]:
    out_dir = Path(out_dir)
    meta_path = out_dir / "meta.json"
    rows_path = out_dir / "rows.jsonl.gz"
    seeds = shard_range(spec, shard, of)
    teams = spec["_teams"]
    labels = spec["variants"]
    th_list = [_team_hash(t) for t in teams]
    if meta_path.is_file() and rows_path.is_file():
        old = json.loads(meta_path.read_text())
        if old.get("spec") == spec["_rel"] and old.get("shard") == shard and old.get("of") == of \
                and old.get("name") == spec["name"] and old.get("battles") == len(seeds) * len(teams) * len(labels):
            print(f"[shard_run] shard {shard}/{of} already done ({old['battles']} battles); skipping", flush=True)
            return old
    tasks = [(ti, lab, s) for s in seeds for ti in range(len(teams)) for lab in labels]
    nproc = _nproc()
    workers = nproc if workers <= 0 else workers
    out_dir.mkdir(parents=True, exist_ok=True)
    tmp = rows_path.with_suffix(".gz.tmp")
    t0 = time.time()
    chunk = max(1, min(256, len(tasks) // max(1, workers * 8)))
    done = 0
    with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=6) as fh:
        if workers == 1:
            _init_worker(spec["engine"], teams)
            it = map(_battle, tasks)
            pool = None
        else:
            pool = Pool(workers, initializer=_init_worker, initargs=(spec["engine"], teams))
            it = pool.imap(_battle, tasks, chunksize=chunk)
        try:
            for ti, label, seed, win, turns, end in it:
                row = {"team_hash": th_list[ti], "variant": norm_label(label), "seed": seed, "win": win,
                       "turns": turns, "end_reason": end, "engine": spec["engine"], "run": spec["name"]}
                fh.write(json.dumps(row, separators=(",", ":")) + "\n")
                done += 1
                if done % 5000 == 0:
                    print(f"[shard_run] shard {shard}/{of}: {done}/{len(tasks)} battles, "
                          f"{done / max(time.time() - t0, 1e-9):.0f}/s", flush=True)
        finally:
            if pool is not None:
                pool.close()
                pool.join()
    tmp.replace(rows_path)
    seconds = round(time.time() - t0, 2)
    meta = {
        "name": spec["name"], "shard": shard, "of": of, "battles": done, "engine": spec["engine"],
        "nproc": nproc, "workers": workers, "seconds": seconds, "python": platform.python_version(),
        "runner": runner, "host": socket.gethostname().split(".")[0], "spec": spec["_rel"],
        "seed_start": spec["seed_start"], "n": spec["n"], "seed_lo": seeds.start, "seed_hi": seeds.stop,
        "variants": [norm_label(v) for v in labels], "teams": teams, "team_hashes": th_list,
        "run_id": os.environ.get("GITHUB_RUN_ID"),
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    meta_tmp = meta_path.with_suffix(".json.tmp")
    meta_tmp.write_text(json.dumps(meta, indent=1), encoding="utf-8")
    meta_tmp.replace(meta_path)
    print(f"[shard_run] {spec['name']} shard {shard}/{of}: {done} battles in {seconds}s "
          f"({done / max(seconds, 1e-9):.0f}/s on {workers} workers, nproc {nproc})", flush=True)
    return meta


def _team_hash(team: Any) -> str:
    from common import team_hash
    return team_hash(team)


# ---------------------------------------------------------------------------- parity gate
def _full_hash(r: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


def parity_cases(n: int, seed_base: int) -> List[Tuple[List[Dict[str, Any]], str, int]]:
    """Teams x labels x seeds, seed-major, truncated to n. Labels: all 8 official variants, one tier-3
    file config and one forced-lead public label."""
    from common import canonical_team
    teams = []
    for rel in PARITY_TEAMS:
        obj = json.loads((REPO / rel).read_text(encoding="utf-8"))
        teams.append(canonical_team(obj))
    labels = OFFICIAL + [f"file:{PARITY_FILE_CONFIG}", PARITY_LEAD]
    per_seed = len(teams) * len(labels)
    cases = []
    for k in range(math.ceil(n / per_seed)):
        for team in teams:
            for lab in labels:
                cases.append((team, lab, seed_base + k))
    return cases[:n]


def run_parity(n: int = 200, seed_base: int = 900_000) -> int:
    from variants_ext import run_any
    cases = parity_cases(n, seed_base)
    bad = []
    t0 = time.time()
    for team, lab, seed in cases:
        a = run_any(team, lab, seed, "fast", debug=True)
        b = run_any(team, lab, seed, "vendor", debug=True)
        if "error" in a or "error" in b:
            bad.append((lab, seed, "error", a.get("error"), b.get("error")))
        elif _full_hash(a) != _full_hash(b):
            bad.append((lab, seed, _team_hash(team), a["winner"], b["winner"]))
    labels = sorted({c[1] for c in cases})
    print(f"[parity] fast vs vendor/sim, debug=True full log: {len(cases)} battles, "
          f"{len(set(c[2] for c in cases))} seeds, {len(labels)} labels, {len(set(_team_hash(c[0]) for c in cases))} teams; "
          f"mismatches: {len(bad)} ({time.time() - t0:.1f}s)", flush=True)
    for row in bad[:10]:
        print(f"[parity] MISMATCH {row}", flush=True)
    return 1 if bad else 0


# ---------------------------------------------------------------------------- official validator
def run_validate() -> int:
    cwd = os.getcwd()
    try:
        os.chdir(VENDOR)
        if str(VENDOR) not in sys.path:
            sys.path.insert(0, str(VENDOR))
        from engine.runner import _get_data, parse_team
        from engine.validator import calculate_team_cost, validate_team
        data = _get_data()
        bad = 0
        files = sorted((REPO / "submission").glob("*.json"))
        if not files:
            print("[validate] no submission/*.json files found")
            return 1
        for fp in files:
            obj = json.loads(fp.read_text(encoding="utf-8"))
            team = parse_team(obj)
            ok, errs = validate_team(team, data=data)
            cost = calculate_team_cost(team, data=data)
            bad += 0 if ok else 1
            print(f"[validate] submission/{fp.name}: {'LEGAL' if ok else 'ILLEGAL'} cost={cost}/40 errors={errs}",
                  flush=True)
        return 1 if bad else 0
    finally:
        os.chdir(cwd)


# ---------------------------------------------------------------------------- CLI
def cmd_plan(a) -> int:
    spec = load_spec(a.spec, resolve_teams=False, strict=True)
    k = int(a.shards) if a.shards not in (None, "") else int(spec["shards"])
    if not 1 <= k <= MAX_SHARDS or k > int(spec["n"]):
        print(f"[plan] shards={k} out of range (1..{min(MAX_SHARDS, spec['n'])})", file=sys.stderr)
        return 2
    matrix = list(range(k))
    out = {"name": spec["name"], "spec": spec["_rel"], "shards": k, "matrix": matrix}
    print(json.dumps(out), flush=True)
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8") as fh:
            fh.write(f"matrix={json.dumps(matrix)}\nshards={k}\nname={spec['name']}\n")
    return 0


def cmd_run(a) -> int:
    spec = load_spec(a.spec)
    if not 0 <= a.shard < a.of <= MAX_SHARDS:
        print("[run] need 0 <= shard < of <= 20", file=sys.stderr)
        return 2
    out = Path(a.out) if a.out else REPO / "shard_out" / f"{spec['name']}-shard{a.shard}"
    run_shard(spec, a.shard, a.of, a.workers, out, runner=a.runner)
    return 0


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("--spec", required=True)
    p.add_argument("--shards", default="")
    p.add_argument("--github-output", default="")
    p.set_defaults(fn=cmd_plan)
    r = sub.add_parser("run")
    r.add_argument("--spec", required=True)
    r.add_argument("--shard", type=int, required=True)
    r.add_argument("--of", type=int, required=True)
    r.add_argument("--workers", type=int, default=0, help="0 = nproc")
    r.add_argument("--out", default="")
    r.add_argument("--runner", default=os.environ.get("RUNNER_NAME", "local"))
    r.set_defaults(fn=cmd_run)
    q = sub.add_parser("parity")
    q.add_argument("--n", type=int, default=200)
    q.add_argument("--seed-base", type=int, default=900_000)
    q.set_defaults(fn=lambda a: run_parity(a.n, a.seed_base))
    v = sub.add_parser("validate")
    v.set_defaults(fn=lambda a: run_validate())
    a = ap.parse_args(argv)
    try:
        return int(a.fn(a) or 0)
    except SpecError as exc:
        print(f"[shard_run] invalid spec: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
