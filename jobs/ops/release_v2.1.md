**v2.1**: v2 with Alakazam → Primeape. Submit `submission/team_v2_1.json` + `submission/policy_v2.py` (policy unchanged).

Paired holdout on the original vendor/sim, policies sandboxed, seeds 80,000,000+, same seeds for v2 and v2.1, 10,000 battles per variant in the fitted board mix:
- fitted S **99.02** vs v2 98.68 (+0.34 pp, z 4.63);
- worst case over the plausible board mixes 95.81 (v2 95.72);
- rank 1 with probability 99.98% (1,800-battle bootstrap).

Trade-off: the private `aggressive` Cynthia drops from 97.3% to 49.1%. No plausible board mix uses it; v2 stays available as the hedge.

Details: reports/S8_hedge.md.
