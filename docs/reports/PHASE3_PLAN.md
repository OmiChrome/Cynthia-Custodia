![header](../../assets/docs/PHASE3_PLAN.png)

# Phase 3 plan (session 2): find the best team

Source of truth: CLAUDE.md, overridden by `STATE.md` corrections and `reports/SESSION1.md`. This file is the user's Phase 3 brief (2026-12-01) plus the orchestrator's implementation decisions (marked **Impl**). The orchestrator (Opus) makes all final judgements. Sub-agents run on Haiku (effort high) and are trusted only after their acceptance tests pass.

## Ground truth from session 1 (do not re-derive)
- fastsim is bit-exact with vendor/sim (84.5k battles, 0 mismatches): ~179 battles/s/core, ~2.7M/h on this 4-core box. No Kaggle, GPU or Rust.
- Every battle is a pure damage race: speed, priority, accuracy, PP, crits, damage rolls. There are no status effects, stat stages or flinch.
- The pilot cannot see the opponent's HP. It plays argmax min(E[dmg], 100), with ties going to the lowest move slot, so **move order is part of the team**. The phantom-KO bug makes it switch voluntarily (±37 pp swings).
- Cynthia's leads: public is uniform over her 6, aggressive is always Salamence, patient is always Gliscor. Our slot 0 almost always faints.
- Extreme Speed is +2 priority. Feint is 50 BP, +2, and always hits. Cynthia's scorer counts accuracy twice, so she rarely misses.
- Slaking (13 points) is >= 0.98 in 1v1 against every Tier 1 mon, and it is the only answer to Giratina (0.62).
- Baselines (Tier 1 mean, N=1000/variant, seeds 50000-50999): MEOMEOW 69.2, DataSage 66.3. Public is the bottleneck.

## Objectives
- **L (leaderboard)** = mean win rate over public, aggressive and patient. Maximize it.
- **R (all-rounder)** = 0.60·L + 0.25·T2 + 0.15·T3core.
  - T2 = mean(offensive, defensive, speed, status, policy).
  - T3core = the Tier 3 synthetic configs except the **stretch** bucket (`t3_ubers`, `t3_ubers_d1`, `t3_dpp_ou_bulky`), which is reported separately.
- **Finalist gates:** every Tier 1 variant >= 75%, and policy (Giratina) reported.
- If the best-L team differs from the best-R team, deliver both.
- **Targets:** L >= 85% (milestone), L >= 92% (stretch). Every claim gives a CI, N and the seed range.

## Seeds (CRN)
- **Impl:** search seeds lie in [0, 10,000,000), split into blocks of 100,000. Block `b` = seeds `b*100000 .. b*100000+99999`.
- A rung with n battles per variant uses the first n seeds of the current block, the same for every team (CRN). Rung 1 is the first 60, rung 2 the first 240, and so on.
- Blocks rotate every 3 generations. Block 0 (0-99,999) overlaps session-1 experiments and the 1v1 table (300000+), so the search starts at block 1. The baselines' seeds 50000-50999 are a reference set and are not searched on.
- **Holdout seeds (>= 10,000,000) are used only by the Stage 8 verifier.**

## CPU rule
Only ONE heavy simulation job runs at a time, through `tools/jobqueue.py`: a persistent FIFO queue with resume, stored under `checkpoints/jobqueue/`. A job is a shell command plus metadata; on restart, queued and interrupted jobs re-run, and the jobs themselves are idempotent. Agents write code and run only small tests (<= 1 core, < 2 min). **Impl:** the queue runner owns all 4 cores (jobs use `--workers 4`).

## Sub-agents (`.claude/agents/*.md`, `model: haiku`, `effort: high`)

