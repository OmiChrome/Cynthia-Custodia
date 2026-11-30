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

## 4. Pruning (458 -> 74 species, 257 sets)

Strict Pareto dominance on the 19-dimensional duel vector removes almost nothing (422 survive), so pruning uses an **epsilon-frontier**: 23 criteria (each of the 19 pool opponents, each Tier-1 team mean, the weighted total). Species A survives a criterion if no other species that is cheaper (or same cost with a higher total) gets within delta of A's value (delta = 0.15 per opponent, i.e. about 15% HP left; 0.05 for aggregates). A is pruned only if it survives no criterion and is not protected. Protected: best priority and best fixed/OHKO specialist at each cost 1-4, top-3 fillers at costs 1 and 2, and every species of the MEOMEOW and DataSage baselines (Rotom, Starmie, Weavile, Pichu survive only through this). Each pruned entry lists the species that epsilon-covers it on the most criteria (e.g. Dragonite -> Garchomp 22/23, Lucario -> Heracross 22/23, Tyranitar -> Lickilicky 21/23) and its best set, so the pruning can be re-checked.

Kept per cost: 1:3, 2:9, 3:5, 4:17, 5:5, 6:12, 7:5, 8:7, 9:6, 10:3, 11:1 (Garchomp), 13:1 (Slaking).
Pruned per cost: 1:2, 2:14, 3:21, 4:66, 5:28, 6:44, 7:31, 8:76, 9:59, 10:24, 11:4.

The duel model is deterministic and coarse (no roll/crit/accuracy variance, no 6v6 context). Section 6 checks it against the real 1v1 table and re-runs the best pruned species per cost.

## 5. 1v1 mode and the matchup table

