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

