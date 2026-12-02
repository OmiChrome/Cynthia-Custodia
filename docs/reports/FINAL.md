![header](../../assets/docs/FINAL.png)

# FINAL: independent holdout verification (Stage 8, session 2)

Verifier: independent Stage 8 agent. It did not take part in the search and did not read the search checkpoints (`checkpoints/S2_*`), the search directory, or any board or leaderboard. Its one exposure: `STATE.md` was read at startup, and its progress lines contain search-time L and R figures. No number in this report comes from those lines. Every number comes from the holdout rows. Inputs: the 5 candidate teams in `checkpoints/S2_final/verifier_candidates.json` (top 5 by L, and the top 3 by R within them), `pool/manifest.json`, and the bucket rules of `search/objectives.py`.

## Protocol

- **Engine:** the ORIGINAL `vendor/sim`, verified by `tools/verify_vendor.sh` before and after the runs. Official variants: `engine.runner.run_battle(team, seed, variant=name)`, never `policy=`. File configs (T3core, stretch, adv): `tools/custom_variant.run_battle_cfg`, a verified copy of the same loop (session 1: 800/800 identical to `run_battle`). fastsim is not used anywhere in this report.
- **Seeds (holdout, never used in search):** Tier 1 (public, aggressive, patient) = 10,000,000 to 10,009,999, N = 10,000 per variant. T2, T3core, stretch and adv = 10,000,000 to 10,001,999, N = 2,000 per config. The same seeds for every team (CRN).
- **Buckets:** T2 = offensive, defensive, speed, status, policy (policy = Giratina, reported explicitly). T3core = the 27 manifest tier-3 configs that are not stretch. Stretch = t3_ubers, t3_ubers_d1, t3_dpp_ou_bulky. Adv = the 6 files `pool/tier3/t3_adv_*.json`. Adv and stretch are reported separately and not in R.
- **Metrics:** win rate with Wilson 95% CI. L = mean of the three Tier-1 win rates, with SE from the three binomials (L CI = L ± 1.96 SE). T2 and T3core are unweighted means of their configs. R = 0.60·L + 0.25·T2 + 0.15·T3core. Gate: every Tier-1 variant >= 75%.
- **Engine equality (PyPy):** the unchanged vendor/sim also runs under PyPy 3.11.13 (about 1.7x faster on one core here). Before any holdout run, the two interpreters were compared on 550 battles (5 teams x 11 configs: the 8 official variants and 3 file configs, x 10 seeds at 20,000,000 to 20,000,009; debug on). Winner, turns, end_reason and the full-log hash matched in **550/550**. `results/official_S2_verify_enginecheck_cpython3.13.jsonl` against `..._pypy3.11.jsonl`, compare with `python3 tools/verify_final.py compare A B`.
- **Runs:** 25 resumable jobs (5 teams x 5 buckets) under PyPy with 4 workers, through `tools/jobqueue.py`. Rows: `results/official_S2_verify_<team>_<bucket>.jsonl` (run `official_S2_verify`, engine `vendor`, one row per battle).

## Results (all holdout, original vendor/sim under PyPy 3.11, 112,000 battles per team)

**Submitted (`submission/team.json`): `d92ee6b7a6961744`** (slaking, marill, garchomp, hoppip, gliscor, togepi; cost 39/40). It is the best R of the top-3 R teams and the best L under the selection rule (see Picks). L = 94.91% [94.68, 95.15], N = 30,000 Tier-1 battles. All three Tier-1 variants pass the 75% gate. Milestones: L >= 85% met; L >= 92% stretch met.

Headline numbers for the submitted team (N, seeds 10,000,000 to 10,009,999 for Tier 1; 10,000,000 to 10,001,999 for the rest):
- public 85.61% [84.91, 86.28] (N = 10,000, 12.5 turns in wins). This is the bottleneck.
- aggressive 99.99% [99.94, 100.00] (N = 10,000).
- patient 99.14% [98.94, 99.30] (N = 10,000).
- Giratina (policy, T2) 32.40% [30.38, 34.48] (N = 2,000).
- T2 mean 75.70%; T3core mean 52.31% (27 configs, N = 2,000 each); stretch 17.82% (3 configs); adv 1.52% (6 configs).
- R = 0.60 · 94.91 + 0.25 · 75.70 + 0.15 · 52.31 = **83.72%** (SE about 0.12 pp).

The T3core and stretch buckets are much weaker than Tier 1 for all five teams. Examples for the submitted team: `t3_fast_special` 0/2,000, `t3_dpp_ou_offense` 15/2,000, `t3_ubers` and `t3_ubers_d1` in the stretch bucket. The cause was not investigated in this stage. These buckets are reported, not optimized.

### Picks and the selection rule (as implemented in `tools/verify_final.py submit`)

