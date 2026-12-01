"""Phase 4 infra tests for the Actions shard pipeline. Run: python -m pytest -q tests/test_shards.py

Covers: spec validation, the seed partition, shard union == single run, shard rows == the Evaluator (simapi),
artifact verification (missing shard, bad counts, coverage), idempotent ingest and simcount, minutes, the parity
gate, and workflow safety (pinned Python, no secrets, dispatch input only reaches env vars).
Everything here is small (about 1 core, seconds).
"""
from __future__ import annotations

import gzip
import hashlib
from collections import defaultdict
import io
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(REPO / "tools"))

import shard_run as SR  # noqa: E402
import shard_collect as SC  # noqa: E402
import actions_minutes as AM  # noqa: E402
import simcount  # noqa: E402
from resultsdb import ResultsDB  # noqa: E402
from simapi import Evaluator  # noqa: E402
from common import team_hash  # noqa: E402

MEO = json.loads((REPO / "baselines" / "meomeow.json").read_text())
MEO_TEAM = MEO["pokemon"] if isinstance(MEO, dict) else MEO


def _spec(tmp_path, **over):
    spec = {"name": "t_shard", "engine": "fast", "teams": [MEO_TEAM], "variants": ["public", "patient"],
            "seed_start": 500, "n": 5, "shards": 2}
    spec.update(over)
    p = tmp_path / "spec.json"
    p.write_text(json.dumps(spec))
    return p


# ---------------------------------------------------------------------------- spec validation
def test_valid_spec_loads_and_resolves_teams(tmp_path):
    spec = SR.load_spec(_spec(tmp_path))
    assert spec["_teams"][0][0]["species"] == MEO_TEAM[0]["species"].lower()
    assert spec["shards"] == 2


@pytest.mark.parametrize("over", [
    {"name": "../evil"},
    {"engine": "gpu"},
    {"variants": ["nonsense"]},
    {"variants": ["public", "public"]},
    {"variants": ["public_lead:mewtwo"]},
    {"variants": ["file:../../etc/passwd.json"]},
    {"shards": 21},
    {"shards": 6, "n": 5},
    {"n": 0},
    {"seed_start": -1},
    {"teams": [MEO_TEAM[:5]]},
    {"teams_file": "submission/team.json"},  # both teams and teams_file
])
def test_invalid_specs_are_rejected(tmp_path, over):
    spec = {"name": "t", "engine": "fast", "teams": [MEO_TEAM], "variants": ["public"],
            "seed_start": 1, "n": 4, "shards": 1}
    spec.update(over)
    p = tmp_path / "s.json"
    p.write_text(json.dumps(spec))
    with pytest.raises(SR.SpecError):
        SR.load_spec(p)


def test_strict_mode_only_accepts_repo_jobs_specs(tmp_path):
    with pytest.raises(SR.SpecError):
        SR.load_spec(_spec(tmp_path), strict=True)  # outside the repo
    with pytest.raises(SR.SpecError):
        SR.load_spec("jobs/../submission/team.json", strict=True)
    spec = SR.load_spec("jobs/smoke.json", resolve_teams=False, strict=True)
    assert spec["name"] == "smoke"


def test_every_committed_job_spec_plans(tmp_path):
    for fp in sorted((REPO / "jobs").glob("*.json")):
        spec = SR.load_spec(fp.relative_to(REPO).as_posix(), resolve_teams=False, strict=True)
        assert 1 <= spec["shards"] <= SR.MAX_SHARDS


# ---------------------------------------------------------------------------- partition
@pytest.mark.parametrize("n,of", [(400, 4), (7, 3), (5, 5), (1, 1), (101, 20)])
def test_shards_partition_the_seed_range(n, of):
    spec = {"seed_start": 30_000_000, "n": n}
    seen = []
    for i in range(of):
        seen += list(SR.shard_range(spec, i, of))
    assert seen == list(range(30_000_000, 30_000_000 + n))


def test_shard_union_equals_single_run(tmp_path):
    spec = SR.load_spec(_spec(tmp_path, n=6, shards=2, variants=["public", "public_lead:gastrodon"]))
    one = tmp_path / "one"
    SR.run_shard(spec, 0, 1, 1, one)
    rows_one = [json.loads(l) for l in gzip.open(one / "rows.jsonl.gz", "rt")]
    rows_two = []
    for i in range(2):
        d = tmp_path / f"two{i}"
        SR.run_shard(spec, i, 2, 1, d)
        rows_two += [json.loads(l) for l in gzip.open(d / "rows.jsonl.gz", "rt")]
    key = lambda r: (r["team_hash"], r["variant"], r["seed"])  # noqa: E731
    assert sorted(rows_one, key=key) == sorted(rows_two, key=key)
    assert len(rows_one) == 6 * 2


