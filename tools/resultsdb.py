#!/usr/bin/env python3
"""Results store + index (Stage 0, infra).

Durable record: per-run zstd parquet shards, results/runs/<run>/part-XXXXX.parquet (git-tracked).
  Columns: team_hash, variant, seed, win, turns, end_reason, engine, run.
  A shard is written every 200k rows, and on flush()/close(). Each shard is < 50 MB.
Index (cache, gitignored): results/index.sqlite (WAL). Rebuildable with `rebuild`.
  battles(team_hash, variant, seed, win, turns, end_reason, engine, run, run_class,
          PRIMARY KEY(team_hash, variant, seed, run_class))
  teams(team_hash PRIMARY KEY, team_json, first_seen)
  team_telem(team_hash, variant, run, run_class, n, wins, ..., PRIMARY KEY(team_hash, variant, run))
run_class = 'official' for runs named official_*, else 'search'. Queries never mix the two unless asked.
Dedupe: the first row for a (team_hash, variant, seed, run_class) wins (same as tools/objective.py).

Session-1 JSONL files (results/*.jsonl) are read by `rebuild` and are not copied to parquet:
run = 'S1_' + file stem, except D_baselines.jsonl, which is the official run 'official_S1_baselines'.
Top-level JSONL files named S2_* or official_* keep their stem as the run name.

Only the parent process writes to the index (WAL). Workers never touch it.

CLI:
  python tools/resultsdb.py rebuild     # drop and rebuild battles + team_telem from parquet + S1 JSONL
  python tools/resultsdb.py stats       # rows per run and run_class
"""
from __future__ import annotations

import glob
import json
import sqlite3
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

REPO = Path(__file__).resolve().parent.parent
RESULTS = REPO / "results"
RUNS_DIR = RESULTS / "runs"
INDEX_PATH = RESULTS / "index.sqlite"
TELEM_SUMMARY_DIR = REPO / "telemetry" / "summary"
TELEM_AGG_DIR = REPO / "telemetry" / "agg"
D_BASELINE_FILE = "D_baselines"
D_BASELINE_RUN = "official_S1_baselines"
SHARD_ROWS = 200_000
SUMMARY_SHARD_ROWS = 20_000  # summary rows are ~1 KB each: keep shards well under 50 MB

TEAM_TELEM_COLS = [
    "n", "wins", "sum_turns_wins", "our_crits", "our_misses", "her_crits", "her_misses",
    "vol_switches", "vol_switches_phantom", "vol_switches_b", "tie_battles", "tie_events",
    "pp_exhausted", "struggle_a", "struggle_b", "timeouts", "kos_a", "kos_b", "hp_left_a", "hp_left_b",
]


def run_class_of(run: str) -> str:
    return "official" if run.startswith("official_") else "search"


# ---------------------------------------------------------------------------- parquet shards
def _pa():
    import pyarrow as pa
    return pa


def battles_schema():
    pa = _pa()
    return pa.schema([
        ("team_hash", pa.string()), ("variant", pa.string()), ("seed", pa.int64()),
        ("win", pa.int8()), ("turns", pa.int16()), ("end_reason", pa.string()),
        ("engine", pa.string()), ("run", pa.string()),
    ])


def summary_schema():
    """Per-battle telemetry summary (see fastsim/telemetry.summarize). Mon and tie lists are JSON."""
    pa = _pa()
    i, s = pa.int64(), pa.string()
    return pa.schema([
        ("team_hash", s), ("variant", s), ("seed", i), ("run", s), ("win", pa.int8()), ("turns", pa.int16()),
        ("end_reason", s), ("cynthia_lead", s), ("our_lead", s), ("kos_a", i), ("kos_b", i),
        ("mons_a", s), ("mons_b", s), ("our_crits", i), ("our_misses", i), ("her_crits", i), ("her_misses", i),
        ("vol_switches", i), ("vol_switches_phantom", i), ("vol_switches_b", i), ("tie_count", i),
        ("tie_list", s), ("pp_exhausted", i), ("struggle_uses", i), ("struggle_uses_b", i), ("timeout", i),
        ("hp_left_a", i), ("hp_left_b", i),
    ])


