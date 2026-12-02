![header](../../assets/docs/adversary.png)

# Stage 6: adversary (one-sided double oracle vs our top 5)

Tool: `tools/adversary.py` (resumable; `round`, `validate`, `giratina`, `status`). Tests: `tests/test_adversary.py`. Run store: `results/runs/S2_adv` (search, block 70) and `results/runs/S2_adv_val` (fresh, block 71). Engine: fastsim (bit-exact with vendor/sim). No `policy=` was passed anywhere.

## 1. Method
- **Opponent genome.** A Cynthia config with 6 legal Pokémon: default form, not legendary or mythical, Gen 1-4, any cost, unique. Each has 4 distinct supported non-status moves from its Gen 4 learnset. AI params are sampled from the value ranges of the 8 official variant files: styles {balanced, offensive, defensive, speed, status, aggressive, patient}, floats uniform in the observed min-max, switch_cooldown from {2,3,4,6}, shuffle_lead, lead_order, closer_species (one of her mons), search_depth 0 (85%) or 1 (15%, a deliberate extension, since official files only use 0), node_budget 500.
- **Legality.** `check_config()` runs the engine validator with the cost cap lifted (`budget_cap=1e9`), then adds explicit checks: Gen 1-4, no status moves, learnset membership, support, lead_order permutation, style and parameter ranges, closer on team, variant name `t3_adv_r<k>_<id>`. Our own team is validated by the engine; Cynthia's team is not, so the checker is the only guard.
- **Fitness.** `1 - mean win rate of OUR top-5 distinct teams`, on CRN seeds 7,000,000-7,000,059 (block 70), same for every team and opponent. Our top 5 are snapshotted from `checkpoints/leaderboard.json` and the race boards at the start of each round (`checkpoints/S2_adv/round<k>/our_top5.json`), ranked by L with each team's most-tested record.
- **Search.** Gen 0 is 60 random legal opponents. Gens 1-15 are (mu+lambda): 57 tournament-selected mutants (swap species, swap move, re-sample AI params, reorder) and 3 random immigrants per gen, population 60. Each opponent gets 60 battles per our team. After gen 15, the top 10 of the whole archive (960 opponents) get 300 battles per team (seeds 7,000,000-7,000,299).
- **Winners.** The top-10 with a 5-team mean win rate < 0.5 are saved as `pool/tier3/t3_adv_r<k>_<id>.json`, the same JSON as the candidate file (the Evaluator label is the file stem, so it is stable). All 10 qualified in every round, so the "3 strongest" fallback never fired.
- **Validation.** `validate --round k` evaluates each winner on fresh seeds (block 71, 300 battles per our team) and checks direct fastsim against Evaluator rows on 30 seeds (`determinism_direct_vs_evaluator`).

## 2. Rounds
Our top-5 snapshots (L = mean win rate vs public, aggressive, patient, from the leaderboard or race boards):

| round | our top 5 (L) | archive (opponents) | winners | search battles (approx) |
|---|---|---|---|---|
| 1 | 0.926, 0.926, 0.926, 0.925, 0.925 | 960 | 10 | 288k (60-seed) + 12k (300-seed) |
| 2 | 0.951, 0.950, 0.944, 0.928, 0.927 | 960 | 10 | same |
| 3 | 0.951, 0.950, 0.949, 0.948, 0.944 | 960 | 10 | same |

Battle count is from the design (960 opponents × 5 teams × 60, plus 10 × 5 × 240 new seeds). The counter `tools/simcount.py` reports 8,885,241 battles in total, which includes earlier stages. The round's own battle count was not separately metered.

## 3. Fresh-seed validation (block 71, 300 battles per team, 1,500 per winner; Wilson CI on the pooled 1,500)
Criterion from the brief: fresh mean win rate of our top 5 < the reported (block 70) rate. Determinism held in all three rounds.

| winner | reported (b70) | fresh (b71) | 95% CI | wins/1500 | below? |
|---|---|---|---|---|---|
| r1_942 | 0.00 | 0.13 | 0.04-0.48 | 2 | no |
| r1_881 | 0.53 | 0.13 | 0.04-0.48 | 2 | yes |
| r1_901 | 1.13 | 0.53 | 0.27-1.05 | 8 | yes |
| r1_830 / r1_866 | 7.67 | 6.27 | 5.15-7.61 | 94 | yes |
| r1_884 | 8.00 | 6.07 | 4.97-7.39 | 91 | yes |
| r1_895 / 910 / 924 | 11.00 | 9.40 | 8.03-10.98 | 141 | yes |
| r1_841 | 12.13 | 9.33 | 7.96-10.91 | 140 | yes |
| r2_827/858/887/915/916/921/937 | 0.27 | 0.13 | 0.04-0.48 | 2 | yes (x7) |
| r2_948 | 0.33 | 0.33 | 0.14-0.78 | 5 | no |
| r2_864 | 0.87 | 1.00 | 0.61-1.64 | 15 | no |
| r2_941 | 0.87 | 0.87 | 0.51-1.48 | 13 | yes |
| r3_847 / 934 / 952 | 2.73-3.00 | 3.87 | 3.00-4.97 | 58 | no |
| r3_615 / 686 / 692 / 735 | 2.93 | 3.07 | 2.31-4.07 | 46 | no |
| r3_742 | 3.07 | 3.20 | 2.42-4.22 | 48 | no |
| r3_916 | 3.27 | 3.53 | 2.71-4.59 | 53 | no |
| r3_947 | 3.33 | 3.00 | 2.25-3.99 | 45 | yes |

