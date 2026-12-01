# Cynthia's Gauntlet: Official Rulebook

**A Pokémon Data Science Hackathon by Custodia × WiTS**

24 to 28 November 2026 · Open to IIT Madras students only

---

## At a Glance

| | |
|---|---|
| **Goal** | Build a team of 6 Pokémon (and optionally a battle policy) that beats Cynthia |
| **Who** | IIT Madras students, solo or in teams of up to 4 |
| **Registration closes** | 23 November, 11:59 PM |
| **Event starts** | 24 November, 11:00 AM |
| **Submission deadline** | 28 November, 11:59 PM |
| **Results** | Announced between 1 and 5 December |
| **Winners decided by** | Win rate on hidden seeds |
| **Prize pool** | ₹5,000 |

All times are in Indian Standard Time (IST).

---

## 1. The Challenge

Cynthia is a scripted opponent inside a custom Pokémon battle simulator. Your job is to **build a team of 6 Pokémon that beats her**. You can also write a **battle policy**, which is code that decides what your team does each turn.

You can win with data analysis, search, optimization, hand-written heuristics, or machine learning. Machine learning is allowed but never required.

**Winners are decided only by win rate on hidden seeds.**

---

## 2. Who Can Participate

- This event is open to **IIT Madras students only**. Every team member must be an IIT Madras student.
- **Team size is 1 to 4 members.** Solo entries are allowed and are judged exactly like teams.
- Each person can belong to **only one** team.

### Registration

Register through the official Google Form. You will need:

- Team name
- Email (registered with Custodia)
- WhatsApp number
- GitHub profile link
- Names and Gmails of all team members
- Team logo and banner (file names must match your team name)

**Registration closes on 23 November at 11:59 PM.**

---

## 3. Schedule

| Date and time | What happens |
|---|---|
| **23 Nov, 11:59 PM** | Registration closes |
| **24 Nov, 11:00 AM** | Event starts. The tournament package (`CynthiaXCustodia.zip`) and data are released |
| **24 to 28 Nov** | Build, test, and improve your team and policy locally |
| **28 Nov, 11:59 PM** | **Submission deadline** |
| **1 to 5 Dec** | Results announced |

There is no checkpoint. You have one deadline.

---

## 4. What You Get (The ZIP Package)

The tournament simulator is distributed directly to participants as a self-contained ZIP archive (`CynthiaXCustodia.zip`). It requires zero external pip packages and runs locally on standard Python 3.10+.

Inside the ZIP you get:
- **The battle simulator & local Web UI**, written in pure Python.
- **Data files** for Gen 1 to 4 Pokémon: stats, types, moves, learnsets, the type chart, and the point-cost table.
- **The public Cynthia variant** (`variants/public.json`), whose team and behaviour are visible, for local practice.
- **A baseline policy and search-optimized policy** (`engine/baseline_policy.py`, `examples/best_policy.py`, `policy.py`).
- **A team validator** that checks whether your team is legal.
- **Local batch evaluation tools** (`run_1000_eval.py` and the UI evaluator) using multi-core processing.

### How to Open and Close the Simulator:
1. **Extract:** Right-click `CynthiaXCustodia.zip` and extract all files to a folder.
2. **Open Terminal:** Open a terminal / command prompt in that extracted folder.
3. **Start the Local Server:**
   ```bash
   python -m ui.server
   ```
   *(Keep this terminal window open while using the simulator)*
4. **Open UI in Browser:** Navigate to **`http://localhost:8000`**.
5. **Close the Server:** When you are finished testing, switch back to the terminal and press **`Ctrl + C`** to shut down the server.

The data comes from PokéAPI, which is released under the BSD-3-Clause licence. Pokémon and Pokémon character names are trademarks of Nintendo. This event is not affiliated with or endorsed by Nintendo or The Pokémon Company.

---

## 5. How Battles Work

- **Gen 4 rules.** You can use any Pokémon and move from Gens 1 to 4, with Gen 4 base stats, types, move values, and the Gen 4 type chart. There is no Fairy type.
- **6v6 singles**, with every Pokémon at **Level 50**.
- **Fixed stats.** Every Pokémon has IVs of 31, EVs of 0, and a neutral nature. EVs cannot be changed.
- **No abilities, items, weather, or doubles.**
- **PP is tracked.** A move with no PP left cannot be used. A Pokémon with no PP on any move uses Struggle.
- **Supported moves.** The simulator supports damage moves, status conditions (burn, paralysis, poison, sleep, freeze, confusion), flinching, stat changes, draining, healing, multi-hit moves, and critical hits. A small number of unusual moves are not supported. The full list is published with the simulator, and the validator rejects any team that uses an unsupported move.
- **Winning.** You win a battle when all of Cynthia's Pokémon have fainted.
- **Turn limit.** A battle lasts at most 200 turns. Reaching the limit counts as a loss.
- **Determinism.** All randomness comes from one seeded random number generator. The same seed and the same inputs always give the same result on every machine.

