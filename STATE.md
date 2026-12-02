# STATE.md: single source of truth

## ✅ PROJECT COMPLETE (2026-12-02)
- **Final team: `e96a4919c79cee4d`** (`submission/team.json` = `team_allrounder.json`): Slaking / Marill / Garchomp / Delibird / Gliscor / Azurill, cost 40, LEGAL.
- **Holdout (original vendor/sim, seeds 20,000,000+, 50,000 per variant):** L **96.51%**, public 89.86 [89.59, 90.12], aggressive 99.98, patient 99.67; R 86.12.
- Session 4 (last targeted search, `docs/reports/SESSION4.md`): the Roserade-answer filler race (4,779 candidates) and the exhaustive filler move order (13,824) found nothing better; e96a49 stays.
- **Battles simulated: 98,754,175** (Actions 78,061,580; 5,246 Actions minutes over 36 runs).
- Session 5 (`docs/reports/SESSION5.md`): on 100 fresh unseen opponents, e96a49 scores **G 72.29%** (worst quarter 18.99%). The best finalist gains only +0.76 pp (< 1 pp bar), so e96a49 stays final. All commits are now co-authored by OmiChrome (`docs/COMMITS.md`).
- Session 6 (policy backup + redesign): `submission/policy.py` is self-contained, sandbox-valid and tuned on Actions. Holdout (vendor/sim, seeds 50M+, 20k/variant): **P 84.99%** with `submission/team_with_policy.json` (a46047), 83.99% with e96a49, 78.30% with no policy; MEOMEOW's policy 84.24% (tie with ours on e96a49), DataSage's 71.59%. Details: `docs/POLICY.md`. Team-only `submission/team.json` (e96a49, L 96.51) stays primary. README redesigned in the poster theme; all numbers come from `assets/stats.json` (`tools/build_stats.py`, checked by `tools/check_readme.py`). Team space 1.27e47 (exact in assets/combinatorics.json); 53,235 unique teams simulated. **Battles: 102,809,177.**
- Reports moved to `docs/reports/` (the `reports` symlink keeps old paths working). README: run `tools/readme_counter.py` and `tools/make_charts.py`.


Last update: 2026-12-01 (session 2 = Phase 3, orchestrator)

## Session 2 scope (Phase 3)
Find the best team. Plan: `reports/PHASE3_PLAN.md` (objectives L and R, gates, stages 0-8). Sub-agents (Haiku, effort high) are defined in `.claude/agents/`. Session 1 (Phases 0-2) is DONE: `reports/SESSION1.md`.

**Heavy jobs only via `tools/jobqueue.py`** (one at a time). Runner: `setsid nohup python3 tools/jobqueue.py run --forever --poll 5 >> checkpoints/jobqueue/runner.log 2>&1 &` (restart it if `pgrep -af 'jobqueue.py run'` is empty). Status: `tools/jobqueue.py status`.

## Provenance
| Item | SHA256 |
|---|---|
| Upload `Cynthia_X_Custodia.zip.zst` | `6812dc4e5119890e6e77d94fbf137f915dbc1772b3ff93da05a600083959ddf2` |
| `CynthiaXCustodia.zip` (decompressed, extracted to `vendor/sim/`) | `174d4596c7f96a5293733397bc8ad329e95683642a032ee57b365ddd47df5562` |
| Upload `cynthia_data.zip` (newer data, in `data/cynthia_data_v2/`) | `7f712d1feda67af17113281c447dfb7076a5590a4d2de005b25d18414781eb9e` |

- `vendor/sim/` holds 35,578 files, committed with `git add -f` because its own `.gitignore` would hide `variants_private/` etc. Per-file hashes are in `vendor/SIM_MANIFEST.sha256`. Run `tools/verify_vendor.sh` to check that it is unchanged.
- `data/cynthia_data_v2/` differs from `vendor/sim/cynthia_data/` only in `learnsets.csv` and `DATA_NOTES.md`. v2 is pre-filtered to supported moves: it drops 19,450 rows, **all of them unsupported moves (verified)**, so team legality is unchanged.
- Baselines: `baselines/meomeow.json` (shiroanon/meomeow @ 17f0e67), `baselines/datasage.json` (DataSage-Parth/cynthia-gauntlet @ 1614264), `baselines/example_best_team.json`.

## How to run (ground truth)
```python
import sys; sys.path.insert(0, "vendor/sim")
from engine.runner import run_battle
r = run_battle(team, seed=s, variant="public")   # NEVER pass policy=
```

