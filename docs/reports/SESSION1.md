![header](../../assets/docs/SESSION1.png)

# Session 1 report: Phases 0–2

Scope: Phase 0 (setup), Phase 1 (fast evaluator + parity), Phase 2 (exploit audit, candidates + 1v1 tables, opponent pool + objective). **No team search was run.** Detail is in `reports/parity.md`, `reports/exploits.md`, `reports/candidates.md` and `reports/pool.md`. Branch `claude/lucid-pascal-1zhtkj`, draft PR OmiChrome/Cynthia-Custodia#1.

## 1. Speed and parity

| Platform | Engine | 1 worker (battles/s) | All workers (battles/s) | Battles/hour |
|---|---|---|---|---|
| This box (4 cores, Xeon 2.1 GHz) | stock `vendor/sim` | 11.8 | 45 (4 workers, box shared with agents) | ~160k |
| This box | **fastsim** | 179 | 751 (4 workers) | **~2.7M** |
| Kaggle CPU kernel (4 vCPU = 2 cores with hyperthreading, 31 GB) | stock | 6.1 | 11.9 (4 workers) | ~43k |
| Kaggle CPU kernel | fastsim | 96 | 225 (4 workers) | ~810k per session |
| Kaggle TPU v5e-8 VM (as a CPU box) | none | not measured: the TPU v5e-8 probe kernel has sat in Kaggle's queue for 5+ h (capacity). 0 TPU hours used. | | |

Throughput is measured with `tools/probe_box.py` on MEOMEOW, cycling public/aggressive/patient, 60 s per setting, on an idle box (fastsim rows). Per core, fastsim is about 15x stock here (179 vs 11.8 battles/s). Agent A's same-core comparison of stock vs fast is **13.8x** (7.3 vs 101 ms/battle with the box loaded); `reports/parity.md` has the profile.

- **fastsim** (`fastsim/`) is a copy of the engine with only behaviour-preserving optimizations: memoized `expected_damage`, damage and type lookups; copy-on-write state instead of deepcopy; data loaded once per process. It has the same API as `engine.runner.run_battle`; `variant` may also be a JSON path or dict, and `run_battle_teams` runs 1v1 and other non-6v6 matchups.
- **Parity:**
  - Agent A's preliminary gate: 11,000 battles, **0 mismatches**. That is seeds 0–199 × 5 teams × (8 official variants + 3 synthetic configs), comparing the full `debug=True` log and every result field.
  - Full gate: **84,500 battles, 0 mismatches** (seeds 0–1999 × 5 teams × 8 official variants + seeds 0–299 × 3 synthetic configs; `python tools/parity.py summary`).
  - My own spot-check (`tools/parity_spotcheck.py`): 4 new random legal teams plus both baselines with their move order reversed, × 8 variants × seeds 777000+. **720/720 identical.**
  - Agent C's check: 1v1 mode, 150 cells × 40 seeds, 0 mismatches.
  - Both engines also match under PyPy (same 11k battles), so the RNG is identical.
- **PyPy 3.11 works but is not worth it.** The stock engine runs 2x faster under PyPy; fastsim runs 2x *slower* under PyPy (15 ms). Use CPython + fastsim.
- **Rust is not needed.** The brief's threshold of about 100k battles/hour is beaten by about 27x on this box alone.
- `tools/eval.py` is the CLI (multiprocess, CRN seeds, resumable, Wilson CIs). It takes `--team`, `--variants tier1|tier2|all|name|file:x.json`, `--n`, `--seed-start`, `--workers`, `--engine fast|vendor` and `--out`.

## 2. Exploit findings, ranked (Agent B; vendor/sim, seeds 0–299, paired z on shared seeds)

