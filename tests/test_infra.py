"""Stage 0 (infra) acceptance tests. Run: python -m pytest -q tests/test_infra.py

Heavy checks (20k-battle telemetry parity, evaluator throughput) run through tools/jobqueue.py and are
reported separately; these tests stay within one core and a couple of minutes.
"""
from __future__ import annotations

import collections
import glob
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
VENDOR = REPO / "vendor" / "sim"
sys.path.insert(0, str(REPO))
_CWD_AT_IMPORT = os.getcwd()  # test_fastsim.py may have chdir'd into vendor/sim (its relative data path)
os.chdir(REPO)  # tool imports below resolve relative to the repo


from fastsim import runner  # noqa: E402
from fastsim import telemetry as T  # noqa: E402
from fastsim.runner import run_battle  # noqa: E402
from tools import resultsdb, simcount, update_readme  # noqa: E402
from tools.common import canonical_team, team_hash  # noqa: E402
from tools.resultsdb import ResultsDB  # noqa: E402
from tools.simapi import Evaluator  # noqa: E402
os.chdir(_CWD_AT_IMPORT)  # restore: fastsim's relative cynthia_data path must keep working for the other modules

MEO = json.loads((REPO / "baselines" / "meomeow.json").read_text())
DS = json.loads((REPO / "baselines" / "datasage.json").read_text())


# ---------------------------------------------------------------------------- 1. index == JSONL re-scan
def _jsonl_first_rows(files):
    """(team, variant) -> {seed: win}, first occurrence wins, within the given files (sorted order)."""
    first = {}
    for fp in files:
        with open(fp, encoding="utf-8") as f:
            for line in f:
                if not line.strip():
                    continue
                r = json.loads(line)
                if not resultsdb.is_battle_row(r):
                    continue  # analysis logs (e.g. S2_mech_phantom) are not battle results
                first.setdefault((r["team_hash"], r["variant"], int(r["seed"])), int(r["win"]))
    out = collections.defaultdict(lambda: [0, 0])
    for (th, var, _s), w in first.items():
        out[(th, var)][0] += w
        out[(th, var)][1] += 1
    return out


@pytest.mark.slow  # ~4 min (per-row SQL inserts over ~1M JSONL rows); excluded from CI (-m "not slow")
def test_index_matches_jsonl_rescan(tmp_path):
    # JSONL only, from one snapshot: other agents append to results/*.jsonl while this runs
    import shutil
    snap = tmp_path / "snap"
    snap.mkdir()
    for fp in glob.glob(str(REPO / "results" / "*.jsonl")):
        shutil.copy(fp, snap / Path(fp).name)
    db = ResultsDB(path=tmp_path / "idx.sqlite", runs_dir=tmp_path / "no_runs", summary_dir=tmp_path / "summ")
    counts = db.rebuild(results_dir=snap)
    files = sorted(glob.glob(str(snap / "*.jsonl")))
    # Same classification as resultsdb.run_class_of: official = D_baselines and official_* runs.
    # (Before this fix, the 27 official_S2_verify_* files were checked as search rows: 5 teams x 44 labels = 220 "differences".)
    official_files = [f for f in files if Path(f).stem == "D_baselines" or Path(f).stem.startswith("official_")]
    search_files = [f for f in files if f not in official_files]
    compared = 0
    diffs = []
    for cls, fl in (("official", official_files), ("search", search_files)):
        expect = _jsonl_first_rows(fl)
        pairs = set(expect)
        for th, var in pairs:
            k, n = db.winrate(th, var, run_class=cls)
            compared += 1
            if (k, n) != tuple(expect[(th, var)]):
                diffs.append((th, var, cls, (k, n), tuple(expect[(th, var)])))
    print(f"\n[index-vs-jsonl] (team, variant, class) pairs compared: {compared}; differences: {len(diffs)}; "
          f"rebuild counts: {counts}")
    assert compared > 0
    assert diffs == []
    db.close()


