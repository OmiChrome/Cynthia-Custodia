![header](../../assets/docs/analysis.png)

# Analysis, first pass (Stage 7, analyst)

Scope: the MEOMEOW and DataSage baselines, Tier 1, seeds 100000–100999 (1,000 per variant, CRN). Engine: fastsim (bit-exact with vendor/sim). CIs are Wilson 95%. The analyst agent wrote this text; the orchestrator saved it after the agent's own write was refused.

Win rates:
- MEOMEOW: public 34.6% [31.7, 37.6], aggressive 100.0%, patient 72.5%, mean 69.0% [67.7, 70.4].
- DataSage: public 52.7% [49.6, 55.8], aggressive 70.6%, patient 71.9%, mean 65.1% [63.4, 66.7].

Artifacts: `checkpoints/analysis/<team>/{losses,luck,slots}.{md,json}` and `cf.jsonl`; plots in `notebooks/plots/analysis_<team>_*.png`.

## Luck
- **Method:** single-stream replay with the draw patch (`tools/analysis/counterfactual.py`; analysis-only; with the patch off, results are identical to vendor). After an intervention, the later draws are a different realisation of the same distribution, so each flip is one realisation per seed.
- **The three-factor ceiling is not valid.** The fixed roll constant drives it: MEOMEOW public 34.3 / 8.9 / 8.9 / 0.0% for roll 85 / 92 / 93 / 100; DataSage public 31.3 / 47.0 / 83.0% for roll 85 / 92 / 100.
  - **Orchestrator decision:** use the crit+miss ceiling with the roll left random. The 16× roll-averaged replay is reserved for the Stage 7 finalists.
- **Crit+miss only (roll random):**
  - MEOMEOW public: 34.6% → 26.6% with crits and misses removed; ceiling 41.0% [38.0, 44.1] (144 wins lost, 64 losses gained).
  - DataSage public: 52.7% → 50.6%; ceiling 57.2% [54.1, 60.2] (66 lost, 45 gained).

## Loss taxonomy
- **MEOMEOW** (929 losses of 3,000):
  - Weavile is the first faint in 654 losses.
  - Main killers: Garchomp's Earthquake (1.15 per loss) and Lucario's Aura Sphere (1.02 per loss).
  - Pilot ties: 3.27 per loss vs 1.60 per win.
  - By public lead: Lucario 13.5% wins, Garchomp 49.7%.
  - No PP exhaustion, Struggle or timeouts.
- **DataSage** (1,048 losses):
  - Slaking is the first faint in 80% of battles.
  - By public lead: Roserade 99.4% wins vs 14–20% for Spiritomb, Gastrodon and Milotic.
  - Lucario's Aura Sphere: 0.40 KOs per loss, 0.00 per win.

## Slot contribution (paired leave-one-out swaps, 1,000 seeds per variant, positive = the swap wins more)
| team | slot | mon | filler | public Δpp (z) | aggressive Δpp (z) | patient Δpp (z) |
|---|---|---|---|---|---|---|
| MEOMEOW | 0 | Weavile | Feebas | −29.8 (−16.1) | −0.4 (−2.0) | −68.6 (−26.0) |
| MEOMEOW | 1 | Garchomp | Feebas | −30.8 (−16.8) | −51.3 (−22.6) | −68.9 (−25.7) |
| MEOMEOW | 2 | Starmie | Ralts | −25.6 (−14.6) | −0.1 (−1.0) | −61.3 (−24.3) |
| MEOMEOW | 3 | Alakazam | Ralts | −24.6 (−15.2) | −3.9 (−6.2) | −55.1 (−23.3) |
| MEOMEOW | 4 | Swinub | Feebas | +1.6 (+3.6) | +0.0 | −2.9 (−2.9) |
| MEOMEOW | 5 | Pichu | Feebas | +1.7 (+4.1) | +0.0 | −7.5 (−6.8) |
| DataSage | 0 | Slaking | Feebas | −52.6 (−22.9) | −70.5 (−26.5) | −71.8 (−26.8) |
| DataSage | 1 | Weavile | Feebas | −39.7 (−19.9) | −69.9 (−26.4) | −62.8 (−25.1) |
| DataSage | 2 | Ludicolo | Feebas | −36.4 (−18.0) | −3.4 (−2.8) | −45.4 (−21.1) |
| DataSage | 3 | Rotom | Feebas | −10.8 (−9.9) | −12.4 (−10.3) | −31.3 (−17.5) |
| DataSage | 4 | Swinub | Feebas | +0.2 (+0.8) | +0.1 (+0.6) | −14.6 (−11.3) |
| DataSage | 5 | Ralts | Feebas | +0.4 (+2.0) | +0.1 (+1.0) | +12.8 (+11.2) |

