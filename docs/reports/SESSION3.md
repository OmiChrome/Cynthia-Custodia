![header](../../assets/docs/SESSION3.png)

# Session 3 report: Phase 4 (crack public)

Plan: `reports/PHASE4_PLAN.md`. Verification: `reports/FINAL_v2.md`. Levers: `reports/levers.md`. Analysis: `reports/analysis.md` (Phase 4 section).

## 1. Best team(s): holdout, ORIGINAL vendor/sim, seeds 20,000,000+
Tier 1: 50,000 battles per variant (seeds 20,000,000–20,049,999). T2/T3: 2,000 per config (seeds 20,000,000–20,001,999). Run on GitHub Actions; picked by a fresh verifier with the rule fixed in advance (paired L, ties broken by turns). All files are LEGAL.

| file | team | **L** | public | aggressive | patient | R | Giratina | T3core |
|---|---|---|---|---|---|---|---|---|
| `team.json` = `team_allrounder.json` | `e96a49` | **96.51** (±0.09) | **89.86** [89.59, 90.12] | 99.98 | 99.67 | **86.12** | 37.05 | 55.41 |
| (reference) old best `0dc6e7` | | 94.97 | 85.23 | 99.98 | 99.70 | 83.38 | 35.6 | 50.55 |
| `team_no_slaking.json` (fails the 75% public gate) | `85b340` | 88.27 | 70.81 | 99.18 | 94.81 | 74.75 | 21.25 | 45.21 |

- **Paired vs the old best on the same holdout seeds: public +4.63 pp (z = +31.3), L +1.54 pp (z = +30.4)**, aggressive ±0, patient −0.02 (ns).
- Team `e96a49` (move order matters):
  - slaking [ice-punch, earthquake, fire-punch, strength]
  - marill [double-edge, surf, ice-beam, aqua-jet]
  - garchomp [surf, earthquake, dragon-claw, fire-blast]
  - delibird [ice-shard, water-pulse, brick-break, seed-bomb]
  - gliscor [earthquake, fire-fang, ice-fang, guillotine]
  - azurill [body-slam, headbutt, surf, blizzard]
  - Cost 40.
- **Per forced lead, public** (fastsim, 10,000 each, seeds 8,000,000+; `checkpoints/lead_dashboard*.json`):

| team | public | Spiritomb | Roserade | Gastrodon | Lucario | Milotic | Garchomp |
|---|---|---|---|---|---|---|---|
| S3 best (submitted) e96a49 | 90.11 | 90.3 | 97.4 | 90.3 | 86.2 | 90.3 | 83.9 |
| no-Slaking fallback 85b340 | 69.84 | 78.6 | 88.0 | 97.7 | 68.2 | 79.1 | 12.0 |
| S2 best-L 0dc6e7 (old) | 85.21 | 85.5 | 93.0 | 85.2 | 71.4 | 85.2 | 91.5 |
| S2 best-R d92ee6 (old) | 86.11 | 80.9 | 96.2 | 80.5 | 86.3 | 80.5 | 89.2 |

## 2. Levers (Stage B, paired, 10,000 per forced lead, seeds 8.1M+; keep = public z ≥ 3 and aggressive/patient ≥ 99%)
| lever | public Δ | verdict |
|---|---|---|
| **B3 filler repurposing, combinatorial** (3,000 filler triples, 5 rungs, Actions) | **+4.1 pp** (85.36 → 89.43) | **KEPT** (became the new team) |
| B3 Marill for Hoothoot (single swap) | +0.44 (z = +3.8) | kept (subsumed by the race) |
| B3 single lead-specific answers (Magby / Bellsprout / Magnemite) | −4.6 / −12.8 / −1.5 | rejected |
| B5 budget re-split: drop Gliscor (3 variants) | −24.5 to −38.3 | rejected |
| B5 budget re-split: drop Garchomp (2 variants) | −24.6 to −34.8 (aggressive 60–68%) | rejected |
| B1 scout lead (Hoppip / Togepi / Hoothoot) | −22.9 / −42.0 / −33.9 | rejected |
| B6 move order (Slaking Fire Punch in slot 1 / others) | −28.5 / 0.0 / 0.0 / −0.07 | rejected |
| Stage C neighbourhood, gen1 / gen2 | +0.24 / +0.04 | stopped (< 0.5 pp over 2 generations) |
| D1 best without Slaking | L 88.06 (search), 88.27 (holdout) | fallback only |
| D2 Giratina within 0.5 pp of best L | best 36.5 vs 35.2 (search) | no trade worth making |
| D3 turns among near-ties | 12.28 vs 12.29 | no separation |

