# Default Player Policy (Baseline)

## Overview
The default policy controls the player's team in the simulator whenever a custom decision script is not provided (e.g. in the practice web UI or baseline benchmarks).

To ensure complete fairness, transparency, and a level playing field, the default player policy is built directly from the **same unified decision engine** as the opponent Cynthia, but configured with **weaker parameters**. This ensures that battle outcomes are determined by team composition and move quality, rather than random noise.

---

## Architecture & Configuration

The default player policy is implemented in `engine/baseline_policy.py` using `engine/ai_core.py` and `engine/ai_search.py`.

### Parameter Specification (`BASELINE_CONFIG`)
- **Evaluation Level**: Level 3 (Expected Damage + KO Awareness + Matchup-aware replacement).
- **Search Depth**: 1 (Shallow lookahead evaluating direct consequences of moves).
- **Node Budget**: 50 nodes (Fast, bounded evaluation under 5 ms per turn).
- **Time Budget**: 10.0 ms per turn.
- **Opponent Prediction (`p_predict`)**: `0.0` (Zero prediction; assumes minimax / standard responses without modeling opponent tendencies).
- **Switching Strategy**:
  - Tactical switching is disabled during active turns (`search_depth=1` prioritizes move actions).
  - Forced switches (upon faint) select the healthiest bench teammate with the best defensive and offensive type matchup.
- **Aggression**: `1.0` (Balanced evaluation of expected damage).
- **Status Weight**: `1.0`.
- **Priority Weight**: `1.0`.

---

## Decision Logic

1. **Move Selection**:
   - Scores each legal move using expected damage accounting for:
     - Base power, physical/special split, attack vs. defense stats and stat stages.
     - Type effectiveness (including dual-type multipliers and immunities).
     - Same-Type Attack Bonus (STAB = 1.5x).
     - Burn reduction (0.5x for physical moves).
     - Move accuracy and average damage roll (85..100).
     - Critical hit expectation.
   - **Guaranteed KOs**: If a move is guaranteed to faint the opposing active Pokémon at the minimum damage roll (85), it receives top priority.
   - **Priority Finishes**: Priority moves are prioritized if the player is slower and faces incoming lethal threat.
   - **PP Awareness**: Moves with 0 PP cannot be selected. Low-PP moves (<= 2 PP) are conserved if an alternative move achieves similar damage.

2. **Forced Bench Replacements**:
   - When the active Pokémon faints, the policy scores all available bench Pokémon:
     $$\text{Score} = \text{Offense} - \text{Threat} + \text{Speed Advantage}$$
   - Sends in the teammate that takes minimal threat from the opponent's revealed types while maximizing outgoing damage.

3. **Fallback Safety**:
   - Any malformed state or unexpected exception is caught and deterministically falls back to the first legal move or action, guaranteeing zero crashes.
