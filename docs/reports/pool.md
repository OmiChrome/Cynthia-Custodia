![header](../../assets/docs/pool.png)

# Opponent pool and robust objective (workstream D)

Author: Agent D. Date: 2026-11-30. All numbers come from `results/D_baselines.jsonl`.

## 1. What was built

| Item | File | Status |
|---|---|---|
| Custom-variant loader | `tools/custom_variant.py` (`run_battle_cfg(team, seed, cfg_path_or_dict)`) | A copy of `engine.runner.run_battle` in which only `CynthiaBot(config_path=...)` changed. `vendor/sim` is untouched. **Self-test: 800/800 identical** to `run_battle` (8 official variants × 50 seeds 0–49 × MEOMEOW/DataSage; winner, turns, end_reason and full debug-log hash). Run it with `python tools/custom_variant.py --selftest`. |
| Pool | `pool/tier1` (3), `pool/tier2` (5), `pool/tier3` (30), `pool/manifest.json`, `pool/README.md` | Built by `tools/pool_build.py`. The build is deterministic (sampler seed 20261130); re-running it reproduces the same bytes. |
| Pool runner | `tools/pool_eval.py` | Resumable. Engine `vendor` or `fast`. Flags: `--skip-scope all` (global `results/`) or `out` (only its own file), `--hash-v1`. |
| Objective | `tools/objective.py` (CLI + `compute_objective(th, seeds)`) | `J = 0.70·mean(T1) + 0.15·mean(T2) + 0.15·CVaR25(T3)`. CIs: Wilson per variant. Tier means, CVaR and J use a bootstrap (per-variant Binomial resampling, 1000–2000 draws, includes CVaR's selection effect). `--glob 'D_*.jsonl'` limits which results files are read. |
| Markdown tables | `tools/pool_report.py` | Produces the tables below. |

### How the engine uses the variant config (checked in `vendor/sim/engine`)
- `CynthiaBot.variant = params["variant"]`. The lead shuffle uses `random.Random(f"lead-{variant}-{seed}")`, so each synthetic config has a unique name (`t3_*`).
- `Battle(variant=...)`: `"policy"` turns on **boss mode** (on seeds where `crc32(seed)%10 < 3`, which is 30%, not the "~60%" in the code comment: Cynthia's damage ×1.15 and ours ×0.85). `"public"` changes only the debug log. Synthetic names avoid both.
- These Cynthia parameters are read but never used in a decision: `level`, `switch_threshold`, `time_budget_ms`. `status_weight` and `stall_penalty` affect only status moves (none are supported) or the depth-1 search eval. `endgame_closer_weight` affects only the depth-1 search eval. Only the styles `aggressive` (no tactical switches, +0.15 to its highest-power move) and `patient` (danger −0.15) have their own code paths. The other styles are labels.
- `search_depth=1` works (SearchAgent, node-budgeted, deterministic) and is about 1.3× slower. Four tier-3 configs use it (`*_d1`).
- `variants/policy.json` uses `shadow-force`, which is in `unsupported_moves.json`. The engine still runs it as a plain 120-BP Ghost hit with no charge turn. Cynthia's official Roserade has `extrasensory`, which is not in Roserade's Gen 4 learnset. Cynthia's team is never validated.

## 2. The pool

- **Tier 1** (the score; weight 0.70/3 each): `public`, `aggressive`, `patient` (byte-exact copies).
- **Tier 2** (weight 0.15/5 each): `offensive`, `defensive`, `speed`, `status`, `policy` (boss mode included, as in the official runner).
- **Tier 3** (30 configs, CVaR25 term): 18 team archetypes.
  - Cynthia's real teams with re-rolled AI parameters: public ×4, aggressive ×2, patient ×2, Giratina ×1.
  - DPP OU bulky and hyper offense.
  - Ubers.
  - Mono-Dragon (×2).
  - Mono-Steel.
  - Fast special.
  - Bulky water/stall.
  - Ghost-heavy.
  - Priority-heavy.
  - No-weakness walls (Spiritomb/Sableye/...).
  - Physical brutes.
  - OHKO spam.
  - Fire/Electric specials.
  - Fighting-heavy (anti-Slaking).
  - Fast physical.
  - Sub-uber legendaries (×2).
  - Fixed-damage users.

  Every move is a supported, Gen-4-learnable damaging move. Legendaries are allowed. AI parameters are sampled uniformly from the min–max ranges found in the official files (danger 0.45–0.85, weak_offense 0.2–0.6, aggression 0.65–1.8, priority_weight 0.9–1.8, cooldown 2–6, shuffle_lead p=0.6, style from all 7). Some parameters are forced so that every code path is covered: aggressive ×4, patient, and depth 1. The full parameter table is in `pool/README.md`.

## 3. Baselines

Engine: vendor (CPython) for Tier 1 and for everything on MEOMEOW. For DataSage Tier 2/3, 4,800 rows are vendor and 5,700 are fastsim (after Agent A's parity PASS; my own spot-check showed 90/90 identical on 3 tier-3 configs). Seeds (CRN): Tier 1 50000–50999 (N=1000/variant); Tier 2/3 50000–50299 (N=300/variant).
**Team hash used: v1** (`team_hash_v1`; computed before the orchestrator's v1→v2 migration). After migration, rerun without `--v1`: `python tools/pool_report.py --team baselines/meomeow.json --team baselines/datasage.json`.

Sanity check against CLAUDE.md (seeds 50000–50299): MEOMEOW 33.7 / 100.0 / 76.3 (brief: 34/100/76); DataSage 51.7 / 68.7 / 72.7 (brief: 52/69/73). ✔

<!-- team hash: v1: meomeow=526433951c09743e, datasage=50cac6c7c5c8910d -->

| tier | variant | meomeow win% [95% CI] | n | turns(win) | datasage win% [95% CI] | n | turns(win) |
|---|---|---|---|---|---|---|---|
| 1 | public | 33.3 [30.4, 36.3] | 1000 | 13.0 | 54.8 [51.7, 57.9] | 1000 | 13.4 |
| 1 | aggressive | 100.0 [99.6, 100.0] | 1000 | 10.6 | 71.0 [68.1, 73.7] | 1000 | 10.2 |
| 1 | patient | 74.3 [71.5, 76.9] | 1000 | 13.4 | 73.0 [70.2, 75.7] | 1000 | 17.1 |
| 2 | offensive | 32.3 [27.3, 37.8] | 300 | 12.6 | 60.0 [54.4, 65.4] | 300 | 13.1 |
| 2 | defensive | 29.7 [24.8, 35.1] | 300 | 13.5 | 50.7 [45.0, 56.3] | 300 | 16.1 |
| 2 | speed | 35.0 [29.8, 40.6] | 300 | 13.1 | 51.3 [45.7, 56.9] | 300 | 13.9 |
| 2 | status | 34.0 [28.9, 39.5] | 300 | 13.0 | 47.3 [41.8, 53.0] | 300 | 12.9 |
| 2 | policy | 13.7 [10.2, 18.0] | 300 | 12.0 | 29.7 [24.8, 35.1] | 300 | 13.8 |
| 3 | t3_cyn_public_a | 17.3 [13.5, 22.0] | 300 | 12.2 | 84.3 [79.8, 88.0] | 300 | 13.1 |
| 3 | t3_cyn_public_b | 36.0 [30.8, 41.6] | 300 | 13.1 | 70.7 [65.3, 75.5] | 300 | 13.4 |
| 3 | t3_cyn_public_c | 6.0 [3.8, 9.3] | 300 | 12.1 | 92.7 [89.1, 95.1] | 300 | 12.1 |
| 3 | t3_cyn_public_d1 | 39.3 [34.0, 45.0] | 300 | 12.8 | 64.3 [58.8, 69.5] | 300 | 12.9 |
| 3 | t3_cyn_aggressive_a | 92.0 [88.4, 94.6] | 300 | 11.3 | 42.3 [36.9, 48.0] | 300 | 12.3 |
| 3 | t3_cyn_aggressive_b | 100.0 [98.7, 100.0] | 300 | 10.7 | 43.0 [37.5, 48.7] | 300 | 9.8 |
| 3 | t3_cyn_patient_a | 56.0 [50.3, 61.5] | 300 | 14.2 | 51.3 [45.7, 56.9] | 300 | 15.9 |
| 3 | t3_cyn_patient_b | 51.3 [45.7, 56.9] | 300 | 14.3 | 44.0 [38.5, 49.7] | 300 | 16.1 |
| 3 | t3_cyn_giratina | 40.3 [34.9, 46.0] | 300 | 11.9 | 41.0 [35.6, 46.6] | 300 | 12.8 |
| 3 | t3_dpp_ou_bulky | 0.0 [0.0, 1.3] | 300 | n/a | 0.0 [0.0, 1.3] | 300 | n/a |
| 3 | t3_dpp_ou_offense | 9.0 [6.3, 12.8] | 300 | 11.2 | 20.7 [16.5, 25.6] | 300 | 12.9 |
| 3 | t3_dpp_ou_offense_d1 | 9.7 [6.8, 13.5] | 300 | 13.1 | 1.7 [0.7, 3.8] | 300 | 13.8 |
| 3 | t3_ubers | 0.0 [0.0, 1.3] | 300 | n/a | 0.0 [0.0, 1.3] | 300 | n/a |
| 3 | t3_ubers_d1 | 0.0 [0.0, 1.3] | 300 | n/a | 0.0 [0.0, 1.3] | 300 | n/a |
| 3 | t3_mono_dragon | 81.0 [76.2, 85.0] | 300 | 10.0 | 95.3 [92.3, 97.2] | 300 | 9.5 |
| 3 | t3_mono_dragon_aggr | 41.3 [35.9, 47.0] | 300 | 9.9 | 95.7 [92.7, 97.5] | 300 | 9.9 |
| 3 | t3_mono_steel | 88.0 [83.8, 91.2] | 300 | 11.0 | 10.3 [7.4, 14.3] | 300 | 15.5 |
| 3 | t3_fast_special | 40.7 [35.3, 46.3] | 300 | 11.7 | 4.3 [2.5, 7.3] | 300 | 12.2 |
| 3 | t3_bulky_stall | 6.0 [3.8, 9.3] | 300 | 16.1 | 75.7 [70.5, 80.2] | 300 | 15.5 |
| 3 | t3_ghost_heavy | 14.0 [10.5, 18.4] | 300 | 12.3 | 61.3 [55.7, 66.7] | 300 | 11.9 |
| 3 | t3_priority_heavy | 52.0 [46.4, 57.6] | 300 | 10.3 | 5.0 [3.1, 8.1] | 300 | 13.2 |
| 3 | t3_no_weakness | 48.3 [42.7, 54.0] | 300 | 16.5 | 55.7 [50.0, 61.2] | 300 | 18.1 |
| 3 | t3_physical_brutes | 9.3 [6.5, 13.2] | 300 | 13.9 | 5.0 [3.1, 8.1] | 300 | 15.4 |
| 3 | t3_ohko_gamble | 85.0 [80.5, 88.6] | 300 | 12.6 | 76.3 [71.2, 80.8] | 300 | 12.1 |
| 3 | t3_fire_electric | 33.0 [27.9, 38.5] | 300 | 17.4 | 2.3 [1.1, 4.7] | 300 | 15.6 |
| 3 | t3_fighting_heavy | 11.3 [8.2, 15.4] | 300 | 10.3 | 0.3 [0.1, 1.9] | 300 | 11.0 |
| 3 | t3_fast_physical | 7.7 [5.2, 11.2] | 300 | 12.1 | 0.7 [0.2, 2.4] | 300 | 13.5 |
| 3 | t3_legend_mixed | 4.0 [2.3, 6.9] | 300 | 14.7 | 43.0 [37.5, 48.7] | 300 | 14.6 |
| 3 | t3_fixed_damage | 40.7 [35.3, 46.3] | 300 | 14.4 | 90.7 [86.8, 93.5] | 300 | 12.9 |
| 3 | t3_legend_mixed_d1 | 10.3 [7.4, 14.3] | 300 | 15.7 | 48.7 [43.1, 54.3] | 300 | 14.8 |

| metric | meomeow | datasage |
|---|---|---|
| **Tier 1 mean (official score)** | 69.2 [67.9, 70.5] | 66.3 [64.6, 67.9] |
| Tier 2 mean | 28.9 [26.7, 31.1] | 47.8 [45.4, 50.1] |
| Tier 3 mean | 34.3 [33.6, 35.0] | 40.9 [40.1, 41.6] |
| Tier 3 CVaR25 (worst 8 of 30) | 4.1 [3.2, 4.6] | 1.2 [0.7, 1.5] |
| **J** | 53.4 [52.4, 54.4] | 53.7 [52.4, 54.9] |

- Hardest tier-3 for **meomeow**: t3_dpp_ou_bulky 0.0%, t3_ubers 0.0%, t3_ubers_d1 0.0%, t3_legend_mixed 4.0%, t3_cyn_public_c 6.0%, t3_bulky_stall 6.0%, t3_fast_physical 7.7%, t3_dpp_ou_offense 9.0%
- Hardest tier-3 for **datasage**: t3_dpp_ou_bulky 0.0%, t3_ubers 0.0%, t3_ubers_d1 0.0%, t3_fighting_heavy 0.3%, t3_fast_physical 0.7%, t3_dpp_ou_offense_d1 1.7%, t3_fire_electric 2.3%, t3_fast_special 4.3%

## 4. Observations

1. **J does not separate the two baselines** (53.4 vs 53.7). MEOMEOW leads on Tier 1 (69.2 vs 66.3), and DataSage leads on Tier 2 (47.8 vs 28.9) and the Tier 3 mean (40.9 vs 34.3). The two teams have nearly opposite profiles: MEOMEOW beats the aggressive and steel-heavy configs (100% / 88%) but loses to anything built on the public team (6–39%). DataSage is the reverse (public re-rolls 64–93%, mono-steel 10%, fast-special 4%).
2. **CVaR25 is at the floor for both teams (4.1% / 1.2%).** Three configs are at 0% for both: `t3_ubers`, `t3_ubers_d1` and `t3_dpp_ou_bulky` (uncapped legendaries or 600-BST cores against a 40-point team). Most of the bottom 8 sit between 0 and 10%. So the CVaR term will mostly add noise near zero and give little gradient early in the search. Options for the orchestrator (not applied): (a) keep it as the brief says; (b) give the ubers/bulky-OU configs a separate "stretch" bucket and take CVaR over the rest; (c) use CVaR50, or the mean of logit win rates. I recommend (b) once a candidate team clears about 10% on any of them.
3. **Cynthia's fixed lead is the largest single factor for the same team.** With the same six public mons, MEOMEOW goes from 6% (`t3_cyn_public_c`: fixed Lucario lead, aggressive style) to 17% (fixed Milotic lead) to 36–39% (shuffled leads). DataSage goes the other way (93% / 84% / 64–71%). The hidden variants have `shuffle_lead=false`, so lead and slot-0 matchups count for a lot. Phase 3 lead tuning should include the tier-3 fixed-lead configs.
4. **The `aggressive` style (no tactical switching) helps MEOMEOW** when the team is the private aggressive team (92–100%), but hurts it when it is used with the public team (`public_c` 6%). Switch behaviour interacts with the team; it is not a fixed bonus.
5. OHKO-spam Cynthia is weak (76–85% for both teams), and fixed-damage Cynthia is easy for DataSage (91%). Depth-1 search did not make Cynthia uniformly stronger (`public_d1` 39% vs the depth-0 re-rolls; `dpp_ou_offense_d1` 9.7% vs 9.0%).
6. Turns in wins: 10–17. DataSage is slower against `patient` (17.1 vs 13.4).

## 5. Data-hygiene notes for other agents
- `tools/objective.py` reads every `results/*.jsonl` by default and keeps the first row per (variant, seed). Other agents' files also record official variant names (for example B's `public`/`patient` rows for these baselines at seeds 0–299), and A's smoke rows briefly covered DataSage public 50000–50199 and were later removed. That gap is why `pool_eval --skip-scope out` exists: it reran those 200 seeds. **For official numbers, pass `--glob` and `--seeds`.**
- Tier-3 result labels are `file:t3_*` (namespaced so they do not collide with A's `file:synth_*` or B's `file:*_noswitch`).

## 6. Next (D)
- Adversarial Cynthias (one-sided double oracle) once Phase 3 has a best team. Append them as `t3_adv_*` in `tools/pool_build.py:CONFIGS`.
- With fastsim (about 5 ms/battle with 2 workers), a full pool evaluation of one team (3×1000 + 35×300 = 13.5k battles) takes about 35 s per 2 cores.

Credits: CVaR objective (Rockafellar & Uryasev); CRN and successive halving as in the brief.