1. Eligible: all five candidates pass the Tier-1 gate and have complete holdout data.
2. Top L: `0dc6e7` (95.07%). Within one SE of the top L, using the **unpaired** SE of the difference (sqrt(SE_a² + SE_b²)), the set is {d92ee6, cc4083, 874077, 0dc6e7}. Ties go to the higher R, which gives **d92ee6** (R 83.72).
3. Best R among the top-3 R teams (d92ee6, 5697301, cc4083): d92ee6 again, so **no `team_allrounder.json` is written**.

**Open decision for the orchestrator.** The candidates share seeds (CRN), so the paired comparison is the statistically appropriate test (CLAUDE.md, Stage 3). It was run after the rule was fixed, and it is not in the rule:

| Pair (N = 10,000 per variant, same seeds) | win diff, pp | paired SE | z |
|---|---|---|---|
| 0dc6e7 minus d92ee6, public | -0.15 | 0.27 | -0.55 |
| 0dc6e7 minus d92ee6, aggressive | 0.00 | 0.00 | n/a |
| 0dc6e7 minus d92ee6, patient | +0.61 | 0.09 | +6.48 |
| L difference (mean of the three) | +0.15 | 0.095 | about 1.6 SE |

Under the paired test, 0dc6e7 is outside the one-SE band and would be the leaderboard pick (L 95.07% vs 94.91%, the gain coming from patient). Under the rule as written, the pick is d92ee6. `submission/team.json` is d92ee6, per the rule as pre-specified. `0dc6e7` (`0dc6e70ef1bf0935`, cost 40/40, LEGAL) is the alternative, and it is ready to write if the orchestrator adopts the paired test. Both are within noise of each other on public, and both are far above the baselines.

### Gate and per-team comparison
- Tier 1 gate (every variant >= 75%): PASS for all five teams.
- Giratina (policy): 32.0% to 34.2% across the five teams (N = 2,000 each). 87407795 and 0dc6e7 are highest (34.2%); the submitted team is 32.4%.

### Validator
- `python3 -I tools/verify_final.py validate` (official `engine/validator.py` with vendor data):
  ```
  [validate] candidate d92ee6b7a6961744: LEGAL cost=39/40 errors=[]
  [validate] candidate 5697301d6f0b85b2: LEGAL cost=39/40 errors=[]
  [validate] candidate cc4083dc06512ce5: LEGAL cost=39/40 errors=[]
  [validate] candidate 87407795dd7a6146: LEGAL cost=40/40 errors=[]
  [validate] candidate 0dc6e70ef1bf0935: LEGAL cost=40/40 errors=[]
  [validate] submission/team.json: LEGAL cost=39/40 errors=[]
  ```

### PyPy equality check (done before any holdout run)
- 550 battles: 5 teams x 11 configs (8 official, 3 file: `t3_cyn_public_a`, `t3_mono_dragon`, `t3_adv_r1_881`) x 10 seeds (20,000,000 to 20,000,009), debug on, comparing winner, turns, end_reason and the full-log hash. **550/550 identical** (`python3 -I tools/verify_final.py compare results/official_S2_verify_enginecheck_cpython3.13.jsonl results/official_S2_verify_enginecheck_pypy3.11.jsonl`). PyPy 3.11.13 ran 23.9 battles/s on one core against 13.8 for CPython, with logs on.
- The holdout runs themselves used PyPy with debug off, the same as the official call.

## Tables (generated by `tools/verify_final.py stats --update-final`)

<!-- TABLES:BEGIN -->

### Per team (headline)

| Team | L = mean T1 [95% CI] | public | aggressive | patient | T1 gate (all >= 75%) | T2 mean | policy (Giratina) | T3core mean (n) | stretch mean | adv mean | R |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `d92ee6b7a6961744` | **94.91** [94.68, 95.15] | 85.61 | 99.99 | 99.14 | PASS | 75.70 | 32.40 | 52.31 (27) | 17.82 (3) | 1.52 (6) | 83.72 |
| `5697301d6f0b85b2` | **94.88** [94.64, 95.12] | 85.51 | 99.99 | 99.14 | PASS | 75.65 | 32.35 | 52.28 (27) | 17.82 (3) | 1.52 (6) | 83.68 |
| `cc4083dc06512ce5` | **94.91** [94.67, 95.14] | 85.51 | 99.99 | 99.22 | PASS | 75.58 | 32.00 | 52.09 (27) | 17.87 (3) | 1.57 (6) | 83.65 |
| `87407795dd7a6146` | **95.03** [94.80, 95.26] | 85.46 | 99.99 | 99.64 | PASS | 74.32 | 34.20 | 50.42 (27) | 19.08 (3) | 0.80 (6) | 83.16 |
| `0dc6e70ef1bf0935` | **95.07** [94.83, 95.30] | 85.46 | 99.99 | 99.75 | PASS | 74.32 | 34.20 | 50.43 (27) | 19.08 (3) | 0.80 (6) | 83.18 |

### Per variant (N, Wilson 95% CI, avg turns in wins, seeds, complete)