| # | Finding | Evidence | Value |
|---|---|---|---|
| 1 | **The pilot cannot see HP.** The observation omits the opponent's `current_hp`, so the pilot treats every Cynthia mon as 100/100 HP and plays argmax min(E[dmg], 100). Ties go to the **lowest move slot**, so move order is part of the team. | The model matches 94% / 90% of 2,727 pilot decisions. Reversing Slaking's moves in DataSage: patient −10.7 pp (z=−5.3), mean −3.3 pp (z=−4.9). | High |
| 2 | **A phantom-KO bug makes the pilot switch.** An action that does not hit scores as if it KO'd. As a result the pilot switches voluntarily, contrary to the docs, and skips non-KO priority moves when it is doomed. | 49–113 voluntary switches per 100–200 battles. Switching off (analysis only): MEOMEOW vs patient 75% → 38% (z=−8.8); DataSage patient +6 pp, public −2 pp. | High |
| 3 | **No secondary effects exist.** There are no status conditions, stat stages, flinch, recharge or self-drops, and all 201 supported moves are damage moves. CLAUDE.md §6 hypotheses on boosts, flinch and paralysis do not apply. | Code, plus `move_catalog.py` | High (structural) |
| 4 | **Patient Cynthia's switching costs DataSage 13 pp**, while public's switching is not significant. | DataSage vs patient: 76.7 → 89.7% if she never switches (z=+4.0) | High vs patient |
| 5 | **Her lead decides public.** The lead is uniform over her 6. Our slot 0 faints in 200/200 battles. | DataSage: 40/41 vs a Roserade lead, but 9/35 Gastrodon, 7/35 Spiritomb, 7/26 Milotic. MEOMEOW: 3/29 vs a Lucario lead. | High |
| 6 | **Main killers:** Garchomp's EQ, Lucario's Aura Sphere and E-Speed, Roserade's Sludge Bomb, Gastrodon. Cynthia almost never misses: her scorer counts accuracy twice, so she avoids inaccurate moves. | Garchomp's EQ: 191–269 KOs per 200 battles. 3–5 misses per 200 battles. | Med |
| 7 | **Priority quirks in the data.** Extreme Speed is +2 here (Gen 4 is +1). Feint is a plain 50-BP +2 move that always hits. | `moves.csv` | Med |
| 8 | **Cost = max(1, round((BST−150)/40)) exactly.** Slaking (13 points, no Truant) is the outlier. Others: Rampardos 9, Cranidos 5, Alakazam 8. | 458/458 species | High (known) |
| 9 | Fixed-damage moves (50 flat) are fine filler. OHKO moves work (30%, only type immunity stops them) but add nothing. | Swinub Blizzard → Fissure: +0.2 pp (n=900) | Low |
| 10 | `level`, `time_budget_ms` and `switch_threshold` are never read. Results don't depend on machine speed, and "level 6" and "level 1" Cynthia are the same AI. | grep | Info |

## 3. Candidates and 1v1 tables (Agent C)

- **458 legal species** (validator rules), of which 443 can field 4 supported moves. Pruned with an ε-frontier on an expected-damage duel model (Spearman 0.87 vs real 1v1; 94% of win/loss calls correct), then checked by running all 369 pruned species in real 1v1 (9 rescued). **83 species / 292 movesets kept**, stored in pilot move order, in `data/candidates.json`.
- **1v1 table** (`data/matchups_1v1.parquet`): fastsim, 200 CRN seeds per cell; 292 sets × 43 opponent mons (Tier 1 + Giratina + Tier 2 AIs); about 3.9M battles in about 13 min on 2 workers.