## Corrections to CLAUDE.md (trust the code)
- `variants_private/aggressive.json` and `patient.json` have **no `level`, `search_depth` or `node_budget`**, so `CynthiaBot` uses the defaults `level=1`, `search_depth=0`, `node_budget=500` (not level 6). `style="aggressive"` **never tactically switches** (`cynthia.py`: `self.style != "aggressive"`). Both have `shuffle_lead=false`.
- The rulebook in the zip says 100 battles (34/33/33) per final evaluation. The brief's 1000×3 is our measurement protocol; the score is the same expectation (mean win rate).
- The repo `OmiChrome/Cynthia-Custodia` was **public** at session start. The proxy refuses settings writes, so the user was asked to make it private. `tools/checkpoint.sh` refuses to push while it is public.

## Infra
- Local machine: 4 cores, 15 GB RAM, CPython 3.13. No PyPy installed.
- Stock sim speed (CPython 3.13, 1 core): 0.05–0.10 s/battle (MEOMEOW/DataSage, 20 seeds × 3 variants).
- Kaggle CLI is authenticated (user `omichrome`) through `KAGGLE_API_TOKEN`. Colab CLI is present.
- **`engine.data.load_all()` reads `cynthia_data` relative to the CWD**: chdir to `vendor/sim` (or pass an absolute `data_dir`) before running battles.
- Kaggle: `kaggle/pack.sh` uploads code to the PRIVATE dataset `omichrome/cynthia-code`; `kaggle/launch.sh <slug> none|TpuV5E8 "<cmd>"` runs a job; fetch with `kaggle kernels output omichrome/<slug> -p <dir>`.
- Kaggle CPU kernel (probe 2026-11-30): 4 vCPU = 2 physical cores (HT), 31 GB RAM, Xeon 2.20GHz, py3.13. Stock vendor sim (MEOMEOW, T1 mix): 6.1 battles/s on 1 worker, **11.9/s on 4 workers (~43k/h)** vs 45/s (~160k/h) on this 4-core box. A Kaggle CPU session ≈ 1/4 of local throughput.
- Kaggle CPU + fastsim: 96 battles/s (1 worker), 225/s (4 workers) ≈ 810k/h per session. This box + fastsim (idle): 179/s per core, **751/s on 4 workers ≈ 2.7M/h**.
- Kaggle TPU v5e-8 probe (`omichrome/probe-tpu`): still QUEUED after 5+ h; no data, 0 TPU hours used.
- 2026-11-30: results/*.jsonl re-keyed to order-sensitive team_hash v2 (`tools/migrate_hash.py`, rows carry "hv":2). J recomputed on v2: identical to D's v1 numbers.
- Checkpointing: `tools/checkpoint.sh "msg"` (flock-serialized, pull --rebase --autostash, 4 push retries, privacy guard).

## Workstreams (each agent edits ONLY its own section below)

### A. Speed & parity
status: DONE. **fastsim parity: PASS (FULL, N=84,500 = seeds 0-1999 x 5 teams x 8 official + 0-299 x 3 synthetic, 0 mismatches; orchestrator spot-check 720 more, 0 mismatches)**. Earlier prelim: (N=11,000 = seeds 0-199 x 5 teams x (8 official + 3 synthetic dict/path configs), 0 mismatches on the full debug log + all result fields)**. Also PASS under PyPy 3.11 (vendor AND fastsim vs the CPython reference, 11,000, 0 mismatches). Full gate finished 2026-12-01 (`checkpoints/parity_full.log`, `python tools/parity.py summary`).
- Use: `from fastsim.runner import run_battle` (same API as vendor; `variant` may also be a JSON path or a dict), `run_battle_teams(team_a, team_b, seed, variant_cfg)` for unvalidated 1v1/2v2. Docs: `fastsim/README.md`. Works from any CWD.
- Speed: 13.8x vs stock on CPython (7.3 vs 101 ms/battle on a loaded box; about 490k battles/h/core). PyPy: stock 2x faster, fastsim slower -> use CPython+fastsim. Report: `reports/parity.md`.
- Eval CLI: `tools/eval.py --team X.json --variants tier1 --n 1000 --seed-start S --workers 2 --out results/<agent>_<run>.jsonl` (resumable via common.done_keys, CRN, Wilson CI; `file:path.json` variants; `--engine vendor` for ground truth).
- Tests: `pytest tests/test_fastsim.py`. Memo keys never involve move lists (move-slot order preserved).

### B. Exploit auditor
status: DONE (vendor/sim, seeds 0-299) -> reports/exploits.md, scripts tools/exploits/, results/B_*.jsonl
- Pilot is HP-blind (Cynthia mons = 100-HP dummies): picks argmax min(E,100), ties -> lowest move slot. Move order matters (Slaking slots reversed in DS: -3.3 pp mean, -10.7 pp patient, z=-4.9).
- Phantom-KO bug (missing current_hp -> 0): the pilot DOES tactically switch (no cooldown) and skips non-KO priority when doomed. What-if no-switch: MEO patient 75%->38%, DS patient 77%->83% => bench/pivot design is a big lever.
- No secondary effects exist (no status/stages/flinch); 201 supported moves, 0 status moves. E-Speed is +2 (data), Feint = 50BP +2. Patient Cynthia's switching costs DS 13 pp (z=+4.0); public switching ~ns.
- CAUTION for A/E: common.team_hash ignores move order inside a mon -> caches must also key on exact order (paired.py uses order_key).

### C. Candidates & 1v1 matchups
status: DONE (session 1). Report: `reports/candidates.md`.
- `data/candidates.json`: 458 legal species (validator rules), 15 cannot field 4 legal moves (Magikarp, Ditto, Unown, Wobbuffet, Smeargle, ...). **83 kept species / 292 sets** (2-5 per species, stored in PILOT ORDER: keep the move order). 360 pruned, each with its best set and the species that covers it. Pruning = epsilon-frontier on a deterministic expected-duel model (Spearman 0.87 vs the real 1v1), then every pruned species was re-checked in real 1v1 and 9 were rescued (`tools/candidates.py:RESCUED`).
- `data/matchups_1v1.parquet` (+ `.csv.gz`, `data/matchups_1v1_setsummary.csv`): fastsim N=200 per cell, seeds 300000-300199 (CRN), 292 sets x 43 opponent mons (public, aggressive, patient, Giratina, and the Tier-2 public-team variants) + 369 pruned-validation sets x 19. There is also a vendor N=40 ground-truth block for the first 257 sets (`engine == "vendor"`). 1v1 fastsim vs vendor parity: 150 cells x 40, 0 mismatches.
- Tools: `tools/onevone.py` (1v1 on vendor or fast), `tools/matchups.py run|build|report` (resumable, `--shard i/k`, `--workers`, `--source pruned`). Live cells go to `checkpoints/C_1v1_live/` and are merged into `checkpoints/C_1v1/` when a run ends.
- Top 1v1 (Tier-1 mean P(win), best set): Slaking(13) 0.99, Garchomp(11) 0.88, Swampert(10) 0.82, Milotic(10) 0.79, Gliscor(9) 0.77, Hippowdon(9) 0.76, Snorlax(10) 0.75 (public 0.87), Lickilicky(9) 0.71, Gyarados(10) public 0.84. Hardest: Giratina (best 0.62, Slaking only), then Metagross, Garchomp, Milotic, Electivire.
- Engine facts used: there are no status moves or secondary effects; the pilot uses a 100-HP opponent model where the lowest index wins among saturated moves (move order matters); the pilot switches voluntarily; Feint and Extreme Speed are +2; in 1v1, Tier-2 variants equal public except vs Lucario.

### D. Opponent pool & objective
status: DONE (session 1). Report: `reports/pool.md`.
- `tools/custom_variant.py`: `run_battle_cfg(team, seed, cfg_path_or_dict)` = copy of runner.run_battle with `CynthiaBot(config_path=...)`. Selftest vs `run_battle`, 8 official variants x 50 seeds x 2 teams: **800/800 identical** (winner, turns, end_reason, full-log hash).
- `pool/`: tier1 (3) + tier2 (5) official copies, tier3 = 30 synthetic configs from 18 archetypes (`tools/pool_build.py`, sampler seed 20261130, deterministic). `pool/manifest.json` (result_variant: official name or `file:t3_*`), `pool/README.md`.
- `tools/pool_eval.py` (resumable, `--engine vendor|fast`, `--skip-scope all|out`, `--hash-v1`), `tools/objective.py` (J, tier means, CVaR25, bootstrap CIs; `--glob 'D_*.jsonl' --seeds ...` for clean numbers; `--v1`), `tools/pool_report.py`.
- Baselines (`results/D_baselines.jsonl`, **v1 hashes, awaiting tools/migrate_hash.py**). T1 seeds 50000-50999, T2/T3 50000-50299:
  MEOMEOW T1 69.2 [67.9,70.5] (33.3/100/74.3), T2 28.9, T3 mean 34.3, CVaR25 4.1, **J 53.4**;
  DataSage T1 66.3 [64.6,67.9] (54.8/71.0/73.0), T2 47.8, T3 mean 40.9, CVaR25 1.2, **J 53.7**.
- Findings: CVaR25 floors near 0 (ubers, ubers_d1, dpp_ou_bulky = 0% for both) -> consider a separate stretch bucket; Cynthia fixed leads swing the same team 6%..39% (MEOMEOW) / 64%..93% (DataSage); level/switch_threshold/time_budget_ms are inert; policy boss mode = 30% of seeds.
- Next: adversarial `t3_adv_*` configs once Phase 3 has a best team.
## Session 2 progress (orchestrator)
- [x] PHASE3_PLAN.md, tools/jobqueue.py (runner live), .claude/agents/*
- [x] Stage 0 infra (verified: 18 tests, telemetry parity 20k/0)  - [x] Stage 1 mechanics (replicas 100% held-out; reports/mechanics.md)  - [x] Stage 2 MAP-Elites (20,074 teams, 3.6M battles, 40/40 cells; checkpoints/S2_me1)  - [x] Stage 3 racing (6 gens, stopped on plateau; best L 95.1 gen 2, re-measured 94.98 on block 3; checkpoints/S2_race1)  - [x] Stage 4 surrogate (in race: holdout spearman 0.976, MAE 4.1pp)  - [x] Stage 5 fine-tune (30 teams, block 60; checkpoints/S2_ft1)  - [x] Stage 6b re-race (block 61: best L 95.09, R 83.78, same team d92ee6b7a6961744)  - [x] Stage 6 adversary (3 rounds, 30 winners; adv bucket = 2 strongest per round in pool/tier3/t3_adv_*, rest in pool/tier3/adv_extra; reports/adversary.md)  - [x] Stage 7 analysis (baselines + gen-1 best + finalist; reports/analysis.md)  - [x] Stage 8 verify (holdout 10M+, vendor/sim: best L 0dc6e7 95.07 -> submission/team.json; best R d92ee6 R 83.72 -> submission/team_allrounder.json; reports/FINAL.md)

### S2 infra
status: DONE 2026-12-01 (Stage 0). Acceptance tests pass (`python -m pytest -q tests/test_infra.py`: 18 passed). Throughput: 583.5 battles/s with telemetry on (4 workers, MEOMEOW), below the 650 target on the current box; details below.

**What is built**
- `tools/resultsdb.py`: durable store `results/runs/<run>/part-*.parquet` (zstd, 200k rows per shard) plus rebuildable index `results/index.sqlite` (WAL, gitignored). Tables: `battles` (PK team_hash, variant, seed, run_class), `teams`, `team_telem`. Run class is `official` for `official_*` runs, else `search`. CLI: `rebuild | stats`.
- `fastsim/telemetry.py`: recording-only side-channel. `recording()` context, `summarize(res, rec, th, variant, seed, run)` (one row per battle), `log_jsonl_line`, `sampled_for_log` (2% deterministic). Hooks: 2 lines in `fastsim/battle.py` (battle start, step switches) and a `select_action` wrapper plus candidate capture in `fastsim/ai_search.py`. `baseline_policy` sets `agent.tel_side='a'`, so only our pilot records ties and phantom flags. Inactive by default.
- `tools/simapi.py`: `Evaluator(workers=4, run="S2_x", telemetry=True, db=None)`, a context manager with a persistent pool. `evaluate(tasks, full_log_teams=())` takes (team, variant, seed) and returns rows in task order. `winrates(team, variants, seeds) -> {variant: (k, n)}`. Cached rows are never rerun. Variants are official names or `file:<path>`.
- `tools/simcount.py`: per-process shards in `checkpoints/simcount/`. `add(kind, n)`, `total`. Kinds: search, official, parity, onevone, analysis, probe, adversary. Evaluator, eval.py, onevone.py, pool_eval.py and parity.py count the battles they actually run.
- `tools/update_readme.py`: regenerates README.md and `notebooks/plots/progress.png`. Idempotent (no timestamps). Never fails. `tools/checkpoint.sh` calls it before staging.
- Seeds: `reports/findings.json` (10 findings from SESSION1 section 2), `reports/breakpoints.json` (MEOMEOW and DataSage baselines), `checkpoints/progress.jsonl`.
- Telemetry storage: summary rows go to `telemetry/summary/<run>/` (gitignored, about 83 bytes per battle on disk, so 40M battles is about 3.3 GB). Per-run aggregates go to `telemetry/agg/<run>.parquet` (git-tracked). Full logs for the 2% sample go to `telemetry/logs/<run>/*.jsonl.zst` (git-tracked).

**Acceptance results (output pasted in the infra report)**
1. Index vs JSONL rescan, per run class: 91 (team, variant, class) pairs, **0 differences**. Global union differs by 20 battles: `A_eval_smoke` and `D_baselines` hold the same 20 battles (identical results) under different classes. The index keeps them once per class, as intended.
2. Telemetry parity: `python tools/parity.py run --seeds 0:500 --workers 4 --telemetry` (job 1201050703-41c22d): **20,000 battles, 0 mismatches**, recorded to `checkpoints/parity/check_telem.jsonl` (`parity.py summary --tag telem`). RNG `getstate()` is identical with telemetry on and off. Results (full debug log included) are equal on and off for 2 teams x 4 variants x 3 seeds (in tests).
3. Evaluator resume: re-evaluating the same tasks runs 0 battles (test). **Throughput, all through the job queue, 4 workers, same box (the box is slower than in session 1: raw fastsim now runs 631/s, session 1 measured 751/s on an idle box):**
   - Evaluator, telemetry on, MEOMEOW, public/aggressive/patient, seeds 0:3000 (job 1201051851-6c2925): **583.5 battles/s** (146 per core).
   - Evaluator, telemetry on, MEOMEOW + DataSage (job 1201051225-cf9320): 609 battles/s. Evaluator, telemetry off, MEOMEOW + DataSage (job 1201050835-94b6c3): 544 battles/s, measured while another agent held a core.
   - Raw fastsim through `tools/eval.py`, MEOMEOW, same variants (job 1201051522-dda305): 630.8 battles/s. Evaluator overhead vs raw is about 7.5% (parent-side index and telemetry writes, plus one core shared with the parent).
   - In-process telemetry overhead (single core): 198 vs 193 battles/s (2.5%).
   - **The 650/s target is not met on this box as it is now** (583.5 with telemetry on). It is above the raw fastsim rate measured today, so the box, not the Evaluator, is the limit. Possible next steps: move summary aggregation into the workers, or accept about 580/s (about 2.1M battles/h).
4. Counter: `total` matches the Evaluator's ran count exactly (test). Session 1 reconstructed (lower bound): **4,335,980** (official 27,000; parity 192,440; onevone 4,108,720; analysis 6,800; probe 1,020) in `checkpoints/simcount/S1_reconstructed.json`.
5. `tools/verify_vendor.sh` OK. `pytest -q tests/test_fastsim.py`: 29 passed. `checkpoint.sh` syntax OK and the README hook is in place. README regenerates identically.

**Commands**
- `python tools/resultsdb.py rebuild` (or `stats`)
- `python tools/simcount.py total`
- `python tools/simapi.py bench --seeds 0:3000 --workers 4 --dir <scratch>`: throughput probe, queue it.
- `python tools/parity.py run --seeds 0:500 --workers 4 --telemetry`: queue it. Then `python tools/parity.py summary --tag telem`.
- `python tools/update_readme.py`

**Open issues (for the orchestrator)**
- Move-order rows: `B_moveorder_ds` (2,700 rows) and `B_ohko_swinub_ds` (900 v1 rows) have v1 hashes (no `hv`). The index collapses reordered teams into one key (900 unique keys of 2,700 rows). The same happens in `objective.py`. Do not use these rows for move-order questions. Use `paired.py`'s order_key.
- `checkpoint.sh` still adds `Co-Authored-By: Claude Opus 5.5`. My instructions say Haiku 5.5. I did not change it (outside my edit list). Decide the attribution line.
- Git: `.git/rebase-merge/` exists and is empty, so `git status` reports "rebasing". `checkpoint.sh` may need `rm -r .git/rebase-merge` (orchestrator call; I did not touch git).
- `results/*.jsonl` from S2 agents are now kept under their own run name (S2_*), so rebuild does not label them S1.
- Counter: `mech_*` jobs write JSONL but do not call simcount, so they are not counted.
- The `S2_bench_*` and `S2_test_*` runs are not in the repo store (they went to scratch dirs). Their battles are counted in the `search` kind, which means the counter includes benchmark battles as well as real search work. Use `tools/simcount.py total` for the exact figure, and subtract the benchmark battles when reporting search effort.

### S2 mechanics
status: DONE (stage 1). Report: `reports/mechanics.md`. Tests: `tests/test_mechanics.py` (3 pass).
- Task 1 pilot replica (`tools/pilot_model.py`): 100.0% vs vendor baseline: smoke 16,722/16,722, held-out `obs_B` 20,000/20,000.
- Task 2 Cynthia switch replica (`tools/cynthia_model.py`): 100.0% (switch, target, cooldown): 15,351/15,351 smoke, 87,443/87,443 held-out.
- Task 3 phantom-KO (`results/S2_mech_phantom.jsonl`, 10,800 battles, 5,879 voluntary switches): free KO 56%, KO 43%. Switch-in offense >=1.0 gives 96% KO; <0.5 gives 79% free KO. Garchomp bench 95% KO.
- Task 4 move order: the candidates' stored pilot order (`given`) is best or tied. No analytic rule (mean/cap/prio/acc/ko/pp) beats it globally. The one large gain: DS Slaking Ice Punch first (+16 pp patient, z=+12). Treat order as a permutation mutation.
- Task 5 leads: order-only test (`results/S2_mech_lead.jsonl`). Patient is most lead-sensitive (DS Weavile lead 97.7 vs Slaking 71.9). Replacement-design results are confounded and not used. Ice hypothesis REJECTED: no-Ice MEO aggressive 99.9% vs 100.0%.
- Task 6 +2 priority: Makuhita Feint slot 4 vs no-+2 control: aggressive +1.4 pp (z=+3.74), mean +0.5 pp. Small.
- Obs dumps `checkpoints/mech/*.pkl` are local only (gitignored).
- Corrections to earlier notes: none to CLAUDE.md. The pilot's search budget never binds, and it uses the candidate order's tie-break.

### S2 analyst
status: DONE for the baselines (Stage 7, first pass; job 1201070156-dc5e02 done). Losses, crit+miss luck and slot swaps for MEOMEOW and DataSage are final. Key result: the three-factor luck ceiling depends on the fixed roll constant (MEOMEOW public 34/9/9/0% for roll 85/92/93/100), so it is not reported as a bound; crit+miss ceiling is 41.0% (MEOMEOW public), 57.2% (DataSage public). Slot tests: fixed slots.py (no same-species filler, same-role fallback recorded) and reran both teams. Report text: final message of the analyst run (the harness refused reports/analysis.md). Open: roll-averaged luck replacement if the search needs it.
- Counterfactual (analysis-only): patch = `fastsim.battle.BattleRNG` swapped for `CFRNG` inside a `with` block; always consumes the draw, overrides only the crit, accuracy and damage-roll draw sites (found by text, asserted 2+2+2). Patch off = identical to fastsim and to vendor/sim (100 battles spot-check vs vendor: 0 mismatches; tests). Fixed roll 92. Limit: one stream, so a flip after an intervention is one realization of the same distribution.
- `telem.ensure` makes summary rows for cached battles too (the Evaluator writes summaries only for new battles); recomputed wins are checked against the store.
- Outputs: `checkpoints/analysis/<name>/{losses.md,losses.json,cf.jsonl,luck.md,luck.json,slots.md,slots.json}`, plots in `notebooks/plots/analysis_<name>_*.png`.
- Run names: `S2_analysis_<name>` (battles and summaries), `S2_analysis_<name>_slot<i>` (swaps).

### S2 adversary
status: DONE for 3 rounds (Stage 6). 30 winners in `pool/tier3/t3_adv_r{1,2,3}_*.json` (adv bucket). Report `reports/adversary.md`. Tests `tests/test_adversary.py`: 4 pass, 1 FAIL by design (fresh-seed criterion: 12 of 30 winners are not strictly below their reported rate; see report section 3).
- Fresh-seed (block 71) pass count: r1 9/10, r2 8/10, r3 1/10. Round 3 winners are within noise of the reported rate (winner's curse); treat the adv bucket as threat families, not a ranking.
- Families: r1 Absol/Gardevoir/Froslass/Gengar core; r2 Spiritomb/Slaking/Sneasel core; r3 Espeon/Floatzel/Exeggcute/Charizard core.
- Giratina (policy) of our top 5: 25-36% wins/300 (r1 snapshot 25-27%, r3 snapshot 28-36%).
- Round k is resumable: `python3 tools/adversary.py round --round k --gens 15 --pop 60 --minutes 15 --workers 4` (exit 0 = done, 3 = time budget spent, re-queue). Each job is queued as `adv-r<k>` through `tools/jobqueue.py`.
- Opponent genome: 6 legal species (validator rules + Gen 1-4, any cost), 4 supported non-status moves each, AI params from the official variant files' ranges. Fitness = 1 - our top-5 mean win rate on block 70 (7,000,000+). Our top 5 are snapshot at round start (`checkpoints/S2_adv/round<k>/our_top5.json`).
- Outputs: `checkpoints/S2_adv/round<k>/` (gen_XXXX.json, archive.json, final.json, validation.json), candidate configs `checkpoints/S2_adv/cand/`, winners `pool/tier3/t3_adv_r<k>_<id>.json`.
- Report: `reports/adversary.md` (pending numbers). Giratina of our top 5: `python3 tools/adversary.py giratina`.

### S2 verifier
status: DONE (Stage 8), 2026-12-01. Report `reports/FINAL.md`. Submitted `submission/team.json` = d92ee6b7a6961744 (L 94.91% [94.68, 95.15], public 85.61, aggressive 99.99, patient 99.14, R 83.72, 112,000 holdout battles, validator LEGAL 39/40). **Open decision for the orchestrator:** a paired test on shared seeds puts 0dc6e7 (L 95.07%) about 1.6 paired SE above d92ee6 (patient +0.61 pp, z=+6.5, public tied). The pre-specified rule (unpaired SE) picks d92ee6, which is also the best R, so no team_allrounder.json. `submission/`'s alternative is 0dc6e70ef1bf0935 (LEGAL 40/40). Tool: `tools/verify_final.py` (original `vendor/sim` only, never fastsim, never `policy=`; configs via `tools/custom_variant.run_battle_cfg`). Holdout seeds 10,000,000+. Input: `checkpoints/S2_final/verifier_candidates.json` (5 teams).
- Engine check: PyPy 3.11.13 (scratchpad copy of downloads.python.org pypy3.11-v7.3.20) vs CPython 3.13. 550 battles (5 teams x 11 configs x seeds 20,000,000-20,000,009, debug on): **0 mismatches** on winner, turns, end_reason and full-log hash. PyPy is 1.7x faster (23.9 vs 13.8 battles/s/core). Files: `results/official_S2_verify_enginecheck_*.jsonl`; compare: `python3 tools/verify_final.py compare A B`.
- Holdout runs: 25 jobs (5 teams x t1/t2/t3core/stretch/adv) queued under PyPy, 4 workers. Rows: `results/official_S2_verify_<team>_<bucket>.jsonl`. Resume: re-queue the same command (skips finished seeds).
- Then: `stats --update-final`, `validate`, `submit`. Report: `reports/FINAL.md`.

### S3 infra
status: DONE for Phase 4 ops (2026-12-01). End-to-end proof passed: CI green on PR #3 (head 7d91eb3, run 46678817442), squash-merged to main by tools/pr_merge.sh; smoke shard run 46679208042 (4 Actions shards, nproc 4 each, 800 battles, 3.2 Actions minutes) collected by tools/shard_collect.py; all 800 rows equal the local Evaluator (fastsim) row by row (win, turns, end_reason): 0 mismatches; win rates public 346/400, public_lead:gastrodon 341/400.
- **CI** `.github/workflows/ci.yml` (PR to main, push to the working branch): `tools/verify_vendor.sh`, `tools/shard_run.py validate` (official validator on submission/*.json), `tools/shard_run.py parity --n 200` (fastsim vs vendor/sim, full debug-log hash; 10 labels = 8 official + one tier-3 file config + `public_lead:garchomp`; 4 teams; 200/200 battles locally, 0 mismatches, 17.6 s), then `pytest -m "not slow"` on test_fastsim, test_variants_ext, test_shards, test_infra.
- **Excluded from CI, on purpose:** `tests/test_adversary.py` (known fresh-seed winner's-curse failure, see adversary section above) and `tests/test_mechanics.py` and `test_analysis.py`, which are simply not in the CI selection (not checked in a clean checkout; `test_mechanics` is data-dependent). `test_infra.py::test_index_matches_jsonl_rescan` is `@pytest.mark.slow` (about 217 s).
- **Index test cause (fixed in the test, not the store):** the 27 `results/official_S2_verify_*.jsonl` files were compared as search rows. 5 teams x 44 labels = 220 "differences", exactly the count reported. `resultsdb.run_class_of` puts `official_*` in the official class, and the test now does the same. Queued run: `S3-infra-idxtest` (1 passed, 217 s).
- **Shard compute** `.github/workflows/shard.yml` (`workflow_dispatch`, inputs `spec`, `shards`): plan job (stdlib, strict spec check, matrix <= 20), then shards on `ubuntu-latest` with Python 3.13 and a pip cache. Each shard prints nproc, runs a 20-battle parity smoke, runs `tools/shard_run.py run`, and uploads `shard-<i>` (rows.jsonl.gz + meta.json). Standard runners of a public repo; secrets are never referenced.
- **Collect** `tools/shard_collect.py --run-id ID | --latest NAME`: verifies shards (presence, counts, uniqueness, coverage vs the spec at the run's commit), ingests once per run id (`checkpoints/actions/ingested.json`), counts simcount kind `actions`, logs minutes (`tools/actions_minutes.py`, `checkpoints/actions/minutes.jsonl`), prints Wilson win rates.
- **Auto-merge** `tools/pr_merge.sh <branch>`: REST only; opens/finds the PR, waits for the head sha's check runs, squash-merges pinned to that sha only if all succeeded, then fast-forwards (or merges) local main. It never pushes; the local merge commit goes out through checkpoint.sh.
- **README** `tools/update_readme.py` rewritten: best team with holdout scores, battles split into S1 / S2-S3 local / Actions, Actions minutes, per-lead dashboard (reads `checkpoints/lead_dashboard.json`, "pending" when absent), findings, breakpoints, progress, reproduce, credits. Idempotent.
- **Bugs found and fixed during the proof:** (1) pr_merge.sh skipped PR creation when an old merged PR with the same head name existed (PR #2); it now opens a PR unless the head commit is already contained in origin/main. (2) test_infra's import-time chdir broke test_fastsim's relative data path when both were collected together; it now restores the cwd. (3) checkpoint.sh had no README hook; added. (4) two index tests that call the full rebuild are `@pytest.mark.slow`.
- **Deviations (for the orchestrator to review):** `tools/checkpoint.sh` now also stages `.github`, `jobs` and `requirements-ci.txt` (otherwise the CI files could never be committed through the sanctioned route), and its Co-Authored-By line is Haiku 5.5 as the session instructions require (it said Opus 5.5 before). `gh auth status` reports GH_TOKEN as invalid, but `gh api` (REST) works with push and admin rights, so the REST calls are used.
- **Commands:** `python3 tools/simcount.py total`, `python3 tools/shard_run.py parity --n 200`, `python3 tools/shard_run.py run --spec jobs/smoke.json --shard I --of 4`, `python3 tools/shard_collect.py --latest smoke`, `tools/pr_merge.sh claude/lucid-pascal-1zhtkj`.

### S3 verifier
status: DONE (Stage F, 2026-12-01). Holdout 20M+ on vendor/sim (Actions runs 46749463999 t1, 46757584140 rest; 1,624,000 battles, 1,029.2 Actions min). Picks: best L = best R = `e96a4919c79cee4d` (L 96.51%, R 86.12%, +1.535 pp L vs old best 0dc6e7, z=+30.4); `submission/team_allrounder.json` = same team; no_slaking group fails the T1 gate (public 70.81%), so no team_no_slaking.json. Report `reports/FINAL_v2.md`. Tool `tools/verify_final_v2.py` (plan | run --part t1|rest | stats | select | validate), committed 2026-12-01. Holdout seeds 20,000,000+ on ORIGINAL vendor/sim via Actions shards only (engine vendor, 20 shards). Parts queued as `verify3-t1` (1,050,000 battles: 7 teams x public/aggressive/patient x 50,000) and `verify3-rest` (574,000 battles: 7 teams x 41 configs x 2,000 = T2 5 + T3core 27 + stretch 3 + adv 6). Spec names `official_S3_verify_t1` / `official_S3_verify_rest`, specs in `jobs/auto/`. Candidates: `checkpoints/S3_final/verifier_candidates.json` (7 teams). Stats and selection records: `checkpoints/S3_verify/{stats,select}.json`. Report: `reports/FINAL_v2.md` (pending numbers).
- Selection rule (fixed): eligible = T1 gate (each variant >= 75%) + complete; best L = highest L among top5_L; tied = within 1 paired SE of the leader; winner = lower mean turns in wins (T1). Best R over top3_R with the same rule. no_slaking group = one team.
- Resume: `python3 tools/verify_final_v2.py run --part <t1|rest>` (skips when the store already holds every key; failed Actions runs are re-dispatched, never replaced by fastsim).

## Session 3 (Phase 4) progress (orchestrator)
Plan: `reports/PHASE4_PLAN.md`. The repo is PUBLIC (user's decision); Actions shards are the heavy engine (`tools/actions_prefetch.py`, used automatically by `search/race_pub.py` for rungs of >= 150k battles).
- [x] Ops: CI (`.github/workflows/ci.yml`) + auto-merge (`tools/pr_merge.sh`, PR #3 merged), Actions shards (`.github/workflows/shard.yml`, `tools/shard_run.py`/`shard_collect.py`; smoke equal to local, 0 mismatches), LFS auto-track > 95 MB, simcount with Actions.
- [x] Stage A: forced-lead variants `public_lead:<mon>` (`tools/variants_ext.py`; exact vs public on natural-lead seeds, fast == vendor; tests/test_variants_ext.py). Dashboard `checkpoints/lead_dashboard.json` (12 teams x 7 labels x 10k, seeds 8.0M+). The uniform avg of the 6 leads matches public within 1.35 SE for all 12 teams. Best-L team: Lucario lead 71.4% is the weakest.
- [~] Stage B: battery 1 done (`reports/levers.md`): 1 kept (Marill for Hoothoot, +0.44 pp, z=3.8). B1 scout leads, B5 re-splits and B6 orders are all rejected. **Filler race (3,000 candidates, 5 rungs on Actions): Marill/Delibird/Ralts public 89.43 (+4.1 pp), agg 99.95, pat 99.45, implied L 96.3** (`checkpoints/S3_C/race_fillers_gen0.json`).
- [x] Stage C: gen1 best `521380` (Marill/Delibird/Azurill) public 89.90, L 96.51; gen2 +0.04 pp -> STOP (< 0.5 pp over 2 gens).
- [x] D1 non-Slaking best L 88.06; D2 front = `521380` (L 96.51, R 85.85; Giratina 35.2, best 36.5 within 0.5 pp); D3 turns flat (12.28).
- [x] Stage E per-lead analysis (reports/analysis.md, Phase 4 section).
- [x] Stage F (fresh verifier): holdout 20M+ on vendor/sim (50k per T1 variant): `e96a49` L 96.51, R 86.12 -> submission/team.json = team_allrounder.json; no-Slaking fallback `85b340` (L 88.27, fails public gate) -> submission/team_no_slaking.json. reports/FINAL_v2.md.
- [x] reports/SESSION3.md written.
Resume: runner `setsid nohup python3 tools/jobqueue.py run --forever --poll 5 >> checkpoints/jobqueue/runner.log 2>&1 &`; jobs are resumable (Evaluator cache + Actions ingest).

## Next
Session 2 (Phase 3) is DONE: `reports/SESSION2.md`. Submissions in `submission/` (verified on holdout). Waiting for the user's choice of file and their next instructions.
