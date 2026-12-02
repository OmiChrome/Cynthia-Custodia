# Cynthia's Gauntlet: team optimization

Find the 6-Pokemon team (4 moves each, total cost at most 40) with the highest win rate against Cynthia when played by the organizers' default policy. Score = mean of the three official win rates (public, aggressive, patient). The engine is the organizers' Gen 4 simulator (`vendor/sim/`, read-only); our bit-exact fast copy (`fastsim/`) runs the search. Live status: `STATE.md`. Plans: `reports/`.

## Best team and holdout scores

| | `e96a4919c79cee4d` | `85b34023d2756e64` |
|---|---|---|
| **Role** | team.json = team_allrounder.json (best L and best R) | team_no_slaking.json (fallback; FAILS public gate) |
| **L** (mean of public, aggressive, patient) | **96.51%** | **88.27%** |
| **R** (all-rounder) | 86.12% | 74.75% |
| T2 (offensive, defensive, speed, status, policy) | 79.62% | 60.03% |
| T3 core (27 synthetic Cynthias) | 55.41% | 45.21% |
| stretch (ubers, dpp_ou_bulky) | 20.87% | 1.75% |
| public (95% CI, N) | 89.86 [89.59, 90.12] (N 50000) | 70.81 [70.41, 71.21] (N 50000) |
| aggressive (95% CI, N) | 99.98 [99.97, 99.99] (N 50000) | 99.18 [99.09, 99.25] (N 50000) |
| patient (95% CI, N) | 99.67 [99.62, 99.72] (N 50000) | 94.81 [94.62, 95.00] (N 50000) |
| policy (95% CI, N) | 37.05 [34.96, 39.19] (N 2000) | 21.25 [19.51, 23.10] (N 2000) |

- **submission/team.json = team_allrounder.json (best L and best R)** (VERIFIED on holdout 20M+ (Stage F, reports/FINAL_v2.md)): `[{"species":"slaking","moves":["ice-punch","earthquake","fire-punch","strength"]},{"species":"marill","moves":["double-edge","surf","ice-beam","aqua-jet"]},{"species":"garchomp","moves":["surf","earthquake","dragon-claw","fire-blast"]},{"species":"delibird","moves":["ice-shard","water-pulse","brick-break","seed-bomb"]},{"species":"gliscor","moves":["earthquake","fire-fang","ice-fang","guillotine"]},{"species":"azurill","moves":["body-slam","headbutt","surf","blizzard"]}]`
- **submission/team_no_slaking.json (fallback; FAILS public gate)** (VERIFIED on holdout 20M+; public 70.8 < 75 gate): `[{"species":"alakazam","moves":["focus-blast","energy-ball","psychic","shadow-ball"]},{"species":"garchomp","moves":["earthquake","dragon-claw","stone-edge","flamethrower"]},{"species":"starmie","moves":["surf","thunderbolt","psychic","blizzard"]},{"species":"gliscor","moves":["quick-attack","earthquake","fire-fang","ice-fang"]},{"species":"marill","moves":["aqua-jet","surf","ice-beam","double-edge"]},{"species":"feebas","moves":["blizzard","secret-power","dragon-breath","waterfall"]}]`

Holdout = seeds 20,000,000+ on the ORIGINAL `vendor/sim` (Phase 4 holdout, never used in the search; the Session 2 holdout at 10,000,000+ is retired). Tier 1 is 50,000 battles per variant; T2 and T3 are 2,000 per config.

**Best L so far:** 96.51%

## Battles and compute

- **Battles simulated: 72,820,735** = S1 4,335,980 (reconstructed, a lower bound) + S2/S3 local 16,356,615 + GitHub Actions 52,128,140 (`tools/simcount.py total`).
- **Actions minutes used: 3,980.0** over 32 run(s). The repo is public, so standard runners are free; minutes are logged for the record.

## Per-lead public dashboard

Public Cynthia leads with one of her six Pokemon, uniformly at random. Each column forces that lead.

