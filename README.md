# Cynthia's Gauntlet: team optimization

Find the `team.json` (6 Pokemon x 4 moves, cost <= 40) with the highest win rate against Cynthia when played by the organizers' default policy. Simulator: the organizers' Gen 4 engine in `vendor/sim/` (read-only ground truth); our fast copy `fastsim/` is bit-exact with it. Score = mean of the three official win rates (public, aggressive, patient). The brief is `CLAUDE.md`; the plan is `reports/PHASE3_PLAN.md`; the live status is `STATE.md`.

**Battles simulated: 16,927,321** (S1: 4,335,980 reconstructed, a lower bound + S2: 12,591,341 counted by `tools/simcount.py`).

**Best L so far:** 95.1%

## Current best team(s)

| name | L (Tier-1 mean) | R (all-rounder) | T2 | T3 core | stretch |
|---|---|---|---|---|---|
| best-L #1 | 95.1% | 83.8% | 75.7% | 52.0% | 17.3% |
| best-L #2 | 95.0% | 83.6% | 75.9% | 50.7% | 18.7% |
| best-L #3 | 94.8% | 83.1% | 74.5% | 50.6% | 18.6% |

**best-L #1**: `[{"species":"slaking","moves":["ice-punch","earthquake","fire-punch","strength"]},{"species":"marill","moves":["brick-break","double-edge","ice-beam","surf"]},{"species":"garchomp","moves":["surf","earthquake","dragon-claw","fire-blast"]},{"species":"hoppip","moves":["bullet-seed","confusion","aerial-ace","seed-bomb"]},{"species":"gliscor","moves":["earthquake","fire-fang","ice-fang","aqua-tail"]},{"species":"togepi","moves":["water-pulse","signal-beam","double-edge","fire-blast"]}]`

| variant | win rate | 95% CI | N | seeds |
|---|---|---|---|---|
| public | 85.9% | [84.8%, 86.9%] | 4000 | 6100000-6103999 |
| aggressive | 99.9% | [99.8%, 100.0%] | 4000 | 6100000-6103999 |
| patient | 99.5% | [99.2%, 99.6%] | 4000 | 6100000-6103999 |
| policy | 32.7% | [27.6%, 38.2%] | 300 | 6100000-6100299 |

**best-L #2**: `[{"species":"slaking","moves":["ice-punch","earthquake","fire-punch","strength"]},{"species":"garchomp","moves":["surf","earthquake","dragon-claw","fire-blast"]},{"species":"togepi","moves":["water-pulse","signal-beam","double-edge","fire-blast"]},{"species":"hoppip","moves":["bullet-seed","confusion","aerial-ace","seed-bomb"]},{"species":"gliscor","moves":["earthquake","fire-fang","ice-fang","guillotine"]},{"species":"hoothoot","moves":["aerial-ace","night-shade","air-cutter","heat-wave"]}]`

| variant | win rate | 95% CI | N | seeds |
|---|---|---|---|---|
| public | 85.5% | [84.4%, 86.6%] | 4000 | 6100000-6103999 |
| aggressive | 99.9% | [99.8%, 100.0%] | 4000 | 6100000-6103999 |
| patient | 99.6% | [99.4%, 99.8%] | 4000 | 6100000-6103999 |
| policy | 36.3% | [31.1%, 41.9%] | 300 | 6100000-6100299 |

**best-L #3**: `[{"species":"slaking","moves":["ice-punch","earthquake","fire-punch","strength"]},{"species":"bidoof","moves":["quick-attack","rock-smash","thunderbolt","thunder"]},{"species":"garchomp","moves":["surf","earthquake","dragon-claw","fire-blast"]},{"species":"hoppip","moves":["bullet-seed","confusion","aerial-ace","seed-bomb"]},{"species":"gliscor","moves":["ice-fang","fire-fang","earthquake","guillotine"]},{"species":"hoothoot","moves":["aerial-ace","night-shade","air-cutter","heat-wave"]}]`

