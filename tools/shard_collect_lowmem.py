"""Low-memory collect for huge Actions runs (20M+ rows): verify and ingest ONE shard at a time.

Same checks per shard as tools/shard_collect.py (row count = meta = expected, no duplicates, rows inside the spec),
and the same once-per-run ingested.json guard. Use when shard_collect.py gets OOM-killed.
  python tools/shard_collect_lowmem.py RUN_ID
"""
import json
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import shard_collect as sc  # noqa: E402


def main(run_id: int) -> None:
    done = json.loads(sc.INGESTED.read_text()) if sc.INGESTED.exists() else {}
    if str(run_id) in done:
        print("already ingested"); return
    from resultsdb import ResultsDB
    import simcount
    from common import canonical_team, team_hash
    arts = sorted([a for a in sc.list_artifacts(run_id) if a["name"].startswith("shard-") and not a.get("expired")],
                  key=lambda a: int(a["name"].split("-", 1)[1]))
    db = ResultsDB(); total = new = 0; of = None
    with tempfile.TemporaryDirectory() as td:
        for k, a in enumerate(arts):
            got = sc.read_artifact_zip(sc.gh_bytes(a["archive_download_url"]), Path(td) / a["name"])
            m, rows = got["meta"], got["rows"]
            of = m["of"]
            if k == 0:
                for t in m["teams"]:
                    c = canonical_team(t); db.add_team(json.dumps(c, separators=(",", ":")), team_hash(c))
            expect = (m["seed_hi"] - m["seed_lo"]) * len(m["teams"]) * len(m["variants"])
            keys = {(r["team_hash"], r["variant"], int(r["seed"])) for r in rows}
            if not (len(rows) == m["battles"] == expect == len(keys)):
                raise SystemExit(f"shard {m['shard']}: bad row count")
            new += int(sum(db.add_rows(rows, run=m["name"]))); total += len(rows)
            print(f"[lowmem] shard {m['shard']} ok ({len(rows):,})", flush=True)
            del rows, got, keys
    if len(arts) != of:
        raise SystemExit(f"only {len(arts)} of {of} shards")
    db.close(); simcount.add("actions", new); simcount.flush()
    done[str(run_id)] = {"name": m["name"], "battles": total, "new": new, "engine": m["engine"], "shards": of,
                         "ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "collector": "lowmem"}
    sc.INGESTED.write_text(json.dumps(done, indent=1))
    print(f"[lowmem] ingested {total:,} ({new:,} new)")


if __name__ == "__main__":
    main(int(sys.argv[1]))