| Team | Bucket | Variant | N | wins | win % [95% Wilson] | avg turns (wins) | seeds | complete |
|---|---|---|---|---|---|---|---|---|
| `d92ee6b7a6961744` | t1 | public | 10000 | 8561 | 85.61 [84.91, 86.28] | 12.5 | 10000000-10009999 | yes |
| `d92ee6b7a6961744` | t1 | aggressive | 10000 | 9999 | 99.99 [99.94, 100.00] | 8.7 | 10000000-10009999 | yes |
| `d92ee6b7a6961744` | t1 | patient | 10000 | 9914 | 99.14 [98.94, 99.30] | 16.9 | 10000000-10009999 | yes |
| `d92ee6b7a6961744` | t2 | offensive | 2000 | 1730 | 86.50 [84.93, 87.93] | 12.2 | 10000000-10001999 | yes |
| `d92ee6b7a6961744` | t2 | defensive | 2000 | 1733 | 86.65 [85.09, 88.07] | 13.2 | 10000000-10001999 | yes |
| `d92ee6b7a6961744` | t2 | speed | 2000 | 1715 | 85.75 [84.15, 87.21] | 12.6 | 10000000-10001999 | yes |
| `d92ee6b7a6961744` | t2 | status | 2000 | 1744 | 87.20 [85.66, 88.59] | 12.7 | 10000000-10001999 | yes |
| `d92ee6b7a6961744` | t2 | policy | 2000 | 648 | 32.40 [30.38, 34.48] | 12.3 | 10000000-10001999 | yes |
| `5697301d6f0b85b2` | t1 | public | 10000 | 8551 | 85.51 [84.81, 86.19] | 12.5 | 10000000-10009999 | yes |
| `5697301d6f0b85b2` | t1 | aggressive | 10000 | 9999 | 99.99 [99.94, 100.00] | 8.7 | 10000000-10009999 | yes |
| `5697301d6f0b85b2` | t1 | patient | 10000 | 9914 | 99.14 [98.94, 99.30] | 16.9 | 10000000-10009999 | yes |
| `5697301d6f0b85b2` | t2 | offensive | 2000 | 1729 | 86.45 [84.88, 87.88] | 12.2 | 10000000-10001999 | yes |
| `5697301d6f0b85b2` | t2 | defensive | 2000 | 1732 | 86.60 [85.04, 88.02] | 13.2 | 10000000-10001999 | yes |
| `5697301d6f0b85b2` | t2 | speed | 2000 | 1714 | 85.70 [84.10, 87.17] | 12.6 | 10000000-10001999 | yes |
| `5697301d6f0b85b2` | t2 | status | 2000 | 1743 | 87.15 [85.61, 88.55] | 12.7 | 10000000-10001999 | yes |
| `5697301d6f0b85b2` | t2 | policy | 2000 | 647 | 32.35 [30.34, 34.43] | 12.3 | 10000000-10001999 | yes |
| `cc4083dc06512ce5` | t1 | public | 10000 | 8551 | 85.51 [84.81, 86.19] | 12.5 | 10000000-10009999 | yes |
| `cc4083dc06512ce5` | t1 | aggressive | 10000 | 9999 | 99.99 [99.94, 100.00] | 8.7 | 10000000-10009999 | yes |
| `cc4083dc06512ce5` | t1 | patient | 10000 | 9922 | 99.22 [99.03, 99.37] | 17.0 | 10000000-10009999 | yes |
| `cc4083dc06512ce5` | t2 | offensive | 2000 | 1729 | 86.45 [84.88, 87.88] | 12.2 | 10000000-10001999 | yes |
| `cc4083dc06512ce5` | t2 | defensive | 2000 | 1732 | 86.60 [85.04, 88.02] | 13.2 | 10000000-10001999 | yes |
| `cc4083dc06512ce5` | t2 | speed | 2000 | 1714 | 85.70 [84.10, 87.17] | 12.6 | 10000000-10001999 | yes |
| `cc4083dc06512ce5` | t2 | status | 2000 | 1743 | 87.15 [85.61, 88.55] | 12.7 | 10000000-10001999 | yes |
| `cc4083dc06512ce5` | t2 | policy | 2000 | 640 | 32.00 [29.99, 34.08] | 12.3 | 10000000-10001999 | yes |
| `87407795dd7a6146` | t1 | public | 10000 | 8546 | 85.46 [84.76, 86.14] | 12.4 | 10000000-10009999 | yes |
| `87407795dd7a6146` | t1 | aggressive | 10000 | 9999 | 99.99 [99.94, 100.00] | 8.6 | 10000000-10009999 | yes |
| `87407795dd7a6146` | t1 | patient | 10000 | 9964 | 99.64 [99.50, 99.74] | 16.1 | 10000000-10009999 | yes |
| `87407795dd7a6146` | t2 | offensive | 2000 | 1604 | 80.20 [78.40, 81.89] | 12.0 | 10000000-10001999 | yes |
| `87407795dd7a6146` | t2 | defensive | 2000 | 1659 | 82.95 [81.24, 84.53] | 12.9 | 10000000-10001999 | yes |
| `87407795dd7a6146` | t2 | speed | 2000 | 1705 | 85.25 [83.63, 86.74] | 12.6 | 10000000-10001999 | yes |
| `87407795dd7a6146` | t2 | status | 2000 | 1780 | 89.00 [87.55, 90.30] | 12.6 | 10000000-10001999 | yes |
| `87407795dd7a6146` | t2 | policy | 2000 | 684 | 34.20 [32.15, 36.31] | 12.3 | 10000000-10001999 | yes |
| `0dc6e70ef1bf0935` | t1 | public | 10000 | 8546 | 85.46 [84.76, 86.14] | 12.4 | 10000000-10009999 | yes |
| `0dc6e70ef1bf0935` | t1 | aggressive | 10000 | 9999 | 99.99 [99.94, 100.00] | 8.6 | 10000000-10009999 | yes |
| `0dc6e70ef1bf0935` | t1 | patient | 10000 | 9975 | 99.75 [99.63, 99.83] | 16.1 | 10000000-10009999 | yes |
| `0dc6e70ef1bf0935` | t2 | offensive | 2000 | 1604 | 80.20 [78.40, 81.89] | 12.0 | 10000000-10001999 | yes |
| `0dc6e70ef1bf0935` | t2 | defensive | 2000 | 1659 | 82.95 [81.24, 84.53] | 12.9 | 10000000-10001999 | yes |
| `0dc6e70ef1bf0935` | t2 | speed | 2000 | 1705 | 85.25 [83.63, 86.74] | 12.6 | 10000000-10001999 | yes |
| `0dc6e70ef1bf0935` | t2 | status | 2000 | 1780 | 89.00 [87.55, 90.30] | 12.6 | 10000000-10001999 | yes |
| `0dc6e70ef1bf0935` | t2 | policy | 2000 | 684 | 34.20 [32.15, 36.31] | 12.3 | 10000000-10001999 | yes |