| team | public | vs spiritomb | vs roserade | vs gastrodon | vs lucario | vs milotic | vs garchomp | avg of 6 leads | avg - public |
|---|---|---|---|---|---|---|---|---|---|
| `S3 best (submitted) e96a49` | 90.11% | 90.28% | 97.38% | 90.35% | 86.23% | 90.35% | 83.91% | 89.75% | -0.36 pp (SE 0.32) |
| `no-Slaking fallback 85b340` | 69.84% | 78.62% | 87.97% | 97.73% | 68.23% | 79.10% | 11.98% | 70.60% | +0.76 pp (SE 0.48) |
| `S2 best-L 0dc6e7 (old submission)` | 85.21% | 85.49% | 92.99% | 85.25% | 71.43% | 85.25% | 91.46% | 85.31% | +0.10 pp (SE 0.38) |
| `S2 best-R d92ee6 (old allrounder)` | 86.11% | 80.92% | 96.15% | 80.55% | 86.32% | 80.55% | 89.20% | 85.61% | -0.50 pp (SE 0.37) |
| `S2 top 1 (569730)` | 86.10% | 80.93% | 96.18% | 80.58% | 86.14% | 80.58% | 89.22% | 85.61% | -0.49 pp (SE 0.37) |
| `S2 top 2 (cc4083)` | 86.10% | 80.93% | 96.18% | 80.58% | 86.14% | 80.58% | 89.22% | 85.61% | -0.49 pp (SE 0.37) |
| `S2 top 3 (874077)` | 85.21% | 85.49% | 92.99% | 85.25% | 71.43% | 85.25% | 91.46% | 85.31% | +0.10 pp (SE 0.38) |
| `S2 top 4 (de8184)` | 84.93% | 85.44% | 92.90% | 84.50% | 71.11% | 84.96% | 91.13% | 85.01% | +0.08 pp (SE 0.39) |
| `S2 top 5 (5e8eee)` | 84.75% | 84.94% | 92.95% | 84.69% | 71.14% | 84.69% | 90.40% | 84.80% | +0.05 pp (SE 0.39) |
| `S2 top 6 (586ad9)` | 84.75% | 84.84% | 92.92% | 84.57% | 71.07% | 84.57% | 90.12% | 84.68% | -0.07 pp (SE 0.39) |
| `S2 top 7 (378d7e)` | 84.73% | 84.34% | 93.15% | 84.30% | 70.82% | 84.30% | 90.90% | 84.64% | -0.10 pp (SE 0.39) |
| `S2 top 8 (260f1f)` | 84.73% | 84.34% | 93.15% | 84.30% | 70.82% | 84.30% | 90.90% | 84.64% | -0.10 pp (SE 0.39) |
| `S2 top 9 (c528e2)` | 83.73% | 77.31% | 95.90% | 77.04% | 84.36% | 77.04% | 89.19% | 83.47% | -0.26 pp (SE 0.40) |
| `S2 top 10 (e6fa0d)` | 79.03% | 85.49% | 55.68% | 85.26% | 71.51% | 85.26% | 91.46% | 79.11% | +0.08 pp (SE 0.44) |

Each cell is a win rate over N = 10,000 seeds 8000000-8009999 (common random numbers, fastsim). Columns vs X = Cynthia's team is forced to lead with X (the rest keep their shuffled order). The uniform average of the six forced leads should match plain public within the SE.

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
27. **Cheap filler slots, not the pillars, decide public: Marill/Delibird/Azurill (or Ralts) lifts public by about 4 pp.** Filler race (3,000 candidates, 5 rungs, GitHub Actions): public 85.36 -> 89.43 (rung 5, 10,000 per forced lead, seeds 8,200,000+); gen1 Azurill variant public 89.90, L 96.51. Priority Ice moves (Ice Shard, Aqua Jet, Ice Beam) on 1-4 point mons finish a weakened Garchomp. (reports/levers.md)
28. **Every structural re-split and scout lead loses; the three pillars are indispensable.** Lever battery 1 (10,000 per forced lead, seeds 8,100,000+): dropping Gliscor -24.5 to -38.3 pp public; dropping Garchomp -24.6 to -34.8 pp (aggressive 60-68%); scout leads -23 to -42 pp; Slaking Fire Punch in slot 1 -28.5 pp. (reports/levers.md)
29. **Public decomposes exactly by Cynthia's lead; the weak lead moved from Lucario to Garchomp.** Forced-lead variants reproduce public exactly on natural-lead seeds (tests/test_variants_ext.py); the 6-lead mean matches public within 1.35 SE for 12 teams (10,000 each). Base: Lucario lead 71.4%; new best: Lucario 85, Garchomp 83.6 (23% luck share; Roserade Sludge Bomb sweeps). (checkpoints/lead_dashboard.json, reports/analysis.md)