| variant | win rate | 95% CI | N | seeds |
|---|---|---|---|---|
| public | 85.0% | [83.9%, 86.1%] | 4000 | 6100000-6103999 |
| aggressive | 99.9% | [99.8%, 100.0%] | 4000 | 6100000-6103999 |
| patient | 99.6% | [99.3%, 99.7%] | 4000 | 6100000-6103999 |
| policy | 34.7% | [29.5%, 40.2%] | 300 | 6100000-6100299 |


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
11. **Pilot and Cynthia decisions replicated exactly from the observation.** tools/pilot_model.py 20,000/20,000 held-out decisions (seeds 200000-200029, 23 teams, 8 variants); tools/cynthia_model.py switch decision 87,443/87,443. (reports/mechanics.md)
12. **Phantom-KO switches pay off only when the switch-in out-damages the active.** 5,879 voluntary switches in 10,800 battles (seeds 100000-100299): switch-in offense >= 1.0 -> 96% KO (N=1,465); offense < 0.5 -> 79% free KO for Cynthia (N=2,363). (reports/mechanics.md task 3)
13. **Lead choice is worth up to 26 pp vs patient; an Ice attacker is not why MEOMEOW beats aggressive.** DataSage with Weavile leading: patient 97.7% vs 71.9% with Slaking (1000 seeds/arm). MEOMEOW Ice Punch -> Aerial Ace: aggressive 99.9 vs 100.0 (z=-1.0). (reports/mechanics.md task 5)
14. **+2 priority (Feint, Extreme Speed) is worth little under this pilot.** DataSage Makuhita Feint vs Cross Chop: mean +0.5 pp (aggressive +1.4 pp, z=+3.74; public/patient ~0), 1000 seeds/variant. (reports/mechanics.md task 6)
15. **Luck removal with a fixed damage roll is not a valid luck ceiling (constant-dependent).** All three luck factors removed (crit never, always hit, fixed roll): MEOMEOW public structural win rate 34.3/8.9/8.9/0.0% for roll 85/92/93/100 (real 34.6%); DataSage public 31.3/47.0/83.0% for roll 85/92/100 (real 52.7%). N=1000 per cell, seeds 100000-100999, fastsim. The three-factor ceiling is therefore not reported as a bound. (checkpoints/analysis/*/luck.json; tools/analysis/counterfactual.py)
16. **Crit and miss luck carry about 8 pp of MEOMEOW's public win rate; crit+miss ceiling 41.0% (DataSage 57.2%).** Public, roll left random, crit and miss removed: MEOMEOW 346 -> 266 wins (144 wins lost, 64 losses gained; ceiling 41.0% [38.0, 44.1]); DataSage 527 -> 506 (66 lost, 45 gained; ceiling 57.2% [54.1, 60.2]). N=1000 per team, seeds 100000-100999, single-stream replay (flips are one realisation per seed).
17. **MEOMEOW public losses: Weavile is the first faint and Garchomp/Lucario are the killers.** N=929 losses of 3000 Tier-1 battles (seeds 100000-100999). Slot 0 Weavile is the first faint in 654 losses; Garchomp Earthquake 1.15 KOs per loss and Lucario Aura Sphere 1.02 (public Lucario lead wins 13.5%, N=148). Losses have 3.27 pilot tie events per battle vs 1.60 in wins. 0 PP exhaustion, 0 Struggle, 0 timeouts. (checkpoints/analysis/meomeow/losses.md)
18. **DataSage public: Slaking faints first in 80% of battles; Spiritomb, Gastrodon and Milotic leads win 14-20%.** N=3000 Tier-1 battles (seeds 100000-100999). Slaking is the first faint in 80% of battles (1543/1952 wins, 870/1048 losses). Public win rate by Cynthia lead: Roserade 99.4% (N=165), Lucario 91.9%, Garchomp 84.1%, Spiritomb 13.8%, Gastrodon 19.9%, Milotic 20.0%. Lucario Aura Sphere: 0.40 KOs per loss, 0.00 per win. (checkpoints/analysis/datasage/losses.md)
19. **Slaking's move order is worth +7 pp on public: Ice Punch must sit in slot 0.** Same core, Slaking [ice-punch, earthquake, fire-punch, strength] vs [earthquake, ice-punch, ...]: public 85.6 vs 78.6, L 95.1 vs 92.6 (N=4000/variant, seeds 200000-203999). Pilot ties at the 100 cap go to the lowest slot; Ice Punch is 4x on Garchomp. Fire Punch first instead: public 79.4 -> 56.5 (z=-12.4, N=1000, seeds 6000000+).
20. **Garchomp and Lucario decide public; a Roserade lead was the worst case.** Pre-fix best team: Roserade lead 54% vs 80-90% others (N=676/4000 public); in those losses her Lucario survives 95% and Garchomp's EQ kills our Garchomp in the mirror (equal speed = coin flip).
21. **Best team (race gen 1): public gap is mostly the Roserade lead (structural), and crit/miss luck flips about half the other public losses.** checkpoints/S2_race1/best_gen1.json, public, N=1000, seeds 100000-100999 (fastsim, Wilson 95%). Public 77.5% [74.8, 80.0]; 225 losses. Roserade lead 71 losses (win 57.0%). Crit+miss removed (roll random): 119 losses flip, 106 stay. 61 of the 106 structural losses are the Roserade lead. Luck ceiling (crit+miss) 89.4% [87.3, 91.2]. (checkpoints/analysis/best_gen1/luck_cm.md)
22. **Best team (race gen 1): every public loss has Slaking as the first faint; Garchomp is the main killer and phantom switching is negligible.** checkpoints/S2_race1/best_gen1.json, public losses N=225 of 1000 (seeds 100000-100999). Slaking is the first faint in 225/225 losses (median turn 5). Garchomp Earthquake 1.08 KOs per loss and Dragon Claw 0.97 (per win: 0.12 and 0.09). Pilot ties 3.34 per loss vs 1.92 per win. Voluntary switches 0.067 per loss battle (0.005 phantom per win). (checkpoints/analysis/best_gen1/losses.md)
23. **Uncapped adversarial Cynthias beat every 40-point team; they are a stress test, not a target.** Double oracle, 3 rounds x 15 gens: best evolved non-legendary teams hold our top 5 to 0-4% wins (N=1500, fresh seeds 7,100,000+). Families: Absol/Gardevoir/Froslass/Gengar; Spiritomb/Slaking/Sneasel; Espeon/Floatzel/Exeggcute/Charizard. (reports/adversary.md)
24. **Finalist d92ee6: public losses are 70% crit/miss luck; crit+miss ceiling 95.5%, structural losses sit in the Gastrodon, Spiritomb and Milotic leads.** checkpoints/S2_final/finalist_d92ee6.json, public, N=2000, seeds 100000-101999 (fastsim, Wilson 95%). Public 84.9% [83.2, 86.4], 303 losses. Crit+miss removed (roll random): 213 losses flip, 90 stay; ceiling 95.5% [94.5, 96.3]. Structural public losses: Gastrodon 23, Spiritomb 22, Milotic 18. (checkpoints/analysis/final_d92ee6/luck_cm.md)
25. **Finalist d92ee6: Slaking and Garchomp carry the team (-59 to -93 pp when swapped); Gliscor is public and patient only; Togepi and Marill add a few points on public.** Leave-one-out, filler of the same role, 1000 seeds per variant (seeds 100000-100999), paired. Swap deltas (pp, public/aggressive/patient): Slaking -82.7/-80.4/-92.1; Garchomp -59.0/-41.8/-51.8; Gliscor -51.4/-4.7/-15.4; Togepi -10.9/0.0/-0.6; Marill -3.9/0.0/-0.3; Hoppip -1.7/0.0/+1.0. Slaking faints first in 99.6% of battles. (checkpoints/analysis/final_d92ee6/slots.md)
26. **Finalist d92ee6: public losses always lose slaking first and carry about three pilot ties; no PP exhaustion, Struggle or timeouts in 6000 battles.** Finalist d92ee6, Tier 1, N=2000 per variant, seeds 100000-101999. Slaking is the first faint in 303/303 public losses (median turn 5). Public losses average 2.93 pilot ties per battle vs 1.83 in wins. Killers per public loss: Garchomp Earthquake 1.04, Roserade Sludge Bomb 0.90, Garchomp Dragon Claw 0.87. 0 PP exhaustion, Struggle or timeouts in 6000 battles. (checkpoints/analysis/final_d92ee6/losses.md)

## Major breaking points

| date | breaking point | before | after | evidence |
|---|---|---|---|---|
| 2026-11-30 | Reference team: MEOMEOW (shiroanon/meomeow) L = 69.2 | CLAUDE.md table: 70% mean (300 battles per variant) | Tier-1 mean L = 69.2 [67.9, 70.6] (N=1000 per variant, seeds 50000-50999): public 33.3, aggressive 100.0, patient 74.3 | results/D_baselines.jsonl (official_S1_baselines); reports/SESSION1.md section 4 |
| 2026-11-30 | Reference team: DataSage-Parth/cynthia-gauntlet L = 66.3 | MEOMEOW L 69.2 (best known) | Tier-1 mean L = 66.3 [64.5, 67.8]: public 54.8, aggressive 71.0, patient 73.0. Better public, worse aggressive. Public is the bottleneck. | results/D_baselines.jsonl (official_S1_baselines); reports/SESSION1.md section 4 |
| 2026-12-01 | CP-SAT warm start (1v1-coverage, Slaking core, Ludicolo lead) jumps L from 69.2 to 90.6 | best known L = 69.2 (MEOMEOW, N=1000/variant, seeds 50000-50999) | L = 90.6 (public 83.7 [81.3,85.9], aggressive 94.2 [92.6,95.5], patient 93.9 [92.2,95.2]); N=1000/variant, search seeds 5,000,000-5,000,999 (fastsim; not yet holdout-verified) | search/warmstart.py src cpsat:thr0.75:force:1:lead2; checkpoints/S2_me1/evaluated.jsonl (rung-1 0.967 on 60/variant); orchestrator check 3,000 battles |
| 2026-12-01 | Racing gen 0: Slaking+Garchomp+Gliscor core with cheap fillers reaches L = 92.6 (past the 92% stretch, search seeds) | L = 90.6 (CP-SAT Ludicolo/Slaking/Hippowdon, N=1000/variant) | L = 92.60 +/- 0.22 (public 78.6, aggressive 100.0, patient 99.2), R = 81.3; N=4000/variant, search seeds 200000-203999 (fastsim; holdout pending) | checkpoints/S2_race1/board_gen000.json (team 17511408a96e9a55: slaking, marill, garchomp, hoppip, gliscor, togepi) |
| 2026-12-01 | Move-order exploit: Slaking with Ice Punch in slot 0 (tie-break) lifts L to 95.1 | L = 92.6 (Slaking [earthquake, ice-punch, ...]; public 78.6) | L = 95.12 +/- 0.19 (public 85.6, aggressive 100.0, patient 99.8), R = 83.1; N=4000/variant, search seeds 200000-203999. Best R: 83.9 (Marill variant, L 94.95) | checkpoints/S2_race1/board_gen002.json (0dc6e70ef1bf0935; d92ee6b7a6961744); racing gen 2 (surrogate-guided) |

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
| search | S2_adv | 900,000 |
| search | S2_adv_val | 45,000 |
| search | S2_analysis_best_gen1 | 2,820 |
| search | S2_analysis_datasage_slot0 | 3,000 |
| search | S2_analysis_datasage_slot1 | 3,000 |
| search | S2_analysis_datasage_slot2 | 3,000 |
| search | S2_analysis_datasage_slot3 | 3,000 |
| search | S2_analysis_datasage_slot4 | 3,000 |
| search | S2_analysis_datasage_slot5 | 6,000 |
| search | S2_analysis_final_d92ee6 | 6,000 |
| search | S2_analysis_final_d92ee6_slot0 | 3,000 |
| search | S2_analysis_final_d92ee6_slot1 | 3,000 |
| search | S2_analysis_final_d92ee6_slot2 | 3,000 |
| search | S2_analysis_final_d92ee6_slot3 | 3,000 |
| search | S2_analysis_final_d92ee6_slot4 | 3,000 |
| search | S2_analysis_final_d92ee6_slot5 | 3,000 |
| search | S2_analysis_meomeow_slot0 | 3,000 |
| search | S2_analysis_meomeow_slot1 | 3,000 |
| search | S2_analysis_meomeow_slot2 | 3,000 |
| search | S2_analysis_meomeow_slot3 | 3,000 |
| search | S2_analysis_meomeow_slot4 | 3,000 |
| search | S2_analysis_meomeow_slot5 | 3,000 |
| search | S2_final_rerace | 899,100 |
| search | S2_ft1 | 2,217,000 |
| search | S2_me1 | 3,612,960 |
| search | S2_mech_lead | 97,550 |
| search | S2_mech_order | 105,000 |
| search | S2_race1 | 3,962,340 |

## Commands

- `python tools/resultsdb.py rebuild` rebuilds the results index from the parquet shards and the session-1 JSONL files.
- `python tools/simcount.py total` prints the battle counts by kind.
- `tools/jobqueue.py add --name NAME -- "<command>"` queues a heavy simulation job (one at a time).
- `python tools/parity.py summary --tag telem` shows the telemetry-on parity gate.