<details><summary>Per Tier 3 / stretch / adv config (N = 2,000 each, seeds 10,000,000-10,001,999)</summary>

| Team | Bucket | Config | wins/N | win % [95% Wilson] | avg turns (wins) | complete |
|---|---|---|---|---|---|---|
| `d92ee6b7a6961744` | t3core | file:t3_cyn_public_a | 1645/2000 | 82.25 [80.51, 83.86] | 12.7 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_public_b | 1760/2000 | 88.00 [86.50, 89.35] | 12.2 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_public_c | 1824/2000 | 91.20 [89.88, 92.36] | 12.2 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_public_d1 | 1769/2000 | 88.45 [86.97, 89.78] | 12.1 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_aggressive_a | 1975/2000 | 98.75 [98.16, 99.15] | 10.0 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_aggressive_b | 1999/2000 | 99.95 [99.72, 99.99] | 9.1 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_patient_a | 1836/2000 | 91.80 [90.52, 92.92] | 14.8 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_patient_b | 1836/2000 | 91.80 [90.52, 92.92] | 14.8 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_cyn_giratina | 987/2000 | 49.35 [47.16, 51.54] | 12.3 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_dpp_ou_offense | 15/2000 | 0.75 [0.46, 1.23] | 12.5 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_dpp_ou_offense_d1 | 119/2000 | 5.95 [5.00, 7.07] | 13.1 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_mono_dragon | 307/2000 | 15.35 [13.84, 17.00] | 12.7 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_mono_dragon_aggr | 376/2000 | 18.80 [17.15, 20.57] | 13.4 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.9 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `d92ee6b7a6961744` | t3core | file:t3_bulky_stall | 8/2000 | 0.40 [0.20, 0.79] | 15.0 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_ghost_heavy | 90/2000 | 4.50 [3.68, 5.50] | 14.2 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_priority_heavy | 1334/2000 | 66.70 [64.60, 68.73] | 11.1 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_no_weakness | 1961/2000 | 98.05 [97.35, 98.57] | 13.5 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_physical_brutes | 304/2000 | 15.20 [13.69, 16.84] | 15.4 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_ohko_gamble | 1269/2000 | 63.45 [61.32, 65.53] | 16.4 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_fire_electric | 1387/2000 | 69.35 [67.29, 71.33] | 11.4 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_fighting_heavy | 1866/2000 | 93.30 [92.12, 94.31] | 11.6 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_fast_physical | 842/2000 | 42.10 [39.95, 44.28] | 13.7 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_legend_mixed | 6/2000 | 0.30 [0.14, 0.65] | 14.8 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_fixed_damage | 719/2000 | 35.95 [33.88, 38.08] | 11.5 | yes |
| `d92ee6b7a6961744` | t3core | file:t3_legend_mixed_d1 | 15/2000 | 0.75 [0.46, 1.23] | 14.8 | yes |
| `d92ee6b7a6961744` | stretch | file:t3_dpp_ou_bulky | 1069/2000 | 53.45 [51.26, 55.63] | 11.2 | yes |
| `d92ee6b7a6961744` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `d92ee6b7a6961744` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `d92ee6b7a6961744` | adv | file:t3_adv_r1_881 | 14/2000 | 0.70 [0.42, 1.17] | 14.4 | yes |
| `d92ee6b7a6961744` | adv | file:t3_adv_r1_942 | 10/2000 | 0.50 [0.27, 0.92] | 13.5 | yes |
| `d92ee6b7a6961744` | adv | file:t3_adv_r2_827 | 16/2000 | 0.80 [0.49, 1.30] | 13.7 | yes |
| `d92ee6b7a6961744` | adv | file:t3_adv_r2_858 | 16/2000 | 0.80 [0.49, 1.30] | 13.7 | yes |
| `d92ee6b7a6961744` | adv | file:t3_adv_r3_847 | 63/2000 | 3.15 [2.47, 4.01] | 14.8 | yes |
| `d92ee6b7a6961744` | adv | file:t3_adv_r3_934 | 63/2000 | 3.15 [2.47, 4.01] | 14.8 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_public_a | 1642/2000 | 82.10 [80.36, 83.72] | 12.7 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_public_b | 1757/2000 | 87.85 [86.35, 89.21] | 12.2 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_public_c | 1824/2000 | 91.20 [89.88, 92.36] | 12.2 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_public_d1 | 1769/2000 | 88.45 [86.97, 89.78] | 12.1 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_aggressive_a | 1975/2000 | 98.75 [98.16, 99.15] | 10.0 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_aggressive_b | 1999/2000 | 99.95 [99.72, 99.99] | 9.1 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_patient_a | 1836/2000 | 91.80 [90.52, 92.92] | 14.8 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_patient_b | 1836/2000 | 91.80 [90.52, 92.92] | 14.8 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_cyn_giratina | 974/2000 | 48.70 [46.51, 50.89] | 12.2 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_dpp_ou_offense | 15/2000 | 0.75 [0.46, 1.23] | 12.5 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_dpp_ou_offense_d1 | 119/2000 | 5.95 [5.00, 7.07] | 13.1 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_mono_dragon | 307/2000 | 15.35 [13.84, 17.00] | 12.7 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_mono_dragon_aggr | 376/2000 | 18.80 [17.15, 20.57] | 13.4 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.9 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `5697301d6f0b85b2` | t3core | file:t3_bulky_stall | 8/2000 | 0.40 [0.20, 0.79] | 15.0 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_ghost_heavy | 90/2000 | 4.50 [3.68, 5.50] | 14.2 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_priority_heavy | 1334/2000 | 66.70 [64.60, 68.73] | 11.1 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_no_weakness | 1961/2000 | 98.05 [97.35, 98.57] | 13.5 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_physical_brutes | 304/2000 | 15.20 [13.69, 16.84] | 15.4 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_ohko_gamble | 1269/2000 | 63.45 [61.32, 65.53] | 16.4 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_fire_electric | 1387/2000 | 69.35 [67.29, 71.33] | 11.4 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_fighting_heavy | 1866/2000 | 93.30 [92.12, 94.31] | 11.6 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_fast_physical | 842/2000 | 42.10 [39.95, 44.28] | 13.7 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_legend_mixed | 6/2000 | 0.30 [0.14, 0.65] | 14.8 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_fixed_damage | 719/2000 | 35.95 [33.88, 38.08] | 11.5 | yes |
| `5697301d6f0b85b2` | t3core | file:t3_legend_mixed_d1 | 15/2000 | 0.75 [0.46, 1.23] | 14.8 | yes |
| `5697301d6f0b85b2` | stretch | file:t3_dpp_ou_bulky | 1069/2000 | 53.45 [51.26, 55.63] | 11.2 | yes |
| `5697301d6f0b85b2` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `5697301d6f0b85b2` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `5697301d6f0b85b2` | adv | file:t3_adv_r1_881 | 14/2000 | 0.70 [0.42, 1.17] | 14.4 | yes |
| `5697301d6f0b85b2` | adv | file:t3_adv_r1_942 | 10/2000 | 0.50 [0.27, 0.92] | 13.5 | yes |
| `5697301d6f0b85b2` | adv | file:t3_adv_r2_827 | 16/2000 | 0.80 [0.49, 1.30] | 13.7 | yes |
| `5697301d6f0b85b2` | adv | file:t3_adv_r2_858 | 16/2000 | 0.80 [0.49, 1.30] | 13.7 | yes |
| `5697301d6f0b85b2` | adv | file:t3_adv_r3_847 | 63/2000 | 3.15 [2.47, 4.01] | 14.8 | yes |
| `5697301d6f0b85b2` | adv | file:t3_adv_r3_934 | 63/2000 | 3.15 [2.47, 4.01] | 14.8 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_public_a | 1642/2000 | 82.10 [80.36, 83.72] | 12.7 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_public_b | 1757/2000 | 87.85 [86.35, 89.21] | 12.2 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_public_c | 1824/2000 | 91.20 [89.88, 92.36] | 12.2 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_public_d1 | 1769/2000 | 88.45 [86.97, 89.78] | 12.1 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_aggressive_a | 1975/2000 | 98.75 [98.16, 99.15] | 10.0 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_aggressive_b | 1999/2000 | 99.95 [99.72, 99.99] | 9.1 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_patient_a | 1831/2000 | 91.55 [90.25, 92.69] | 14.7 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_patient_b | 1820/2000 | 91.00 [89.67, 92.18] | 14.8 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_cyn_giratina | 965/2000 | 48.25 [46.07, 50.44] | 12.2 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_dpp_ou_offense | 15/2000 | 0.75 [0.46, 1.23] | 12.5 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_dpp_ou_offense_d1 | 119/2000 | 5.95 [5.00, 7.07] | 13.1 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_mono_dragon | 307/2000 | 15.35 [13.84, 17.00] | 12.7 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_mono_dragon_aggr | 376/2000 | 18.80 [17.15, 20.57] | 13.4 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.9 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_fast_special | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `cc4083dc06512ce5` | t3core | file:t3_bulky_stall | 5/2000 | 0.25 [0.11, 0.58] | 13.4 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_ghost_heavy | 90/2000 | 4.50 [3.68, 5.50] | 14.2 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_priority_heavy | 1334/2000 | 66.70 [64.60, 68.73] | 11.1 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_no_weakness | 1961/2000 | 98.05 [97.35, 98.57] | 13.5 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_physical_brutes | 288/2000 | 14.40 [12.93, 16.01] | 15.5 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_ohko_gamble | 1230/2000 | 61.50 [59.35, 63.61] | 16.5 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_fire_electric | 1387/2000 | 69.35 [67.29, 71.33] | 11.4 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_fighting_heavy | 1866/2000 | 93.30 [92.12, 94.31] | 11.6 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_fast_physical | 827/2000 | 41.35 [39.21, 43.52] | 14.0 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_legend_mixed | 6/2000 | 0.30 [0.14, 0.65] | 14.8 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_fixed_damage | 719/2000 | 35.95 [33.88, 38.08] | 11.5 | yes |
| `cc4083dc06512ce5` | t3core | file:t3_legend_mixed_d1 | 15/2000 | 0.75 [0.46, 1.23] | 14.8 | yes |
| `cc4083dc06512ce5` | stretch | file:t3_dpp_ou_bulky | 1072/2000 | 53.60 [51.41, 55.78] | 11.2 | yes |
| `cc4083dc06512ce5` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `cc4083dc06512ce5` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `cc4083dc06512ce5` | adv | file:t3_adv_r1_881 | 14/2000 | 0.70 [0.42, 1.17] | 14.4 | yes |
| `cc4083dc06512ce5` | adv | file:t3_adv_r1_942 | 10/2000 | 0.50 [0.27, 0.92] | 13.5 | yes |
| `cc4083dc06512ce5` | adv | file:t3_adv_r2_827 | 16/2000 | 0.80 [0.49, 1.30] | 13.7 | yes |
| `cc4083dc06512ce5` | adv | file:t3_adv_r2_858 | 16/2000 | 0.80 [0.49, 1.30] | 13.7 | yes |
| `cc4083dc06512ce5` | adv | file:t3_adv_r3_847 | 66/2000 | 3.30 [2.60, 4.18] | 14.8 | yes |
| `cc4083dc06512ce5` | adv | file:t3_adv_r3_934 | 66/2000 | 3.30 [2.60, 4.18] | 14.8 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_public_a | 1409/2000 | 70.45 [68.41, 72.41] | 12.4 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_public_b | 1634/2000 | 81.70 [79.95, 83.33] | 12.0 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_public_c | 1782/2000 | 89.10 [87.66, 90.39] | 12.1 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_public_d1 | 1597/2000 | 79.85 [78.04, 81.55] | 11.9 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_aggressive_a | 1975/2000 | 98.75 [98.16, 99.15] | 9.8 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_aggressive_b | 1999/2000 | 99.95 [99.72, 99.99] | 8.9 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_patient_a | 1854/2000 | 92.70 [91.48, 93.76] | 14.5 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_patient_b | 1822/2000 | 91.10 [89.77, 92.27] | 14.5 | yes |
| `87407795dd7a6146` | t3core | file:t3_cyn_giratina | 1100/2000 | 55.00 [52.81, 57.17] | 12.4 | yes |
| `87407795dd7a6146` | t3core | file:t3_dpp_ou_offense | 10/2000 | 0.50 [0.27, 0.92] | 11.6 | yes |
| `87407795dd7a6146` | t3core | file:t3_dpp_ou_offense_d1 | 47/2000 | 2.35 [1.77, 3.11] | 11.5 | yes |
| `87407795dd7a6146` | t3core | file:t3_mono_dragon | 173/2000 | 8.65 [7.50, 9.96] | 12.0 | yes |
| `87407795dd7a6146` | t3core | file:t3_mono_dragon_aggr | 159/2000 | 7.95 [6.84, 9.22] | 13.0 | yes |
| `87407795dd7a6146` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.9 | yes |
| `87407795dd7a6146` | t3core | file:t3_fast_special | 2/2000 | 0.10 [0.03, 0.36] | 13.0 | yes |
| `87407795dd7a6146` | t3core | file:t3_bulky_stall | 10/2000 | 0.50 [0.27, 0.92] | 13.4 | yes |
| `87407795dd7a6146` | t3core | file:t3_ghost_heavy | 129/2000 | 6.45 [5.45, 7.61] | 14.4 | yes |
| `87407795dd7a6146` | t3core | file:t3_priority_heavy | 1368/2000 | 68.40 [66.33, 70.40] | 11.2 | yes |
| `87407795dd7a6146` | t3core | file:t3_no_weakness | 1943/2000 | 97.15 [96.33, 97.79] | 13.6 | yes |
| `87407795dd7a6146` | t3core | file:t3_physical_brutes | 458/2000 | 22.90 [21.11, 24.79] | 14.3 | yes |
| `87407795dd7a6146` | t3core | file:t3_ohko_gamble | 1108/2000 | 55.40 [53.21, 57.57] | 15.6 | yes |
| `87407795dd7a6146` | t3core | file:t3_fire_electric | 1392/2000 | 69.60 [67.55, 71.58] | 11.4 | yes |
| `87407795dd7a6146` | t3core | file:t3_fighting_heavy | 1823/2000 | 91.15 [89.83, 92.32] | 11.3 | yes |
| `87407795dd7a6146` | t3core | file:t3_fast_physical | 648/2000 | 32.40 [30.38, 34.48] | 13.8 | yes |
| `87407795dd7a6146` | t3core | file:t3_legend_mixed | 53/2000 | 2.65 [2.03, 3.45] | 14.6 | yes |
| `87407795dd7a6146` | t3core | file:t3_fixed_damage | 674/2000 | 33.70 [31.66, 35.80] | 11.3 | yes |
| `87407795dd7a6146` | t3core | file:t3_legend_mixed_d1 | 59/2000 | 2.95 [2.29, 3.79] | 14.9 | yes |
| `87407795dd7a6146` | stretch | file:t3_dpp_ou_bulky | 1145/2000 | 57.25 [55.07, 59.40] | 10.4 | yes |
| `87407795dd7a6146` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `87407795dd7a6146` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `87407795dd7a6146` | adv | file:t3_adv_r1_881 | 1/2000 | 0.05 [0.01, 0.28] | 13.0 | yes |
| `87407795dd7a6146` | adv | file:t3_adv_r1_942 | 1/2000 | 0.05 [0.01, 0.28] | 13.0 | yes |
| `87407795dd7a6146` | adv | file:t3_adv_r2_827 | 5/2000 | 0.25 [0.11, 0.58] | 13.6 | yes |
| `87407795dd7a6146` | adv | file:t3_adv_r2_858 | 5/2000 | 0.25 [0.11, 0.58] | 13.6 | yes |
| `87407795dd7a6146` | adv | file:t3_adv_r3_847 | 42/2000 | 2.10 [1.56, 2.83] | 14.8 | yes |
| `87407795dd7a6146` | adv | file:t3_adv_r3_934 | 42/2000 | 2.10 [1.56, 2.83] | 14.8 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_a | 1409/2000 | 70.45 [68.41, 72.41] | 12.4 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_b | 1634/2000 | 81.70 [79.95, 83.33] | 12.0 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_c | 1782/2000 | 89.10 [87.66, 90.39] | 12.1 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_public_d1 | 1598/2000 | 79.90 [78.09, 81.60] | 11.9 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_aggressive_a | 1975/2000 | 98.75 [98.16, 99.15] | 9.8 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_aggressive_b | 1999/2000 | 99.95 [99.72, 99.99] | 8.9 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_patient_a | 1857/2000 | 92.85 [91.64, 93.90] | 14.5 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_patient_b | 1832/2000 | 91.60 [90.30, 92.74] | 14.5 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_cyn_giratina | 1100/2000 | 55.00 [52.81, 57.17] | 12.4 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_dpp_ou_offense | 10/2000 | 0.50 [0.27, 0.92] | 11.6 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_dpp_ou_offense_d1 | 47/2000 | 2.35 [1.77, 3.11] | 11.5 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_mono_dragon | 173/2000 | 8.65 [7.50, 9.96] | 12.0 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_mono_dragon_aggr | 159/2000 | 7.95 [6.84, 9.22] | 13.0 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_mono_steel | 2000/2000 | 100.00 [99.81, 100.00] | 8.9 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_fast_special | 2/2000 | 0.10 [0.03, 0.36] | 13.0 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_bulky_stall | 10/2000 | 0.50 [0.27, 0.92] | 13.4 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_ghost_heavy | 128/2000 | 6.40 [5.41, 7.56] | 14.4 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_priority_heavy | 1368/2000 | 68.40 [66.33, 70.40] | 11.2 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_no_weakness | 1945/2000 | 97.25 [96.44, 97.88] | 13.6 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_physical_brutes | 437/2000 | 21.85 [20.09, 23.71] | 14.1 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_ohko_gamble | 1118/2000 | 55.90 [53.71, 58.06] | 15.6 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_fire_electric | 1392/2000 | 69.60 [67.55, 71.58] | 11.4 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_fighting_heavy | 1823/2000 | 91.15 [89.83, 92.32] | 11.3 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_fast_physical | 648/2000 | 32.40 [30.38, 34.48] | 13.8 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_legend_mixed | 53/2000 | 2.65 [2.03, 3.45] | 14.6 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_fixed_damage | 674/2000 | 33.70 [31.66, 35.80] | 11.3 | yes |
| `0dc6e70ef1bf0935` | t3core | file:t3_legend_mixed_d1 | 59/2000 | 2.95 [2.29, 3.79] | 14.9 | yes |
| `0dc6e70ef1bf0935` | stretch | file:t3_dpp_ou_bulky | 1145/2000 | 57.25 [55.07, 59.40] | 10.4 | yes |
| `0dc6e70ef1bf0935` | stretch | file:t3_ubers | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `0dc6e70ef1bf0935` | stretch | file:t3_ubers_d1 | 0/2000 | 0.00 [0.00, 0.19] | - | yes |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r1_881 | 1/2000 | 0.05 [0.01, 0.28] | 13.0 | yes |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r1_942 | 1/2000 | 0.05 [0.01, 0.28] | 13.0 | yes |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r2_827 | 5/2000 | 0.25 [0.11, 0.58] | 13.6 | yes |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r2_858 | 5/2000 | 0.25 [0.11, 0.58] | 13.6 | yes |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r3_847 | 42/2000 | 2.10 [1.56, 2.83] | 14.8 | yes |
| `0dc6e70ef1bf0935` | adv | file:t3_adv_r3_934 | 42/2000 | 2.10 [1.56, 2.83] | 14.8 | yes |