## Major breaking points

| date | breaking point | before | after | evidence |
|---|---|---|---|---|
| 2026-11-30 | Reference team: MEOMEOW (shiroanon/meomeow) L = 69.2 | CLAUDE.md table: 70% mean (300 battles per variant) | Tier-1 mean L = 69.2 [67.9, 70.6] (N=1000 per variant, seeds 50000-50999): public 33.3, aggressive 100.0, patient 74.3 | results/D_baselines.jsonl (official_S1_baselines); reports/SESSION1.md section 4 |
| 2026-11-30 | Reference team: DataSage-Parth/cynthia-gauntlet L = 66.3 | MEOMEOW L 69.2 (best known) | Tier-1 mean L = 66.3 [64.5, 67.8]: public 54.8, aggressive 71.0, patient 73.0. Better public, worse aggressive. Public is the bottleneck. | results/D_baselines.jsonl (official_S1_baselines); reports/SESSION1.md section 4 |
| 2026-12-01 | CP-SAT warm start (1v1-coverage, Slaking core, Ludicolo lead) jumps L from 69.2 to 90.6 | best known L = 69.2 (MEOMEOW, N=1000/variant, seeds 50000-50999) | L = 90.6 (public 83.7 [81.3,85.9], aggressive 94.2 [92.6,95.5], patient 93.9 [92.2,95.2]); N=1000/variant, search seeds 5,000,000-5,000,999 (fastsim; not yet holdout-verified) | search/warmstart.py src cpsat:thr0.75:force:1:lead2; checkpoints/S2_me1/evaluated.jsonl (rung-1 0.967 on 60/variant); orchestrator check 3,000 battles |
| 2026-12-01 | Racing gen 0: Slaking+Garchomp+Gliscor core with cheap fillers reaches L = 92.6 (past the 92% stretch, search seeds) | L = 90.6 (CP-SAT Ludicolo/Slaking/Hippowdon, N=1000/variant) | L = 92.60 +/- 0.22 (public 78.6, aggressive 100.0, patient 99.2), R = 81.3; N=4000/variant, search seeds 200000-203999 (fastsim; holdout pending) | checkpoints/S2_race1/board_gen000.json (team 17511408a96e9a55: slaking, marill, garchomp, hoppip, gliscor, togepi) |
| 2026-12-01 | Move-order exploit: Slaking with Ice Punch in slot 0 (tie-break) lifts L to 95.1 | L = 92.6 (Slaking [earthquake, ice-punch, ...]; public 78.6) | L = 95.12 +/- 0.19 (public 85.6, aggressive 100.0, patient 99.8), R = 83.1; N=4000/variant, search seeds 200000-203999. Best R: 83.9 (Marill variant, L 94.95) | checkpoints/S2_race1/board_gen002.json (0dc6e70ef1bf0935; d92ee6b7a6961744); racing gen 2 (surrogate-guided) |
| 2026-12-01 | Holdout verification on the original simulator: L = 95.07 (best L) / R = 83.72 (best R) | search estimates L 95.0-95.1 (fastsim, search seeds) | 0dc6e70ef1bf0935: L 95.07 [94.83,95.30] (public 85.46, aggressive 99.99, patient 99.75); d92ee6b7a6961744: L 94.91, R 83.72. N=10,000/variant, seeds 10,000,000-10,009,999, vendor/sim | reports/FINAL.md; results/official_S2_verify_*.jsonl |
| 2026-12-01 | Phase 4 filler race: fillers Marill/Delibird/Ralts lift public to 89.4 (+4.1 pp), implied L about 96.3 | best L 0dc6e7: public 85.36, aggressive 99.98, patient 99.77 (same protocol) | 99f94344497f54e5: public 89.43, aggressive 99.95, patient 99.45; implied L 96.28. N=10,000 per forced lead (60k public) + 10k agg/pat, search seeds 8,200,000-8,209,999 (fastsim; holdout pending) | checkpoints/S3_C/race_fillers_gen0.json; search/race_pub.py (3,000 filler candidates, 5 rungs, rungs 1-5 on GitHub Actions) |
| 2026-12-01 | Phase 4 holdout verification: L = 96.51, R = 86.12 (filler repurposing: Marill/Delibird/Azurill) | S2 best 0dc6e7 on the same holdout: L 94.97, public 85.23, R 83.38 | e96a4919c79cee4d: L 96.51 (public 89.86, aggressive 99.98, patient 99.67), R 86.12, Giratina 37.05; paired vs old best: public +4.63 pp (z=+31.3), L +1.54 pp (z=+30.4). N=50,000 per Tier-1 variant, seeds 20,000,000-20,049,999, original vendor/sim on GitHub Actions | reports/FINAL_v2.md; checkpoints/S3_verify/stats.json; Actions runs 46749463999, 46757584140 |

