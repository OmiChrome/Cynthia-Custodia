![header](../../assets/docs/candidates.png)

# Candidates & 1v1 matchups (Agent C)

Engine: original `vendor/sim` (no fastsim yet). Code: `tools/candidates.py`, `tools/onevone.py`, `tools/matchups.py`.
Outputs: `data/candidates.json`, `data/matchups_1v1.parquet` (+ `.csv.gz`), `data/matchups_1v1_setsummary.csv`.

## 1. Engine facts that shape the candidate list (read from the code, checked by experiment)

| Fact | Where | Consequence |
|---|---|---|
| Only **201 moves are supported, and every one is damaging**. No status move is legal (`config/unsupported_moves.json` bans all of them). | `engine/data.py:is_move_supported` | The 4 slots are always 4 attacks. "Dead slot" status moves cannot even be chosen. |
| `battle.py` never applies ailments, flinch, stat changes or healing. It applies: power, accuracy, priority, crit stage, multi-hit, drain (+heal / -recoil), fixed damage (Sonic Boom 20, Dragon Rage 40, Seismic Toss / Night Shade 50), OHKO (30%, deals max HP, type immunity respected). | `Battle._execute_move` | Value of a move = expected damage only. Ancient Power / Charge Beam boosts, Air Slash flinch, Thunderbolt paralysis etc. are worth nothing. Recoil moves (Double-Edge, Flare Blitz, Brave Bird, Volt Tackle, Wood Hammer, Head Smash) cost real HP. |
| Charge/recharge/self-KO/variable-power moves are all banned (Hyper Beam, Giga Impact, Solar Beam, Sky Attack, Explosion, Close Combat, Superpower, Outrage, Overheat, Draco Meteor, Return, Low Kick, Grass Knot, Sucker Punch, Fake Out, ...). | unsupported list | Nothing to exploit there. Feint is legal: +2 priority, 50 BP, and it always hits (the Gen 4 "fails unless target protects" rule is not implemented). Extreme Speed is also +2 here. |
| 15 legal species cannot field 4 distinct legal moves (Magikarp, Caterpie, Metapod, Weedle, Kakuna, Ditto, Unown, Wobbuffet, Smeargle, Wurmple, Silcoon, Cascoon, Wynaut, Kricketot, Burmy). | learnsets ∩ supported | Unusable (validator requires exactly 4 moves). Feebas and Pichu are fine. |
| **Pilot (baseline) = SearchAgent depth 1.** It simulates each of our moves against every *revealed* opponent move (Tackle before any is revealed) using expected damage, and models the opponent with `current_hp = max_hp = 100` because the observation hides the opponent's HP. | `ai_search.simulate_turn_outcome`, `position_value` | Every move whose expected damage is >= ~99.5 "KOs" in its model; those moves tie and the **lowest move index wins**. Verified: Slaking `[double-edge, earthquake, shadow-claw, ice-punch]` vs Garchomp uses Double-Edge 36/36 times (ED 123, recoil); with Ice Punch first it uses Ice Punch (ED 206) and wins every time in 1.25 turns. **Move order inside a set matters for strong attackers.** |
| When the pilot thinks it will be KOed before it moves, all its moves score -100 and it uses **index 0** (or a priority move that "KOs" in the 100-HP model). | same | Index 0 should be a move that is good on average. |
| The pilot DOES switch voluntarily sometimes: `SearchAgent.select_action` adds `should_tactical_switch` as a candidate. 40 public battles: MEOMEOW 19 voluntary switches out of 189 side-a switches, DataSage 6/136. | `ai_search.py:select_action` | Correction to the brief ("switches only when a Pokemon faints"). Not relevant to 1v1 (no bench). |
| Cynthia (`search_depth 0`) scores a non-KO move as `min(ED,hp)/hp * aggression * accuracy`, where ED already includes accuracy, so accuracy is counted twice; a guaranteed KO (roll 85) scores `2 + acc (+0.5 if faster or priority)`. | `ai_core.score_legal_move` | She under-uses inaccurate moves (Stone Edge, Hydro Pump, Focus Blast, Fire Blast). |
| Shedinja has 1 HP (`calc_stats` special case) and no Wonder Guard. | `stats.py` | Dies to anything; kept only as a frontier oddity. |

## 2. Legal species (validator rules)