| Agent | Stage | Output | Acceptance test |
|---|---|---|---|
| infra | 0 | `tools/resultsdb.py` (sqlite index), fastsim telemetry hooks, `tools/simcount.py`, `tools/update_readme.py`, README.md | Index matches a JSONL re-scan exactly; parity on 20k battles with hooks enabled = 0 mismatches; RNG state identical with hooks on/off; counters add up; README regenerates idempotently |
| mechanics | 1 | `tools/pilot_model.py`, `tools/cynthia_model.py`, `reports/mechanics.md` (with orchestrator) | 100% agreement with the vendor policy oracle on >= 5k random states (pilot) and on Cynthia's switch decision |
| adversary | 6 | `pool/tier3/t3_adv_*.json`, `reports/adversary.md` | Every config loads, is legal (non-legendary Gen 1-4, supported learnset moves), and beats our top 5 below its target win rate on fresh seeds |
| analyst | 7 | `reports/analysis.md`, `notebooks/plots/*.png` | Every number has N and seeds; the counterfactual replay is analysis-only and separate from parity |
| verifier | 8 | `reports/FINAL.md`, `submission/team.json` (+ `team_allrounder.json`) | Original vendor/sim, holdout seeds >= 10M, official validator passes |

Every agent prompt includes CLAUDE.md, STATE.md, SESSION1.md, this plan, its own task, its acceptance tests and its output paths. The orchestrator reviews each report before using it.

## Stages
- **Stage 0 (infra; blocks the rest):**
  - sqlite results index `results/index.sqlite`, keyed by (team_hash_v2, variant, seed), with per-run files; Tier 1 official runs are kept separate.
  - Telemetry side-channel in fastsim (never touches the RNG; parity on 20k battles stays 0 mismatches). A summary row for every battle (parquet, partitioned by run). Full event logs for a 2% sample, plus 100% of the battles of any team at rung >= 3.
  - Simulation counter `tools/simcount.py`, with session 1 reconstructed as a lower bound.
  - README auto-update (counter, best teams, KEY FINDINGS, MAJOR BREAKING POINTS, progress PNG) on every checkpoint.
  - **Impl:** the orchestrator writes `tools/jobqueue.py` itself first, because everything depends on it.
- **Stage 1 (mechanics):** an exact pilot replica; the phantom-KO trigger and its switch target as rules; a move-order rule validated by paired test on 5 teams; lead analysis (fixed Salamence and Gliscor leads, uniform public); +2 priority (Extreme Speed, Feint) usefulness. Output `reports/mechanics.md`.
- **Stage 2 (MAP-Elites):**
  - Genome: 6 ordered (species, moveset, move order), cost <= 40, unique species. Mutations: swap species (budget-repaired), swap set, permute moves, swap lead/bench order. With 5% probability, take a species from outside candidates.json.
  - Descriptors: has_Slaking × number of <= 2-point slots (0-3) × lead role (Ice/Ground/Fighting/Water/other). Fitness: L at rung 1 (60/variant).
  - Seeds: MEOMEOW, DataSage, Slaking cores filled from the threat → cheapest-answer table (Garchomp and Lucario answers mandatory), and CP-SAT coverage solutions.
  - Budget about 20k teams (~3.6M battles); checkpoint every generation.
- **Stage 3 (racing memetic):**
  - Start from the top ~200 across niches. Successive halving 60 → 240 → 1,000 → 4,000 per Tier 1 variant, keeping the top third per rung.
  - Conservative promotion: anything within 1 SE of the cut is kept; paired z / McNemar on shared seeds.
  - Rotate the seed block every 3 generations. Rung >= 3 teams also run T2 + T3core at 300/variant.
  - Stop when the best L gains < 0.5 pp over 3 generations, or at 40M battles.
