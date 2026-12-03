# Postmortem: how the organizers scored, and where we would have landed

Data: `tools/org_repro.py` on GitHub Actions (run 47095962122), original `vendor/sim` code in a temp copy,
seeds 0–1999, **2,000 battles per opponent**, 150,000 battles. Third-party policies were loaded only via
`engine.policy.load_policy_callable(path, sandbox=True)`, on Actions runners. Policy fallbacks: 0 in 80,000 policy battles.
Summary: `checkpoints/org/summary.json`. ±values are 95% CIs (about ±0.4–1.2 pp per setup).

## 1. What the organizers ran

| setup (opponents) | pcsd (board 92.72) | MEOMEOW (97.44) | DataSage (97.72) |
|---|:-:|:-:|:-:|
| A team only, public/aggressive/patient | 55.50 | 69.40 | 67.23 |
| A team only, public + 4 swaps | 82.57 | 45.06 | 69.85 |
| B policy + runner swap (public → Giratina boss), set (i) | 67.40 | 84.77 | 80.07 |
| B policy + runner swap, set (ii) | 86.25 | 85.04 | 89.48 |
| C policy, no swap, set (i) | 79.03 | 98.50 | 90.48 |
| C policy, no swap, set (ii) | 93.23 | 93.28 | 95.73 |
| **best fit: policy, no swap, public roster only** | **93.15** | **98.00** | **98.85** |

- No setup lands inside the CI for all three teams. The best fit is **policy + public Cynthia with no Giratina swap**: 0.8 pp RMSE, right order (DataSage > MEOMEOW > pcsd). It still overshoots by 0.4 to 1.1 pp, so the organizers' opponent mix also had something we don't have.
- Team-only setups miss by ≥ 24 pp RMSE over every subset of our opponents. With the swap on (B), the public column drops to 54–68% for every team. So the board was **policy-on, without the boss swap**.
- Every board score is a multiple of 1/1800. The smallest denominator that fits all 14 scores is 1,800 battles in total: for example 3×600, 6×300 or 9×200. It is **not** the rulebook's 3×1,000.
- Adding our `variants_private` aggressive/patient to the mix only makes the fit worse (MEOMEOW drops, pcsd collapses to 47–59% on them). The real hidden variants were not these files.

## 2. Our team under that setup (public roster, policy on, no swap)

| entry | best-fit (public roster) | rank | C, set (i) | rank |
|---|:-:|:-:|:-:|:-:|
| e96a49, team only | 89.15 | 15 / 15 | 96.30* | 6 |
| e96a49 + our policy | 85.95 | 15 | 95.23 | 7 |
| team_with_policy (a46047) + our policy | 91.95 | 12 | 97.13 | 6 |

\* team only vs public, aggressive and patient (A, set i). Board: 98.11, 97.72, 97.44, 97.44, 97.39, 96.17, 94.61, 94.61, 93.61, 93.44, 92.72, 92.17, 91.06, 90.33.

## 3. Why we ranked lower, and which assumptions were wrong

1. **Rulebook version.** We optimized "team only, baseline AI, 3×1,000" (CLAUDE.md §2). The board used submitted **policies**, and every score is k/1800. Rival policies add +13 to +65 pp on the public roster (MEOMEOW 33.25 → 98.00). Ours adds −3.2 pp (89.15 → 85.95).
2. **Giratina swap.** We assumed passing a policy would always trigger the runner's public → Giratina boss swap, so we tuned our policy for P = mean(Giratina, aggressive, patient). The board did not apply that swap. On the real public roster our policy is worse than the baseline AI.
3. **Private variants.** We treated `variants_private/aggressive|patient` as the hidden scoring set and spent most compute on them (our 99.98 / 99.67). They don't explain the board. Their likely role was only a sanity check, and the real hidden mix differed.
4. **What still holds.** Team-only on public (89.15), e96a49 is still strong for a team without a policy. The gap is the policy: the top teams pair 6-mon cores with policies that switch and play the matchup.

