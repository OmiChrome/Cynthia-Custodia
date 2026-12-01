# Cynthia's Gauntlet: team optimization

Find the `team.json` (6 Pokemon x 4 moves, cost <= 40) with the highest win rate against Cynthia when played by the organizers' default policy. Simulator: the organizers' Gen 4 engine in `vendor/sim/` (read-only ground truth); our fast copy `fastsim/` is bit-exact with it. Score = mean of the three official win rates (public, aggressive, patient). The brief is `CLAUDE.md`; the plan is `reports/PHASE3_PLAN.md`; the live status is `STATE.md`.

**Battles simulated: 4,606,161** (S1: 4,335,980 reconstructed, a lower bound + S2: 270,181 counted by `tools/simcount.py`).

**Best L so far:** 69.2%

## Current best team(s)

_No team has passed the Stage 6/7 gates yet. The leaderboard is written by the search orchestrator to `checkpoints/leaderboard.json`._

## Key findings and exploits

1. **The pilot cannot see HP; move order is part of the team.** Pilot plays argmax min(E[dmg],100) with ties to the lowest move slot; model matches 94%/90% of 2,727 decisions. Reversing Slaking's moves in DataSage: mean -3.3 pp (z=-4.9), patient -10.7 pp (z=-5.3). (reports/exploits.md #1)
2. **Phantom-KO bug makes the pilot switch voluntarily.** 49-113 voluntary switches per 100-200 battles. Switching off (analysis only): MEOMEOW vs patient 75% -> 38% (z=-8.8); DataSage patient +6 pp, public -2 pp. (reports/exploits.md #2)
3. **No secondary effects exist (no status, stat stages, flinch, recharge).** All 201 supported moves are damage moves; 0 supported status moves. CLAUDE.md section 6 hypotheses on boosts, flinch and paralysis do not apply. (reports/exploits.md #3)
4. **Patient Cynthia's switching costs DataSage 13 pp.** DataSage vs patient: 76.7% -> 89.7% if she never switches (z=+4.0); public switching not significant. (reports/exploits.md #4)
5. **Her lead decides public; our slot 0 almost always faints.** Public lead is uniform over her 6. DataSage: 40/41 vs Roserade lead, 9/35 vs Gastrodon, 7/35 vs Spiritomb. Our slot 0 faints in 200/200 battles. (reports/exploits.md #5)
6. **Main killers on public: Garchomp EQ, Lucario Aura Sphere and E-Speed, Roserade Sludge Bomb.** MEOMEOW: Garchomp EQ 269 KOs and Aura Sphere 236 per 200 battles. Cynthia misses only 3-5 per 200 battles (her scorer counts accuracy twice). (reports/exploits.md #6)
7. **Extreme Speed is +2 in the data (Gen 4: +1); Feint is 50 BP +2.** moves.csv: Lucario's E-Speed beats all of our +1 moves. Feint is a plain 50-BP +2 move that always hits. (reports/exploits.md #7)
8. **Cost = max(1, round((BST-150)/40)) for all 458 legal species; Slaking is the outlier.** 0 exceptions in 458/458 species. Slaking (13 points, 225 HP / 180 Atk / 120 Spe, no Truant) does about 2 KOs per DataSage battle. (reports/exploits.md #8)
9. **Fixed-damage moves and OHKO moves add little.** Seismic Toss/Night Shade 50 fixed, OHKO 30% at equal level. Swinub Blizzard to Fissure: 0.689 -> 0.691 over 900 battles (b=0, c=2). (reports/exploits.md #9-10)
10. **Slaking is the only answer to Giratina; it is >= 0.98 in 1v1 vs every Tier 1 mon.** 1v1 table (fastsim N=200 per cell, seeds 300000-300199): Slaking 0.99 Tier-1 mean; Giratina best 0.62, Slaking only. (reports/SESSION1.md section 3)

## Major breaking points

| date | breaking point | before | after | evidence |
|---|---|---|---|---|
| 2026-11-30 | Reference team: MEOMEOW (shiroanon/meomeow) L = 69.2 | CLAUDE.md table: 70% mean (300 battles per variant) | Tier-1 mean L = 69.2 [67.9, 70.6] (N=1000 per variant, seeds 50000-50999): public 33.3, aggressive 100.0, patient 74.3 | results/D_baselines.jsonl (official_S1_baselines); reports/SESSION1.md section 4 |
| 2026-11-30 | Reference team: DataSage-Parth/cynthia-gauntlet L = 66.3 | MEOMEOW L 69.2 (best known) | Tier-1 mean L = 66.3 [64.5, 67.8]: public 54.8, aggressive 71.0, patient 73.0. Better public, worse aggressive. Public is the bottleneck. | results/D_baselines.jsonl (official_S1_baselines); reports/SESSION1.md section 4 |

## Progress

![Best L vs battles simulated](notebooks/plots/progress.png)

## Results store

| run class | run | battles |
|---|---|---|
| official | official_S1_baselines | 27,000 |
| search | S1_A_eval_smoke | 60 |
| search | S1_B_cyn_noswitch_ds | 600 |
| search | S1_B_cyn_noswitch_ds_pat | 600 |
| search | S1_B_cyn_noswitch_meo | 600 |
| search | S1_B_moveorder_ds | 900 |
| search | S1_B_ohko_swinub_ds | 1,200 |
| search | S2_me1 | 15,420 |
| search | S2_mech_lead | 97,550 |
| search | S2_mech_order | 105,000 |

## Commands

- `python tools/resultsdb.py rebuild` rebuilds the results index from the parquet shards and the session-1 JSONL files.
- `python tools/simcount.py total` prints the battle counts by kind.
- `tools/jobqueue.py add --name NAME -- "<command>"` queues a heavy simulation job (one at a time).
- `python tools/parity.py summary --tag telem` shows the telemetry-on parity gate.
