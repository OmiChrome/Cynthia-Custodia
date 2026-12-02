![header](../../assets/docs/parity.png)

# Workstream A: fastsim speed and parity

Agent A, session 1. All numbers come from this repo's tools. The commands to reproduce them are at the end.

## 1. Bottom line

- `fastsim/` is a copy of `vendor/sim/engine` with only behavior-preserving changes. It is about **13.8x faster than stock on CPython 3.13** (7.3 ms vs 101 ms per battle, measured interleaved on the same core and seeds, debug=False, while the box was loaded at about 5.5 on 4 cores). That is about **490k battles/hour/core** under contention, and more on an idle core.
- **Parity:** 11,000 battles compared bit-for-bit, **0 mismatches**: seeds 0–199 × 5 teams × (8 official variants + 3 synthetic configs passed as a dict or a path). The comparison covers the full `debug=True` log and every result field. **Full gate (seeds 0–1999 × 5 teams × 8 variants + 0–299 × 3 synthetic configs): 84,500 battles, 0 mismatches** (finished 2026-12-01; `python tools/parity.py summary`).
- **PyPy 3.11 (portable tarball) works and its RNG matches CPython,** but fastsim is slower under PyPy (14.9 ms vs 7.3 ms). The stock engine is 2x faster under PyPy than under CPython, which is still about 7x slower than CPython fastsim. **Recommendation: CPython + fastsim.** No Rust port is needed at this stage: the brief's threshold of about 100k battles/hour is exceeded about 20x on 4 cores.

## 2. Profile of the stock engine (cProfile, MEOMEOW and DataSage × public/aggressive/patient, 8 seeds each)

| Function (cumulative) | Share of time | Note |
|---|---|---|
| `baseline_policy.choose_move` (our pilot, depth-1 SearchAgent) | 73% | Cynthia's `choose_move` is 24% |
| `ai_core.expected_damage` | 72% | about 670 calls per battle, each running 32 `calculate_damage` calls (16 rolls × crit/no-crit) |
| `damage.calculate_damage` | 68% | **about 20,600 calls per battle** (the brief says 21k) |
| `ai_core.compute_matchup` | 50% | called by `should_tactical_switch` on BOTH sides every turn, and by switch scoring |
| `copy.deepcopy` (in `simulate_turn_outcome`) | 16% | 3 deep copies per simulated node |
| `stats.calc_stats` / `TypeChart.effectiveness` | about 9% / 14% (self + `strip`/`lower`) | recomputed inside every damage call |
| `load_all` | about 1 s per process | the vendor loads 4 identical GameData copies (runner, baseline, cynthia, ai_core) |

Stock speed (CPython 3.13, 1 core, idle): 60–110 ms/battle. This is slower than the 0.05–0.10 s in STATE.md because this box is loaded; the ratio in section 4 is what counts. `time_budget_ms` is **never read** (grep: it is only defined in `ai_config.py` / `baseline_policy.py` and mentioned in a docstring). The search counts nodes only, so results do not depend on machine speed (confirmed).

## 3. Parity

Gate: `tools/parity.py`. For every (team, variant, seed) it compares sha256 (canonical JSON, sort_keys) of the **whole result dict** (winner, turns, end_reason, survivors_hp, first_faint_a/b, policy_fallbacks, variant, log) and of the **debug=True log** separately. Vendor references are computed once and stored compactly in `checkpoints/parity/vendor_ref.jsonl` (resumable). Per-battle checks are in `checkpoints/parity/check*.jsonl`.

Teams: `baselines/meomeow.json`, `baselines/datasage.json`, `baselines/example_best_team.json`, plus 2 random legal teams generated with `random.Random(20261130)` and validated by `engine/validator.py`: `tests/fixtures/rand_a.json` (has fissure, sheer-cold, double-slap, bullet-seed, giga-drain, double-edge) and `tests/fixtures/rand_edge.json` (biased toward edge cases: head-smash, take-down, double-edge, rock-blast, sonic-boom, swift, stone-edge, focus-blast, blizzard, thunder).

