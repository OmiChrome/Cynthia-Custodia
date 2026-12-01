# 📖 A Note to Participants — Cynthia's Gauntlet

**When:** 24–28 November 2026 · **Deadline:** 28 November, 11:59 PM IST  
**What:** Build a team of 6 Pokémon (40-point budget) — and optionally a battle policy — to beat Cynthia in a deterministic Gen 4 simulator.

Read this once before you start; it will save you hours. The full rules are in `docs/rulebook.txt`, the engine details in `docs/SIMULATOR_SPEC.md`.

---

## 🏆 The Challenge

Beat Cynthia's team in a Gen 4 singles battle. You bring a **team** (`team.json`, required) and optionally a **battle policy** (`policy.py`). Your score is your **win rate on 100 hidden battles**, split evenly across her three variants. No luck, no judging panel — same seed and same inputs always produce the same battle, on every machine.

---

## 👥 Building Your Team (`team.json`)

Your team must pass every rule — the validator checks all of them:

| Rule | Value |
|---|---|
| Team size | Exactly **6** Pokémon, no duplicate species |
| Budget | Total **≤ 40 points** per the point-cost table |
| Moves | Exactly **4** per Pokémon, each from its Gen 4 learnset |
| Forms | Base forms only (no Deoxys-Attack, Rotom-Wash, etc.) |
| Ban list | No Legendaries, no Mythicals |
| Normalization | Level 50, neutral nature, 31 IVs, 0 EVs |
| Not in the engine | No abilities, items, weather, or doubles |

⚠️ **Not every legal move is supported.** A few unusual moves are rejected by the validator; the full list is `config/unsupported_moves.json`. The team builder only offers supported moves, so build there if you can — pasting raw JSON with a banned move will be rejected.

💡 **Type coverage wins games.** `examples/best_team.json` is a verified-legal 40/40 starting point — but it is a template, not a benchmark: it loses to the public bot as-is. Take it apart, improve the matchups, and test every change.

---

## 🧠 Writing a Policy (`policy.py`, optional)

No policy? A built-in baseline plays your team, and a team-only submission is completely valid. Bring one and you control every decision:

```python
def choose_move(state: dict) -> dict:
    # return {"action": "move",   "index": 0..3}
    #     or {"action": "switch", "index": 0..5}
    #     or {"action": "struggle"}
```

- `state` gives you your full party (stats, HP, status, stat stages, moves + PP), the opponent's active Pokémon (species, types, HP%, moves seen so far), the turn number, battle history, and `legal_actions`.
- **Never rely on hidden information** — seeds, Cynthia's unrevealed team, or her variant. It is not in `state`, and that is enforced.
- **Safety net:** A crash, a turn over 1 second, or an illegal action just means the baseline plays that turn. You are not disqualified — but write robust code, because silent fallbacks hide bugs.
- **Validate first:** `python -m engine.policy --check policy.py` runs the security scan and three sample turns. The simulator's **Battle Policy** button does the same in the browser.
- **Forbidden:** Imports such as `os`, `sys`, `socket`, `subprocess`, `threading`, and builtins such as `open`, `eval`, `exec`. The AST scanner rejects them before any battle runs. Pure Python only — everything you need arrives in `state`.
- Start from `examples/example_policy.py` (short, readable, greedy) and compare against `examples/best_policy.py` (stronger search-based baseline).

---

## 🧪 How to Run and Test (Local ZIP)

The simulator is 100% self-contained in the provided **`CynthiaXCustodia.zip`** package. It runs locally on your machine with **zero external pip dependencies** (standard Python 3.10+).

### 1. Starting the Simulator (Web UI)
1. **Extract the ZIP:** Right-click `CynthiaXCustodia.zip` and extract all files to a folder.
2. **Open Terminal / Command Prompt:**
   - Open that extracted folder.
   - Click the folder path bar at the top of File Explorer, type `cmd` or `powershell`, and press Enter.
3. **Start the Local Server:**
   ```bash
   python -m ui.server
   ```
   *(Keep this terminal window open while testing)*
4. **Open in Browser:** Navigate to **`http://localhost:8000`**.
   - Build your team in the interactive Team Builder.
   - Paste or test your custom policy in **Battle Policy → Check Policy → Save & Apply**.
   - Run live visual battles or batch evaluate (100, 250, 500, or 1000 seeds) running in parallel across your local CPU cores.

### 2. Closing the Simulator
- When you are finished, switch back to the terminal window and press **`Ctrl + C`** to stop and close the server.

### 3. Headless CLI Testing (Optional)
If you prefer running evaluations directly in your terminal:
```bash
python run_1000_eval.py
```
Or to run the full unit test suite:
```bash
pytest
```

---

## ⚖️ How You'll Be Judged

Your submission plays **100 battles on hidden seeds, spread as evenly as possible across Cynthia's three variants** (34 / 33 / 33). The public variant in the ZIP is for practice; the hidden ones may use different teams and behaviour, so build general coverage — not a counter-team to one fixed opponent.

```
Score = overall win rate × 100        (e.g. 51 wins of 100 → 51.0)
```

**Tie-break:** Lower average number of turns in your won battles ranks higher — win fast, not just often.

Edge cases: Reaching the 200-turn limit counts as a **loss**; an illegal team is disqualified; a policy that fails validation is not used, and the baseline plays instead.

---

## 📋 Submission Checklist

- [ ] `team.json` — 6 Pokémon, ≤40 points, 4 supported moves each, validates clean
- [ ] `policy.py` *(optional)* — passes `--check`, no forbidden imports, respects `legal_actions`
- [ ] `README.md` — your strategy, what the policy does, who did what
- [ ] GitHub repository, made **public** after submission, matching your uploaded files
- [ ] Tested on many seeds — not just the ones you tuned on

---

## 🛡️ Fair Play

The engine is deterministic and open: organizers can reproduce any disputed battle exactly. Anything the engine does not hand you in `state` is off-limits — do not try to read the RNG, hidden variants, or files outside your observation. The scanner, the sandbox, and evaluation logs enforce this automatically. Do not modify the simulator or evaluator in your submission.

**Cynthia is beatable.** Teams that cover her weaknesses and survive many seeds do win — but your first draft almost certainly won't. Iterate, measure, and trust the numbers over your intuition.

Good luck, and have fun. 🎮

*Questions? Ask in the tournament WhatsApp channel — and check `docs/rulebook.txt` and `docs/SIMULATOR_SPEC.md` before asking something already answered there.*