def test_resume_skips_a_finished_shard(tmp_path):
    spec = SR.load_spec(_spec(tmp_path))
    d = tmp_path / "s0"
    first = SR.run_shard(spec, 0, 2, 1, d)
    again = SR.run_shard(spec, 0, 2, 1, d)
    assert first == again  # meta returned unchanged, nothing re-run


def test_shard_rows_match_the_evaluator(tmp_path):
    """The Actions path (shard_run, workers) and the local Evaluator (simapi) give identical battles."""
    spec = SR.load_spec(_spec(tmp_path, n=4, shards=1, variants=["public", "public_lead:gastrodon"]))
    d = tmp_path / "s"
    SR.run_shard(spec, 0, 1, 2, d)  # two workers: exercises the pool path too
    rows = {(r["team_hash"], r["variant"], r["seed"]): r for r in
            (json.loads(l) for l in gzip.open(d / "rows.jsonl.gz", "rt"))}
    db = ResultsDB(path=tmp_path / "idx.sqlite", runs_dir=tmp_path / "runs", summary_dir=tmp_path / "summ")
    tasks = [(MEO_TEAM, v, s) for v in ["public", "public_lead:gastrodon"] for s in range(500, 504)]
    with Evaluator(workers=1, run="S3_test_shards_eval", telemetry=False, db=db) as ev:
        got = ev.evaluate(tasks)
    th = team_hash(MEO_TEAM)
    assert len(got) == len(rows) == 8
    for r in got:
        k = (th, r["variant"], r["seed"])
        assert rows[k]["win"] == r["win"] and rows[k]["turns"] == r["turns"] and rows[k]["end_reason"] == r["end_reason"]


