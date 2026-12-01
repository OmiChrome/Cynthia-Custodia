#!/usr/bin/env python3
"""Persistent FIFO job queue: the ONLY way to run heavy simulation jobs (CPU rule: one heavy job at a time).

State is an append-only event log, checkpoints/jobqueue/events.jsonl:
  {"ev":"add","id":..,"name":..,"cmd":..,"prio":0,"ts":..} | {"ev":"start",...} | {"ev":"done","rc":0,...}
  | {"ev":"fail","rc":..} | {"ev":"cancel"}
A job that has "start" but no "done"/"fail" (runner died) is re-run on the next `run`. Jobs MUST be idempotent/resumable.
Order: lowest prio first, then FIFO. A failed job is retried up to --retries times, then left failed.

Usage:
  tools/jobqueue.py add --name NAME [--prio P] -- <shell command>     # enqueue (cwd = repo root)
  tools/jobqueue.py run [--forever] [--poll 10]                        # single runner (flock); logs in checkpoints/jobqueue/logs/
  tools/jobqueue.py status [--all]                                     # queued / running / done / failed
  tools/jobqueue.py cancel ID
  tools/jobqueue.py wait ID                                            # block until job ID finishes, print its rc
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
QDIR = REPO / "checkpoints" / "jobqueue"
EVENTS = QDIR / "events.jsonl"
LOGS = QDIR / "logs"
RUNLOCK = QDIR / "runner.lock"


def _append(ev: dict) -> None:
    QDIR.mkdir(parents=True, exist_ok=True)
    ev.setdefault("ts", time.strftime("%Y-%m-%dT%H:%M:%S"))
    with open(EVENTS, "a", encoding="utf-8") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        f.write(json.dumps(ev) + "\n")
        f.flush()
        os.fsync(f.fileno())
        fcntl.flock(f, fcntl.LOCK_UN)


def load() -> dict:
    jobs: dict = {}
    if not EVENTS.exists():
        return jobs
    for line in open(EVENTS, encoding="utf-8"):
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        j = jobs.setdefault(e["id"], {"id": e["id"], "state": "queued", "tries": 0})
        if e["ev"] == "add":
            j.update(name=e["name"], cmd=e["cmd"], prio=e.get("prio", 0), added=e["ts"], seq=len(jobs))
        elif e["ev"] == "start":
            j.update(state="running", started=e["ts"], tries=j["tries"] + 1)
        elif e["ev"] == "done":
            j.update(state="done", rc=e.get("rc", 0), finished=e["ts"])
        elif e["ev"] == "fail":
            j.update(state="failed", rc=e.get("rc"), finished=e["ts"])
        elif e["ev"] == "requeue":
            j.update(state="queued")
        elif e["ev"] == "cancel":
            j.update(state="cancelled")
    return jobs


def add(name: str, cmd: str, prio: int = 0) -> str:
    jid = time.strftime("%m%d%H%M%S") + "-" + uuid.uuid4().hex[:6]
    _append({"ev": "add", "id": jid, "name": name, "cmd": cmd, "prio": prio})
    return jid


def _next(jobs: dict, retries: int):
    cand = []
    for j in jobs.values():
        if "cmd" not in j:
            continue
        if j["state"] in ("queued", "running"):  # running here == orphaned by a dead runner (we hold the lock)
            cand.append(j)
        elif j["state"] == "failed" and j["tries"] <= retries:
            cand.append(j)
    cand.sort(key=lambda j: (j["prio"], j["seq"]))
    return cand[0] if cand else None


def run(forever: bool, poll: float, retries: int) -> None:
    QDIR.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    lockf = open(RUNLOCK, "w")
    try:
        fcntl.flock(lockf, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("[jobqueue] another runner is active; exiting")
        return
    lockf.write(str(os.getpid()))
    lockf.flush()
    while True:
        j = _next(load(), retries)
        if j is None:
            if not forever:
                print("[jobqueue] queue empty")
                return
            time.sleep(poll)
            continue
        _append({"ev": "start", "id": j["id"]})
        print(f"[jobqueue] start {j['id']} {j['name']}: {j['cmd']}", flush=True)
        t0 = time.time()
        with open(LOGS / f"{j['id']}.log", "a", encoding="utf-8") as log:
            log.write(f"\n=== {time.strftime('%F %T')} {j['cmd']}\n")
            log.flush()
            rc = subprocess.call(j["cmd"], shell=True, cwd=REPO, stdout=log, stderr=subprocess.STDOUT)
        _append({"ev": "done" if rc == 0 else "fail", "id": j["id"], "rc": rc, "sec": round(time.time() - t0, 1)})
        print(f"[jobqueue] {'done' if rc == 0 else 'FAIL'} {j['id']} rc={rc} {time.time()-t0:.0f}s", flush=True)


def status(show_all: bool) -> None:
    jobs = sorted(load().values(), key=lambda j: j.get("seq", 0))
    for j in jobs:
        if not show_all and j["state"] in ("done", "cancelled"):
            continue
        print(f"{j['id']}  {j['state']:9s} tries={j['tries']} prio={j.get('prio',0)}  {j.get('name','?')}: {j.get('cmd','')[:120]}")
    c = {}
    for j in jobs:
        c[j["state"]] = c.get(j["state"], 0) + 1
    print("[jobqueue]", c)


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="op", required=True)
    a = sub.add_parser("add"); a.add_argument("--name", required=True); a.add_argument("--prio", type=int, default=0)
    a.add_argument("cmd", nargs=argparse.REMAINDER)
    r = sub.add_parser("run"); r.add_argument("--forever", action="store_true"); r.add_argument("--poll", type=float, default=10)
    r.add_argument("--retries", type=int, default=1)
    s = sub.add_parser("status"); s.add_argument("--all", action="store_true")
    c = sub.add_parser("cancel"); c.add_argument("id")
    q = sub.add_parser("requeue"); q.add_argument("id")
    w = sub.add_parser("wait"); w.add_argument("id"); w.add_argument("--poll", type=float, default=5)
    args = ap.parse_args()
    if args.op == "add":
        cmd = args.cmd[1:] if args.cmd and args.cmd[0] == "--" else args.cmd
        print(add(args.name, " ".join(cmd), args.prio))
    elif args.op == "run":
        run(args.forever, args.poll, args.retries)
    elif args.op == "status":
        status(args.all)
    elif args.op == "cancel":
        _append({"ev": "cancel", "id": args.id})
    elif args.op == "requeue":
        _append({"ev": "requeue", "id": args.id})
    elif args.op == "wait":
        while True:
            j = load().get(args.id)
            if j and j["state"] in ("done", "failed", "cancelled"):
                print(j["state"], j.get("rc"))
                sys.exit(0 if j["state"] == "done" else 1)
            time.sleep(args.poll)


if __name__ == "__main__":
    main()