</details>

<!-- TABLES:END -->

## Reproduce

```
bash tools/verify_vendor.sh                               # vendor/sim unchanged
PYPY=<pypy3.11 binary>; python3 -I tools/verify_final.py selfcheck --n 10
$PYPY -I tools/verify_final.py selfcheck --n 10
python3 -I tools/verify_final.py compare results/official_S2_verify_enginecheck_cpython3.13.jsonl results/official_S2_verify_enginecheck_pypy3.11.jsonl
python3 tools/verify_final.py plan --py $PYPY             # 25 queue commands (5 teams x 5 buckets)
python3 tools/jobqueue.py add --name verify-<team>-<bucket> -- "$PYPY -I tools/verify_final.py run --team <hash> --bucket <bucket> --workers 4"
python3 -I tools/verify_final.py stats --update-final     # tables
python3 -I tools/verify_final.py submit                  # selection rule -> submission/
python3 -I tools/verify_final.py validate
```

The run is resumable: re-running a bucket skips seeds already in `results/official_S2_verify_<team>_<bucket>.jsonl`.

## Totals and limits
- Battles run by the verifier: 560,000 holdout (5 teams x 112,000), 1,100 engine-equality battles (550 per interpreter, debug on), and 55 from an initial smoke test. About 561,155 in total.
- PyPy is a different interpreter from the one the organizers used, but it runs the same unchanged source. It was verified on 550 battles with full logs against CPython, not on the full holdout. The holdout ran only under PyPy. A CPython re-run of the submitted team on a sample would tighten this, if needed.
- Adv and stretch are reported separately and are not part of L or R.
- The `policy` variant (Giratina) is an official variant name passed as `variant=`. It is never the `policy=` argument, which is always left as `None`.

