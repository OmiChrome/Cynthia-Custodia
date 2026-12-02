![header](../../assets/docs/mechanics.png)

# Mechanics (S2 Stage 1): pilot and Cynthia replicas, phantom-KO, move order, leads, +2 priority

Engine for every number: fastsim (bit-exact with vendor/sim, `tools/parity.py` gate), except the
oracle checks, which compare replicas against the ORIGINAL vendor/sim. Teams: MEOMEOW (MEO),
DataSage (DS), greedy0/1/2 (see Task 4). Win rates are Tier-1 (public, aggressive, patient), seeds
100000-100999 (block 1, CRN) unless stated. "pp" = percentage points. CI = Wilson 95%.
z = McNemar paired z = (c-b)/sqrt(b+c), b = baseline wins only, c = arm wins only.

## Task 1: pilot replica (`tools/pilot_model.py`, `pilot_decide(obs)`)
Oracle: vendor `engine.baseline_policy.choose_move` vs `pilot_decide`, on observations recorded from
fastsim battles (`tools/mech_collect.py`).
| set | seeds / teams | N decisions | agreement |
|---|---|---|---|
| smoke | seeds 0-19, MEO/DS/example + 3 random legal teams, 8 official variants | 16,722 (4,390 forced) | **100.0%** (16,722/16,722) |
| held-out | seeds 200000-200029, 3 baselines + 20 random legal teams, 8 variants (first 20,000 of `obs_B`) | 20,000 | **100.0%** (20,000/20,000); fastsim == vendor 20,000/20,000 |
fastsim-recorded action equals vendor on 16,722/16,722 of the smoke set.

## Task 2: Cynthia switch replica (`tools/cynthia_model.py`)
Oracle: vendor `CynthiaBot` (cooldown set to the recorded pre-call value) vs `cynthia_decide`.
- N = 15,351 decisions (3,432 vendor switches), all 8 variants: switch/no-switch and switch target
  **100.0%** (15,351/15,351); cooldown after the call also 15,351/15,351.
- Her non-switch move choice is not replicated (out of scope).

## Task 3: phantom-KO / voluntary pilot switches (`tools/mech_phantom.py`, `results/S2_mech_phantom.jsonl`)
Battles: MEO, DS and 10 random legal candidate teams x {public, aggressive, patient} x seeds
100000-100299 = 10,800 battles, 4,714 with at least one voluntary switch. Voluntary = the pilot
returned a switch on a normal turn. We follow the debug log from that switch until the switched-in mon leaves.
Outcome: `KO` = it KOs a Cynthia mon; `FREE_KO` = it faints without a KO.

Overall, N = 5,879 voluntary switches (0.54 per battle):
- P(KO) = 0.43 (KO_SURVIVE 424, KO_FAINT 2,075, KO_SURVIVE_END 26); **P(free KO for Cynthia) = 0.56** (FREE_KO 3,287); SWITCH_OUT_NO_KO 67.
- By variant: public 0.44 / 0.54 free; aggressive 0.38 / 0.62 free; patient 0.44 / 0.55 free.

Rate by the switch-in's pilot features (from the replica's matchup numbers at the decision):
| feature | bin | N | P(KO) | P(free KO) |
|---|---|---|---|---|
| switch-in offense vs active (E/HP) | < 0.5 | 2,363 | 0.20 | **0.79** |
| | 0.5-0.8 | 1,739 | 0.36 | 0.63 |
| | 0.8-1.0 | 312 | 0.11 | 0.89 |
| | >= 1.0 | 1,465 | **0.96** | 0.04 |
| switch-in threat | < 0.2 | 1,345 | 0.36 | 0.62 |
| | 0.2-0.3 | 584 | 0.63 | 0.37 |
| | 0.3-0.4 | 3,950 | 0.42 | 0.57 |
| active threat at switch | < 0.8 | 540 | 0.21 | 0.79 |
| | 0.8-1.2 | 1,173 | 0.45 | 0.53 |
| | 1.2-1.6 | 1,492 | 0.30 | 0.69 |
| | >= 1.6 | 2,134 | 0.48 | 0.51 |
| switch-in faster than target | no / yes | 2,808 / 3,071 | 0.32 / 0.53 | 0.68 / 0.45 |
| switch-in is Garchomp | no / yes | 5,397 / 482 | 0.38 / **0.95** | 0.61 / 0.05 |
Targets with N>=30 and the highest free-KO rates: wooper, riolu, bulbasaur, magnemite, teddiursa,
azumarill, hoppip (0-2% KO); gastrodon 12%, grovyle 11%, vaporeon 20%, machoke 16%. Best: garchomp 95%, swampert 77%, rotom 77%, lickilicky 70%.