- **Stage 4 (surrogate):** from >= 2,000 evaluated teams, LightGBM per variant (species/moveset bag, lead, cost and speed profiles, 1v1-table sums, mechanics features). Each generation: 50k mutations → mean + bootstrap std → top 200 simulated. Retrain every generation and log the held-out error.
- **Stage 5 (fine-tuning, top 30):** lead × bench order × move order, guided by telemetry (permute only mons with logged ties; reorder the bench only where replacement ties occur). Paired tests at 4,000/variant.
- **Stage 6 (adversary):** 2-3 double-oracle rounds against the top 5 → `adv` bucket in T3; re-race the top 30; report Giratina explicitly.
- **Stage 7 (analyst, continuous):**
  - Loss taxonomy for the top 10.
  - **Luck ceiling:** (a) crit against us, (b) our miss, (c) damage roll, (d) structural, using a deterministic counterfactual replay (analysis-only).
  - Per-slot contribution, tie frequency, phantom-KO outcomes, PP/Struggle/timeouts.
- **Stage 8 (verifier, fresh):** top 5 by L and top 3 by R on the ORIGINAL vendor/sim with holdout seeds >= 10M: 10,000 battles per Tier 1 variant, 2,000 per T2/T3 variant. Then the official validator, `submission/`, and `reports/FINAL.md`.

## Checkpointing
Everything resumes from STATE.md + `checkpoints/`. Push at least every 15 minutes and at every stage end. The job queue persists its queued and running jobs. Assume the session can die at any moment.

## End of session
`reports/SESSION2.md`: best team(s) with full scores and CIs, ranked findings, breaking points, luck ceiling, total battles, what is left and the next step. If time runs out before Stage 8, it records where we stopped and the exact resume command.

## Implementation decisions (orchestrator, 2026-12-01)
- **Battle store.** The durable record is per-run, git-tracked, zstd parquet shards (< 50 MB each) in `results/runs/<run>/`. Each row holds team_hash, variant, seed, win, turns, end_reason, engine and run. `results/index.sqlite` is a **rebuildable cache** (gitignored; `tools/resultsdb.py rebuild`). Only the parent process writes to it (WAL mode). Session-1 JSONL files are imported once. Official/reference runs (baseline seeds 50000-50999, verifier holdout) use runs named `official_*` and are never mixed into search queries.
- **Telemetry storage.** The summary row for EVERY battle is kept locally (59 GB free) in `telemetry/summary/<run>/part-*.parquet`; this directory is gitignored. Git gets (a) per-(team, variant) telemetry aggregates for every evaluated team, (b) full summary rows for rung >= 3 teams, and (c) the 2% sample of full event logs. Rationale: 40M rows × ~100 B is about 4 GB, too large for git.
- **Telemetry source.** The summary is parsed from fastsim's `debug=True` log (measured overhead about 1%: 5.79 vs 5.71 ms/battle, DataSage public, 200 seeds). Pilot tie and phantom-KO events come from recording-only hooks in fastsim's AI code. Hooks never draw from the RNG or change any value. Gate: 20k-battle parity with hooks on = 0 mismatches.
- **Evaluator API** (infra builds it; the search uses only this): `tools/simapi.py` exposes `Evaluator(workers=4, run=...)`, a persistent fastsim worker pool with data loaded once per worker. `Evaluator.evaluate(tasks)` takes tasks (team, variant, seed[, telemetry level]) and returns rows. It skips anything already in the index, writes results, telemetry and simcount, and chunks work to keep IPC low.
- **Search code** (Stages 2-5: genome, mutations, MAP-Elites, racing, surrogate) is written by the orchestrator in `search/`. It runs as resumable jobs in the queue and checkpoints to `checkpoints/S2_*`.
- **Update after Stage 0 (2026-12-01):** full event logs measure about 1.9 KB per battle, so a 2% sample of 40M battles is about 1.5 GB. `telemetry/logs/` (2% sample + rung >= 3 teams) is therefore **local-only** (gitignored), like the summary rows (about 83 B per battle, about 3.3 GB per 40M). Git keeps the per-(team, variant) aggregates `telemetry/agg/`. Evaluator throughput is 583 battles/s with telemetry vs 631 raw fastsim (7.5% overhead); accepted.