## Orchestrator decision (2026-12-01): paired selection rule adopted
The candidates share the holdout seeds (CRN), so the correct "within 1 SE" test is the paired one. The verifier's unpaired rule ignores the strong positive correlation between near-identical teams.
- Paired: `0dc6e7` − `d92ee6` = +0.15 pp L (paired SE 0.095, about 1.6 SE). The gain comes from patient: +0.61 pp, z = +6.48. Public −0.15 pp, z = −0.55. So `0dc6e7` is the best-L team.
- `d92ee6` has the best R (83.72 vs 83.18: T2 75.70 vs 74.32, T3core 52.31 vs 50.43).

Final files (both LEGAL with the official validator; vendor/sim verified unchanged):
- **`submission/team.json`: `0dc6e70ef1bf0935` (best L).** slaking, hoothoot, garchomp, hoppip, gliscor, togepi; cost 40.
  - L **95.07%** [94.83, 95.30]: public 85.46, aggressive 99.99, patient 99.75. N = 10,000 per variant, seeds 10,000,000–10,009,999.
  - R 83.18; Giratina 34.20 (N = 2,000).
- **`submission/team_allrounder.json`: `d92ee6b7a6961744` (best R).** slaking, marill, garchomp, hoppip, gliscor, togepi; cost 39.
  - L 94.91% [94.68, 95.15]: public 85.61, aggressive 99.99, patient 99.14.
  - **R 83.72**; Giratina 32.40.