# ---------------------------------------------------------------------------- verification
def _artifact(shard_dir: Path) -> dict:
    """Zip a shard directory the way upload-artifact does, then read it back through the collector."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for f in ("meta.json", "rows.jsonl.gz"):
            zf.write(shard_dir / f, f)
    return SC.read_artifact_zip(buf.getvalue(), shard_dir.parent / ("unz-" + shard_dir.name))


def _run_all(tmp_path, spec_path, of):
    spec = SR.load_spec(spec_path)
    arts = []
    for i in range(of):
        d = tmp_path / f"art{of}-{i}"
        SR.run_shard(spec, i, of, 1, d)
        arts.append(_artifact(d))
    return spec, arts


def test_verify_accepts_a_complete_run(tmp_path):
    spec, arts = _run_all(tmp_path, _spec(tmp_path, n=5, shards=2), 2)
    s = SC.verify_shards(arts, spec)
    assert s["battles"] == 5 * 2 and s["of"] == 2


def test_verify_rejects_a_missing_shard(tmp_path):
    spec, arts = _run_all(tmp_path, _spec(tmp_path, n=5, shards=2), 2)
    with pytest.raises(SC.CollectError, match="missing"):
        SC.verify_shards(arts[:1], spec)


def test_verify_rejects_a_truncated_shard(tmp_path):
    spec, arts = _run_all(tmp_path, _spec(tmp_path, n=5, shards=2), 2)
    arts[1]["rows"] = arts[1]["rows"][:-1]
    with pytest.raises(SC.CollectError, match="rows="):
        SC.verify_shards(arts, spec)


def test_verify_rejects_coverage_different_from_the_spec(tmp_path):
    spec, arts = _run_all(tmp_path, _spec(tmp_path, n=5, shards=2), 2)
    spec["seed_start"] += 1  # the artifacts were made for seeds 500.., not 501..
    with pytest.raises(SC.CollectError):
        SC.verify_shards(arts, spec)


def test_verify_rejects_duplicate_rows(tmp_path):
    spec, arts = _run_all(tmp_path, _spec(tmp_path, n=5, shards=2), 2)
    arts[0]["rows"][1] = dict(arts[0]["rows"][0])
    arts[0]["meta"]["battles"] = len(arts[0]["rows"])
    with pytest.raises(SC.CollectError):
        SC.verify_shards(arts, spec)


# ---------------------------------------------------------------------------- ingest, counting, minutes
def test_ingest_once_and_count_actions(tmp_path, monkeypatch):
    simcount.flush()
    shard_dir = tmp_path / "simcount"
    monkeypatch.setattr(simcount, "SHARD_DIR", shard_dir)
    monkeypatch.setattr(simcount, "_shard", shard_dir / "test-actions.jsonl")
    monkeypatch.setattr(simcount, "_buf", defaultdict(int))
    spec, arts = _run_all(tmp_path, _spec(tmp_path, n=5, shards=2), 2)
    summary = SC.verify_shards(arts, spec)
    db = ResultsDB(path=tmp_path / "idx.sqlite", runs_dir=tmp_path / "runs", summary_dir=tmp_path / "summ")
    ledger = tmp_path / "ingested.json"
    new = SC.ingest(summary, 111, "abc123", ingested_path=ledger, db=db)
    assert new == 10
    assert SC.ingest(summary, 111, "abc123", ingested_path=ledger, db=db) == 0  # same run id: nothing new
    db.close()
    simcount.flush()
    totals = simcount.totals()
    assert totals["actions"]["shards"] == 10
    assert json.loads(ledger.read_text())["111"]["new"] == 10
    assert simcount.KINDS[-1] == "actions"


def test_minutes_sum_job_durations_and_are_idempotent(tmp_path):
    jobs = [
        {"started_at": "2026-12-01T10:00:00Z", "completed_at": "2026-12-01T10:30:00Z"},
        {"started_at": "2026-12-01T10:00:00Z", "completed_at": "2026-12-01T10:12:30Z"},
        {"started_at": None, "completed_at": None},  # never ran: 0
    ]
    assert AM.job_minutes(jobs) == pytest.approx(42.5)
    path = tmp_path / "minutes.jsonl"
    assert AM.record_minutes(7, "smoke", "sha", path=path, jobs=jobs) == pytest.approx(42.5)
    assert AM.record_minutes(7, "smoke", "sha", path=path, jobs=[]) == pytest.approx(42.5)  # already logged
    assert AM.total_minutes(path) == {"runs": 1, "minutes": 42.5}


# ---------------------------------------------------------------------------- parity gate
def test_parity_cases_cover_all_label_kinds():
    cases = SR.parity_cases(40, 900_000)
    labels = {c[1] for c in cases}
    assert set(SR.OFFICIAL) <= labels
    assert f"file:{SR.PARITY_FILE_CONFIG}" in labels and SR.PARITY_LEAD in labels
    assert len(cases) == 40


def test_parity_gate_passes_on_a_small_sample(capsys):
    assert SR.run_parity(n=12, seed_base=900_000) == 0
    assert "mismatches: 0" in capsys.readouterr().out


def test_hash_of_full_result_detects_one_changed_field():
    from variants_ext import run_any
    a = run_any(MEO_TEAM, "public", 3, "fast", debug=True)
    b = json.loads(json.dumps(a))
    assert SR._full_hash(a) == SR._full_hash(b)
    b["log"][-1] = {**b["log"][-1], "extra": 1}
    assert SR._full_hash(a) != SR._full_hash(b)


# ---------------------------------------------------------------------------- workflows and scripts
def test_workflows_parse_and_follow_the_brief():
    import yaml
    ci = yaml.safe_load((REPO / ".github/workflows/ci.yml").read_text())
    shard = yaml.safe_load((REPO / ".github/workflows/shard.yml").read_text())
    assert ci[True]["pull_request"]["branches"] == ["main"]
    assert "claude/lucid-pascal-1zhtkj" in ci[True]["push"]["branches"]
    assert "workflow_dispatch" in shard[True]
    assert shard["jobs"]["shard"]["strategy"]["matrix"]["shard"] == "${{ fromJSON(needs.plan.outputs.matrix) }}"
    for wf in (ci, shard):
        assert wf["permissions"] == {"contents": "read"}
    steps = [s for s in ci["jobs"]["test"]["steps"] if "setup-python" in s.get("uses", "")]
    assert steps and steps[0]["with"]["python-version"] == "3.13"


def test_workflows_never_reference_secrets_and_keep_dispatch_input_out_of_scripts():
    for name in ("ci.yml", "shard.yml"):
        text = (REPO / ".github/workflows" / name).read_text()
        assert "secrets." not in text
    text = (REPO / ".github/workflows/shard.yml").read_text()
    # the dispatch input reaches the shell only through env vars, never through ${{ }} in a run: line
    for line in text.splitlines():
        if line.strip().startswith("run:") and "inputs." in line:
            raise AssertionError(f"dispatch input interpolated into a shell line: {line}")


def test_pr_merge_script_parses_and_refuses_force_push():
    subprocess.run(["bash", "-n", str(REPO / "tools" / "pr_merge.sh")], check=True)
    text = (REPO / "tools" / "pr_merge.sh").read_text()
    assert "--force" not in text and " -f " in text and "merge_method=squash" in text


def test_simcount_total_reports_local_actions_and_grand_total():
    out = subprocess.run([sys.executable, str(REPO / "tools" / "simcount.py"), "total"],
                         capture_output=True, text=True, check=True).stdout
    assert "local S2/S3 counted" in out and "Actions counted" in out and "GRAND TOTAL" in out
    assert re.search(r"^actions\s", out, re.M)