Synthetic Cynthia configs (custom-variant code path), in `tests/fixtures/`:
- `synth_dict`: all-Dragon team, defensive style, shuffle_lead, closer = dragonite; passed to fastsim as a **dict**.
- `synth_search`: public team, `search_depth=2`, `node_budget=120`, `p_predict=0.5`. This runs Cynthia's SearchAgent at depth 2, which exercises the copy-on-write state copy on simulated states. Passed as a **path**.
- `synth_aggro`: Steel team with Garchomp, aggressive style, reversed lead_order, includes `hidden-power`. Passed as a **path**.

On the vendor side, custom configs run via `tools/parity.py:vendor_run_cfg`. That is a copy of the vendor runner loop with `CynthiaBot(variant=cfg["variant"], config_path=...)`, the same convention as `tools/custom_variant.py`.

### Result: seeds 0–199 (CPython 3.13)

| team | public | offensive | defensive | speed | status | policy | aggressive | patient | synth_dict | synth_search | synth_aggro |
|---|---|---|---|---|---|---|---|---|---|---|---|
| datasage | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 |
| example | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 |
| meomeow | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 |
| rand_a | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 |
| rand_edge | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 | 200/200 |

**11,000 / 11,000 identical.** Full gate (seeds 0–1,999 × 5 × 8 = 80,000, plus 0–299 × 5 × 3 synthetic): see section 3b (status is also in STATE.md).

### 3b. Full gate status
Started 2026-11-30 about 23:20 UTC as a detached job (2 workers): `tools/parity.py run --seeds 0:2000 --chunk 50`, then `--seeds 0:300 --custom`. The log is in `checkpoints/parity_full.log` and the per-battle checks are appended to `checkpoints/parity/check.jsonl`. At about 13 battles/s on the loaded box, it needs about 1.5 h. It is resumable: re-running the same command skips battles that already passed. Check with `python tools/parity.py summary`.

### PyPy gate (seeds 0–199, all 5 teams × 11 configs)
Under PyPy 3.11.13, **both** the vendor engine and fastsim were re-run and compared with the CPython vendor reference: **11,000 / 11,000 identical for each engine, 0 mismatches** (`checkpoints/parity/check_pypy.jsonl`).

`tests/test_fastsim.py` (pytest, 29 tests, about 11 s) re-checks a few seeds per variant and team, the dict and path custom variants, an illegal team (identical error dict), and `run_battle_teams`.

## 4. Speed (tools/bench.py: vendor and fast interleaved per battle, same core, same seeds, debug=False)

Seeds 50000–50014 × {MEOMEOW, DataSage}, so n=30 per variant. Box load was about 5.5 on 4 cores (other agents running), so the absolute times are inflated; the ratio is robust.

| variant | CPython vendor ms | CPython fast ms | ratio | PyPy vendor ms | PyPy fast ms |
|---|---|---|---|---|---|
| public | 105.4 | 7.92 | 13.3x | 53.3 | 20.1 |
| offensive | 94.2 | 7.06 | 13.3x | 47.0 | 17.0 |
| defensive | 129.1 | 9.09 | 14.2x | 56.7 | 14.9 |
| speed | 113.7 | 7.94 | 14.3x | 43.7 | 12.0 |
| status | 95.1 | 6.56 | 14.5x | 40.4 | 12.7 |
| policy | 111.0 | 7.64 | 14.5x | 48.2 | 16.6 |
| aggressive | 69.7 | 5.57 | 12.5x | 41.9 | 12.1 |
| patient | 91.6 | 6.72 | 13.6x | 57.0 | 14.1 |
| **all** | **101.2** | **7.31** | **13.8x** | **48.5** | **14.9** |