class ShardWriter:
    """Buffers rows per run and writes part-XXXXX.parquet files under base/<run>/."""

    def __init__(self, base: Path, schema_fn, flush_rows: int = SHARD_ROWS) -> None:
        self.base = Path(base)
        self.schema_fn = schema_fn
        self.flush_rows = flush_rows
        self.buf: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        self.pending = 0
        self.written_files: List[str] = []

    def add(self, run: str, rows: Iterable[Dict[str, Any]]) -> None:
        rows = list(rows)
        if not rows:
            return
        self.buf[run].extend(rows)
        self.pending += len(rows)
        if self.pending >= self.flush_rows:
            self.flush()

    def flush(self) -> None:
        import pyarrow as pa
        import pyarrow.parquet as pq
        if not self.pending:
            return
        schema = self.schema_fn()
        for run, rows in list(self.buf.items()):
            if not rows:
                continue
            d = self.base / run
            d.mkdir(parents=True, exist_ok=True)
            idx = len(list(d.glob("part-*.parquet")))
            path = d / f"part-{idx:05d}.parquet"
            cols = {f.name: [r[f.name] for r in rows] for f in schema}
            table = pa.table(cols, schema=schema)
            tmp = path.with_suffix(".tmp")
            pq.write_table(table, tmp, compression="zstd")
            tmp.replace(path)  # atomic: a killed writer never leaves a torn shard
            self.written_files.append(str(path))
        self.buf.clear()
        self.pending = 0


# ---------------------------------------------------------------------------- index
_DDL = """
CREATE TABLE IF NOT EXISTS battles (
  team_hash TEXT NOT NULL, variant TEXT NOT NULL, seed INTEGER NOT NULL,
  win INTEGER NOT NULL, turns INTEGER, end_reason TEXT, engine TEXT, run TEXT NOT NULL,
  run_class TEXT NOT NULL,
  PRIMARY KEY (team_hash, variant, seed, run_class));
CREATE INDEX IF NOT EXISTS battles_run ON battles(run);
CREATE TABLE IF NOT EXISTS teams (
  team_hash TEXT PRIMARY KEY, team_json TEXT NOT NULL, first_seen TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS team_telem (
  team_hash TEXT NOT NULL, variant TEXT NOT NULL, run TEXT NOT NULL, run_class TEXT NOT NULL,
  n INTEGER DEFAULT 0, wins INTEGER DEFAULT 0, sum_turns_wins INTEGER DEFAULT 0,
  our_crits INTEGER DEFAULT 0, our_misses INTEGER DEFAULT 0, her_crits INTEGER DEFAULT 0, her_misses INTEGER DEFAULT 0,
  vol_switches INTEGER DEFAULT 0, vol_switches_phantom INTEGER DEFAULT 0, vol_switches_b INTEGER DEFAULT 0,
  tie_battles INTEGER DEFAULT 0, tie_events INTEGER DEFAULT 0, pp_exhausted INTEGER DEFAULT 0,
  struggle_a INTEGER DEFAULT 0, struggle_b INTEGER DEFAULT 0, timeouts INTEGER DEFAULT 0,
  kos_a INTEGER DEFAULT 0, kos_b INTEGER DEFAULT 0, hp_left_a INTEGER DEFAULT 0, hp_left_b INTEGER DEFAULT 0,
  PRIMARY KEY (team_hash, variant, run));
"""


def telem_delta(s: Dict[str, Any]) -> Dict[str, int]:
    """Per-battle contribution of a summary row to team_telem."""
    win = int(s["win"])
    return {
        "n": 1, "wins": win, "sum_turns_wins": int(s["turns"]) if win else 0,
        "our_crits": s["our_crits"], "our_misses": s["our_misses"],
        "her_crits": s["her_crits"], "her_misses": s["her_misses"],
        "vol_switches": s["vol_switches"], "vol_switches_phantom": s["vol_switches_phantom"],
        "vol_switches_b": s["vol_switches_b"], "tie_battles": 1 if s["tie_count"] else 0,
        "tie_events": s["tie_count"], "pp_exhausted": s["pp_exhausted"],
        "struggle_a": s["struggle_uses"], "struggle_b": s["struggle_uses_b"], "timeouts": s["timeout"],
        "kos_a": s["kos_a"], "kos_b": s["kos_b"], "hp_left_a": s["hp_left_a"], "hp_left_b": s["hp_left_b"],
    }


