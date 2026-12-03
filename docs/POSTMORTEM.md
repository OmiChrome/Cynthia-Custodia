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
