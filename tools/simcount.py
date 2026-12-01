#!/usr/bin/env python3
"""Simulation counter: how many battles this project has actually run, by kind.

Each process appends to its own shard, checkpoints/simcount/<host>-<pid>.jsonl, so concurrent
jobs never write the same file. add() is buffered and flushed when >= 10,000 battles are pending
or at interpreter exit. Callers count only battles they actually ran (cached rows are not counted).

Kinds: search (search-run Evaluator and eval.py battles), official (official_* runs and D's
baseline pool runs), parity (vendor/fast gate battles), onevone (1v1 tables), analysis
(exploit audits and other experiments), probe (timing and smoke probes), adversary (Stage 6), actions (GitHub
Actions shard artifacts, counted once per run when tools/shard_collect.py ingests them).

Usage:
  python tools/simcount.py total          # per-kind sums over all shards + S1 reconstruction
  python tools/simcount.py add KIND N     # manual add (rare)
"""
from __future__ import annotations

import atexit
import json
import os
import socket
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict

REPO = Path(__file__).resolve().parent.parent
SHARD_DIR = REPO / "checkpoints" / "simcount"
S1_FILE = SHARD_DIR / "S1_reconstructed.json"
KINDS = ("search", "official", "parity", "onevone", "analysis", "probe", "adversary", "actions")
ACTIONS_KINDS = ("actions",)  # battles run on GitHub Actions shards (counted by tools/shard_collect.py at ingest)
FLUSH_AT = 10_000

_buf: Dict[str, int] = defaultdict(int)
_pending = 0
_host = socket.gethostname().split(".")[0] or "host"
_shard = SHARD_DIR / f"{_host}-{os.getpid()}.jsonl"


def _check(kind: str) -> None:
    if kind not in KINDS:
        raise ValueError(f"unknown simcount kind {kind!r}; expected one of {KINDS}")


def flush() -> None:
    """Write the buffered counts to this process's shard (append, one line per kind)."""
    global _pending
    if not _buf:
        return
    SHARD_DIR.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y-%m-%dT%H:%M:%S")
    with open(_shard, "a", encoding="utf-8") as f:
        for kind, n in sorted(_buf.items()):
            if n:
                f.write(json.dumps({"ts": ts, "kind": kind, "n": int(n), "pid": os.getpid(), "host": _host}) + "\n")
        f.flush()
    _buf.clear()
    _pending = 0


def add(kind: str, n: int) -> None:
    """Count n battles of `kind` that this process has just run."""
    global _pending
    _check(kind)
    n = int(n)
    if n <= 0:
        return
    _buf[kind] += n
    _pending += n
    if _pending >= FLUSH_AT:
        flush()


atexit.register(flush)


def totals() -> Dict[str, Dict[str, int]]:
    """{kind: {'shards': n, 's1_reconstructed': m}} summed over every shard and the S1 file."""
    out: Dict[str, Dict[str, int]] = {k: {"shards": 0, "s1_reconstructed": 0} for k in KINDS}
    if SHARD_DIR.is_dir():
        for fp in sorted(SHARD_DIR.glob("*-*.jsonl")):
            for line in fp.open(encoding="utf-8"):
                try:
                    o = json.loads(line)
                except json.JSONDecodeError:
                    continue  # torn line from a killed process
                if o.get("kind") in out:
                    out[o["kind"]]["shards"] += int(o.get("n", 0))
    if S1_FILE.is_file():
        s1 = json.loads(S1_FILE.read_text())
        for kind, parts in s1.get("by_kind", {}).items():
            if kind in out:
                out[kind]["s1_reconstructed"] = int(sum(parts.values()) if isinstance(parts, dict) else parts)
    return out


def main() -> None:
    if len(sys.argv) >= 2 and sys.argv[1] == "total":
        t = totals()
        grand_shard = grand_s1 = 0
        print(f"{'kind':12s} {'shards (this S2 counter)':>26s} {'S1 reconstructed (lower bound)':>32s}")
        for k in KINDS:
            s, r = t[k]["shards"], t[k]["s1_reconstructed"]
            grand_shard += s
            grand_s1 += r
            print(f"{k:12s} {s:26,d} {r:32,d}")
        print(f"{'TOTAL':12s} {grand_shard:26,d} {grand_s1:32,d}")
        local = sum(t[k]["shards"] for k in KINDS if k not in ACTIONS_KINDS)
        actions = sum(t[k]["shards"] for k in ACTIONS_KINDS)
        s1 = sum(t[k]["s1_reconstructed"] for k in KINDS)
        print(f"[simcount] local S2/S3 counted: {local:,}")
        print(f"[simcount] Actions counted: {actions:,}")
        print(f"[simcount] S1 reconstructed (lower bound): {s1:,}")
        print(f"[simcount] GRAND TOTAL (S1 + S2/S3 local + Actions): {s1 + local + actions:,}")
    elif len(sys.argv) == 4 and sys.argv[1] == "add":
        add(sys.argv[2], int(sys.argv[3]))
        flush()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