Throughput projection (CPython fastsim, at the loaded-box rate of 136.7 battles/s/core):
- **About 490k battles/hour/core, about 1.97M/hour on 4 cores.** An idle core is faster: 4–6 ms/battle was measured earlier, which is about 600–900k/hour/core.
- Kaggle 4 vCPU: expect about 1.5–2M battles/hour per session if its vCPUs match this box. Measure there with `python tools/bench.py --engines fast`.
- With `tools/eval.py`: 1,000 seeds × 3 Tier-1 variants for one team takes about 11 s on 2 workers.

Memory: after 400 mixed battles the memo tables hold about 8k pre-damage and 4k expected-damage entries (RSS 34 MB). Stat stages never change in this engine, so the key space is about species × moves. The caps (500k/300k entries, cleared when reached) are far away.

## 5. PyPy

- `pypy3.11-v7.3.20-linux64.tar.bz2` from downloads.python.org (sha256 `1410db3a…ccb3e`) runs from the scratchpad; nothing is installed system-wide.
- `random.Random(int)` and `random.Random("lead-public-7")` (string seeding, sha512 path) produce the same sequences as CPython: checked directly, and by the parity gate below.
- Speed: PyPy runs the stock engine 2.1x faster than CPython, but it runs fastsim 2x **slower** than CPython does: the memo-dict-heavy code gains little from the JIT. Not worth using.
- PyPy parity gate (vendor under PyPy AND fastsim under PyPy, each vs the CPython vendor reference, seeds 0–199, all teams and variants): **11,000 battles, 0 mismatches.** PyPy is therefore a valid ground-truth runner if ever needed (for example, a 2x faster vendor/sim for Phase 4 holdout runs).

## 6. What fastsim changes

See `fastsim/README.md`. In short:
- Damage steps 1–4 are memoized on a key that holds every input they read (species stats and types, move fields, the stages actually read, burn, crit, level, config and chart). Roll, STAB and effectiveness are applied per call with the original float/floor order.
- `expected_damage` is memoized whole.
- `calc_stats`, `stage_multiplier` and type effectiveness are memoized.
- Unused stats dicts are not built.
- In `simulate_turn_outcome`, deepcopy is replaced by copy-on-write: only the containers it mutates are copied.
- One shared GameData per process; variant JSON text is cached; validation is memoized.

Nothing touches the RNG or the arithmetic.

Memo keys never include move lists (each key holds one move's fields), so move-slot order, which matters per B's finding 1, is untouched. The validation memo key is `json.dumps(team)`, which preserves list order.

## 7. Notes for other workstreams

- Stock observations: the engine applies **no secondary effects at all** (no ailments, stat changes or flinch; `battle.py` only does damage, drain and recoil), and there are no status moves among the supported ones. As a result, stat stages are always 0.
- `should_tactical_switch` runs for our baseline pilot too: `SearchAgent.select_action` adds the tactical switch as a candidate. So **our pilot can switch voluntarily**, not only on faints (for B to confirm).
- `tools/common.done_keys` re-reads every results file on each `evaluate()` call. That is fine now, but it will get slow at millions of rows (Phase 3: keep an in-memory index, or one file per run).

## Reproduce

```bash
python tools/parity.py fixtures                                   # regenerate fixtures (deterministic)
python tools/parity.py run --seeds 0:200 --workers 2              # official variants
python tools/parity.py run --seeds 0:200 --workers 2 --custom     # synthetic configs
python tools/parity.py run --seeds 0:2000 --workers 2             # full gate (resumable)
python tools/parity.py summary
PYPY=/path/to/pypy3; $PYPY tools/parity.py run --seeds 0:200 --tag pypy --vendor-too
python tools/bench.py --n 15 --json reports/A_bench/bench_cpython.json
$PYPY tools/bench.py --n 15 --warmup 60 --json reports/A_bench/bench_pypy.json
python -m pytest -q tests/test_fastsim.py
```

Credits: the successive-halving and other search references are in the brief. This workstream uses only the Python standard library and PyPy.