- The core mons cost 25–72 pp each. The back-slot fillers barely matter on public, but they matter on patient, where battles run long enough to reach them.
- DataSage's Ralts → Feebas gains 12.8 pp on patient. That is relative to Feebas, so it is a lead to test, not a finding.
- Fillers are the first cost-1 set of the same damage class, not optimal replacements.

## Limits
Single-stream replay; fillers are not optimal replacements; only the two baselines so far; SHAP is still a stub.

Reproduce: `tools/analysis/losses.py`, `tools/analysis/counterfactual.py run|summarize`, `tools/analysis/slots.py`, `pytest tests/test_analysis.py` (11 passed).

## Best team (race gen 1)

Team: `checkpoints/S2_race1/best_gen1.json` = Slaking (earthquake, ice-punch, fire-punch, strength), Marill, Garchomp, Hoppip, Gliscor, Togepi. Seeds 100000-100999 (1,000 per variant, CRN), fastsim, Wilson 95%.

Win rates: public **77.5%** [74.8, 80.0], aggressive 99.8% [99.3, 99.9], patient 98.8% [97.9, 99.3], mean **92.0%** [91.1, 92.9].
Cross-check: the index holds 5,000 battles per variant for this team (seeds 100000-203999). There, public is 3,919/5,000 = 78.4%, aggressive 4,997/5,000, patient 4,957/5,000, which agrees with the 78.6% quoted by the orchestrator. The numbers here are the N=1,000 block only.

Public losses: 225 of 1,000.

- **By Cynthia lead.** Roserade 71 losses (win 57.0%, N=165), Spiritomb 42 (75.9%), Gastrodon 41 (78.0%), Lucario 29 (80.4%), Milotic 29 (82.9%), Garchomp 13 (91.7%).
- **Killers, per public loss.** Garchomp Earthquake 1.08 (244 KOs), Garchomp Dragon Claw 0.97 (219), Lucario Aura Sphere 0.77 (173), Roserade Sludge Bomb 0.61 (138), Spiritomb Dark Pulse 0.51 (115), Gastrodon Surf 0.40 (91). Per public win, Garchomp Earthquake is 0.12 and Garchomp Dragon Claw 0.09, so Garchomp is the main killer in losses.
- **Our first faint.** Slaking is the first faint in all 225 public losses (median turn 5). In wins it is the first faint in 2,751 of 2,761 battles (median turn 6).
- **Ties.** Public losses average 3.34 pilot tie events per battle, and 99.1% of losses have at least one. Wins average 1.92. Every tie is a move tie (lowest-slot break).
- **Phantom-KO switches.** Negligible for this team. Public losses have 0.067 voluntary switches per battle (0.013 phantom); wins have 0.005 phantom per battle. Voluntary switching is not a lever here.

**Luck, public (crit and miss removed, roll random; the ceiling used in the reports).**

| quantity | value |
|---|---|
| real win rate | 77.5% |
| win rate with crit and miss removed | 85.4% (wins lost 40, losses gained 119) |
| luck ceiling (real wins + gained losses) | **89.4%** [87.3, 91.2] (k = 894) |
| public losses that flip (crit/miss luck) | 119 of 225 = **52.9%** |
| public losses that stay (structural) | 106 of 225 = 47.1% |

Luck share of losses by lead (flipped / losses): Roserade 10/71 (14%), Spiritomb 29/42 (69%), Gastrodon 29/41 (71%), Milotic 20/29 (69%), Lucario 24/29 (83%), Garchomp 7/13 (54%).

**Where the structural public losses are.** Of the 106 structural losses, 61 come from the Roserade lead (58%), plus 13 Spiritomb, 12 Gastrodon, 9 Milotic, 6 Garchomp, 5 Lucario. Roserade is the largest single gap on public, and its losses are not explained by crit or miss luck. Roserade's Sludge Bomb (0.61 KOs per loss) is the killer to answer.

