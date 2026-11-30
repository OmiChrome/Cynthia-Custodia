# STATE.md: single source of truth

Last update: 2026-11-30 (session 1, orchestrator)

## Session 1 scope
Phases 0, 1 and 2 only. **No Phase 3 (team search) until the user reviews `reports/SESSION1.md`.**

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
- Checkpointing: `tools/checkpoint.sh "msg"` (flock-serialized, pull --rebase --autostash, 4 push retries, privacy guard).

## Workstreams (each agent edits ONLY its own section below)

### A. Speed & parity
status: in progress. **fastsim parity: PASS (prelim, N=8,000 = seeds 0-199 x 5 teams x 8 variants, 0 mismatches, full debug log sha256)**. Full 2,000-seed gate + custom-variant gate running.
- Use: `from fastsim.runner import run_battle` (same API as vendor; `variant` may also be a JSON path or a dict), `run_battle_teams(team_a, team_b, seed, variant_cfg)` for unvalidated 1v1/2v2. Docs: `fastsim/README.md`. Works from any CWD (reads data from vendor/sim).
- Speed (CPython, debug=False, steady state): ~5-8 ms/battle vs 60-110 ms stock (about 12-15x). Eval CLI: `tools/eval.py --team X.json --variants tier1 --n 1000 --seed-start S --workers 2 --out results/<agent>_<run>.jsonl` (resumable, CRN, Wilson CI).
- Parity: `tools/parity.py run --seeds A:B` (vendor ref hashes in checkpoints/parity/vendor_ref.jsonl). Tests: `pytest tests/test_fastsim.py`.

### B. Exploit auditor
status: in progress (code audit done; experiments running). Scripts in tools/exploits/, report reports/exploits.md.

### C. Candidates & 1v1 matchups
status: running. Vendor 1v1 table DONE (4,883 cells x N=40, seeds 300000-300039). Fastsim 1v1 parity vs vendor: 150 random cells x 40 seeds, 0 mismatches (wins, turns, HP, pilot move counts), 8.6x faster. Now running on fastsim, 2 workers: Tier-1+Giratina N=200, pruned-validation N=200, Tier-2 N=200.
- Live 1v1 output is written to untracked `.c_run_C/` and appended to `checkpoints/C_1v1/` when a run ends (another agent's `checkpoint.sh` autostash dropped 15 appended lines from a tracked live file once; they were re-run). Other agents with long-running appenders to tracked files should do the same.
- `tools/candidates.py` -> `data/candidates.json`: 458 legal species, 443 can field 4 legal moves, 74 kept (257 sets) after epsilon-frontier pruning on a deterministic expected-damage duel model.
- `tools/onevone.py` (1v1 mode, vendor or fastsim), `tools/matchups.py` (resumable, `--shard i/k`, cells in `checkpoints/C_1v1/*.jsonl`, `build` -> `data/matchups_1v1.parquet`).
- Engine facts used (verified in code): all 201 supported moves are damaging (no status move is legal); secondary effects/stat changes/healing are never applied; pilot models the opponent as 100 HP so all moves with ED >= ~99.5 tie and the LOWEST MOVE INDEX wins (move order matters; e.g. Slaking [double-edge, ..., ice-punch] uses Double-Edge on Garchomp, ice-punch-first uses Ice Punch).

### D. Opponent pool & objective
status: pool built + loader verified; baseline measurements running (vendor, 1 worker)
- `tools/custom_variant.py`: `run_battle_cfg(team, seed, cfg_path_or_dict)` = copy of runner.run_battle with `CynthiaBot(config_path=...)`. Selftest vs `run_battle` on 8 official variants x 50 seeds x 2 teams: **800/800 identical** (winner, turns, end_reason, full-log hash).
- `pool/`: tier1 (3) + tier2 (5) official copies, tier3 = 30 synthetic configs (`tools/pool_build.py`, sampler seed 20261130, deterministic). `pool/manifest.json`, `pool/README.md`.
- `tools/pool_eval.py` (resumable pool runner, vendor or fast), `tools/objective.py` (J, tier means, CVaR25, bootstrap CIs).
- Code facts: Cynthia's `level`, `switch_threshold`, `time_budget_ms` are inert; only `aggressive`/`patient` styles have code paths; `search_depth=1` works (SearchAgent, ~1.3x slower). Policy boss mode is 30% of seeds (code default GAUNTLET_BOSS_FREQ=3), not 60% as the comment says.
- Baselines → `results/D_baselines.jsonl` (Tier1 seeds 50000-50999, Tier2/3 50000-50299).

## Next
Phase 1/2 workstreams A–D in parallel, then `reports/SESSION1.md`, then STOP for user review.