Best 1v1 performers (mean P(win) over each team's 6 mons, best set):

| vs | Top species (cost) |
|---|---|
| public | Slaking (13) 0.98, Snorlax (10) 0.87, Gyarados (10) 0.84, Garchomp (11) 0.81, Starmie (9) 0.71, Heracross (9) 0.69 |
| aggressive | Slaking 0.99, Garchomp 0.99, Hippowdon (9) 0.97, Swampert (10) 0.96, Gliscor (9) 0.95, Gastrodon (8) 0.94, Quagsire (7) 0.92 |
| patient | Slaking 1.00, Milotic (10) 0.96, Feraligatr (10) 0.91, Vaporeon (9) 0.90, Politoed (9) 0.88, Swampert 0.87 |
| Tier 1 overall | Slaking 0.99, Garchomp 0.88, Swampert 0.82, Milotic 0.79, Gliscor 0.77, Hippowdon 0.76, Snorlax 0.75 |

- Hardest single opponents: Giratina (only Slaking beats it, at 0.62), then Metagross, Garchomp, Milotic, Electivire.
- Cheap answers: Garchomp → Sealeo (6) 0.93; Spiritomb → Magnemite (4) 0.91; Skarmory → Magnemite or Voltorb (4) 1.00.
- Caveat: 1v1 starts both sides at full HP, Cynthia cannot switch, and games last 1–4 turns. Use it as a prior or surrogate feature, not as a score.

## 4. Baselines across the pool (Agent D; Tier 1: 1,000 seeds per variant from 50000; Tier 2/3: 300 per variant)

| | MEOMEOW | DataSage |
|---|---|---|
| public / aggressive / patient | 33.3 / 100.0 / 74.3 | 54.8 / 71.0 / 73.0 |
| **Tier 1 mean (official score)** | **69.2** [67.9, 70.6] | **66.3** [64.5, 67.8] |
| Tier 2 mean (offensive, defensive, speed, status, policy) | 28.9 | 47.8 |
| Tier 3 mean / CVaR25 (30 synthetic Cynthias) | 34.3 / 4.1 | 40.9 / 1.2 |
| J = .70·T1 + .15·T2 + .15·CVaR25(T3) | 53.4 [52.4, 54.4] | 53.7 [52.5, 54.9] |

- At seeds 50000–50299 these reproduce CLAUDE.md's table (MEOMEOW 33.7/100/76.3, DataSage 51.7/68.7/72.7).
- The two teams are near-opposites: MEOMEOW beats the aggressive and steel-heavy teams, DataSage beats everything built on the public team.
- The pool tooling is in place: `tools/custom_variant.py` (custom variants on vendor/sim, 800/800 identical to `run_battle`), `pool/manifest.json`, `tools/objective.py` (J with bootstrap CIs) and `tools/pool_eval.py`.

## 5. Surprises, corrections to CLAUDE.md, and the Phase 3 plan

**Things CLAUDE.md got wrong (the code wins; also listed in STATE.md):**
1. **"The pilot switches only on faint" is false.** It also switches tactically, through the phantom-KO bug, and this swings results by ±37 pp.
2. **No secondary effects exist.** §6 hypothesis 7 (boosts, flinch, paralysis) does not apply.
3. **Cynthia's level does nothing.** `level` is never read, and the private variants run the default config (depth 0, no `level` key). `aggressive` never switches tactically. Neither private variant shuffles its lead, so her leads are fixed: Salamence (aggressive) and Gliscor (patient).
4. **Battles are faster than stated:** 0.06–0.10 s stock (brief says 0.1–0.5), and 4–7 ms on fastsim.
5. **Kaggle "4 vCPU" is only 2 real cores**, about a quarter of this box.
6. **The `policy` boss mode is active on about 30% of seeds**, not the 60% the code comment says. Extreme Speed is +2 priority.
7. **The rulebook in the zip scores 100 battles per evaluation** (34/33/33). The expectation is the same; ours is just a lower-variance estimate.
8. **`team_hash` was move-order-insensitive.** It is now v2 (order-sensitive), and old rows are migrated (`tools/migrate_hash.py`).

**Infrastructure fixes made this session:**
- `checkpoint.sh` used `--autostash`, which raced with live appenders and lost 15 rows once; it now rebases only if the remote has diverged.
- `engine.data.load_all` reads `cynthia_data` relative to the CWD.

**Recommended Phase 3 plan:**
1. **Optimize the Tier 1 mean directly in fastsim; use J only as a tie-break and robustness gate.**
   - The hidden variants are known exactly and the user allows their use, so Tier 1 is the target.
   - J does not separate the two baselines (53.4 vs 53.7), and its CVaR25 term sits at the floor: 3 Tier-3 configs are 0% for every team.
   - Fix (Agent D's option b): move `t3_ubers*` and `t3_dpp_ou_bulky` to a "stretch" bucket and take CVaR over the rest.
2. **The search space must include move order and lead.**
   - Genome: 6 ordered slots × (species, moveset in pilot order).
   - Mutations: swap species (budget-repaired), swap set, permute moves within a mon, swap the lead/order.
   - The pilot's tie-break and voluntary switching make the bench part of the policy, so evaluate whole teams in the real sim. 1v1 tables serve as priors only.
3. **Warm starts:**
   - MEOMEOW and DataSage.
   - Slaking cores (Slaking is ≥ 0.98 vs every Tier 1 team in 1v1), filled to 40 points with answers from the 1v1 "threat → cheapest answer" table. Garchomp and Lucario answers are mandatory.
   - CP-SAT over the 1v1 table for coverage, cost ≤ 40.
4. **Evaluation budget:**
   - A Tier-1 rung of 3×1,000 battles costs about 4 s on this box, so roughly 900 full-fidelity teams/hour.
   - Use successive halving (60 → 240 → 1,000 → 4,000 per variant, CRN seeds, paired z / McNemar), with conservative elimination. The racing literature reports >20% losses from aggressive racing under heavy noise.
   - Rotate seed blocks every few generations. Holdout seeds start at 10,000,000.
5. **Surrogate and diversity:**
   - A LightGBM surrogate once about 2k teams are evaluated, with 1v1-table features.
   - A MAP-Elites archive over (cost profile, lead type), as in DSA-ME (Zhang et al., arXiv:2112.03534).
   - No GPU is needed.
6. **Housekeeping before Phase 3:**
   - Replace `common.done_keys` (re-scans all JSONL on each call) with per-run files plus an index (sqlite).
   - Keep Tier-1 official runs in their own files (`--glob`).

Reading that informed the plan:
- Zhang, Fontaine et al., *Deep Surrogate Assisted MAP-Elites for Automated Hearthstone Deckbuilding* (arXiv:2112.03534).
- Fontaine et al., *Mapping Hearthstone Deck Spaces through MAP-Elites with Sliding Boundaries* (GECCO 2019).
- Birattari et al., F-Race / iterated F-Race (irace), and the 2022 study on statistical races under noise (arXiv:2204.09353).
- Reis et al., *An adversarial approach for automated Pokémon team building and metagame balance* (IEEE ToG 2023).