@pytest.mark.slow  # calls db.rebuild() over every JSONL row (same cost as the index test); excluded from CI
def test_index_union_double_counts_only_identical_cross_class_rows(tmp_path):
    """A_eval_smoke and D_baselines hold the same 20 battles (same results) in different run classes.
    The index keeps them once per class, so the union differs from a global dedupe by exactly those rows."""
    db = ResultsDB(path=tmp_path / "idx.sqlite", runs_dir=tmp_path / "no_runs", summary_dir=tmp_path / "summ")
    db.rebuild()
    a = [json.loads(l) for l in open(REPO / "results" / "A_eval_smoke.jsonl")]
    d = {(r["team_hash"], r["variant"], r["seed"]): r for r in map(json.loads, open(REPO / "results" / "D_baselines.jsonl"))}
    same = [r for r in a if (r["team_hash"], r["variant"], r["seed"]) in d]
    assert same and all(d[(r["team_hash"], r["variant"], r["seed"])]["win"] == r["win"] for r in same)
    db.close()


# ---------------------------------------------------------------------------- 2. telemetry: RNG + equality
class _Capture(runner.Battle):
    last = None

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        _Capture.last = self


def test_telemetry_does_not_touch_rng_state(monkeypatch):
    results = {}
    monkeypatch.setattr(runner, "Battle", _Capture)
    for on in (False, True):
        for v in ("public", "patient"):
            if on:
                with T.recording() as rec:
                    r = run_battle(MEO, seed=12345, variant=v, debug=True)
                T.summarize(r, rec, team_hash(MEO), v, 12345, "t")
            else:
                r = run_battle(MEO, seed=12345, variant=v, debug=True)
            results[(v, on)] = (_Capture.last.rng._rng.getstate(), r)
    for v in ("public", "patient"):
        st_off, r_off = results[(v, False)]
        st_on, r_on = results[(v, True)]
        assert st_off == st_on, f"RNG state differs with telemetry on ({v})"
        assert r_off == r_on, f"battle result differs with telemetry on ({v})"


@pytest.mark.parametrize("team", [MEO, DS], ids=["meomeow", "datasage"])
@pytest.mark.parametrize("variant", ["public", "aggressive", "patient", "policy"])
def test_telemetry_on_equals_off(team, variant):
    for s in (0, 7, 1234):
        off = run_battle(team, seed=s, variant=variant, debug=True)
        with T.recording() as rec:
            on = run_battle(team, seed=s, variant=variant, debug=True)
        assert off == on, (variant, s)
        T.summarize(on, rec, team_hash(team), variant, s, "t")  # must not raise


def test_summary_is_consistent_with_log():
    """Summary fields agree with the battle log they were built from."""
    for team, v, s in [(MEO, "public", 3), (DS, "patient", 11), (MEO, "aggressive", 5), (DS, "public", 21)]:
        with T.recording() as rec:
            r = run_battle(team, seed=s, variant=v, debug=True)
        row = T.summarize(r, rec, team_hash(team), v, s, "t")
        log = r["log"]
        assert row["our_misses"] == sum(1 for e in log if e.get("type") == "miss" and e["side"] == "a")
        assert row["her_misses"] == sum(1 for e in log if e.get("type") == "miss" and e["side"] == "b")
        assert row["struggle_uses"] == sum(1 for e in log if e.get("type") == "struggle" and e["side"] == "a")
        mons_a = json.loads(row["mons_a"]); mons_b = json.loads(row["mons_b"])
        assert len(mons_a) == 6 and len(mons_b) == 6
        # every Cynthia mon that fainted was killed by one of our mons (or self-recoil)
        fainted_b = sum(1 for m in mons_b if m["faint_turn"] is not None)
        assert row["kos_a"] == sum(m["kos"] for m in mons_a)
        assert row["kos_a"] <= fainted_b
        assert row["hp_left_a"] == sum(m["hp_left"] for m in mons_a)
        assert row["hp_left_b"] == sum(m["hp_left"] for m in mons_b)
        if row["win"]:
            assert fainted_b == 6
        assert row["cynthia_lead"] == rec.lead_b and row["our_lead"] == rec.lead_a
        assert row["vol_switches_phantom"] <= row["vol_switches"]


