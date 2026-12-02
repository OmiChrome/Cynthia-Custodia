![header](../../assets/docs/SESSION2.png)

# Session 2 report: Phase 3 (team search)

Plan: `reports/PHASE3_PLAN.md`. Branch `claude/lucid-pascal-1zhtkj`.

**Summary:** we found a team that scores **L = 95.07% on the holdout seeds with the original simulator** (target 85%, stretch 92%; best known public team 69.2%). The best all-rounder scores R = 83.72%. Stages 0–8 are complete. Every number below gives N, the seed range and the engine.

## 1. Best team(s): verified on HOLDOUT with the original vendor/sim
Stage 8 was run by an independent verifier on seeds 10,000,000+ (Tier 1: 10,000 per variant, seeds 10,000,000–10,009,999; T2/T3: 2,000 per config, seeds 10,000,000–10,001,999). It used PyPy, after re-confirming 550/550 identical results to CPython on full-log hashes. Both files pass the official validator. Move order and slot order are part of each team.

**Best L, `submission/team.json` (`0dc6e70ef1bf0935`, cost 40):**
- slaking [ice-punch, earthquake, fire-punch, strength]
- hoothoot [aerial-ace, night-shade, air-cutter, heat-wave]
- garchomp [surf, earthquake, dragon-claw, fire-blast]
- hoppip [bullet-seed, confusion, aerial-ace, seed-bomb]
- gliscor [earthquake, fire-fang, ice-fang, guillotine]
- togepi [water-pulse, signal-beam, double-edge, fire-blast]

**Best R, `submission/team_allrounder.json` (`d92ee6b7a6961744`, cost 39):** the same team except slot 1 is marill [brick-break, double-edge, ice-beam, surf] and Gliscor carries aqua-tail instead of guillotine.

| team | **L** [95% CI] | public | aggressive | patient | R | T2 | Giratina | T3core | stretch | adv |
|---|---|---|---|---|---|---|---|---|---|---|
| best L `0dc6e7` | **95.07** [94.83, 95.30] | 85.46 | 99.99 | 99.75 | 83.18 | 74.32 | 34.20 | 50.43 | 19.08 | 0.80 |
| best R `d92ee6` | 94.91 [94.68, 95.15] | 85.61 | 99.99 | 99.14 | **83.72** | 75.70 | 32.40 | 52.31 | 17.82 | 1.52 |
| MEOMEOW (reference) | 69.2 [67.9, 70.6] | 33.3 | 100.0 | 74.3 | — | 28.9 | 13.7 | — | — | — |

- **Selection:** on shared seeds the paired difference is `0dc6e7` − `d92ee6` = +0.15 pp L (1.6 paired SE; patient +0.61 pp, z = +6.5). So `0dc6e7` is the best-L team and `d92ee6` the best-R team. The verifier's pre-set unpaired rule would have picked `d92ee6` for both; I overrode it as orchestrator (reasoning in `reports/FINAL.md`). **You choose which file to submit.**
- **Gates:** every Tier 1 variant is ≥ 75% for both teams (lowest is public, 85.5%). Targets: milestone 85% met; stretch 92% met.
- **Search vs holdout:** the search estimate was 95.0–95.1 (fastsim, blocks 2/3/60/61). The holdout gives 94.9–95.1, so there's no sign of overfitting.
- MEOMEOW row: S1 measurement on seeds 50000–50999; T2 and Giratina at 300 per config.

## 2. Key findings and exploits (ranked)
1. **Move order is part of the team: +7 pp public.**
   - The pilot cannot see HP. It plays argmax min(E[dmg], 100), and ties go to the lowest slot.
   - Slaking with Ice Punch in slot 0 instead of Earthquake: public 78.6% → 85.6%, L 92.6 → 95.1 (N=4,000/variant, seeds 200,000+).
   - Fire Punch first is much worse: public −23 pp (z=−12.4).
   - Stage 5 rediscovered the same swap independently on 5 teams (+2.2 to +2.5 pp each, z ≥ 14.8).
