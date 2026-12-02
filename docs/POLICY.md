![header](../assets/docs/POLICY.png)

# Policy (optional backup submission)

- **What:** `submission/policy.py` is one self-contained file (stdlib only; it passes `python -m engine.policy --check` and the sandbox). Its baseline fallback is an exact copy of the organizers' pilot (0 mismatches on 5,000 recorded turns).
- **How:** an HP-aware evaluator uses exact Gen 4 damage numbers, true KO odds and a damage-race switch simulator. It only runs vs Cynthia's public/Giratina species; against every other opponent it plays exactly like the baseline. Its 20 parameters were tuned by racing on GitHub Actions (`tools/s6_tune.py`).
- **Scoring caveat:** when a policy is passed, the engine swaps `public` for `policy` (Giratina boss mode), so **P = mean(Giratina mode, aggressive, patient)**. P is not comparable to the team-only score L.
- **Holdout** (original vendor/sim, seeds 50,000,000+, 20,000 battles per variant):

| setup | P | Giratina | aggressive | patient |
|---|---|---|---|---|
| e96a49, no policy | 78.30 | 35.23 | 99.98 | 99.70 |
| e96a49 + our policy | 83.99 ± 0.23 | 52.27 | 99.98 | 99.70 |
| **a46047 + our policy** (`team_with_policy.json`) | **84.99 ± 0.23** | 55.35 | 99.98 | 99.64 |
| e96a49 + MEOMEOW policy (n = 5,000) | 84.24 ± 0.51 | 58.98 | 96.92 | 96.82 |
| e96a49 + DataSage policy (n = 5,000) | 71.59 ± 0.60 | 37.70 | 79.78 | 97.30 |

- Paired on the same seeds:
  - a46047 vs e96a49, both with our policy: +1.01 pp (z 13.9).
  - Ours vs MEOMEOW on e96a49: −0.08 pp (z −0.3, a tie).
  - Ours + a46047 vs MEOMEOW + e96a49: +0.93 pp (z 3.6).
- **Luck:** against Giratina the crit+miss ceiling is 55.4% vs 54.5% real, so those losses are structural (boss mode deals 1.15x damage), not luck. Without a policy that ceiling is 37.9%. The policy closes the skill gap, not the luck gap.
- **Secondary** (e96a49, 500 per config):
  - T3core: 57.2% with the policy vs 55.3% without.
  - Fresh-pool G: 72.6% vs 72.4%.
- **Team-only stays primary:** `submission/team.json` (e96a49, L 96.51) is the official submission. The policy and `team_with_policy.json` are a backup for the case where policies count.