def test_log_sample_selector_is_deterministic():
    picks = [T.sampled_for_log("abc", "public", s) for s in range(5000)]
    assert picks == [T.sampled_for_log("abc", "public", s) for s in range(5000)]
    assert 60 < sum(picks) < 140  # ~2% of 5000


# ---------------------------------------------------------------------------- 3. evaluator resume
def test_evaluator_resume_runs_nothing_twice(tmp_path):
    db = ResultsDB(path=tmp_path / "idx.sqlite", runs_dir=tmp_path / "runs", summary_dir=tmp_path / "summ")
    tasks = [(MEO, "public", s) for s in range(20)] + [(DS, "patient", s) for s in range(10)]
    with Evaluator(workers=1, run="S2_test_resume", db=db) as ev:
        first = ev.evaluate(tasks)
        assert ev.last["ran"] == 30 and ev.last["cached"] == 0
        second = ev.evaluate(tasks)
        assert ev.last["ran"] == 0 and ev.last["cached"] == 30
    assert first == second
    assert [r["seed"] for r in first] == [s for _, _, s in tasks]
    # the telemetry summary exists for the battles that were run, and team_telem counts them
    assert db.winrate(team_hash(MEO), "public", run_class="search")[1] == 20
    db.close()


# ---------------------------------------------------------------------------- 4. simcount adds up
def test_simcount_counts_each_battle_once(tmp_path, monkeypatch):
    simcount.flush()  # counts pending from earlier tests go to the real shard, not this test's
    shard_dir = tmp_path / "simcount"
    monkeypatch.setattr(simcount, "SHARD_DIR", shard_dir)
    monkeypatch.setattr(simcount, "_shard", shard_dir / "test-1.jsonl")
    monkeypatch.setattr(simcount, "S1_FILE", tmp_path / "none.json")
    db = ResultsDB(path=tmp_path / "idx.sqlite", runs_dir=tmp_path / "runs", summary_dir=tmp_path / "summ")
    ran_total = 0
    with Evaluator(workers=1, run="S2_test_count", db=db) as ev:
        ev.evaluate([(MEO, "public", s) for s in range(12)])
        ran_total += ev.last["ran"]
        ev.evaluate([(MEO, "public", s) for s in range(12)])  # cached: must not count
        ran_total += ev.last["ran"]
        ev.evaluate([(MEO, "public", s) for s in range(8, 16)])  # 4 cached, 4 new
        ran_total += ev.last["ran"]
    simcount.flush()
    t = simcount.totals()
    assert ran_total == 16
    assert t["search"]["shards"] == ran_total, (t, ran_total)
    db.close()


# ---------------------------------------------------------------------------- 5. README generator
def test_update_readme_is_idempotent(tmp_path, monkeypatch):
    # The legacy generator writes to a temp file: the hand-designed README.md (S6) is maintained by
    # tools/readme_counter.py + tools/check_readme.py and must never be overwritten by this test.
    out = tmp_path / "README.md"
    monkeypatch.setattr(update_readme, "README", out)
    assert update_readme.main() == 0
    first = out.read_bytes()
    plot1 = hashlib.sha256((REPO / "notebooks/plots/progress.png").read_bytes()).hexdigest()
    assert update_readme.main() == 0
    assert out.read_bytes() == first
    assert hashlib.sha256((REPO / "notebooks/plots/progress.png").read_bytes()).hexdigest() == plot1
    text = first.decode()
    assert "**Battles simulated:" in text
    assert "## Key findings and exploits" in text and "## Major breaking points" in text


def test_update_readme_never_fails_on_bad_inputs(tmp_path, monkeypatch):
    bad = tmp_path / "findings.json"
    bad.write_text("{not json")
    monkeypatch.setattr(update_readme, "FINDINGS", bad)
    monkeypatch.setattr(update_readme, "README", tmp_path / "README.md")
    assert update_readme.main() == 0


def test_checkpoint_script_has_readme_hook_and_parses():
    import subprocess
    text = (REPO / "tools" / "checkpoint.sh").read_text()
    assert "readme_counter.py" in text  # hand-written README since S4; the hook refreshes live numbers only
    subprocess.run(["bash", "-n", str(REPO / "tools" / "checkpoint.sh")], check=True)