**Caveats.** The flip counts are single-stream replays (see Luck in the earlier sections), so each per-battle classification is one realisation, and the ceiling is an estimate. Roll is left random, so the three-factor ceiling is not used. These are 1,000 battles, so the public breakdown by lead has N between 13 and 165 per cell; the lead-level luck shares are the least precise numbers in this section.

## Finalist (d92ee6b7a6961744)

Team: `checkpoints/S2_final/finalist_d92ee6.json` = Slaking (ice-punch, earthquake, fire-punch, strength), Marill (brick-break, double-edge, ice-beam, surf), Garchomp (surf, earthquake, dragon-claw, fire-blast), Hoppip, Gliscor (earthquake, fire-fang, ice-fang, aqua-tail), Togepi. Seeds 100000-101999 (2,000 per variant, CRN), fastsim, Wilson 95%. Run name `final_d92ee6`; outputs in `checkpoints/analysis/final_d92ee6/`.

**Win rates.** Public **84.9%** [83.2, 86.4] (N=2,000), aggressive 99.9% [99.6, 99.9], patient 99.0% [98.4, 99.3], mean **94.5%** [94.0, 95.1]. These agree with the orchestrator's block-61 numbers (public 85.9, aggressive 99.9, patient 99.5) within sampling noise, and they are the N=2,000 search-seed block.

**(1) Loss taxonomy.**

*Public: 303 losses of 2,000.*
- **By Cynthia lead.** Gastrodon 77 losses (win 78.8%), Spiritomb 68 (80.3%), Milotic 62 (81.8%), Lucario 50 (84.8%), Garchomp 31 (89.9%), Roserade 15 (95.2%).
- **Killers, per public loss.** Garchomp Earthquake 1.04 (316 KOs), Roserade Sludge Bomb 0.90 (273), Garchomp Dragon Claw 0.87 (263), Lucario Aura Sphere 0.51, Roserade Energy Ball 0.48, Gastrodon Earthquake 0.48, Milotic Hydro Pump 0.42, Spiritomb Dark Pulse 0.34. Per public win, Garchomp Earthquake is 0.48 and Roserade Sludge Bomb 0.35; Lucario Aura Sphere is 0.00 per win.
- **Our first faint.** Slaking is the first faint in all 303 public losses (median turn 5). In wins, slaking is the first faint in 5,651 of 5,673 battles across variants.
- **Ties.** 2.93 pilot tie events per public loss against 1.83 per public win; 98.3% of losses have at least one.
- **Phantom-KO switches.** Negligible. Public losses have 0.079 voluntary switches per battle (0.013 phantom); public wins have 0.003 phantom per battle.

*Aggressive: 3 losses (all Salamence lead, slaking first faint, 12-13 turns).* Killers are the Gengar and Infernape/Electivire set. All three are flipped by removing crit and miss.

*Patient: 21 losses (all Gliscor lead, slaking first faint, 19-23 turns).* Killers: Umbreon Dark Pulse (47 KOs over 21 losses), Hippowdon Earthquake (34), Vaporeon Surf (21). All 21 are flipped by removing crit and miss.

**(2) Crit+miss luck ceiling** (crit and miss removed, roll random; N=2,000 per variant, Wilson 95%).

| variant | real win | crit+miss removed | wins lost | losses gained | ceiling | losses (luck / structural) |
|---|---|---|---|---|---|---|
| public | 84.9% | 93.3% | 43 | 213 | **95.5%** [94.5, 96.3] | 303 (213 / 90) |
| aggressive | 99.9% | 100.0% | 0 | 3 | 100.0% [99.8, 100] | 3 (3 / 0) |
| patient | 99.0% | 100.0% | 0 | 21 | 100.0% [99.8, 100] | 21 (21 / 0) |
| pooled | 94.5% | 97.8% | 43 | 237 | 98.5% [98.2, 98.8] | 327 (237 / 90) |

Public structural losses by lead: Gastrodon 23, Spiritomb 22, Milotic 18, Garchomp 12, Lucario 10, Roserade 5. Public luck share of losses is 70.3%. The public ceiling is 95.5%, so public has about 4.5 pp left that crit and miss luck does not explain; the structural losses sit mostly in the Gastrodon, Spiritomb and Milotic leads.

