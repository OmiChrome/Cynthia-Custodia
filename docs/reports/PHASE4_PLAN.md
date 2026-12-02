![header](../../assets/docs/PHASE4_PLAN.png)

# Phase 4 plan (session 3): crack public

The user's Phase 4 brief (2026-12-01), as amended by the user's STEERING UPDATE (the update wins where they conflict), plus the orchestrator's implementation decisions (**Impl**). Sources: CLAUDE.md < STATE.md < SESSION1 < SESSION2 < mechanics.md < FINAL.md (later overrides earlier). The orchestrator (Opus) makes the decisions. Sub-agents run on Haiku (effort high) and are trusted only after their tests pass.

## Where we are
- Best L `0dc6e7`: L = **95.07%** on holdout (vendor/sim, 10k/variant): public 85.46, aggressive 99.99, patient 99.75.
- Best R `d92ee6`: R = 83.72. Giratina about 34%, T3core about 50%.
- Luck replay: public 84.9 → 95.5 without crits and misses. 70% of public losses are luck and 30% structural, mostly from her Gastrodon, Spiritomb and Milotic leads. L ceiling for this team is about 98.5%.
- Slaking is the core (−80 to −92 pp leave-one-out); Garchomp and Gliscor are the pillars; the 3 fillers are worth 0–11 pp.
- The surrogate predicts L with Spearman 0.976. The search converged on one archetype, so structural ideas are what can move it now.

## Objective
- **Search objective:** maximize PUBLIC subject to aggressive ≥ 99.0% and patient ≥ 99.0%; report L.
- Reduce luck exposure: the luck share of losses is a property of the team.

## Ops (first)
1. **Auto-merge.** Every stage ends with a PR from `claude/lucid-pascal-1zhtkj` to main. CI (`.github/workflows/ci.yml`) runs the validator on `submission/*.json`, a 200-battle fastsim-vs-vendor parity smoke test, and the unit tests. Merge on green; the user pre-approved merges.
2. **GitHub Actions compute** (`.github/workflows/shard.yml`). The repo is PUBLIC, so standard runners are free and unlimited (minutes are logged for the record only).
   - `workflow_dispatch(spec)`, a matrix of up to 20 shards. Each shard runs `tools/shard_run.py` on its seed slice, fastsim or vendor. The first step prints `nproc`, and workers = nproc.
   - Shards upload artifacts (results + battle counts), not commits. `tools/shard_collect.py` (local) downloads them, merges them into `results/index.sqlite`, the durable shards and simcount (kind `actions_*`), and commits once.
   - Python is pinned and deps cached. Each shard runs a parity smoke test and fails fast on any mismatch.
   - Secrets are never printed or committed, and fork PRs get no secrets.
   - Use Actions for big batches: Stage A/B at 10k per forced lead, race rungs ≥ 3, and the final holdout. Small experiments stay local.
3. **Big files.** No history rewrite. Files > 95 MB are tracked by Git LFS automatically (checkpoint.sh), and anything needed to reproduce results is committed.
4. **simcount** includes Actions shards (each artifact carries its count).

**Impl:**
- **Privacy guard.** The repo is now public by the user's decision, so `checkpoint.sh`'s privacy guard changes from "refuse to push" to a logged notice.
- **Branch.** The working branch stays `claude/lucid-pascal-1zhtkj`. Shard job specs are committed to it under `jobs/` and the workflow is dispatched with `ref` = that branch.

## Stage A: decompose public by lead
- Variants `public_lead_<mon>` for her 6 mons. **Impl (semantics):** public AI params; the per-seed team order is exactly what public's `team_for_seed` shuffle gives, with `<mon>` moved to the front and the other five keeping their shuffled order; same battle RNG seed. Checks:
  - When public's natural lead for a seed is `<mon>`, the forced variant must give the identical battle result. This is an exactness check on those seeds.
  - The uniform average of the 6 forced leads must match public within CI on CRN seeds.
  - The user's spec said "shuffle_lead false, rest of the order as the engine would produce it". Keeping the shuffled remainder is the closest documented match to public.
