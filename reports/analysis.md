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
