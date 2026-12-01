# FINAL: independent holdout verification (Stage 8, session 2)

Verifier: independent Stage 8 agent. It did not take part in the search and did not read the search checkpoints, boards or leaderboards. Inputs: the 5 candidate teams in `checkpoints/S2_final/verifier_candidates.json` (top 5 by L, and the top 3 by R within them), `pool/manifest.json`, and the bucket rules of `search/objectives.py`.

## Protocol

- **Engine:** the ORIGINAL `vendor/sim`, verified by `tools/verify_vendor.sh` before and after the runs. Official variants: `engine.runner.run_battle(team, seed, variant=name)`, never `policy=`. File configs (T3core, stretch, adv): `tools/custom_variant.run_battle_cfg`, a verified copy of the same loop (session 1: 800/800 identical to `run_battle`). fastsim is not used anywhere in this report.
- **Seeds (holdout, never used in search):** Tier 1 (public, aggressive, patient) = 10,000,000 to 10,009,999, N = 10,000 per variant. T2, T3core, stretch and adv = 10,000,000 to 10,001,999, N = 2,000 per config. The same seeds for every team (CRN).
- **Buckets:** T2 = offensive, defensive, speed, status, policy (policy = Giratina, reported explicitly). T3core = the 27 manifest tier-3 configs that are not stretch. Stretch = t3_ubers, t3_ubers_d1, t3_dpp_ou_bulky. Adv = the 6 files `pool/tier3/t3_adv_*.json`. Adv and stretch are reported separately and not in R.
- **Metrics:** win rate with Wilson 95% CI. L = mean of the three Tier-1 win rates, with SE from the three binomials (L CI = L ± 1.96 SE). T2 and T3core are unweighted means of their configs. R = 0.60·L + 0.25·T2 + 0.15·T3core. Gate: every Tier-1 variant >= 75%.
- **Engine equality (PyPy):** the unchanged vendor/sim also runs under PyPy 3.11.13 (about 1.7x faster on one core here). Before any holdout run, the two interpreters were compared on 550 battles (5 teams x 11 configs: the 8 official variants and 3 file configs, x 10 seeds at 20,000,000 to 20,000,009; debug on). Winner, turns, end_reason and the full-log hash matched in **550/550**. `results/official_S2_verify_enginecheck_cpython3.13.jsonl` against `..._pypy3.11.jsonl`, compare with `python3 tools/verify_final.py compare A B`.
- **Runs:** 25 resumable jobs (5 teams x 5 buckets) under PyPy with 4 workers, through `tools/jobqueue.py`. Rows: `results/official_S2_verify_<team>_<bucket>.jsonl` (run `official_S2_verify`, engine `vendor`, one row per battle).

<!-- TABLES:BEGIN -->
<!-- TABLES:END -->
