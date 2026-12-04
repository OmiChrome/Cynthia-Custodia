**Safe pick for unknown tests**: v2 with Heracross in place of Weavile. Submit `submission/team_safe.json` + `submission/policy_v2.py`.

Generalization: 100 unseen Cynthia teams (Session 5 fresh pool), 500 battles each, seeds 90,000,000+, original vendor/sim, policy sandboxed, no Giratina swap:

| pick | fitted S | mean G | worst-25% G | aggressive | patient |
|---|:-:|:-:|:-:|:-:|:-:|
| Safe (this release) | 98.45 | **82.77** | **49.97** | 98.8 | 98.0 |
| Leaderboard (v2.1) | 98.97 | 71.32 | 27.42 | 46.6 | 71.0 |
| v2 | 98.76 | 79.36 | 44.99 | 97.0 | 67.8 |

Use v2.1 for the board's known mix. Use this release when the opponents are unknown. Details: reports/S8_hedge.md.
