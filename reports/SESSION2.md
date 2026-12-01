# Session 2 report: Phase 3 (team search)

Plan: `reports/PHASE3_PLAN.md`. Branch `claude/lucid-pascal-1zhtkj`.

**Summary:** we found a team that scores **L = 94.9% on the holdout seeds with the original simulator** (target 85%, stretch 92%; best known public team 69.2%). Stages 0–8 are complete. Every number below gives N, the seed range and the engine.

## 1. Best team(s)

**`d92ee6b7a6961744`: best L and best R (the same team).** It is in `submission/team.json`. Move order and slot order matter, so they are exactly as written here.

| slot | species | moves (pilot order) |
|---|---|---|
| 0 (lead) | slaking | ice-punch, earthquake, fire-punch, strength |
| 1 | marill | brick-break, double-edge, ice-beam, surf |
| 2 | garchomp | surf, earthquake, dragon-claw, fire-blast |
| 3 | hoppip | bullet-seed, confusion, aerial-ace, seed-bomb |
| 4 | gliscor | earthquake, fire-fang, ice-fang, aqua-tail |
| 5 | togepi | water-pulse, signal-beam, double-edge, fire-blast |

Cost: 13 + 4 + 11 + 2 + 9 + 1 = 40.

| measurement | public | aggressive | patient | **L** | R | T2 | T3core | Giratina (policy) | stretch | adv |
|---|---|---|---|---|---|---|---|---|---|---|
| **Holdout, original vendor/sim**, 10,000 per variant (seeds 10,000,000–10,009,999); T2/T3 2,000 per config (10,000,000–10,001,999) | **85.61** [84.91, 86.28] | **99.99** [99.94, 100.0] | **99.14** [98.94, 99.30] | **94.91** | __R__ | __T2__ | __T3__ | __POL__ | __STR__ | __ADV__ |
| Search, fastsim, block 61 (4,000 per variant; 300 per config) | 85.9 | 99.9 | 99.5 | 95.09 | 83.78 | 75.7 | 52.0 | 32.7 | 17.3 | 1.8 |

- Gates: every Tier 1 variant is ≥ 75%, so it passes. Giratina is reported above.
- __VERIFIER_SUMMARY__
- Reference teams, same protocol except seeds 50000–50999: MEOMEOW L 69.2, DataSage L 66.3.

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
| 2026-12-01 | Holdout verification on the original sim | 94.9 confirmed | 10,000/variant, seeds 10.0M+ |

## 4. Luck ceiling
Crits and misses are removed in an analysis-only replay of the same seeds, with the damage roll left random (2,000/variant, seeds 100,000–101,999).
- **Public:** 84.9% real → **95.5%** [94.5, 96.3] ceiling. Of 303 losses, 213 are luck (70%) and 90 are structural (30%). The structural losses come mostly from Gastrodon, Spiritomb and Milotic leads (23, 22 and 18).
- **Aggressive and patient:** ceiling 100%; all 3 and 21 losses flip.
- **Estimated L ceiling ≈ 98.5%** for this team. The remaining structural gap is about 4.5 pp on public.
- Caveats: the replay uses a single RNG stream. A three-factor version that also fixes the roll is invalid because it depends on the constant chosen.

## 5. Battles simulated
- **Session 2: __S2__ counted by `tools/simcount.py`.** That includes MAP-Elites 3.6M, racing about 5.5M, fine-tuning, re-race, adversary, analysis, and __VER__ holdout battles on vendor/sim.
- Session 1: 4,335,980 (reconstructed, a lower bound).
- **Total: __TOT__.**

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
