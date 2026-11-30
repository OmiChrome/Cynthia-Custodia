"""Example participant policy for Cynthia's Gauntlet.

Copy this file, rename it ``policy.py``, and customize ``choose_move(state)``.

Required interface
------------------
Your file MUST define a top-level function:

    def choose_move(state: dict) -> dict

Return one of:
  {"action": "move",   "index": <0-3>}   - use move in slot <index>
  {"action": "switch", "index": <0-5>}   - switch to party slot <index>
  {"action": "struggle"}                 - use Struggle when out of PP

Any invalid action, exception, or timeout (> 1.0s per turn) automatically
falls back to the organizer's baseline policy for that turn.

Validate your policy before running battles:
    python -m engine.policy --check examples/example_policy.py
"""

# Complete Gen 4 (17-type) offensive effectiveness chart
_SUPER: dict[str, set[str]] = {
    "normal":   set(),
    "fire":     {"grass", "ice", "bug", "steel"},
    "water":    {"fire", "ground", "rock"},
    "grass":    {"water", "ground", "rock"},
    "electric": {"water", "flying"},
    "ice":      {"grass", "ground", "flying", "dragon"},
    "fighting": {"normal", "ice", "rock", "dark", "steel"},
    "poison":   {"grass"},
    "ground":   {"fire", "electric", "poison", "rock", "steel"},
    "flying":   {"grass", "fighting", "bug"},
    "psychic":  {"fighting", "poison"},
    "bug":      {"grass", "psychic", "dark"},
    "rock":     {"fire", "ice", "flying", "bug"},
    "ghost":    {"psychic", "ghost"},
    "dragon":   {"dragon"},
    "dark":     {"psychic", "ghost"},
    "steel":    {"ice", "rock"},
}

_NOT_VERY: dict[str, set[str]] = {
    "normal":   {"rock", "steel"},
    "fire":     {"fire", "water", "rock", "dragon"},
    "water":    {"water", "grass", "dragon"},
    "grass":    {"fire", "grass", "poison", "flying", "bug", "dragon", "steel"},
    "electric": {"electric", "grass", "dragon"},
    "ice":      {"fire", "water", "ice", "steel"},
    "fighting": {"poison", "flying", "psychic", "bug"},
    "poison":   {"poison", "ground", "rock", "ghost"},
    "ground":   {"grass", "bug"},
    "flying":   {"electric", "rock", "steel"},
    "psychic":  {"psychic", "steel"},
    "bug":      {"fire", "fighting", "poison", "flying", "ghost", "steel"},
    "rock":     {"fighting", "ground", "steel"},
    "ghost":    {"dark", "steel"},
    "dragon":   {"steel"},
    "dark":     {"fighting", "dark", "steel"},
    "steel":    {"fire", "water", "electric", "steel"},
}

_IMMUNE: dict[str, set[str]] = {
    "normal":   {"ghost"},
    "fighting": {"ghost"},
    "electric": {"ground"},
    "ground":   {"flying"},
    "poison":   {"steel"},
    "psychic":  {"dark"},
    "ghost":    {"normal"},
}


def _eff(move_type: str, def_types: list[str]) -> float:
    """Compute Gen 4 type effectiveness multiplier."""
    mult = 1.0
    imm = _IMMUNE.get(move_type, set())
    sup = _SUPER.get(move_type, set())
    nve = _NOT_VERY.get(move_type, set())
    for d in def_types:
        if d in imm:
            return 0.0
        if d in sup:
            mult *= 2.0
        elif d in nve:
            mult *= 0.5
    return mult


def choose_move(state: dict) -> dict:
    """Return the legal move with the highest expected damage (power * acc * STAB * eff)."""
    legal = state.get("legal_actions", [])
    if not legal:
        return {"action": "struggle"}

    move_actions = [a for a in legal if a.get("action") == "move"]
    switch_actions = [a for a in legal if a.get("action") == "switch"]

    if not move_actions:
        return switch_actions[0] if switch_actions else {"action": "struggle"}

    if any(a.get("action") == "struggle" for a in legal):
        return {"action": "struggle"}

    opp_types = state.get("opponent_active", {}).get("types", [])
    own = state.get("active_pokemon", {})
    own_types = own.get("types", [])
    moves = own.get("moves", [])

    best_action = move_actions[0]
    best_score = -1.0

    for a in move_actions:
        idx = a.get("index", 0)
        if idx >= len(moves):
            continue
        m = moves[idx]
        power = m.get("power") or 0
        acc = (m.get("accuracy") or 100) / 100.0
        m_type = m.get("type", "normal")
        stab = 1.5 if m_type in own_types else 1.0
        eff = _eff(m_type, opp_types)
        score = power * acc * stab * eff

        if score > best_score:
            best_score = score
            best_action = a

    return best_action
