#!/usr/bin/env python3
"""Collect GitHub Actions shard artifacts into the local results store (Phase 4 infra).

  python tools/shard_collect.py --run-id <id>             # one shard.yml run
  python tools/shard_collect.py --latest <name>           # newest completed shard.yml run whose spec name is <name>
  python tools/shard_collect.py --run-id <id> --dry-run   # download + verify only, no ingest

For each run: download every `shard-<i>` artifact (REST via gh api, one zip per shard, unpacked into its own new
directory and read only as data), verify that all shards 0..of-1 are present and consistent, that each shard's
rows match its meta.json, that the (team, variant, seed) keys are unique and cover exactly the seeds of the spec,
then ingest the rows through tools/resultsdb (run = spec name; names starting official_ are the official class).
Each run is ingested once (checkpoints/actions/ingested.json); the battles it inserted are counted under simcount
kind `actions`, and its Actions minutes (jobs API, completed_at - started_at) go to checkpoints/actions/minutes.jsonl.
Then it prints per-(team, variant) win rates with Wilson 95% intervals.

Artifacts contain only rows and metadata. Nothing from them is executed.
"""
from __future__ import annotations

import argparse
import base64
import gzip
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
for _p in (str(REPO), str(TOOLS)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

SLUG = os.environ.get("CYNTHIA_REPO_SLUG", "OmiChrome/Cynthia-Custodia")
BRANCH = os.environ.get("CYNTHIA_BRANCH", "claude/lucid-pascal-1zhtkj")
ACTIONS_DIR = REPO / "checkpoints" / "actions"
INGESTED = ACTIONS_DIR / "ingested.json"
MINUTES = ACTIONS_DIR / "minutes.jsonl"
WORKFLOW = "shard.yml"


class CollectError(RuntimeError):
    pass


# ---------------------------------------------------------------------------- GitHub REST via gh
def gh_bytes(endpoint: str) -> bytes:
    proc = subprocess.run(["gh", "api", endpoint], capture_output=True)
    if proc.returncode != 0:
        raise CollectError(f"gh api {endpoint} failed: {proc.stderr.decode(errors='replace')[:300]}")
    return proc.stdout


def api_json(endpoint: str) -> Any:
    return json.loads(gh_bytes(endpoint).decode("utf-8"))


def repo_path(suffix: str) -> str:
    return f"repos/{SLUG}/{suffix}"


def run_info(run_id: int) -> Dict[str, Any]:
    return api_json(repo_path(f"actions/runs/{run_id}"))


def list_artifacts(run_id: int) -> List[Dict[str, Any]]:
    out, page = [], 1
    while True:
        data = api_json(repo_path(f"actions/runs/{run_id}/artifacts?per_page=100&page={page}"))
        out += data.get("artifacts", [])
        if len(out) >= data.get("total_count", 0) or not data.get("artifacts"):
            return out
        page += 1


def fetch_spec(path: str, sha: str) -> Dict[str, Any]:
    data = api_json(repo_path(f"contents/{path}?ref={sha}"))
    raw = data.get("content") or ""
    if not raw.strip():  # contents API omits content for files > 1 MB: use the git blob API (up to 100 MB)
        blob = api_json(repo_path(f"git/blobs/{data['sha']}"))
        raw = blob["content"]
    return json.loads(base64.b64decode(raw).decode("utf-8"))


# ---------------------------------------------------------------------------- artifacts
def read_artifact_zip(blob: bytes, dest: Path) -> Dict[str, Any]:
    """Unpack one artifact zip into its own fresh directory; return {'meta': dict, 'rows': [dict]}."""
    dest.mkdir(parents=True, exist_ok=False)
    with zipfile.ZipFile(io.BytesIO(blob)) as zf:
        names = set(zf.namelist())
        if not {"meta.json", "rows.jsonl.gz"} <= names:
            raise CollectError(f"artifact lacks meta.json / rows.jsonl.gz (has {sorted(names)})")
        meta = json.loads(zf.read("meta.json").decode("utf-8"))
        raw = gzip.decompress(zf.read("rows.jsonl.gz")).decode("utf-8")
    (dest / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    rows = [json.loads(line) for line in raw.splitlines() if line.strip()]
    return {"meta": meta, "rows": rows}


def download_shards(run_id: int, scratch: Path) -> List[Dict[str, Any]]:
    arts = [a for a in list_artifacts(run_id) if a["name"].startswith("shard-") and not a.get("expired")]
    if not arts:
        raise CollectError(f"run {run_id} has no live shard-* artifacts")
    shards = []
    for a in sorted(arts, key=lambda a: int(a["name"].split("-", 1)[1])):
        blob = gh_bytes(a["archive_download_url"])
        got = read_artifact_zip(blob, scratch / a["name"])
        got["artifact"] = a["name"]
        shards.append(got)
    return shards


# ---------------------------------------------------------------------------- verification
def verify_shards(shards: List[Dict[str, Any]], spec: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Raise CollectError unless the shards form one complete, consistent run. Returns a summary dict."""
    if not shards:
        raise CollectError("no shards")
    metas = [s["meta"] for s in shards]
    names = {m["name"] for m in metas}
    ofs = {m["of"] for m in metas}
    engines = {m["engine"] for m in metas}
    if len(names) != 1 or len(ofs) != 1 or len(engines) != 1:
        raise CollectError(f"shards disagree: names={names} of={ofs} engines={engines}")
    of = ofs.pop()
    idx = sorted(m["shard"] for m in metas)
    if idx != list(range(of)):
        raise CollectError(f"missing or duplicate shards: have {idx}, need 0..{of - 1}")
    teams = metas[0]["teams"]
    th_list = metas[0]["team_hashes"]
    variants = metas[0]["variants"]
    for m in metas:
        if m["teams"] != teams or m["variants"] != variants:
            raise CollectError(f"shard {m['shard']} has different teams or variants")
    seen = set()
    total = 0
    for s in shards:
        m, rows = s["meta"], s["rows"]
        expect = (m["seed_hi"] - m["seed_lo"]) * len(teams) * len(variants)
        if len(rows) != m["battles"] or m["battles"] != expect:
            raise CollectError(f"shard {m['shard']}: rows={len(rows)} meta={m['battles']} expected={expect}")
        for r in rows:
            key = (r["team_hash"], r["variant"], int(r["seed"]))
            if key in seen:
                raise CollectError(f"duplicate row {key}")
            seen.add(key)
            if r["team_hash"] not in th_list or r["variant"] not in variants:
                raise CollectError(f"row outside the spec: {key}")
            if not m["seed_lo"] <= int(r["seed"]) < m["seed_hi"]:
                raise CollectError(f"seed outside shard {m['shard']}: {key}")
        total += len(rows)
    if spec is not None:
        if spec.get("name") != metas[0]["name"]:
            raise CollectError("spec name differs from artifacts")
        s0, n = int(spec["seed_start"]), int(spec["n"])
        want = {(th, v, s) for th in th_list for v in variants for s in range(s0, s0 + n)}
        if want != seen:
            raise CollectError(f"coverage differs from spec: {len(want - seen)} missing, {len(seen - want)} extra")
    return {"name": metas[0]["name"], "of": of, "battles": total, "teams": teams, "team_hashes": th_list,
            "variants": variants, "engine": metas[0]["engine"], "rows": [r for s in shards for r in s["rows"]],
            "metas": metas}


# ---------------------------------------------------------------------------- ingest
def load_ingested() -> Dict[str, Any]:
    try:
        return json.loads(INGESTED.read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def ingest(summary: Dict[str, Any], run_id: Optional[int], head_sha: Optional[str],
           ingested_path: Path = INGESTED, db: Any = None) -> int:
    """Write the rows to the results store once per run id. Returns the number of NEW battles inserted."""
    from resultsdb import ResultsDB
    import simcount
    from common import canonical_team, team_hash
    done = {} if ingested_path is None else (json.loads(ingested_path.read_text()) if ingested_path.exists() else {})
    key = str(run_id) if run_id is not None else f"local:{summary['name']}:{summary['battles']}"
    if key in done:
        return 0
    own = db is None
    db = db or ResultsDB()
    for team in summary["teams"]:
        canon = canonical_team(team)
        db.add_team(json.dumps(canon, separators=(",", ":")), team_hash(canon))
    inserted = db.add_rows(summary["rows"], run=summary["name"])
    new = int(sum(inserted))
    if own:
        db.close()
    simcount.add("actions", new)
    simcount.flush()
    done[key] = {"name": summary["name"], "battles": summary["battles"], "new": new, "head_sha": head_sha,
                 "engine": summary["engine"], "shards": summary["of"], "ts": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if ingested_path is not None:
        ingested_path.parent.mkdir(parents=True, exist_ok=True)
        ingested_path.write_text(json.dumps(done, indent=1))
    return new



# ---------------------------------------------------------------------------- reporting
def print_rates(summary: Dict[str, Any]) -> None:
    from common import wilson
    counts: Dict[Tuple[str, str], List[int]] = {}
    for r in summary["rows"]:
        k = counts.setdefault((r["team_hash"], r["variant"]), [0, 0])
        k[0] += int(r["win"])
        k[1] += 1
    print(f"{'team':18s} {'variant':22s} {'wins/N':>12s} {'win %':>7s} {'95% Wilson':>18s}")
    for th in summary["team_hashes"]:
        for v in summary["variants"]:
            k, n = counts.get((th, v), [0, 0])
            p, lo, hi = wilson(k, n)
            print(f"{th:18s} {v:22s} {k:>6d}/{n:<5d} {100 * p:7.2f} [{100 * lo:6.2f}, {100 * hi:6.2f}]")


def print_shards(summary: Dict[str, Any]) -> None:
    print(f"{'shard':>5s} {'runner':>22s} {'nproc':>5s} {'workers':>7s} {'battles':>8s} {'seconds':>8s} {'battles/s':>9s}")
    for m in sorted(summary["metas"], key=lambda m: m["shard"]):
        rate = m["battles"] / max(m["seconds"], 1e-9)
        print(f"{m['shard']:>5d} {str(m.get('runner', '?'))[:22]:>22s} {m['nproc']:>5d} {m.get('workers', '?'):>7} "
              f"{m['battles']:>8,d} {m['seconds']:>8.1f} {rate:>9.0f}")


def collect_run(run_id: int, dry_run: bool = False) -> Dict[str, Any]:
    from actions_minutes import record_minutes
    info = run_info(run_id)
    scratch = Path(tempfile.mkdtemp(prefix=f"shard-run-{run_id}-"))
    shards = download_shards(run_id, scratch)
    # the spec is read from the commit the run used, not from the working tree
    spec = None
    spec_path = shards[0]["meta"].get("spec")
    if spec_path and info.get("head_sha"):
        spec = fetch_spec(spec_path, info["head_sha"])
    summary = verify_shards(shards, spec)
    print(f"[collect] run {run_id} ({info.get('display_title', '')}) head {str(info.get('head_sha'))[:10]}: "
          f"{summary['of']} shards, {summary['battles']:,} battles, verified against spec "
          f"{'yes' if spec else 'NO (spec not found at head)'}")
    print_shards(summary)
    if dry_run:
        print("[collect] dry run: nothing ingested")
        return summary
    new = ingest(summary, run_id, info.get("head_sha"))
    minutes = record_minutes(run_id, summary["name"], info.get("head_sha"))
    print(f"[collect] ingested {new:,} new battles for '{summary['name']}' (run {run_id}); Actions minutes {minutes:.1f}")
    print_rates(summary)
    return summary


def latest_run(name: str, branch: str = BRANCH) -> int:
    runs = api_json(repo_path(f"actions/workflows/{WORKFLOW}/runs?branch={branch}&status=success&per_page=30"))
    for run in runs.get("workflow_runs", []):
        arts = [a for a in list_artifacts(run["id"]) if a["name"] == "shard-0" and not a.get("expired")]
        if not arts:
            continue
        meta = read_artifact_zip(gh_bytes(arts[0]["archive_download_url"]), Path(tempfile.mkdtemp(prefix="meta-"))) ["meta"]
        if meta.get("name") == name:
            return run["id"]
    raise CollectError(f"no successful {WORKFLOW} run on {branch} for spec name {name!r}")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--run-id", type=int)
    g.add_argument("--latest")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    try:
        run_id = a.run_id if a.run_id is not None else latest_run(a.latest)
        print(f"[collect] run id {run_id}")
        collect_run(run_id, dry_run=a.dry_run)
        return 0
    except CollectError as exc:
        print(f"[collect] FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
