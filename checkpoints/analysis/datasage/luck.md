### Luck ceiling: datasage

| variant | N | real win | real CI | structural win (all removed) | net luck pp | z | luck losses | structural losses | lucky wins | luck ceiling | ceiling CI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| aggressive | 1000 | 70.6% | 67.7-73.3 | 100.0% | -29.4 | +17.15 | 294 | 0 | 0 | 100.0% | 99.6-100.0 |
| patient | 1000 | 71.9% | 69.0-74.6 | 100.0% | -28.1 | +16.76 | 281 | 0 | 0 | 100.0% | 99.6-100.0 |
| public | 1000 | 52.7% | 49.6-55.8 | 47.0% | +5.7 | -4.94 | 38 | 435 | 95 | 56.5% | 53.4-59.5 |
| pooled | 3000 | 65.1% | 63.3-66.8 | 82.3% | -17.3 | +19.47 | 613 | 435 | 95 | 85.5% | 84.2-86.7 |

Single-factor flips on losses (N losses = 1048): crit 250, miss 15, roll 400; losses by number of single flips {0: 476, 1: 487, 2: 77, 3: 8}; luck losses that need a combination of factors: 84.
Converse (wins that a single removal turns into losses): {'crit': 250, 'miss': 194, 'roll': 81}; lucky wins (win only with luck) = 95.
Replays with a removed real miss: 629; with a removed real crit: 2319. A miss removal can shift the later draw stream (see docstring).