**(3) Slot contributions.** Leave-one-out, filler of the same role (Feebas, or Ralts for the special slot), 1,000 seeds per variant, paired. Positive delta = the swap wins more (the mon was hurting us). Negative = the mon carries the team.

| slot | mon | public Δpp (z) | aggressive Δpp (z) | patient Δpp (z) | faints first |
|---|---|---|---|---|---|
| 0 | Slaking | −82.7 (−28.7) | −80.4 (−28.4) | −92.1 (−30.3) | 99.6% |
| 1 | Marill | −3.9 (−5.6) | 0.0 | −0.3 (−0.8) | 0.0% |
| 2 | Garchomp | −59.0 (−24.3) | −41.8 (−20.4) | −51.8 (−22.7) | 0.0% |
| 3 | Hoppip | −1.7 (−1.9) | 0.0 | +1.0 (+2.7) | 0.0% |
| 4 | Gliscor | −51.4 (−22.3) | −4.7 (−6.9) | −15.4 (−12.3) | 0.0% |
| 5 | Togepi (Ralts filler) | −10.9 (−10.1) | 0.0 | −0.6 (−2.4) | 0.0% |

Slaking, Garchomp and Gliscor carry the team; Gliscor's contribution is mostly public (and some patient), and aggressive barely needs it. Togepi and Marill add a few points on public only. Hoppip is neutral, and is slightly harmful to patient (its removal helps by 1.0 pp, z=+2.7). Fillers are the first cost-1 set of the same damage class, not optimal replacements.

**(4) PP, Struggle and timeouts.** Zero across all 6,000 battles: no PP exhaustion, no Struggle, no 200-turn timeouts. Every battle ends with all opponents fainted (3 to 4 faints for wins in public). No losses come from a stall.

**Caveat.** The crit+miss replay is a single-stream realisation (see the earlier caveat). The patient losses all flip, and that should not be read as "structural zero"; it means the patient losses are sensitive to crit and miss on this stream. Lead-level cells are 15 to 77 losses, so the lead-level structural counts are indicative only.


## Phase 4: per-lead analysis (Stage E)
Teams: base `0dc6e7` (submitted) and the Phase 4 best `521380` (Marill/Delibird/Azurill fillers). Search seeds 100,000–101,999, 2,000 per forced lead (`public_lead:<mon>`, `tools/variants_ext.py`). Engine: fastsim; the forced-lead counterfactual replay was checked equal to normal runs on 50 battles, and fastsim equal to vendor on 20. Luck = losses that flip to wins when crits against us and our misses are removed (damage roll left random). Tool: `tools/analysis/per_lead.py`; outputs in `checkpoints/analysis/p4_{base,s3c}/`.

| Cynthia's lead | win % (base → new) | luck share of losses % | crit+miss ceiling % |
|---|---|---|---|
| Spiritomb | 86.0 → 91.1 | 75.4 → 84.8 | 96.5 → 98.7 |
| Roserade | 93.0 → 97.0 | 77.1 → 80.3 | 98.4 → 99.4 |
| Gastrodon | 86.4 → 90.7 | 71.7 → 84.9 | 96.2 → 98.6 |
| Lucario | 69.8 → **84.8** | 26.6 → 63.3 | 77.8 → 94.4 |
| Milotic | 86.4 → 90.7 | 71.7 → 84.9 | 96.2 → 98.6 |
| Garchomp | 90.5 → **83.6** | 48.4 → **22.9** | 95.1 → **87.4** |

- **The new fillers fix the Lucario hole** (+15 pp). Five of the six leads are now mostly luck-limited (63–85% of losses are crit/miss).
  - Public uniform mean: 89.63% [89.09, 90.17]. Its crit+miss ceiling is 96.2%, up from about 93.4% for the base team.
- **The remaining structural hole is the Garchomp lead (83.6%, only 23% of its losses are luck).** In those losses her Roserade sweeps our late fillers: Sludge Bomb 2.12 KOs per loss (0.47 per win), plus Energy Ball on our Water fillers. Slaking is always our first faint.
  - The competing Pichu/Swinub filler family wins 93.5% against a Garchomp lead but only about 72% against a Lucario lead.
  - Inside the 7-point filler budget this is a trade-off, not a free gain (Stage C gen1/gen2 converged at about 89.5% public).
- No PP exhaustion, Struggle or timeouts in 12,000 battles per team.
