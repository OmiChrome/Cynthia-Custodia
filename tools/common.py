"""Shared helpers for all workstreams: paths, team hashing, results JSONL I/O, CIs.

Results schema (one JSON object per line, append-only, in results/<agent>_<run>.jsonl):
  {"team_hash": str, "variant": str, "seed": int, "win": 0|1, "turns": int,
   "end_reason": str, "engine": "vendor"|"fast", "src": "<agent/run>"}
`variant` is the official variant name, or "file:<stem>" for a custom/synthetic config.
"""
from __future__ import annotations

import fcntl
import glob
import hashlib
import json
import math
import os
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Set, Tuple

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
RESULTS = REPO / "results"

TIER1 = ["public", "aggressive", "patient"]
TIER2 = ["offensive", "defensive", "speed", "status", "policy"]
ALL_OFFICIAL = TIER1 + TIER2


def use_vendor() -> None:
    """Put vendor/sim on sys.path so `import engine` resolves to the original simulator."""
    p = str(VENDOR)
    if p not in sys.path:
        sys.path.insert(0, p)


def canonical_team(team: Any) -> List[Dict[str, Any]]:
    """Normalize a team (file path, dict with 'pokemon', or list) to [{species, moves}] in slot order."""
    if isinstance(team, (str, Path)):
        with open(team, "r", encoding="utf-8") as f:
            team = json.load(f)
    if isinstance(team, dict):
        team = team.get("pokemon", [])
    out = []
    for p in team:
        out.append({"species": str(p.get("species") or p.get("pokemon")).lower(),
                    "moves": [str(m).lower() for m in p.get("moves", [])]})
    return out


def team_hash(team: Any) -> str:
    """Fully order-sensitive hash: slot order AND move order inside each mon.

    Move order matters: the pilot breaks expected-damage ties (capped at 100) by the lowest move slot
    (reports/exploits.md finding 1), so reordering moves changes results.
    """
    t = canonical_team(team)
    key = "v2|" + json.dumps([[p["species"], p["moves"]] for p in t], separators=(",", ":"))
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def team_hash_v1(team: Any) -> str:
    """DEPRECATED (move-order-insensitive). Only for migrating old results rows (tools/migrate_hash.py)."""
    t = canonical_team(team)
    key = json.dumps([[p["species"], sorted(p["moves"])] for p in t], separators=(",", ":"))
    return hashlib.sha1(key.encode()).hexdigest()[:16]


def append_results(path: Path | str, rows: Iterable[Dict[str, Any]]) -> None:
    """Append rows to a JSONL file under an exclusive lock (safe across processes)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = "".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows)
    if not data:
        return
    with open(path, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
        fcntl.flock(f, fcntl.LOCK_UN)


def iter_results(pattern: str = "*.jsonl") -> Iterable[Dict[str, Any]]:
    for fp in sorted(glob.glob(str(RESULTS / "**" / pattern), recursive=True)):
        with open(fp, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    continue  # torn last line from a killed job


def done_keys(team_hashes: Set[str] | None = None) -> Set[Tuple[str, str, int]]:
    """(team_hash, variant, seed) triples already recorded, for idempotent/resumable jobs."""
    out = set()
    for r in iter_results():
        if team_hashes is None or r.get("team_hash") in team_hashes:
            out.add((r["team_hash"], r["variant"], int(r["seed"])))
    return out


def wilson(k: int, n: int, z: float = 1.96) -> Tuple[float, float, float]:
    """Win rate and Wilson 95% interval."""
    if n == 0:
        return (float("nan"), float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (p, c - h, c + h)