## Progress

![Best L vs battles simulated](notebooks/plots/progress.png)

## How to reproduce

Requires Python 3.13 (stdlib only for the engines; `pip install -r requirements-ci.txt` for the tests).

```bash
# 1. Validate the submitted teams with the organizers' validator (vendor/sim, read-only)
python3 tools/shard_run.py validate

# 2. Check that vendor/sim is unchanged
tools/verify_vendor.sh

# 3. Fast local evaluation of a team (fastsim, bit-exact with vendor/sim; seeds are yours to choose)
python3 tools/eval.py --team submission/team.json --variants tier1 --n 1000 --seed-start 1000000 \
    --workers 4 --out checkpoints/readme_check.jsonl

# 4. Holdout check on the ORIGINAL engine (40 battles here; the full holdout runs are Actions shard jobs)
python3 tools/shard_run.py run --spec jobs/example_vendor_holdout.json --shard 0 --of 1 --out shard_out/local

# 5. Dispatch a 4-shard Actions job (spec committed on the ref; see jobs/README.md), then collect it
gh api -X POST repos/OmiChrome/Cynthia-Custodia/actions/workflows/shard.yml/dispatches --input - <<< '{"ref": "main", "inputs": {"spec": "jobs/smoke.json"}}'
python3 tools/shard_collect.py --latest smoke
```

Results: every battle row is in `results/runs/<run>/` (zstd parquet, git-tracked). `results/index.sqlite` is a rebuildable cache (`python3 tools/resultsdb.py rebuild`). Counts: `python3 tools/simcount.py total`.

## Credits

- The organizers' **Cynthia's Gauntlet** simulator (`vendor/sim/`, Gen 4 data), treated as read-only ground truth.
- Reis et al. 2023, *An adversarial approach for automated Pokemon team building and metagame balance* (adversarial Cynthias, one-sided double oracle).
- VGC-Bench (Pokemon battle benchmark and team-building baselines).
- Zhang, Fontaine et al. 2021, *Deep Surrogate Assisted MAP-Elites for Automated Hearthstone Deckbuilding* (arXiv:2112.03534); Fontaine et al. 2019, MAP-Elites with sliding boundaries.
- Hyperband / successive halving; irace and F-Race (Birattari et al.) for racing under noise.
- LightGBM (surrogate models); OR-Tools CP-SAT (warm-start team construction); pyribs-style MAP-Elites archives.
- Wilson score intervals for every win rate.