## 4. v2: team + policy for the real setup

### 4.1 Calibrating the board mix (S)
`tools/mix_fit.py` (output `checkpoints/org/mix_fit.json`) fits equal-weight variant mixes on the k/1800 grid to the four entrants whose team and policy we could rebuild (DataSage 97.72, MEOMEOW 97.44, Twinkle 97.44, pcsd 92.72). The best fit uses k = 9 variants × 200 battles: public roster without the swap ×3, offensive ×2, speed ×2, defensive ×1, glaceon+salamence ×1. Its RMSE is **0.11 pp**, which is under 0.5 pp, so it replaced the steering S (`tools/org_bench.py` `FIT_MIX`). Caveats: 4 points cannot pin down 9 weights, and every good fit uses public-roster variants only, never aggressive or patient. On the fresh holdout the rebuilt rivals land within 0.4 pp of their board scores (DataSage 97.36, MEOMEOW 97.38, Twinkle 97.42, pcsd 92.65).

### 4.2 What the rival policies do (trace of 32k decisions, `tools/org_trace.py`)
- **Twinkle:** changes the baseline's move choice and its pick after a faint in 57% of decisions. It almost never switches voluntarily. Fast wins: 11.8 turns.
- **MEOMEOW:** 22% of its decisions are voluntary switches, mostly **sacrifice pivots**: a cheap mon takes the hit meant for a sweeper (Garchomp vs Milotic → Pichu, Starmie vs Gastrodon → Swinub).
- **pcsd:** few changes: Ice Shard finishers and better picks after a faint.
- **Our v1 policy:** looped switches against her Garchomp and was worse than the baseline on the public roster.

### 4.3 What v2 added (`tools/policy_core.py` → `submission/policy_v2.py`)
- **GUARD:** keep the baseline's move whenever it is within 0.30 of the best score, so every deviation has to earn its place.
- **SW_COOL = 2:** a cooldown between voluntary switches, which ends the switch loops.
- **PIVOT (sacrifice pivot):** when she moves first and would knock out our active mon (cost ≥ 6) with probability ≥ 0.56, switch to the cheapest fodder (cost ≤ 2) so the sweeper survives.
- **Other parameters:** retuned by racing (`tools/s7_tune.py`, successive halving 200 → 1,000 → 3,000, common random numbers).

### 4.4 Sacrifice builds (SAC_BUILD)
- **Pool r1:** 1,136 teams: 600 with 2 fodder leads, 200 with 1 sacrifice lead, 100 with the sacrifice in the middle, 236 without a sacrifice (including all reference teams). Raced with the policy fixed, at 60 → 300 → 1,000 → 3,000 battles per variant (`tools/s7_race.py`). Random sacrifice builds lose badly (best 86.1). The winning core is pcsd's: Slaking, Weavile, Alakazam, Sneasel, Ralts, Swinub (96.73).
- **Pool r2/r3:** every lead and fodder placement of the top 8 teams (`tools/s7_pool2.py`). Co-optimizing alternated between policy and team:

| step | S (3,000 per variant) |
|---|:-:|
| policy v2_r0, original order | 96.84 |
| Ralts lead (sacrifice) | 97.09 |
| retune the policy (PIVOT on) | 98.49 |
| Swinub lead | 98.71 |
| retune again | 98.71 (+0.06, stopped) |

- **Holdout (seeds 60,000,000+, original sim, sandboxed):** sacrifice lead (Swinub) **98.81 ± 0.11** (10,000 per variant) vs the same six with a Slaking lead **97.16 ± 0.26** (4,000), a gain of **+1.65 pp**. The sacrifice lead costs about 0.9 turns per win, but the tie-break only applies within 0.2 pp, so the sacrifice lead stays.
- **Bootstrap:** rank 1 with probability **99.6%** (100,000 samples of 1,800 battles, `tools/rank_boot.py`).
- **Weak spots:** glaceon_for_roserade_salamence 91.1%, and patient 68.9% (not in the fitted mix).