Result: **18 of 30 pass** (r1 9/10, r2 8/10, r3 1/10). The 12 that fail are at the bottom of the scale (0-1% fresh) or in round 3 (within noise of the reported rate). The reported numbers are minimums over near-tied candidates, so winner's curse is large in round 3 (mean reported 2.98% vs fresh 3.36%). The test `tests/test_adversary.py::test_fresh_seed_validation_beats_reported_rate` **fails** because it asserts all winners pass. It is left failing on purpose: I did not change the criterion to make it pass.

## 4. Winners (what they are)
All 30 are in `pool/tier3/t3_adv_r*.json`, and `search/objectives.py` picks them up as the `adv` bucket (30 configs; checked).

- **Round 1, Absol family** (10 winners, identical teams): `absol (punishment, double-edge, strength, bite)`, `seadra (waterfall, blizzard, flash-cannon, surf)`, `gardevoir (energy-ball, focus-blast, charge-beam, psychic)`, `porygon2 (tri-attack, swift, ice-beam, secret-power)`, `froslass (thunderbolt/blizzard, powder-snow, ominous-wind, ice-beam)`, `gengar (poison-jab, shadow-ball, sludge-bomb, psychic)`. Defensive style, fixed lead, closer froslass. The 10 winners differ only by one move or the closer.
- **Round 2, Spiritomb/Slaking family** (10 winners): `spiritomb, slaking, clefable/miltank, lunatone/duskull, jolteon, sneasel`, defensive, fixed lead, closer sneasel or slaking. This is a Slaking-containing opponent, which is informative: our top teams use Slaking, and our top 5 win only 0.1-0.3% of battles against the best of these (300 battles per team).
- **Round 3, Espeon/Floatzel family** (10 winners): `espeon, floatzel, exeggcute, charizard, piloswine, starmie`. Mostly status style, closer exeggcute. Two use search depth 1. This family is the most distinct from round 1 and 2.

## 5. Giratina (policy variant), our top 5 per round snapshot
From the race boards (`wr.policy`, N=300, block 2 seeds 200000-200299):

| round | team (hash) | L | policy wins/300 |
|---|---|---|---|
| 1 | 17511408a96e9a55 | 0.926 | 75 (25.0%) |
| 1 | 00567c9bc398fbb8 | 0.926 | 81 (27.0%) |
| 1 | 3a8d34feb1b14018 | 0.926 | 75 (25.0%) |
| 1 | 1acc133e05d4e7b5 | 0.925 | 75 (25.0%) |
| 1 | 7f842069669fec12 | 0.925 | 75 (25.0%) |
| 3 | 0dc6e70ef1bf0935 (best L) | 0.951 | 99 (33.0%) |
| 3 | de8184cf273fd2e9 | 0.950 | 107 (35.7%) |
| 3 | 87407795dd7a6146 | 0.949 | 107 (35.7%) |
| 3 | d92ee6b7a6961744 | 0.948 | 102 (34.0%) |
| 3 | c528e2a38d311156 | 0.944 | 84 (28.0%) |

Round 2's snapshot shares 3 of 5 teams with round 3's (0dc6, d92e, c528). Giratina beats our top teams only 25-36% of the time. This is a weakness of the policy variant, and Giratina remains the hardest opponent for us (CLAUDE.md, and the 1v1 table in SESSION1: only Slaking beats it). Its 300-battle N is small (CI about ±5 pp), and it is not included in the adversary objective.

## 6. Observations
1. **Our top 5 are beaten by near-identical opponents.** Each round's winners form one family, and fitness saturates: round 2's archive reached fitness 1.000 (0 wins in 60 battles per team) by gen 14-15, and round 1's best team won 0 of 300 battles per team in the final stage. The search finds a threat family quickly and then stops producing diversity. The fallback "3 strongest" is never used, and the 10 winners are often duplicates.
2. **Threats are concrete.** Round 1's family is an Absol/Gengar/Froslass defensive core with Seadra/Porygon2. Round 2's is a Slaking/Spiritomb/Sneasel core. Round 3's is an Espeon/Floatzel/Starmie team with Charizard. Our own pool and surrogate should weight these.
3. **Strength plateaus at 0-4%.** With the top 5 at L 0.93-0.95, the strongest adversaries hold them to 0-4% wins in fresh seeds (mean 3.4% for round 3's winners). Fresh-seed noise is about ±1 pp at N=1500, so the round 3 winners are not separable from each other.
4. **Caveats.** Winners are selected on block 70 (the same seeds used to snapshot the teams, so they are not held out from the search). Fresh-seed checks use block 71, but both are search blocks, not the 10M+ holdout. The search depth 1 extension goes beyond the official variants.

## 7. Files
- Tool and tests: `tools/adversary.py`, `tests/test_adversary.py` (tests: 4 pass, 1 fails by design, see §3)
- Rounds: `checkpoints/S2_adv/round{1,2,3}/` (our_top5.json, gen_XXXX.json, archive.json, final.json, validation.json)
- Candidates: `checkpoints/S2_adv/cand/` (960 per round)
- Winners: `pool/tier3/t3_adv_r{1,2,3}_*.json` (30; manifest not edited, per brief)
- Giratina table: `checkpoints/S2_adv/giratina.json`

## 8. Open issues for the orchestrator
- The fresh-seed criterion fails for 12 of 30 winners. The reported numbers should be read as optimistic, and the adv bucket is best used as a set of threat families rather than as a ranking.
- Winners are near-duplicates within each round. For diversity, select one winner per family before using the adv bucket for scoring.
- `tools/checkpoint.sh` still adds the Opus 5.5 co-author trailer (outside my edit list; not changed).
- Round 3 used the snapshot at its start: best L 0.951 (0dc6e70ef1bf0935), matching the orchestrator's note.