class ResultsDB:
    def __init__(self, path: Path | str = INDEX_PATH, runs_dir: Path | str = RUNS_DIR,
                 summary_dir: Path | str = TELEM_SUMMARY_DIR) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.path), timeout=120, isolation_level=None)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.executescript(_DDL)
        self.runs = ShardWriter(Path(runs_dir), battles_schema)
        self.summaries = ShardWriter(Path(summary_dir), summary_schema, flush_rows=SUMMARY_SHARD_ROWS)
        # telemetry/agg next to the summaries of this store (repo default, or <summary_dir>/../agg for scratch stores)
        self.agg_dir = TELEM_AGG_DIR if Path(summary_dir) == TELEM_SUMMARY_DIR else Path(summary_dir).parent / "agg"

    # ----- writes ----------------------------------------------------------------------------
    def add_team(self, team_json: str, team_hash: str) -> None:
        self.conn.execute("INSERT OR IGNORE INTO teams(team_hash, team_json, first_seen) VALUES (?,?,?)",
                          (team_hash, team_json, time.strftime("%Y-%m-%dT%H:%M:%S")))

    def add_rows(self, rows: Sequence[Dict[str, Any]], run: str,
                 summaries: Optional[Sequence[Optional[Dict[str, Any]]]] = None) -> List[bool]:
        """Insert battle rows for run. Returns, per row, whether it was new in the index.
        New rows are buffered for the parquet shard; new rows with a summary also update team_telem
        and the telemetry summary shard. Call flush() to make the shards durable."""
        rc = run_class_of(run)
        groups: Dict[Tuple[str, str], List[int]] = defaultdict(list)
        for i, r in enumerate(rows):
            groups[(r["team_hash"], r["variant"])].append(i)
        existing: Set[Tuple[str, str, int]] = set()
        for (th, var), idxs in groups.items():
            seeds = sorted({int(rows[i]["seed"]) for i in idxs})
            for j in range(0, len(seeds), 500):
                part = seeds[j:j + 500]
                q = ",".join("?" * len(part))
                for (s,) in self.conn.execute(
                        f"SELECT seed FROM battles WHERE team_hash=? AND variant=? AND run_class=? AND seed IN ({q})",
                        (th, var, rc, *part)):
                    existing.add((th, var, int(s)))
        inserted = [False] * len(rows)
        new_rows: List[Dict[str, Any]] = []
        for i, r in enumerate(rows):
            key = (r["team_hash"], r["variant"], int(r["seed"]))
            if key in existing:
                continue
            existing.add(key)
            inserted[i] = True
            new_rows.append({"team_hash": r["team_hash"], "variant": r["variant"], "seed": int(r["seed"]),
                             "win": int(r["win"]), "turns": int(r["turns"]), "end_reason": r.get("end_reason"),
                             "engine": r.get("engine", "unknown"), "run": run})
        self.conn.execute("BEGIN")
        try:
            self.conn.executemany(
                "INSERT OR IGNORE INTO battles(team_hash, variant, seed, win, turns, end_reason, engine, run, run_class)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                [(r["team_hash"], r["variant"], r["seed"], r["win"], r["turns"], r["end_reason"], r["engine"], run, rc)
                 for r in new_rows])
            if summaries is not None:
                self._telem_upsert([s for s, ok in zip(summaries, inserted) if ok and s is not None], run, rc)
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        self.runs.add(run, new_rows)
        if summaries is not None:
            self.summaries.add(run, [s for s, ok in zip(summaries, inserted) if ok and s is not None])
        return inserted

    def _telem_upsert(self, summaries: Sequence[Dict[str, Any]], run: str, rc: str) -> None:
        agg: Dict[Tuple[str, str], Dict[str, int]] = {}
        for s in summaries:
            k = (s["team_hash"], s["variant"])
            d = telem_delta(s)
            a = agg.setdefault(k, {c: 0 for c in TEAM_TELEM_COLS})
            for c in TEAM_TELEM_COLS:
                a[c] += d[c]
        cols = ", ".join(TEAM_TELEM_COLS)
        marks = ", ".join("?" * (len(TEAM_TELEM_COLS) + 4))
        sets = ", ".join(f"{c} = {c} + excluded.{c}" for c in TEAM_TELEM_COLS)
        sql = (f"INSERT INTO team_telem(team_hash, variant, run, run_class, {cols}) VALUES ({marks}) "
               f"ON CONFLICT(team_hash, variant, run) DO UPDATE SET {sets}")
        for (th, var), a in agg.items():
            self.conn.execute(sql, (th, var, run, rc, *[a[c] for c in TEAM_TELEM_COLS]))

    def flush(self) -> None:
        self.runs.flush()
        self.summaries.flush()

    def close(self) -> None:
        self.flush()
        self.conn.close()

    # ----- reads -----------------------------------------------------------------------------
    def have(self, team_hash: str, variant: str, seeds: Iterable[int], run_class: str = "search") -> Set[int]:
        seeds = sorted({int(s) for s in seeds})
        out: Set[int] = set()
        for j in range(0, len(seeds), 500):
            part = seeds[j:j + 500]
            q = ",".join("?" * len(part))
            for (s,) in self.conn.execute(
                    f"SELECT seed FROM battles WHERE team_hash=? AND variant=? AND run_class=? AND seed IN ({q})",
                    (team_hash, variant, run_class, *part)):
                out.add(int(s))
        return out

    def get_rows(self, team_hash: str, variant: str, seeds: Iterable[int], run_class: str = "search") -> Dict[int, Dict[str, Any]]:
        seeds = sorted({int(s) for s in seeds})
        out: Dict[int, Dict[str, Any]] = {}
        for j in range(0, len(seeds), 500):
            part = seeds[j:j + 500]
            q = ",".join("?" * len(part))
            for seed, win, turns, end_reason, engine, run in self.conn.execute(
                    f"SELECT seed, win, turns, end_reason, engine, run FROM battles "
                    f"WHERE team_hash=? AND variant=? AND run_class=? AND seed IN ({q})",
                    (team_hash, variant, run_class, *part)):
                out[int(seed)] = {"team_hash": team_hash, "variant": variant, "seed": int(seed), "win": int(win),
                                  "turns": turns, "end_reason": end_reason, "engine": engine, "run": run}
        return out

    def winrate(self, team_hash: str, variant: str, seeds: Optional[Iterable[int]] = None,
                run_class: str = "search") -> Tuple[int, int]:
        """(wins, battles) for one team and variant."""
        if seeds is None:
            k, n = self.conn.execute(
                "SELECT COALESCE(SUM(win),0), COUNT(*) FROM battles WHERE team_hash=? AND variant=? AND run_class=?",
                (team_hash, variant, run_class)).fetchone()
            return int(k), int(n)
        rows = self.get_rows(team_hash, variant, seeds, run_class)
        return sum(r["win"] for r in rows.values()), len(rows)

    def stats(self) -> List[Tuple[str, str, int]]:
        return list(self.conn.execute("SELECT run_class, run, COUNT(*) FROM battles GROUP BY run_class, run ORDER BY run_class, run"))

    def export_telem_agg(self, run: str, path: Optional[Path] = None) -> Optional[Path]:
        """Write the per-(team, variant) telemetry aggregates of one run to telemetry/agg/<run>.parquet."""
        import pyarrow as pa
        import pyarrow.parquet as pq
        cols = ["team_hash", "variant", "run", "run_class"] + TEAM_TELEM_COLS
        rows = list(self.conn.execute(f"SELECT {', '.join(cols)} FROM team_telem WHERE run=? ORDER BY team_hash, variant", (run,)))
        if not rows:
            return None
        path = Path(path) if path else self.agg_dir / f"{run}.parquet"
        path.parent.mkdir(parents=True, exist_ok=True)
        table = pa.table({c: [r[i] for r in rows] for i, c in enumerate(cols)})
        tmp = path.with_suffix(".tmp")
        pq.write_table(table, tmp, compression="zstd")
        tmp.replace(path)
        return path

    # ----- rebuild ---------------------------------------------------------------------------
    def rebuild(self, results_dir: Path = RESULTS, runs_dir: Path = RUNS_DIR,
                summary_dir: Path = TELEM_SUMMARY_DIR) -> Dict[str, int]:
        """Drop battles and team_telem and rebuild them from parquet shards and S1 JSONL.
        Order: S1 JSONL files (sorted by name), then parquet runs (sorted by name). First row wins.
        team_telem is rebuilt from telemetry/summary shards, only for battles this run inserted."""
        self.flush()
        owner: Dict[Tuple[str, str, int, str], str] = {}
        counts: Dict[str, int] = defaultdict(int)
        self.conn.execute("BEGIN")
        try:
            self.conn.execute("DELETE FROM battles")
            self.conn.execute("DELETE FROM team_telem")
            for fp in sorted(glob.glob(str(Path(results_dir) / "*.jsonl"))):
                stem = Path(fp).stem
                rows = [r for r in _iter_jsonl(fp) if is_battle_row(r) or counts.__setitem__(
                    f"skipped_non_battle:{stem}", counts.get(f"skipped_non_battle:{stem}", 0) + 1)]
                if stem == D_BASELINE_FILE:
                    run = D_BASELINE_RUN
                elif stem.startswith(("S2_", "official_")):
                    run = stem  # later JSONL outputs keep their own run name (class from the prefix)
                else:
                    run = f"S1_{stem}"
                self._insert_rebuild(rows, run, owner, counts)
            for fp in sorted(glob.glob(str(Path(runs_dir) / "*" / "part-*.parquet"))):
                import pyarrow.parquet as pq
                run = Path(fp).parent.name
                tbl = pq.read_table(fp).to_pylist()
                self._insert_rebuild(tbl, run, owner, counts)
            for fp in sorted(glob.glob(str(Path(summary_dir) / "*" / "part-*.parquet"))):
                import pyarrow.parquet as pq
                run = Path(fp).parent.name
                summ = [s for s in pq.read_table(fp).to_pylist()
                        if owner.get((s["team_hash"], s["variant"], int(s["seed"]), run_class_of(run))) == run]
                self._telem_upsert(summ, run, run_class_of(run))
                counts["telem_rows"] += len(summ)
            self.conn.execute("COMMIT")
        except BaseException:
            self.conn.execute("ROLLBACK")
            raise
        return dict(counts)

    def _insert_rebuild(self, rows: Iterable[Dict[str, Any]], run: str, owner: Dict, counts: Dict[str, int]) -> None:
        rc = run_class_of(run)
        for r in rows:
            key = (r["team_hash"], r["variant"], int(r["seed"]), rc)
            if key in owner:
                continue
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO battles(team_hash, variant, seed, win, turns, end_reason, engine, run, run_class)"
                " VALUES (?,?,?,?,?,?,?,?,?)",
                (r["team_hash"], r["variant"], int(r["seed"]), int(r["win"]), int(r["turns"]),
                 r.get("end_reason"), r.get("engine", "unknown"), run, rc))
            if cur.rowcount:
                owner[key] = run
                counts[run] += 1


BATTLE_KEYS = ("team_hash", "variant", "seed", "win", "turns")


def is_battle_row(r: Dict[str, Any]) -> bool:
    """True for a battle result row. Analysis logs in results/ (e.g. switch-decision traces) are skipped."""
    return all(k in r for k in BATTLE_KEYS)


def _iter_jsonl(fp: str) -> Iterable[Dict[str, Any]]:
    with open(fp, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue  # torn last line from a killed job


def main() -> None:
    if len(sys.argv) < 2 or sys.argv[1] not in ("rebuild", "stats"):
        print(__doc__)
        return
    db = ResultsDB()
    try:
        if sys.argv[1] == "rebuild":
            counts = db.rebuild()
            print("[resultsdb] rebuilt:", json.dumps(counts, sort_keys=True))
        for rc, run, n in db.stats():
            print(f"{rc:9s} {run:32s} {n:>10,d}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
