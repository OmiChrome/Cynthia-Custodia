### Luck ceiling: meomeow

| variant | N | real win | real CI | structural win (all removed) | net luck pp | z | luck losses | structural losses | lucky wins | luck ceiling | ceiling CI |
|---|---|---|---|---|---|---|---|---|---|---|---|
| aggressive | 1000 | 100.0% | 99.6-100.0 | 100.0% | +0.0 | +0.00 | 0 | 0 | 0 | 100.0% | 99.6-100.0 |
| patient | 1000 | 72.5% | 69.7-75.2 | 100.0% | -27.5 | +16.58 | 275 | 0 | 0 | 100.0% | 99.6-100.0 |
| public | 1000 | 34.6% | 31.7-37.6 | 8.9% | +25.7 | -13.60 | 50 | 604 | 307 | 39.6% | 36.6-42.7 |
| pooled | 3000 | 69.0% | 67.4-70.7 | 69.6% | -0.6 | +0.72 | 325 | 604 | 307 | 79.9% | 78.4-81.3 |

Single-factor flips on losses (N losses = 929): crit 128, miss 237, roll 163; losses by number of single flips {0: 528, 1: 281, 2: 113, 3: 7}; luck losses that need a combination of factors: 13.
Converse (wins that a single removal turns into losses): {'crit': 230, 'miss': 11, 'roll': 197}; lucky wins (win only with luck) = 307.
Replays with a removed real miss: 853; with a removed real crit: 2167. A miss removal can shift the later draw stream (see docstring).