B2 (programmable switching) and B4 (luck hardening) were not run as separate levers. Phantom switches are negligible for these teams (≤ 0.3 per battle), and luck exposure was measured per lead in Stage E instead.

## 3. New key findings and breaking points
1. **Cheap filler slots, not the pillars, decide public.** The three pillars (Slaking, Garchomp, Gliscor) are indispensable (−25 to −42 pp without them). Three cheap 1–4-point fillers with **priority/Ice coverage** (Aqua Jet, Ice Shard, Ice Beam, Blizzard) finish her weakened Garchomp and add +4.6 pp public on holdout.
2. **Public decomposes exactly by Cynthia's lead** (forced-lead variants reproduce public exactly on natural-lead seeds; the 6-lead mean matches public within 1.35 SE for 12 teams).
   - The weak lead moved from Lucario (71% → 85%) to Garchomp (91% → 84%).
   - In the remaining Garchomp-lead losses, her Roserade sweeps our Water fillers late.
3. **Scout leads and budget re-splits all lose 23–42 pp.** Slaking must lead and absorb the first hits.
4. **Move order still matters at the margin.** Marill [double-edge … aqua-jet] beats [aqua-jet … double-edge] by +0.02 pp L on 150k paired holdout battles. Most move swaps are behaviourally identical (85% of neighbourhood mutations).
5. **Breaking point (2026-12-01):** L 94.97 → **96.51** on holdout, public 85.23 → **89.86** (+4.6 pp, z = +31).

## 4. Luck ceiling (crit + miss removed, roll random; search seeds 100,000+, 2,000 per lead)
- **Public** for the new team: 89.6% real → **96.2%** ceiling. 63% of public losses are crit/miss luck, up from 37–48% for the old team.
- Five of the six leads are mostly luck-limited (63–85% of losses). The **Garchomp lead is structural** (23% luck share; ceiling 87.4%).
- Aggressive and patient losses are almost all luck (S2: 100% flip).
- **Estimated L ceiling for this team: about 98.7%**, against 96.5% real. About 4.5 pp of public is luck, and about 2 pp is the structural Garchomp-lead hole.

## 5. Battles and compute
- **Grand total: 65,638,015 battles** = S1 4,335,980 (reconstructed) + S2/S3 local 16,356,615 + **GitHub Actions 44,945,420**.
- Session 3 alone: about 48,698,694 (3,753,274 local + 44,945,420 on Actions).
- **Actions minutes: 3,628** over 29 runs (free; the repo is public). Runners: 4 vCPU each, about 350–590 fastsim battles/s per shard; the vendor holdout ran at about 30/s per shard.

## 6. What's left
- **Public plateau at about 89.5–89.9%** within the Slaking + Garchomp + Gliscor + 7-point-filler design. Two Stage C generations gained only +0.28 pp.
- The remaining structural gap is the **Garchomp lead** (Roserade cleans up late). The competing Pichu/Swinub filler family fixes it (93.5%) but loses the Lucario lead (72%). One 7-point filler set can't cover both.
- **Next step, if more is wanted:**
  - a targeted search for a filler that answers Roserade late without giving up the Lucario fix (Fire/Poison/Steel cheap mons with priority);
  - an exhaustive move-order search on the fillers (most swaps are no-ops, so it is cheap with duplicate collapsing).
  - Expected gain ≤ 1 pp public. **We are close to the practical ceiling for this archetype:** about 1.6 pp of L remains above us in the luck ceiling, and most of it is crits and misses.