---

## 6. Team Rules

Your team must pass the validator to be accepted. A team is legal only if all of these are true:

1. It has **exactly 6 Pokémon**, all different species. **No duplicates.**
2. Every Pokémon has **exactly 4 moves**, and each move is one that Pokémon can learn in Gen 4.
3. The total cost of your 6 Pokémon, from the point-cost table, is **no more than 40 points**.
4. Every Pokémon is from Gens 1 to 4, in its **base form**. Alternate forms such as Deoxys Attack or Rotom Wash are not allowed.
5. **No Legendary or Mythical Pokémon.**
6. No unsupported moves.

Illegal teams are rejected and cannot be evaluated.

The point-cost table is published with the simulator. Organizers may adjust the budget cap before the event starts. Any change will be announced on the WhatsApp community.

---

## 7. Cynthia and Her Variants

Cynthia is a scripted opponent, and her behaviour is deterministic for a given seed. She appears in **three variants**:

- **Public variant:** included in the ZIP (`variants/public.json`) for practice. Her team and behaviour are visible to everyone.
- **Two hidden variants:** not revealed until after the deadline. Their teams and behaviour may be different.

Because of this, you cannot build a counter-team to one fixed opponent. Build a team and a policy that are strong in general.

---

## 8. Submissions

### What to submit

You submit through the official submission form, which will be shared on the WhatsApp community. Your submission has two parts:

1. **Your files:**

| File | Required? | Description |
|---|---|---|
| `team.json` | **Required** | Your 6 Pokémon and their 4 moves each |
| `policy.py` | Optional | Your battle policy. If you do not submit one, the baseline policy is used |

2. **Your GitHub repository link.** The repository must contain the same `team.json` and `policy.py` that you submitted, and a short `README.md` explaining how to run your solution.

**Make your repository public after you submit.** Organizers may check it against your submitted files.

A team-only submission that uses the baseline policy is completely valid.

### What is a battle policy?

Your team decides **who** fights. Your policy decides **how** they fight. Each turn, the simulator gives your policy the current battle state: your Pokémon's HP, moves and PP, and the public information about Cynthia's active Pokémon. Your policy returns an action, either to use one of your moves or to switch Pokémon. A policy is a Python function called `choose_move(state)`. The exact format is in the simulator documentation.

### Policy limits

- Your policy has **1 second per turn**.
- If your policy crashes, times out, or returns an illegal action, **the baseline policy plays that turn** and the battle continues.
- Policies run in a restricted environment with no network access and limited time and memory.

### Deadline

The deadline is **28 November at 11:59 PM**. You can resubmit as many times as you like before the deadline, and **only your latest submission before the deadline is evaluated**. Nothing submitted after the deadline is accepted.

---

## 9. Evaluation and Scoring

- The Custodia developers run every submitted team in the simulator.
- The final evaluation is **100 battles on hidden seeds**, spread equally across Cynthia's three variants.
- **Your score is your win rate.** Nothing else is judged. There is no report or presentation.
- **Tie-break:** if two teams have the same win rate, the team with the lower average number of turns in its won battles ranks higher.
- Results are final once published.

---

## 10. Prizes

The total prize pool is **₹5,000**.

| Rank | Prize |
|---|---|
| 1st | ₹2,500 |
| 2nd | ₹1,500 |
| 3rd | ₹1,000 |

Prize money is paid to the **team lead**.

---

## 11. Allowed and Not Allowed

### Allowed

- Machine learning, data analysis, matchup tables, search, optimization, and simulation
- Hand-written heuristics and opponent modelling from the public variant
- Running thousands of practice battles on your own machine
- Discussing ideas in general with other teams

### Not allowed

- Network access or external processes inside your policy
- Sharing your team or code with other teams
- Entering more than one team, or splitting a team to enter more than once
- Submitting changes after the deadline

---

## 12. Code of Conduct and Disputes

- Be respectful to every participant and organizer, whatever their experience level.
- Give credit for any data, library, or idea you use.
- Organizers may warn, penalize, or disqualify any entry that breaks these rules or their spirit.
- **The organizers' decision is final.**

---

## 13. Contact and Updates

- Email: **youtubecustodia@gmail.com**
- WhatsApp community for announcements and questions: https://chat.whatsapp.com/KWEn4uqv6YcFmG4EFsjvyK

Please check the community regularly, because all important announcements will be shared there.

*Good luck, trainers. Cynthia is waiting.*