2. **Slaking is the core.** Leave-one-out costs 80–92 pp on every Tier 1 variant (1,000/variant, seeds 100,000+). Garchomp (−42 to −59 pp) and Gliscor (−5 to −51 pp) are the other two pillars. The three cheap fillers are worth 0–11 pp.
3. **The 1v1 table plus CP-SAT coverage found an 85%+ team at once.** A warm start reached L 90.6 before any search (N=1,000/variant, seeds 5,000,000+). The surrogate predicts team L from 1v1 features with Spearman 0.976 on held-out teams.
4. **Lead and order matter most on patient.** Patient is the most lead-sensitive variant (DataSage: 97.7% with Weavile leading vs 71.9% with Slaking). Bench order gave +0.7 pp in Stage 5 (z=7.7).
5. **Phantom-KO switches pay only if the switch-in out-damages the active mon.** Offense ≥ 1.0: 96% KO. Offense < 0.5: 79% free KO for Cynthia (5,879 switches). In the finalist they are negligible (0.08 per loss).
6. **Behavioural duplicates dominate mutation.** 153 of 182 surrogate offspring had identical outcome vectors on 720 battles (unused filler moves). Collapsing them cut a generation from 52 to 12 minutes.
7. **Uncapped adversarial Cynthias beat every 40-point team (0–4% wins for us).** This is a stress test, not a target. See `reports/adversary.md`.
8. Smaller results: +2 priority (Feint, Extreme Speed) is worth about +0.5 pp; an Ice lead is not why MEOMEOW beats aggressive; no PP exhaustion, Struggle or timeouts were seen in the finalist (6,000 battles).

## 3. Breaking points (L, Tier 1 mean)
| date | change | L before → after | evidence |
|---|---|---|---|
| 2026-11-30 | Baselines | MEOMEOW 69.2, DataSage 66.3 | 1,000/variant, seeds 50,000+ |
| 2026-12-01 | CP-SAT warm start over the 1v1 table (Slaking core, Ludicolo lead) | 69.2 → 90.6 | 1,000/variant, seeds 5.0M+ |
| 2026-12-01 | Racing generation 0: Slaking + Garchomp + Gliscor + fillers | 90.6 → 92.6 | 4,000/variant, seeds 200,000+ |
| 2026-12-01 | Racing generation 2: Slaking Ice Punch in slot 0 (tie-break exploit) | 92.6 → 95.1 | 4,000/variant, seeds 200,000+ |
| 2026-12-01 | Holdout verification on the original sim (Stage 8) | **95.07** (best L), 94.91 (best R) | 10,000/variant, seeds 10.0M+, vendor/sim |

## 4. Luck ceiling
Crits and misses are removed in an analysis-only replay of the same seeds, with the damage roll left random (2,000/variant, seeds 100,000–101,999).
- **Public:** 84.9% real → **95.5%** [94.5, 96.3] ceiling. Of 303 losses, 213 are luck (70%) and 90 are structural (30%). The structural losses come mostly from Gastrodon, Spiritomb and Milotic leads (23, 22 and 18).
- **Aggressive and patient:** ceiling 100%; all 3 and 21 losses flip.
- **Estimated L ceiling ≈ 98.5%** for this team. The remaining structural gap is about 4.5 pp on public.
- Caveats: the replay uses a single RNG stream. A three-factor version that also fixes the roll is invalid because it depends on the constant chosen.

## 5. Battles simulated
- **Session 2: 12,603,341 counted by `tools/simcount.py`.** That includes MAP-Elites 3.6M, racing about 5.5M, fine-tuning, re-race, adversary, analysis, and 560,000 holdout battles on vendor/sim (5 teams × 112,000).
- Session 1: 4,335,980 (reconstructed, a lower bound).
- **Total: 16,939,321.**

## 6. What is left, and the recommended next step
- **The search has converged on one archetype.** The top 30 sit within 0.3 pp after fine-tuning; three racing generations without gain triggered the stop. Further gains need structural changes to public, not more of the same search.
- **Next step:** a targeted search on public structural losses (Gastrodon, Spiritomb and Milotic leads, about 3 pp available):
  - Force each lead role.
  - Try a second Slaking-tier core, which the 40-point budget prevents today.
  - Search move order exhaustively (24⁶ is too many; use tie telemetry per mon, with no cap of 8 pairs).
- **Diversity:** non-Slaking archetypes reached only about 93% at rung 1 in MAP-Elites. A dedicated race for them would give a robustness fallback if the organizers ever change Slaking.
- **Process limits seen:**
  - The Haiku agents' 5-hour usage cap paused the adversary once.
  - Background agents can't get write approvals outside auto mode (the analyst's report was written by the orchestrator).
  - Large files committed early (55 MB and 2 × 16.6 MB) remain in git history; removing them needs a history rewrite, which is your call.