`tools/onevone.run_1v1(our_mon, opp_mon, seed, variant)` = the `engine.runner.run_battle` loop with 1-mon teams and no validator: real pilot (`baseline_policy.choose_move`) vs real `CynthiaBot(variant)` (that variant's AI params), the same `Battle` class and single seeded RNG, both mons active at turn 1 at full HP; `Battle(variant="policy")` keeps boss mode for Giratina. Checked: no code path assumes 6 mons (bench is empty, `needs_replacement` is False once the only mon faints, `_check_battle_end` ends the game). Caveats: in 1v1 Cynthia cannot switch (her switch parameters do nothing), and both AIs see `opponent_remaining_count == 1` (the pilot treats a modelled KO as terminal; Cynthia adds a uniform +0.15*aggression to all attacks). In 6v6 our mon usually enters on a forced replacement against a possibly damaged opponent, so 1v1 P(win) is a matchup feature, not a team win rate.

Table: every kept set x every mon of public, aggressive, patient + Giratina = 257 x 19 = 4,883 cells, N = 40 seeds per cell (seeds 300000-300039, the same for every cell: CRN), 195k battles. Cost: about 4-5 ms per 1v1 battle on 1 core (most 1v1 games last 1-3 turns), about 12 min on 1 core. Columns: `p_win`, `wins`, `n`, `hp_ours`, `hp_theirs`, `hp_ours_in_wins`, `mean_turns`, `speed` (faster/slower/tie, base stats only), `timeouts`, `struggle_battles`, `pilot_moves` (JSON count of the moves the pilot used). Resumable (`checkpoints/C_1v1/*.jsonl`, one line per finished cell) and shardable (`--shard i/k`, `--workers`, `--engine fast` once fastsim passes parity). Re-running with another `--seed-start` adds seed blocks; `report` pools them.

## 6. Results

<!-- 1v1-summary (generated by tools/matchups.py report; everything below is overwritten) -->

Engine: `fast`. Cells: 11469; battles: 2293800; N per cell: [200]; seeds 300000.. (CRN, same list for every cell).

### Top 15 species vs public (mean P(win) over its 6 mons), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, fire-punch, strength | 0.98 | 0.98 | 0.99 | 1.00 | 0.71 |
| 2 | garchomp | 11 | flamethrower, surf, earthquake, dragon-claw | 0.81 | 0.81 | 0.99 | 0.84 | 0.46 |
| 3 | starmie | 9 | surf, thunderbolt, ice-beam, psychic | 0.71 | 0.71 | 0.62 | 0.64 | 0.27 |
| 4 | heracross | 9 | bug-bite, brick-break, megahorn, aerial-ace | 0.69 | 0.69 | 0.23 | 0.61 | 0.35 |
| 5 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.66 | 0.66 | 0.76 | 0.96 | 0.26 |
| 6 | lickilicky | 9 | earthquake, ice-beam, power-whip, fire-blast | 0.66 | 0.66 | 0.64 | 0.83 | 0.29 |
| 7 | swampert | 10 | earthquake, ice-beam, surf, aqua-tail | 0.64 | 0.64 | 0.96 | 0.87 | 0.30 |
| 8 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.61 | 0.61 | 0.51 | 0.81 | 0.34 |
| 9 | weavile | 9 | ice-punch, brick-break, night-slash, ice-beam | 0.58 | 0.58 | 0.49 | 0.39 | 0.42 |
| 10 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.52 | 0.52 | 0.69 | 0.91 | 0.10 |
| 11 | dewgong | 8 | aqua-jet, sheer-cold, ice-beam, surf | 0.51 | 0.51 | 0.18 | 0.81 | 0.25 |
| 12 | houndoom | 9 | dark-pulse, flamethrower, rock-smash, thunder-fang | 0.49 | 0.49 | 0.10 | 0.50 | 0.36 |
| 13 | primeape | 8 | ice-punch, seed-bomb, cross-chop, earthquake | 0.49 | 0.49 | 0.39 | 0.40 | 0.33 |
| 14 | leafeon | 9 | aerial-ace, leaf-blade, strength, x-scissor | 0.49 | 0.49 | 0.14 | 0.41 | 0.26 |
| 15 | alakazam | 8 | energy-ball, charge-beam, focus-blast, psychic | 0.48 | 0.48 | 0.48 | 0.21 | 0.36 |

### Top 15 species vs aggressive (mean P(win) over its 6 mons), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | earthquake, ice-punch, thunder-punch, shadow-claw | 0.99 | 0.98 | 0.99 | 0.99 | 0.73 |
| 2 | garchomp | 11 | dragon-rage, earthquake, dragon-claw, fire-blast | 0.99 | 0.81 | 0.99 | 0.60 | 0.65 |
| 3 | swampert | 10 | earthquake, ice-beam, surf, ancient-power | 0.96 | 0.64 | 0.96 | 0.87 | 0.49 |
| 4 | gastrodon | 8 | earthquake, ice-beam, ancient-power, blizzard | 0.94 | 0.43 | 0.94 | 0.49 | 0.40 |
| 5 | quagsire | 7 | earthquake, ice-beam, ancient-power, aqua-tail | 0.92 | 0.22 | 0.92 | 0.23 | 0.39 |
| 6 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.76 | 0.66 | 0.76 | 0.96 | 0.36 |
| 7 | lickilicky | 9 | brick-break, earthquake, fire-blast, blizzard | 0.76 | 0.38 | 0.76 | 0.72 | 0.28 |
| 8 | alakazam | 8 | psychic, focus-blast, energy-ball, shadow-ball | 0.73 | 0.41 | 0.73 | 0.44 | 0.52 |
| 9 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.69 | 0.52 | 0.69 | 0.91 | 0.31 |
| 10 | starmie | 9 | surf, ice-beam, psychic, thunder | 0.62 | 0.68 | 0.62 | 0.60 | 0.48 |
| 11 | marshtomp | 6 | earthquake, ice-beam, ancient-power, aqua-tail | 0.61 | 0.33 | 0.61 | 0.09 | 0.24 |
| 12 | gabite | 6 | aerial-ace, dragon-pulse, earthquake, fire-blast | 0.51 | 0.11 | 0.51 | 0.20 | 0.25 |
| 13 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.51 | 0.61 | 0.51 | 0.81 | 0.21 |
| 14 | weavile | 9 | ice-punch, brick-break, night-slash, ice-beam | 0.49 | 0.58 | 0.49 | 0.39 | 0.43 |
| 15 | heracross | 9 | brick-break, earthquake, megahorn, stone-edge | 0.45 | 0.67 | 0.45 | 0.63 | 0.28 |

### Top 15 species vs patient (mean P(win) over its 6 mons), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, fire-punch, strength | 1.00 | 0.98 | 0.99 | 1.00 | 0.67 |
| 2 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.96 | 0.66 | 0.76 | 0.96 | 0.47 |
| 3 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.91 | 0.52 | 0.69 | 0.91 | 0.44 |
| 4 | swampert | 10 | earthquake, ice-beam, surf, aqua-tail | 0.87 | 0.64 | 0.96 | 0.87 | 0.42 |
| 5 | garchomp | 11 | surf, earthquake, dragon-claw, fire-blast | 0.85 | 0.81 | 0.99 | 0.85 | 0.52 |
| 6 | lickilicky | 9 | earthquake, ice-beam, power-whip, fire-blast | 0.83 | 0.66 | 0.64 | 0.83 | 0.41 |
| 7 | dewgong | 8 | sheer-cold, ice-beam, surf, aqua-tail | 0.82 | 0.51 | 0.20 | 0.82 | 0.43 |
| 8 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.81 | 0.61 | 0.51 | 0.81 | 0.42 |
| 9 | lanturn | 8 | signal-beam, thunderbolt, ice-beam, surf | 0.68 | 0.34 | 0.19 | 0.68 | 0.28 |
| 10 | gastrodon | 8 | ice-beam, surf, earthquake, ancient-power | 0.67 | 0.42 | 0.93 | 0.67 | 0.21 |
| 11 | starmie | 9 | surf, ice-beam, thunderbolt, flash-cannon | 0.64 | 0.65 | 0.52 | 0.64 | 0.35 |
| 12 | heracross | 9 | brick-break, earthquake, megahorn, stone-edge | 0.63 | 0.67 | 0.45 | 0.63 | 0.31 |
| 13 | pelipper | 7 | aerial-ace, seed-bomb, ice-beam, surf | 0.60 | 0.28 | 0.18 | 0.60 | 0.26 |
| 14 | quagsire | 7 | brick-break, earthquake, ice-beam, surf | 0.60 | 0.14 | 0.92 | 0.60 | 0.12 |
| 15 | sealeo | 6 | earthquake, ice-beam, surf, sheer-cold | 0.54 | 0.32 | 0.18 | 0.54 | 0.22 |

### Top 15 species vs tier1 (mean of the 3 Tier-1 team means), best set per species

| # | species | cost | set (pilot order) | P(win) | public | aggr | patient | HP left (ours, this team) |
|---|---|---|---|---|---|---|---|---|
| 1 | slaking | 13 | ice-punch, earthquake, fire-punch, strength | 0.99 | 0.98 | 0.99 | 1.00 | 0.71 |
| 2 | garchomp | 11 | surf, earthquake, dragon-claw, fire-blast | 0.88 | 0.81 | 0.99 | 0.85 | 0.54 |
| 3 | swampert | 10 | earthquake, ice-beam, surf, ancient-power | 0.82 | 0.64 | 0.96 | 0.87 | 0.40 |
| 4 | milotic | 10 | surf, dragon-pulse, ice-beam, aqua-tail | 0.79 | 0.66 | 0.76 | 0.96 | 0.36 |
| 5 | lickilicky | 9 | earthquake, ice-beam, power-whip, fire-blast | 0.71 | 0.66 | 0.64 | 0.83 | 0.30 |
| 6 | feraligatr | 10 | earthquake, ice-beam, ice-punch, surf | 0.71 | 0.52 | 0.69 | 0.91 | 0.28 |
| 7 | gastrodon | 8 | ice-beam, surf, earthquake, ancient-power | 0.68 | 0.42 | 0.93 | 0.67 | 0.26 |
| 8 | starmie | 9 | surf, thunderbolt, ice-beam, psychic | 0.66 | 0.71 | 0.62 | 0.64 | 0.36 |
| 9 | ludicolo | 8 | fire-punch, seed-bomb, ice-beam, surf | 0.64 | 0.61 | 0.51 | 0.81 | 0.32 |
| 10 | heracross | 9 | brick-break, earthquake, megahorn, stone-edge | 0.58 | 0.67 | 0.45 | 0.63 | 0.32 |
| 11 | quagsire | 7 | brick-break, earthquake, ice-beam, surf | 0.56 | 0.14 | 0.92 | 0.60 | 0.19 |
| 12 | alakazam | 8 | psychic, focus-blast, energy-ball, shadow-ball | 0.52 | 0.41 | 0.73 | 0.44 | 0.31 |
| 13 | dewgong | 8 | sheer-cold, ice-beam, surf, aqua-tail | 0.51 | 0.51 | 0.20 | 0.82 | 0.26 |
| 14 | weavile | 9 | ice-punch, night-slash, brick-break, x-scissor | 0.49 | 0.58 | 0.49 | 0.40 | 0.37 |
| 15 | lanturn | 8 | signal-beam, ice-beam, hydro-pump, thunderbolt | 0.46 | 0.40 | 0.31 | 0.66 | 0.16 |

### Threat -> top 5 answers by cost

Per opponent mon: species (best set) with P(win) >= 0.75, cheapest first (ties: higher P(win)); if fewer than 5 qualify, filled with the highest P(win). Format `species(cost) P(win)`.

| opponent | answers |
|---|---|
| public/spiritomb | magnemite(4) 0.91, murkrow(6) 0.95, marshtomp(6) 0.92, sealeo(6) 0.92, magneton(8) 1.00 |
| public/roserade | magby(5) 0.93, murkrow(6) 1.00, kadabra(6) 0.88, munchlax(6) 0.87, sneasel(7) 0.99 |
| public/gastrodon | bulbasaur(4) 0.95, teddiursa(4) 0.94, snover(5) 1.00, lombre(5) 0.94, tangela(7) 1.00 |
| public/lucario | magby(5) 0.89, monferno(6) 0.79, rotom(7) 0.99, gastrodon(8) 0.94, primeape(8) 0.90 |
| public/milotic | rotom(7) 0.94, lanturn(8) 0.99, ludicolo(8) 0.99, leafeon(9) 0.95, heracross(9) 0.89 |
| public/garchomp | sealeo(6) 0.93, sneasel(7) 0.79, dewgong(8) 0.93, weavile(9) 1.00, starmie(9) 0.97 |
| aggressive/salamence | sealeo(6) 0.90, azumarill(6) 0.87, sneasel(7) 1.00, quagsire(7) 0.87, gastrodon(8) 0.97 |
| aggressive/infernape | krabby(4) 0.96, gabite(6) 1.00, marshtomp(6) 0.99, azumarill(6) 0.99, quagsire(7) 1.00 |
| aggressive/electivire | marshtomp(6) 0.96, munchlax(6) 0.83, quagsire(7) 0.98, gastrodon(8) 0.94, alakazam(8) 0.94 |
| aggressive/tyranitar | mankey(4) 0.81, machop(4) 0.78, machoke(6) 0.96, gabite(6) 0.94, quagsire(7) 0.87 |
| aggressive/metagross | quagsire(7) 0.87, gastrodon(8) 0.87, houndoom(9) 0.82, lickilicky(9) 0.77, swampert(10) 0.93 |
| aggressive/gengar | dugtrio(6) 1.00, marshtomp(6) 0.93, gabite(6) 0.93, quagsire(7) 0.95, gastrodon(8) 1.00 |
| patient/gliscor | luvdisc(4) 0.94, sealeo(6) 0.97, azumarill(6) 0.87, sneasel(7) 0.97, pelipper(7) 0.90 |
| patient/skarmory | mareep(3) 0.88, magnemite(4) 1.00, voltorb(4) 1.00, chinchou(4) 0.92, plusle(6) 1.00 |
| patient/vaporeon | chinchou(4) 0.92, plusle(6) 0.92, rotom(7) 0.94, ludicolo(8) 1.00, lanturn(8) 1.00 |
| patient/umbreon | mankey(4) 0.92, machoke(6) 1.00, monferno(6) 0.98, munchlax(6) 0.88, primeape(8) 1.00 |
| patient/forretress | whismur(2) 0.80, vulpix(4) 1.00, houndour(4) 1.00, mankey(4) 0.88, teddiursa(4) 0.79 |
| patient/hippowdon | lombre(5) 1.00, marshtomp(6) 0.94, bibarel(6) 0.91, azumarill(6) 0.85, tangela(7) 1.00 |
| policy/giratina-altered | slaking(13) 0.62, dugtrio(6) 0.20, garchomp(11) 0.15, phanpy(4) 0.14, snover(5) 0.13 |

### Opponent difficulty (over all kept sets)

| opponent | mean P(win) over all sets | best P(win) | sets with P(win) >= 0.75 |
|---|---|---|---|
| policy/giratina-altered | 0.016 | 0.620 | 0 |
| aggressive/metagross | 0.143 | 1.000 | 27 |
| offensive/garchomp | 0.147 | 1.000 | 25 |
| defensive/garchomp | 0.147 | 1.000 | 25 |
| public/garchomp | 0.147 | 1.000 | 25 |
| speed/garchomp | 0.147 | 1.000 | 25 |
| status/garchomp | 0.147 | 1.000 | 25 |
| offensive/milotic | 0.160 | 1.000 | 21 |
| public/milotic | 0.160 | 1.000 | 21 |
| status/milotic | 0.160 | 1.000 | 21 |
| speed/milotic | 0.160 | 1.000 | 21 |
| defensive/milotic | 0.160 | 1.000 | 21 |
| aggressive/electivire | 0.170 | 1.000 | 28 |
| defensive/roserade | 0.187 | 1.000 | 42 |
| public/roserade | 0.187 | 1.000 | 42 |
| offensive/roserade | 0.187 | 1.000 | 42 |
| speed/roserade | 0.187 | 1.000 | 42 |
| status/roserade | 0.187 | 1.000 | 42 |
| patient/vaporeon | 0.197 | 1.000 | 37 |
| aggressive/gengar | 0.214 | 1.000 | 41 |
| aggressive/salamence | 0.216 | 1.000 | 47 |
| patient/hippowdon | 0.241 | 1.000 | 53 |
| offensive/lucario | 0.242 | 1.000 | 47 |
| aggressive/infernape | 0.242 | 1.000 | 46 |
| public/lucario | 0.243 | 1.000 | 47 |
| speed/lucario | 0.243 | 1.000 | 47 |
| defensive/lucario | 0.243 | 1.000 | 47 |
| status/lucario | 0.243 | 1.000 | 47 |
| speed/spiritomb | 0.247 | 1.000 | 51 |
| offensive/spiritomb | 0.247 | 1.000 | 51 |
| public/spiritomb | 0.247 | 1.000 | 51 |
| defensive/spiritomb | 0.247 | 1.000 | 51 |
| status/spiritomb | 0.247 | 1.000 | 51 |
| patient/gliscor | 0.256 | 1.000 | 57 |
| aggressive/tyranitar | 0.272 | 1.000 | 55 |
| speed/gastrodon | 0.277 | 1.000 | 57 |
| defensive/gastrodon | 0.277 | 1.000 | 57 |
| offensive/gastrodon | 0.277 | 1.000 | 57 |
| status/gastrodon | 0.277 | 1.000 | 57 |
| public/gastrodon | 0.277 | 1.000 | 57 |
| patient/skarmory | 0.299 | 1.000 | 70 |
| patient/umbreon | 0.302 | 1.000 | 55 |
| patient/forretress | 0.386 | 1.000 | 87 |

### Check of the pruning heuristic (deterministic expected duel) against the real 1v1

Spearman(duel score, P(win)) over 4883 cells = 0.848; win/loss call agreement = 0.937.

### Pruning validation: best set of the top-2 pruned species per cost vs the best kept species at the same cost

| pruned species | cost | Tier-1 1v1 P(win) | best kept at that cost | verdict |
|---|---|---|---|---|
| sunkern | 1 | 0.000 | feebas 0.000 | OK (kept is better) |
| azurill | 1 | 0.001 | feebas 0.000 | OK (kept is better) |
| starly | 2 | 0.008 | swinub 0.089 | OK (kept is better) |
| zubat | 2 | 0.009 | swinub 0.089 | OK (kept is better) |
| taillow | 3 | 0.008 | riolu 0.060 | OK (kept is better) |
| barboach | 3 | 0.078 | riolu 0.060 | OK (kept is better) |
| totodile | 4 | 0.044 | seel 0.170 | OK (kept is better) |
| shellos | 4 | 0.126 | seel 0.170 | OK (kept is better) |
| elekid | 5 | 0.132 | magby 0.211 | OK (kept is better) |
| aipom | 5 | 0.146 | magby 0.211 | OK (kept is better) |
| wartortle | 6 | 0.164 | marshtomp 0.424 | OK (kept is better) |
| prinplup | 6 | 0.244 | marshtomp 0.424 | OK (kept is better) |
| seadra | 7 | 0.350 | quagsire 0.555 | OK (kept is better) |
| marowak | 7 | 0.412 | quagsire 0.555 | OK (kept is better) |
| miltank | 8 | 0.554 | gastrodon 0.675 | OK (kept is better) |
| kangaskhan | 8 | 0.603 | gastrodon 0.675 | OK (kept is better) |
| machamp | 9 | 0.515 | lickilicky 0.709 | OK (kept is better) |
| gliscor | 9 | 0.743 | lickilicky 0.709 | CHECK: pruned looks better |
| lapras | 10 | 0.623 | swampert 0.821 | OK (kept is better) |
| snorlax | 10 | 0.748 | swampert 0.821 | OK (kept is better) |
| metagross | 11 | 0.632 | garchomp 0.884 | OK (kept is better) |
| dragonite | 11 | 0.694 | garchomp 0.884 | OK (kept is better) |

### Tier-2 variants (same team as public, different AI params) in 1v1

6138/6168 cells are identical to the public cell (same wins and turns on the same seeds); max |P(win) difference| = 0.040.