**Design rules (from this table):**
- A bench mon helps as a pivot when its best expected damage to the active Cynthia mon is >= 1.0 of the
  mon's HP (100-HP model): it KOs 96% of the time (N=1,465). The one clear rule.
- A bench mon whose best offense is < 0.5 is a free KO for Cynthia 79% of the time (N=2,363). It helps only as an absorber of a switch Cynthia would otherwise make to a faster threat. Avoid it as a designated pivot.
- Garchomp on the bench is the best pivot (95% KO, N=482). Garchomp has to be on the bench, not in slot 0.
- Faster switch-ins KO more often (53% vs 32%).
- Pilot switching is dominated by bench choice, not by when it fires: the bench (who is chosen) decides whether a
  voluntary switch is +KO or a free KO. Evaluate bench composition in the real sim, not 1v1.

## Task 4: move-order rule (`tools/mech_order.py`, `results/S2_mech_order.jsonl`)
Rules: `given` (control = the candidates' pilot-optimal order), `mean_desc` (mean E over the 18
Tier-1 Cynthia mons), `cap_mean` (mean min(E,100), then mean E), `prio_cap` (priority first, then cap_mean),
`acc_cap`, `pp_cap` (max PP first), `ko_count` (number of Cynthia mons with E >= 100). Five teams: MEO, DS, and
greedy0 = [slaking, starmie, leafeon, monferno, ralts, feebas], greedy1 = [garchomp, slaking, starmie, bulbasaur, ralts, feebas],
greedy2 = [swampert, slaking, starmie, monferno, ralts, feebas] (greedy coverage over `duel_vec`, cost <= 40).
Rules that do not change a team's order give identical rows (paired z = 0).

| team | rule | public | aggressive | patient | mean (pp vs given) |
|---|---|---|---|---|---|
| MEO | any except pp_cap | = given | = | = | 0 |
| MEO | pp_cap | +1.8 (z=+2.3) | 0 | -6.6 (z=-6.6) | -1.6 |
| DS | mean/cap/acc/ko | = given | = | -0.2 (z=-1.4) | -0.1 |
| DS | pp_cap | +0.1 | 0 | **+16.0 (z=+12.1)** | **+5.4** |
| greedy0 | mean/cap/acc/ko | -7.7 (z=-8.1) | 0 | +1.5 (z=+2.8) | -2.1 |
| greedy0 | pp_cap | -1.6 (z=-2.6) | **-26.3 (z=-14.0)** | 0 | -7.2 |
| greedy1 | mean/cap/acc/ko | -3.1 (z=-4.1) | 0 | +4.3 (z=+6.4) | +0.4 |
| greedy1 | pp_cap | +1.0 | -29.9 (z=-13.8) | -49.6 (z=-20.7) | -26.5 |
| greedy2 | mean_desc | -30.2 (z=-15.4) | 0 | -12.7 (z=-7.3) | -14.3 |
(Full per-variant output: `checkpoints/mech/order/paired_order.txt`.)

- The `given` order (candidates' duel-emulated pilot-optimal order, which already encodes the pilot's
  lowest-slot tie-breaks) is best or tied in almost every case. No single analytic rule beats it.
- The one large gain is DataSage under `pp_cap`: Slaking leads with **Ice Punch** instead of Earthquake
  (patient +16 pp, z=+12.1). This is a real finding, but the rule is not general (it loses 26-50 pp on
  greedy teams). The search should treat move order as a permutation mutation, not apply a fixed rule.
- Exported rule for the search: `tools/mech_order.order_moves(species, moves, rule="given")`. Default is `given`.
  Non-default rules must be validated per team by paired test.

## Task 5: lead analysis (`results/S2_mech_lead.jsonl`)
Design note: the first design put each of the top-10 1v1 leads into slot 0 **by replacing** the
existing slot-0 mon. That removes Slaking from DS and Weavile from MEO, so it measures the removed
mon, not the lead. Those results are confounded and not used. The valid design is order-only: move each member
to slot 0 with partners and their order unchanged (`checkpoints/mech/lead/orderlead*.json`).

Win rate (Tier-1, 1000 seeds each) by which member leads:
| team | lead | public | aggressive (Salamence fixed) | patient (Gliscor fixed) |
|---|---|---|---|---|
| DS | Slaking (current) | 52.7 | 70.6 | 71.9 |
| DS | Weavile | 45.9 | 35.7 | **97.7** |
| DS | Ludicolo | 27.4 | 73.1 | 24.4 |
| DS | Rotom | 40.7 | 69.4 | 41.2 |
| DS | Swinub | 48.5 | 69.5 | 50.5 |
| DS | Ralts | 37.6 | 75.1 | 50.5 |
| MEO | Weavile (current) | 34.6 | **100.0** | 72.5 |
| MEO | Garchomp | 32.6 | 72.4 | 26.9 |
| MEO | Starmie | 38.4 | 100.0 | 24.7 |
| MEO | Alakazam | 49.6 | 89.6 | 34.4 |
| MEO | Swinub | 30.1 | 100.0 | 18.2 |
| MEO | Pichu | 28.6 | 100.0 | 11.3 |