- For `0dc6e7`, `d92ee6` and the top 10: win rate per forced lead, **10,000 each**. This is the README dashboard.
- Analyst: per-lead loss taxonomy (killer mon+move, turn of first faint, crit/miss/structural share, which of our mons failed).

## Stage B: lever battery
Each lever is a paired test on CRN seeds at **10,000 per forced lead**. A lever is kept only if public improves with z ≥ 3 and aggressive and patient stay ≥ 99%.
- **B1 scout lead:** a cheap (1–3 point) sacrificial lead (Feint, +2 priority or fixed damage). The forced-replacement logic then picks our real "lead" after seeing hers.
- **B2 programmable switching:** use the phantom-KO rules (mechanics.md Task 3: switch-in offense ≥ 1.0 → 96% KO) and `tools/pilot_model.py` to predict switches before simulating.
- **B3 filler repurposing:** lead-specific cheap answers to Gastrodon (Grass), Milotic (Electric/Grass) and Spiritomb (strong neutral or fixed damage), from the 1v1 table, verified in real battles.
- **B4 luck hardening:** crit/non-crit KO thresholds per mon; accuracy-first order where ties happen; fewer-hit finishers; the luck share measured per candidate.
- **B5 budget re-split:** drop Gliscor (9) or Garchomp (11) for two mid-cost public specialists; also Slaking + two 9–10 point mons + three fillers. The surrogate pre-screens and the simulator confirms.
- **B6 full move order:** every relevant ordering for mons with logged ties, with no pair cap.

Output: `reports/levers.md`.

## Stage C: surrogate-guided wide search
- Retrain the surrogate with per-variant and per-forced-lead targets and the new features (crit-survival counts, tie exposure, phantom-switch exposure, lead-answer coverage).
- Beam or exhaustive enumeration of budget-feasible species sets near the best (≥ 2 of the 3 pillars), plus Slaking-free sets for diversity. The surrogate scores them; the top ~300 go to racing (60 → 240 → 1,000 → 4,000 per variant; objective public with the ≥ 99% constraints). Kept levers are applied to every finalist.
- Stop when public improves < 0.5 pp (paired) over 2 generations, or at **100M battles**.

## Stage D: side goals
- **D1:** the best team without Slaking (a dedicated race).
- **D2:** the (L, R) Pareto front; what beats Giratina within 40 points; the best Giratina rate at L − 0.5 pp.
- **D3:** among teams within 0.3 pp of the best L, fewer turns in wins.

## Stage E: analysis (analyst agent, continuous)
- The luck ceiling for the new best team(s).
- The README, which must stay presentation-ready:
  - best team and scores at the top, and the live battle counter (S1 + S2 + S4, local + Actions);
  - KEY FINDINGS & EXPLOITS and MAJOR BREAKING POINTS as clean lists;
  - the per-lead dashboard, the progress chart, short reproduce commands, and credits.

## Stage F: final verification (fresh verifier)
- Candidates: top 5 by L, top 3 by R, and the best non-Slaking team.
- ORIGINAL vendor/sim on a NEW holdout block: seeds **20,000,000+**. **50,000 per Tier 1 variant** (Actions shards) and 2,000 per T2/T3 config.
- Rule fixed before looking: best L by PAIRED comparison on shared seeds; ties within 1 paired SE are broken by fewer turns in wins.
- The validator on all candidates. Outputs: `submission/team.json` (best L), `team_allrounder.json`, `team_no_slaking.json`, `reports/FINAL_v2.md`.

## Checkpointing
Resumable; STATE.md is the source of truth. Push at least every 15 minutes and at every stage end via auto-merged PRs. Assume the session can die at any moment.

## End report
`reports/SESSION3.md`: best team(s) with holdout scores and CIs, per-lead table, levers with numbers, findings and breaking points, luck ceiling, battles (local + Actions) and Actions minutes, what is left. If no lever moves public by ≥ 1 pp, it will say so plainly.
