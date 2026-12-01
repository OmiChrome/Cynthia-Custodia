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