- Patient (fixed Gliscor lead) is the most lead-sensitive: a Weavile lead takes DS from 71.9 to 97.7 (z large; see
  `checkpoints/mech/lead/`). A Garchomp lead takes MEO to 26.9.
- Aggressive (fixed Salamence lead): MEO reaches 100% with four different leads (Weavile, Starmie, Swinub, Pichu), so the
  100% is not a special property of one lead.
- **Hypothesis "a fast Ice attacker explains MEO's 100% vs aggressive" is rejected.** Ablation: MEO with Weavile's
  Ice Punch replaced by Aerial Ace: aggressive 99.9% vs 100.0% (b=1, c=0, z=-1.0, n=1000), while public
  falls 34.6 -> 25.6 (z=-6.0) and patient 72.5 -> 28.9 (z=-18.3). Ice Punch matters for public and patient, not for aggressive.
- Public lead is uniform over her six and has a smaller effect (DS Slaking 52.7 is the best lead).

## Task 6: +2 priority (Feint / Extreme Speed)
Only 12 candidate sets have a +2 move (Feint: makuhita, riolu, ...; Extreme Speed: heracross, houndour, monferno, meditite ...).
Paired test: DataSage with Makuhita:safe (Feint, Bullet Punch, Seismic Toss, Brick Break) in slot 4 (for Swinub) vs
the same set with Feint replaced by Cross Chop (Bullet Punch +1 kept).
- aggressive: 78.0 vs 76.6 (+1.4 pp, b=0, c=14, z=+3.74); public -0.1 (z=-1.0); patient 0.0.
- Mean +0.5 pp. Effect is real vs aggressive only and small. Not worth a slot on its own.
- Slot 1 variant: both arms identical (0 discordant pairs over 3,000 battles). Makuhita in slot 1 replaces Weavile, and the team collapses (public 12.9%), so
  this placement is uninformative.

## Phantom-KO / switch: what the pilot needs (summary for the search)
Voluntary switches are frequent (0.54/battle) and are the main lever (see Task 3; the exploit report measured the
no-switch ablation at MEO patient 75% -> 38%).

## Rules for the search
- Pilot model (exact replica, `tools/pilot_model.pilot_decide`): argmax over legal moves (+ one tactical switch) of the
  min over Cynthia's known moves of a 100-HP position value; ties go to the lowest move slot, moves before switches.
  Slot order is part of the team. Use `pilot_decide` for analysis; use fastsim for scoring.
- Move order: default `given`. Mutate by permuting the four moves within a mon (24 orders). Do not apply
  pp_cap/mean/ko rules globally; they lose on 3 of 4 teams.
- Bench for pivots: include at least two mons whose best expected damage vs the Cynthia active is >= 1.0 (96% KO on a switch).
  Avoid mons with best offense < 0.5 as designated pivots (79% free KO). Garchomp on the bench is the best pivot (95% KO).
- Lead: order-only mutations (swap slot 0) are cheap and matter (patient up to +26 pp, aggressive range 72-100%). Search the lead explicitly.
- Ice is not needed against Salamence (fixed lead): MEO's 100% comes from other reasons; do not require an Ice attacker for it.
- +2 priority: small (+1.4 pp vs aggressive, mean +0.5 pp). Low priority for search slots.

## Files and reproduction
- Replicas and oracle: `tools/pilot_model.py`, `tools/cynthia_model.py`, `tools/mech_oracle.py`, `tools/mech_collect.py`, `tests/test_mechanics.py` (3 tests pass).
- Experiments: `tools/mech_phantom.py` (+ `mech_phantom_report.py`), `tools/mech_order.py`, `tools/mech_lead.py`, `tools/mech_paired.py`.
- Results: `results/S2_mech_phantom.jsonl`, `results/S2_mech_order.jsonl`, `results/S2_mech_lead.jsonl`.
- Local only (gitignored): `checkpoints/mech/obs_smoke.pkl`, `checkpoints/mech/obs_B.pkl`.

## Open items
- Held-out Cynthia oracle on all of `obs_B`: 87,443/87,443 (switch, target and cooldown); 17,382 vendor switches.
- Not done: a 6v6 test of the ordering rules on the 5 teams at >=4000 seeds (only the 1000-seed run above).