`is_default_form`, not legendary, not mythical (`engine/validator.py` rules 4-5); the dataset only contains Gen 1-4. **458 legal species**, 443 of which can field 4 legal supported moves. Cost = `costs.csv` (1-13 among legal species; Garchomp, Dragonite, Tyranitar, Salamence, Metagross are 11, Slaking is the only 13).

## 3. Pilot-friendly movesets (2-5 per species)

1. Legal moves = Gen 4 learnset (all methods) ∩ supported. Prefilter per (type, category): top 2 by stat-weighted value, the best accurate (>=95%, no recoil) one, the best drain and the best >=15 PP one, plus every priority, fixed-damage and OHKO move.
2. Every 4-subset is scored against the 19 pool opponents (public team x6, aggressive x6, patient x6, policy's Giratina) with a closed-form **expected duel**: our best expected damage vs Cynthia's emulated pick (her real scoring rule), turn order from priority then speed, recoil/drain included. Score per opponent: win -> 1 + our HP fraction left; loss -> -(their HP fraction left). Weights: public team 0.45, aggressive 0.25, patient 0.25, Giratina 0.05 (the public team also stands for the 4 Tier-2 variants that share it).
3. Sets kept per species (deduplicated, tags show which criteria picked each): `pool` (best weighted), `public` (best vs public team), `aggr_patient`, `safe` (no move <90% accuracy, no recoil, no 5-PP move), `priority` (best with a priority move), `special` (best with fixed-damage/OHKO), plus the exact sets of the two baseline teams.
4. **Move order** of each set: all 24 orders are replayed in an order-aware duel that emulates the pilot's 100-HP saturation and index-0 doom rule; the best order is stored (ties: accurate, no-recoil, high-PP moves first). Sets in `data/candidates.json` are in pilot order: keep that order in team files.

## 4. Pruning (458 -> 83 species, 292 sets)

Strict Pareto dominance on the 19-dimensional duel vector removes almost nothing (422 survive), so pruning uses an **epsilon-frontier**: 23 criteria (each of the 19 pool opponents, each Tier-1 team mean, the weighted total). Species A survives a criterion if no other species that is cheaper (or same cost with a higher total) gets within delta of A's value (delta = 0.15 per opponent, i.e. about 15% HP left; 0.05 for aggregates). A is pruned only if it survives no criterion and is not protected. Protected: best priority and best fixed/OHKO specialist at each cost 1-4, top-3 fillers at costs 1 and 2, and every species of the MEOMEOW and DataSage baselines (Rotom, Starmie, Weavile, Pichu survive only through this). Each pruned entry lists the species that epsilon-covers it on the most criteria (e.g. Dragonite -> Garchomp 22/23, Lucario -> Heracross 22/23, Tyranitar -> Lickilicky 21/23) and its best set, so the pruning can be re-checked.

The heuristic alone kept 74 species. The real 1v1 table was then run on the best set of **every** pruned species (369, N=200); 9 were rescued (Hippowdon, Gliscor, Snorlax, Gyarados, Vaporeon, Politoed, Grovyle, Spheal, Hippopotas; rule and numbers in `tools/candidates.py:RESCUED` and section 6). Final: **83 species, 292 sets, 360 pruned**.

Kept per cost: 1:3, 2:9, 3:5, 4:19, 5:5, 6:13, 7:5, 8:7, 9:10, 10:5, 11:1 (Garchomp), 13:1 (Slaking).
Pruned per cost: 1:2, 2:14, 3:21, 4:64, 5:28, 6:43, 7:31, 8:76, 9:55, 10:22, 11:4.

The duel model is deterministic and coarse (no roll/crit/accuracy variance, no 6v6 context). Section 6 checks it against the real 1v1 table and re-runs the best pruned species per cost.

## 5. 1v1 mode and the matchup table

`tools/onevone.run_1v1(our_mon, opp_mon, seed, variant)` = the `engine.runner.run_battle` loop with 1-mon teams and no validator: real pilot (`baseline_policy.choose_move`) vs real `CynthiaBot(variant)` (that variant's AI params), the same `Battle` class and single seeded RNG, both mons active at turn 1 at full HP; `Battle(variant="policy")` keeps boss mode for Giratina. Checked: no code path assumes 6 mons (bench is empty, `needs_replacement` is False once the only mon faints, `_check_battle_end` ends the game). Caveats: in 1v1 Cynthia cannot switch (her switch parameters do nothing), and both AIs see `opponent_remaining_count == 1` (the pilot treats a modelled KO as terminal; Cynthia adds a uniform +0.15*aggression to all attacks). In 6v6 our mon usually enters on a forced replacement against a possibly damaged opponent, so 1v1 P(win) is a matchup feature, not a team win rate.

Tables (all cells use the same seed list, CRN):
- **Ground-truth vendor run:** first 257 sets x 19 Tier-1/Giratina mons = 4,883 cells x N=40 (seeds 300000-300039), 195k battles, about 3-5 ms per 1v1 battle on 1 core (1v1 games last 1-4 turns; no timeouts, no Struggle).
- **Fastsim parity for 1v1:** 150 random cells x 40 seeds re-run on fastsim: 0 mismatches (wins, turns, HP, pilot move counts), 0.38 ms vs 3.3 ms per battle.
- **Main table (fastsim, N=200, seeds 300000-300199):** 292 sets x (19 Tier-1/Giratina mons + 24 Tier-2 public-team mons) = 12,556 cells, plus 369 pruned-species validation sets x 19 = 7,011 cells. about 3.9M battles, about 13 min on 2 workers. Sizing for a re-run: cells x N x 0.4 ms / workers.

Columns: `p_win`, `wins`, `n`, `hp_ours`, `hp_theirs`, `hp_ours_in_wins`, `mean_turns`, `speed` (faster/slower/tie on level-50 stats), `timeouts`, `struggle_battles`, `pilot_moves` (JSON count of the moves the pilot used), `engine` (vendor/fast), `seed_start`. Filter `engine == "fast"` for the N=200 table; `set_id` ending in `:pruned_best` = pruning-validation rows. Resumable (`checkpoints/C_1v1/*.jsonl`, one line per finished cell) and shardable (`--shard i/k`, `--workers`, `--engine fast`). Re-running with another `--seed-start` adds seed blocks, and `report` pools them.

Tier-2 note: in 1v1, the offensive, defensive, speed and status variants give results identical to public on the same seeds for every opponent except **Lucario** (45 of 7,008 cells differ, by up to 0.115; Lucario carries the only priority move, Extreme Speed, and the variants differ in priority_weight and aggression). Their switch parameters do nothing in 1v1.

## 6. Results

<!-- 1v1-summary (generated by tools/matchups.py report; everything below is overwritten) -->

Engine: `fast`. Cells: 19567; battles: 3913400; N per cell: [200]; seeds 300000.. (CRN, same list for every cell).

### Top 15 species vs public (mean P(win) over its 6 mons), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, fire-punch, strength | 0.98 | 0.98 | 0.99 | 1.00 | 0.71 |
| 2 | snorlax | 10 | flamethrower, ice-punch, seed-bomb, earthquake | 0.87 | 0.87 | 0.58 | 0.80 | 0.33 |
| 3 | gyarados | 10 | ice-beam, aqua-tail, earthquake, fire-blast | 0.84 | 0.84 | 0.38 | 0.82 | 0.39 |
| 4 | garchomp | 11 | flamethrower, surf, earthquake, dragon-claw | 0.81 | 0.81 | 0.99 | 0.84 | 0.46 |
| 5 | starmie | 9 | surf, thunderbolt, ice-beam, psychic | 0.71 | 0.71 | 0.62 | 0.64 | 0.27 |
| 6 | heracross | 9 | bug-bite, brick-break, megahorn, aerial-ace | 0.69 | 0.69 | 0.23 | 0.61 | 0.35 |
| 7 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.66 | 0.66 | 0.76 | 0.96 | 0.26 |
| 8 | lickilicky | 9 | earthquake, ice-beam, power-whip, fire-blast | 0.66 | 0.66 | 0.64 | 0.83 | 0.29 |
| 9 | vaporeon | 9 | shadow-ball, signal-beam, surf, ice-beam | 0.64 | 0.64 | 0.58 | 0.90 | 0.26 |
| 10 | swampert | 10 | earthquake, ice-beam, surf, ancient-power | 0.64 | 0.64 | 0.96 | 0.87 | 0.30 |
| 11 | gliscor | 9 | earthquake, fire-fang, ice-fang, aqua-tail | 0.62 | 0.62 | 0.95 | 0.65 | 0.34 |
| 12 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.61 | 0.61 | 0.51 | 0.81 | 0.34 |
| 13 | weavile | 9 | ice-punch, brick-break, night-slash, ice-beam | 0.58 | 0.58 | 0.49 | 0.39 | 0.42 |
| 14 | hippowdon | 9 | earthquake, crunch, fire-fang, ice-fang | 0.58 | 0.58 | 0.97 | 0.72 | 0.26 |
| 15 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.52 | 0.52 | 0.69 | 0.91 | 0.10 |

### Top 15 species vs aggressive (mean P(win) over its 6 mons), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, aerial-ace, rock-climb | 0.99 | 0.93 | 0.99 | 0.97 | 0.73 |
| 2 | garchomp | 11 | flamethrower, surf, earthquake, dragon-claw | 0.99 | 0.81 | 0.99 | 0.84 | 0.65 |
| 3 | hippowdon | 9 | earthquake, crunch, fire-fang, ice-fang | 0.97 | 0.58 | 0.97 | 0.72 | 0.51 |
| 4 | swampert | 10 | earthquake, ice-beam, surf, aqua-tail | 0.96 | 0.64 | 0.96 | 0.87 | 0.49 |
| 5 | gliscor | 9 | earthquake, aerial-ace, ice-fang, aqua-tail | 0.95 | 0.62 | 0.95 | 0.61 | 0.52 |
| 6 | gastrodon | 8 | earthquake, ice-beam, ancient-power, blizzard | 0.94 | 0.43 | 0.94 | 0.49 | 0.40 |
| 7 | quagsire | 7 | brick-break, earthquake, ice-beam, surf | 0.92 | 0.14 | 0.92 | 0.60 | 0.39 |
| 8 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.76 | 0.66 | 0.76 | 0.96 | 0.36 |
| 9 | lickilicky | 9 | brick-break, earthquake, fire-blast, blizzard | 0.76 | 0.38 | 0.76 | 0.72 | 0.28 |
| 10 | alakazam | 8 | psychic, focus-blast, energy-ball, shadow-ball | 0.73 | 0.41 | 0.73 | 0.44 | 0.52 |
| 11 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.69 | 0.52 | 0.69 | 0.91 | 0.31 |
| 12 | vaporeon | 9 | shadow-ball, ice-beam, hydro-pump, aqua-tail | 0.64 | 0.57 | 0.64 | 0.88 | 0.31 |
| 13 | starmie | 9 | surf, ice-beam, psychic, thunder | 0.62 | 0.68 | 0.62 | 0.60 | 0.48 |
| 14 | marshtomp | 6 | earthquake, ice-beam, ice-punch, surf | 0.61 | 0.33 | 0.61 | 0.34 | 0.24 |
| 15 | politoed | 9 | earthquake, ice-beam, surf, blizzard | 0.59 | 0.39 | 0.59 | 0.88 | 0.28 |

### Top 15 species vs patient (mean P(win) over its 6 mons), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, fire-punch, strength | 1.00 | 0.98 | 0.99 | 1.00 | 0.67 |
| 2 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.96 | 0.66 | 0.76 | 0.96 | 0.47 |
| 3 | politoed | 9 | brick-break, earthquake, ice-beam, surf | 0.93 | 0.38 | 0.52 | 0.93 | 0.41 |
| 4 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.91 | 0.52 | 0.69 | 0.91 | 0.44 |
| 5 | vaporeon | 9 | shadow-ball, signal-beam, surf, ice-beam | 0.90 | 0.64 | 0.58 | 0.90 | 0.39 |
| 6 | swampert | 10 | earthquake, ice-beam, surf, ancient-power | 0.87 | 0.64 | 0.96 | 0.87 | 0.42 |
| 7 | garchomp | 11 | surf, earthquake, dragon-claw, fire-blast | 0.85 | 0.81 | 0.99 | 0.85 | 0.52 |
| 8 | lickilicky | 9 | earthquake, ice-beam, power-whip, fire-blast | 0.83 | 0.66 | 0.64 | 0.83 | 0.41 |
| 9 | dewgong | 8 | sheer-cold, ice-beam, surf, aqua-tail | 0.82 | 0.51 | 0.20 | 0.82 | 0.43 |
| 10 | gyarados | 10 | ice-beam, aqua-tail, earthquake, fire-blast | 0.82 | 0.84 | 0.38 | 0.82 | 0.49 |
| 11 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.81 | 0.61 | 0.51 | 0.81 | 0.42 |
| 12 | snorlax | 10 | ice-punch, seed-bomb, earthquake, fire-blast | 0.81 | 0.85 | 0.58 | 0.81 | 0.35 |
| 13 | gliscor | 9 | earthquake, fire-fang, ice-fang, guillotine | 0.73 | 0.62 | 0.95 | 0.73 | 0.40 |
| 14 | hippowdon | 9 | earthquake, crunch, fire-fang, ice-fang | 0.72 | 0.58 | 0.97 | 0.72 | 0.26 |
| 15 | lanturn | 8 | signal-beam, thunderbolt, ice-beam, surf | 0.68 | 0.34 | 0.19 | 0.68 | 0.28 |

### Top 15 species vs tier1 (mean of the 3 Tier-1 team means), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, fire-punch, strength | 0.99 | 0.98 | 0.99 | 1.00 | 0.71 |
| 2 | garchomp | 11 | surf, earthquake, dragon-claw, fire-blast | 0.88 | 0.81 | 0.99 | 0.85 | 0.54 |
| 3 | swampert | 10 | earthquake, ice-beam, surf, ancient-power | 0.82 | 0.64 | 0.96 | 0.87 | 0.40 |
| 4 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.79 | 0.66 | 0.76 | 0.96 | 0.36 |
| 5 | gliscor | 9 | earthquake, fire-fang, ice-fang, guillotine | 0.77 | 0.62 | 0.95 | 0.73 | 0.42 |
| 6 | hippowdon | 9 | earthquake, crunch, fire-fang, ice-fang | 0.76 | 0.58 | 0.97 | 0.72 | 0.34 |
| 7 | snorlax | 10 | flamethrower, ice-punch, seed-bomb, earthquake | 0.75 | 0.87 | 0.58 | 0.80 | 0.31 |
| 8 | vaporeon | 9 | shadow-ball, signal-beam, surf, ice-beam | 0.71 | 0.64 | 0.58 | 0.90 | 0.32 |
| 9 | lickilicky | 9 | earthquake, ice-beam, power-whip, fire-blast | 0.71 | 0.66 | 0.64 | 0.83 | 0.30 |
| 10 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.71 | 0.52 | 0.69 | 0.91 | 0.28 |
| 11 | gyarados | 10 | ice-beam, aqua-tail, earthquake, fire-blast | 0.68 | 0.84 | 0.38 | 0.82 | 0.37 |
| 12 | gastrodon | 8 | ice-beam, surf, earthquake, ancient-power | 0.68 | 0.42 | 0.93 | 0.67 | 0.26 |
| 13 | starmie | 9 | surf, thunderbolt, ice-beam, psychic | 0.66 | 0.71 | 0.62 | 0.64 | 0.36 |
| 14 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.64 | 0.61 | 0.51 | 0.81 | 0.32 |
| 15 | politoed | 9 | earthquake, ice-beam, surf, blizzard | 0.62 | 0.39 | 0.59 | 0.88 | 0.27 |

### Threat -> top 5 answers by cost

Per opponent mon: species (best set) with P(win) >= 0.75, cheapest first (ties: higher P(win)); if fewer than 5 qualify, filled with the highest P(win). Format `species(cost) P(win)`.

| opponent | answers |
|---|---|
| public/spiritomb | magnemite(4) 0.91, murkrow(6) 0.95, marshtomp(6) 0.92, sealeo(6) 0.92, magneton(8) 1.00 |
| public/roserade | magby(5) 0.93, murkrow(6) 1.00, kadabra(6) 0.88, munchlax(6) 0.87, sneasel(7) 0.99 |
| public/gastrodon | bulbasaur(4) 0.95, teddiursa(4) 0.94, snover(5) 1.00, lombre(5) 0.94, grovyle(6) 1.00 |
| public/lucario | magby(5) 0.89, monferno(6) 0.79, rotom(7) 0.99, gastrodon(8) 0.94, primeape(8) 0.90 |
| public/milotic | grovyle(6) 0.95, rotom(7) 0.94, ludicolo(8) 0.99, lanturn(8) 0.99, leafeon(9) 0.95 |
| public/garchomp | sealeo(6) 0.93, sneasel(7) 0.79, dewgong(8) 0.93, weavile(9) 1.00, starmie(9) 0.97 |
| aggressive/salamence | sealeo(6) 0.90, azumarill(6) 0.87, sneasel(7) 1.00, quagsire(7) 0.87, gastrodon(8) 0.97 |
| aggressive/infernape | krabby(4) 0.96, gabite(6) 1.00, marshtomp(6) 0.99, azumarill(6) 0.99, quagsire(7) 1.00 |
| aggressive/electivire | marshtomp(6) 0.96, munchlax(6) 0.83, quagsire(7) 0.98, gastrodon(8) 0.94, alakazam(8) 0.94 |
| aggressive/tyranitar | mankey(4) 0.81, machop(4) 0.78, machoke(6) 0.96, gabite(6) 0.94, quagsire(7) 0.87 |
| aggressive/metagross | quagsire(7) 0.87, gastrodon(8) 0.87, gliscor(9) 1.00, hippowdon(9) 0.90, houndoom(9) 0.82 |
| aggressive/gengar | dugtrio(6) 1.00, gabite(6) 0.93, marshtomp(6) 0.93, quagsire(7) 0.95, alakazam(8) 1.00 |
| patient/gliscor | luvdisc(4) 0.94, spheal(4) 0.93, sealeo(6) 0.97, azumarill(6) 0.87, sneasel(7) 0.97 |
| patient/skarmory | mareep(3) 0.88, voltorb(4) 1.00, magnemite(4) 1.00, chinchou(4) 0.92, plusle(6) 1.00 |
| patient/vaporeon | chinchou(4) 0.92, plusle(6) 0.92, rotom(7) 0.94, ludicolo(8) 1.00, lanturn(8) 1.00 |
| patient/umbreon | mankey(4) 0.92, machoke(6) 1.00, monferno(6) 0.98, munchlax(6) 0.88, primeape(8) 1.00 |
| patient/forretress | whismur(2) 0.80, houndour(4) 1.00, vulpix(4) 1.00, mankey(4) 0.88, teddiursa(4) 0.79 |
| patient/hippowdon | lombre(5) 1.00, marshtomp(6) 0.94, grovyle(6) 0.94, bibarel(6) 0.91, azumarill(6) 0.85 |
| policy/giratina-altered | slaking(13) 0.62, snorlax(10) 0.45, hippowdon(9) 0.33, dugtrio(6) 0.20, garchomp(11) 0.15 |

### Opponent difficulty (over all kept sets)

| opponent | mean P(win) over all sets | best P(win) | sets with P(win) >= 0.75 |
|---|---|---|---|
| policy/giratina-altered | 0.020 | 0.620 | 0 |
| defensive/garchomp | 0.184 | 1.000 | 41 |
| public/garchomp | 0.184 | 1.000 | 41 |
| offensive/garchomp | 0.184 | 1.000 | 41 |
| speed/garchomp | 0.184 | 1.000 | 41 |
| status/garchomp | 0.184 | 1.000 | 41 |
| aggressive/metagross | 0.189 | 1.000 | 40 |
| offensive/milotic | 0.193 | 1.000 | 34 |
| public/milotic | 0.193 | 1.000 | 34 |
| status/milotic | 0.193 | 1.000 | 34 |
| speed/milotic | 0.193 | 1.000 | 34 |
| defensive/milotic | 0.193 | 1.000 | 34 |
| aggressive/electivire | 0.195 | 1.000 | 41 |
| defensive/roserade | 0.211 | 1.000 | 56 |
| public/roserade | 0.211 | 1.000 | 56 |
| offensive/roserade | 0.211 | 1.000 | 56 |
| speed/roserade | 0.211 | 1.000 | 56 |
| status/roserade | 0.211 | 1.000 | 56 |
| patient/vaporeon | 0.232 | 1.000 | 48 |
| aggressive/gengar | 0.245 | 1.000 | 54 |
| aggressive/salamence | 0.259 | 1.000 | 66 |
| patient/hippowdon | 0.281 | 1.000 | 72 |
| offensive/lucario | 0.284 | 1.000 | 67 |
| public/lucario | 0.285 | 1.000 | 67 |
| speed/lucario | 0.286 | 1.000 | 67 |
| defensive/lucario | 0.287 | 1.000 | 67 |
| status/lucario | 0.287 | 1.000 | 67 |
| aggressive/infernape | 0.287 | 1.000 | 66 |
| aggressive/tyranitar | 0.297 | 1.000 | 70 |
| public/spiritomb | 0.299 | 1.000 | 75 |
| defensive/spiritomb | 0.299 | 1.000 | 75 |
| offensive/spiritomb | 0.299 | 1.000 | 75 |
| status/spiritomb | 0.299 | 1.000 | 75 |
| speed/spiritomb | 0.299 | 1.000 | 75 |
| patient/gliscor | 0.307 | 1.000 | 79 |
| speed/gastrodon | 0.309 | 1.000 | 70 |
| defensive/gastrodon | 0.309 | 1.000 | 70 |
| offensive/gastrodon | 0.309 | 1.000 | 70 |
| status/gastrodon | 0.309 | 1.000 | 70 |
| public/gastrodon | 0.309 | 1.000 | 70 |
| patient/skarmory | 0.323 | 1.000 | 86 |
| patient/umbreon | 0.355 | 1.000 | 80 |
| patient/forretress | 0.421 | 1.000 | 109 |

### Check of the pruning heuristic (deterministic expected duel) against the real 1v1

Spearman(duel score, P(win)) over 5548 cells = 0.867; win/loss call agreement = 0.938.

### Pruning validation (real 1v1 of the best set of EVERY pruned species)

369 pruned species re-run (best duel set, N=200 per cell, Tier-1 mons). Rescued back into the candidate list (rule in `tools/candidates.py:RESCUED`): gliscor, grovyle, gyarados, hippopotas, hippowdon, politoed, snorlax, spheal, vaporeon. Still-pruned species whose Tier-1 1v1 mean beats the best kept species at <= their cost by > 0.02: 0.

Top 20 pruned species by Tier-1 1v1 mean:

| species | cost | Tier-1 | public | aggr | patient | best kept at <= cost (Tier-1) | status |
|---|---|---|---|---|---|---|---|
| hippowdon | 9 | 0.758 | 0.578 | 0.970 | 0.725 | gliscor 0.767 | rescued |
| snorlax | 10 | 0.748 | 0.853 | 0.584 | 0.807 | swampert 0.821 | rescued |
| gliscor | 9 | 0.743 | 0.621 | 0.954 | 0.652 | gliscor 0.767 | rescued |
| vaporeon | 9 | 0.699 | 0.564 | 0.642 | 0.890 | gliscor 0.767 | rescued |
| dragonite | 11 | 0.694 | 0.500 | 0.778 | 0.805 | garchomp 0.884 | pruned |
| blastoise | 10 | 0.679 | 0.534 | 0.638 | 0.865 | swampert 0.821 | pruned |
| gyarados | 10 | 0.677 | 0.826 | 0.386 | 0.821 | swampert 0.821 | rescued |
| walrein | 10 | 0.671 | 0.576 | 0.519 | 0.918 | swampert 0.821 | pruned |
| whiscash | 8 | 0.670 | 0.343 | 0.902 | 0.766 | gastrodon 0.675 | pruned |
| flygon | 9 | 0.669 | 0.504 | 0.858 | 0.645 | gliscor 0.767 | pruned |
| donphan | 9 | 0.651 | 0.507 | 0.841 | 0.607 | gliscor 0.767 | pruned |
| metagross | 11 | 0.632 | 0.648 | 0.740 | 0.508 | garchomp 0.884 | pruned |
| mamoswine | 10 | 0.630 | 0.569 | 0.698 | 0.622 | swampert 0.821 | pruned |
| kingdra | 10 | 0.623 | 0.426 | 0.646 | 0.797 | swampert 0.821 | pruned |
| lapras | 10 | 0.623 | 0.607 | 0.381 | 0.880 | swampert 0.821 | pruned |
| politoed | 9 | 0.619 | 0.390 | 0.587 | 0.882 | gliscor 0.767 | rescued |
| kangaskhan | 8 | 0.603 | 0.594 | 0.480 | 0.735 | gastrodon 0.675 | pruned |
| porygon-z | 10 | 0.598 | 0.544 | 0.307 | 0.943 | swampert 0.821 | pruned |
| torterra | 9 | 0.585 | 0.612 | 0.689 | 0.454 | gliscor 0.767 | pruned |
| poliwrath | 9 | 0.581 | 0.428 | 0.498 | 0.816 | gliscor 0.767 | pruned |

### Tier-2 variants (same team as public, different AI params) in 1v1

6963/7008 cells are identical to the public cell (same wins and turns on the same seeds); max |P(win) difference| = 0.115.

